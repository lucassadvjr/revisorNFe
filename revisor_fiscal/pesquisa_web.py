"""Pesquisa web para itens sem fonte legal específica, antes do parecer.

Pergunta ao Gemini com Google Search sobre o fundamento de cada pendência interpretativa sem
fonte vinculada. Só viram fontes citáveis as páginas de domínios oficiais (conferidos pelo host
da URL final, depois do redirecionamento da busca). O resumo é do modelo: é marcado como tal e o
parecer recomenda conferir o texto vigente. A busca complementar tem orçamento próprio.
O cache em memória guarda candidatos e resumos por contexto e versão da consulta.
"""
import hashlib
import re
from collections import OrderedDict
from collections.abc import Callable
from datetime import date
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from threading import Lock
from time import monotonic, perf_counter
from urllib.parse import urljoin, urlsplit

from . import parametros
from .chave_fiscal import cests_citados
from .regras import REGRAS

INSTRUCOES_PESQUISA = (Path(__file__).resolve().parent.parent / "PESQUISA_FISCAL.md").read_text(
    encoding="utf-8-sig",
).strip()
MAX_PERGUNTAS = 4
MAX_COMPLEMENTOS = 2
VERSAO_CACHE = "pesquisa-fiscal-2"  # 2: fontes impertinentes à regra deixam de contar (12/12/2026)
TTL_CACHE_SEGUNDOS = 3600
MAX_CACHE = 128
MARCADOR_LACUNA = "COBERTURA_INSUFICIENTE"
REGRAS_PESQUISAVEIS = {
    "NCM_CEST", "CBENEF", "CESTA_ART3", "ART39", "ST_ENTRADA", "MG_ST_ENTRADA", "PMPF",
    "ICMS_PESCADO", "REFERENCIA_DECLARADA", "IBSCBS_ENQUADRAMENTO", "PIS_COFINS",
}
TRIBUTO_PESQUISA = {"IBSCBS_ENQUADRAMENTO": "IBS/CBS", "PIS_COFINS": "PIS/COFINS",
                   "REFERENCIA_DECLARADA": "vigência da referência fiscal declarada"}
FONTES_UF = {"MG": "SEF/MG", "SP": "SEFAZ/SP"}
MATERIAL_MG = ("Consulte o Anexo VII do RICMS/MG e, se a operação for interestadual, "
               "identifique o acordo aplicável e a responsabilidade pela retenção. ")

# Resultados positivos têm validade de uma hora. Falhas e ausência de fontes não são reutilizadas.
_CACHE: OrderedDict[str, tuple[float, str, tuple[str, ...], str]] = OrderedDict()
_TRAVA_CACHE = Lock()


def fonte_especifica(fonte: dict, regra: str, item: dict) -> bool:
    """Confere se a referência local foi vinculada à questão que está em análise."""
    if fonte.get("geral") or fonte.get("origem") == "pesquisa_web":
        return False
    ncm, beneficio = fonte.get("ncm"), fonte.get("cbenef")
    if not (ncm or beneficio) or (ncm and ncm != item.get("ncm")) or (beneficio and beneficio != item.get("cbenef")):
        return False
    # A22: fonte de CEST vinculada só pelo NCM vale para o item com CEST apenas se citar esse CEST.
    cest = re.sub(r"\D", "", str(item.get("cest") or ""))
    if regra == "NCM_CEST" and cest:
        texto = " ".join(str(fonte.get(c) or "") for c in ("codigo", "dispositivo", "resumo"))
        if cest not in cests_citados(texto) and cest not in re.sub(r"\D", " ", texto).split():
            return False
    # Cadastros anteriores já permitem reconhecer o vínculo exato pelo cBenef.
    return fonte.get("regra") == regra or (regra == "CBENEF" and bool(beneficio))


def perguntas(dados: dict) -> list[dict]:
    """Uma pergunta por (regra, NCM, código) pendente sem fonte específica vinculada ao item."""
    fontes_por_item: dict[int, list[dict]] = {}
    for fonte in dados.get("fontes_legais", []):
        for numero in fonte.get("itens", []):
            fontes_por_item.setdefault(numero, []).append(fonte)
    itens = {item["numero"]: item for item in dados.get("itens", [])}
    destino = dados.get("uf_destinatario") or "SP"
    origem = dados.get("uf_emitente") or "não informada"
    contexto = dados.get("contexto_declarado") or {}
    cnae = str(contexto.get("cnae") or "")
    cnae = cnae if re.fullmatch(r"[0-9]{7}", cnae) else "não informado"
    atividade = contexto.get("atividade") or ""
    atividade = atividade if atividade in {"atacadista", "fabricante", "varejista", "outra"} else "não informada"
    operacao = dados.get("operacao") or {}
    autoridades = ", ".join(dict.fromkeys(FONTES_UF[uf] for uf in (origem, destino) if uf in FONTES_UF))
    vistas, saida = set(), []
    achados = sorted(dados.get("achados", []), key=lambda a: (
        a.get("severidade") != "erro", a.get("regra") not in {"ST_ENTRADA", "MG_ST_ENTRADA"},
    ))
    for achado in achados:
        if achado.get("regra") not in REGRAS_PESQUISAVEIS or achado.get("severidade") == "cobertura":
            continue
        numero = achado.get("item")
        item = itens.get(numero)
        regra = achado["regra"]
        decisao = dados.get("decisoes_alertas", {}).get(achado.get("mensagem"))
        if item is None or decisao == "correto" or any(
            fonte_especifica(fonte, regra, item) for fonte in fontes_por_item.get(numero, [])
        ):
            continue
        chave = (regra, item.get("ncm"), item.get("cbenef"), item.get("cest"),
                 item.get("cfop"), item.get("cst"), item.get("csosn"), item.get("descricao"))
        if chave in vistas:
            itens_pergunta = next(p for p in saida if p["chave"] == chave)["itens"]
            if numero not in itens_pergunta:
                itens_pergunta.append(numero)
            continue
        if len(saida) >= MAX_PERGUNTAS:
            continue
        vistas.add(chave)
        codigo = " · ".join(filter(None, (item.get("cbenef") and f"cBenef {item['cbenef']}",
                                          item.get("cest") and f"CEST {item['cest']}")))
        saida.append({"chave": chave, "regra": regra, "itens": [numero], "pergunta": (
            f"Identifique a norma vigente na emissão ({dados.get('emissao') or 'data não informada'}) "
            f"para {TRIBUTO_PESQUISA.get(regra, 'ICMS')} na rota {origem} → {destino}. "
            f"Produto: {str(item.get('descricao') or '')[:160]} (NCM {item.get('ncm')}"
            f"{', ' + codigo if codigo else ''}, CST/CSOSN {item.get('cst') or item.get('csosn')}, CFOP {item.get('cfop')}). "
            f"Finalidade: {dados.get('finalidade_compra') or 'não informada'}. "
            f"Tipo e destino declarados da NF-e: {operacao.get('tipo') or 'não informado'}, "
            f"{operacao.get('destino') or 'não informado'}. "
            f"CNAE principal declarado: {cnae}. Atividade efetiva declarada: {atividade}. "
            "Não deduza a atividade efetiva pelo CFOP nem pelo cadastro. "
            f"Regimes declarados: emitente {dados.get('regime_emitente') or 'não informado'}, "
            f"destinatário {dados.get('regime_destinatario') or 'não informado'}. "
            f"Ponto a esclarecer: {REGRAS[regra].descricao}. "
            + ("Atos citados no documento: "
               + ", ".join(r["referencia"] for r in item.get("referencias_declaradas", [])) + ". "
               if regra == "REFERENCIA_DECLARADA" else "")
            + (MATERIAL_MG if regra == "MG_ST_ENTRADA" else "")
            + f"Use somente fontes oficiais ({autoridades or 'SEFAZ competente'}, CONFAZ, Planalto, Receita Federal). "
              "Responda em até cinco linhas, com ato, dispositivo, condições e vigência histórica. "
              "Confira exceções, alterações e revogações na data de emissão. "
            + ("Distinga o CEST exigível da incidência de ICMS-ST e compare código NCM exato, posição e descrição legal. "
               if regra == "NCM_CEST" else "")
            + f"Se faltar evidência, indique {MARCADOR_LACUNA} e diga qual verificação resta. "
              "Ausência de resultado não demonstra inexistência de obrigação.")})
    return saida


def url_final(uri: str, abrir=HTTPSConnection) -> str:
    """Segue até 3 redirecionamentos com HEAD para revelar o endereço real da fonte."""
    for _ in range(3):
        partes = urlsplit(uri)
        if (partes.scheme not in ("https", "http") or not partes.hostname or partes.username is not None
                or partes.port not in (None, 443 if partes.scheme == "https" else 80)):
            return ""
        # Só é necessário abrir endereços oficiais e o intermediário do grounding.
        if not (parametros.dominio_oficial(partes.hostname, parametros.DOMINIOS_OFICIAIS)
                or partes.hostname == "vertexaisearch.cloud.google.com"):
            return uri
        classe = abrir if partes.scheme == "https" else HTTPConnection
        conexao = classe(partes.hostname, partes.port, timeout=8)
        try:
            conexao.request("HEAD", (partes.path or "/") + (f"?{partes.query}" if partes.query else ""),
                            headers={"User-Agent": "RevisorFiscal/1.0"})
            resposta = conexao.getresponse()
            destino = resposta.getheader("Location")
            if resposta.status not in (301, 302, 303, 307, 308) or not destino:
                return uri
            uri = urljoin(uri, destino)
        except OSError:
            return uri
        finally:
            conexao.close()
    return uri


# Normas identificáveis pela URL e as regras em que podem sustentar uma resposta. Norma fora desta lista segue como
# candidata a conferir; norma da lista fora da sua regra é impertinente. Simplificação local revisada em 12/12/2026:
# não substitui a leitura do dispositivo, da vigência e da hipótese na página.
NORMAS_POR_URL = (
    (re.compile(r"lcp?123\b", re.I), frozenset()),  # LC 123/2006 (Simples Nacional): nenhuma regra pesquisável
    (re.compile(r"lcp?214\b", re.I), frozenset({"IBSCBS_ENQUADRAMENTO"})),
    (re.compile(r"\bl?(10637|10833)\b", re.I), frozenset({"PIS_COFINS"})),
    (re.compile(r"cv142_18", re.I), frozenset({"NCM_CEST", "ST_ENTRADA", "MG_ST_ENTRADA", "PMPF"})),
    (re.compile(r"cv190_17", re.I), frozenset({"CBENEF"})),
)


def pertinente(url: str, regra: str) -> bool:
    """A URL identifica uma norma conhecida que não trata da regra? Então não sustenta a resposta."""
    caminho = urlsplit(url).path
    for padrao, regras in NORMAS_POR_URL:
        if padrao.search(caminho):
            return regra in regras
    return True


def prioridade_fonte(url: str) -> int:
    """Ordena candidatos por tipo de documento, sem decidir a aplicabilidade."""
    partes = urlsplit(url)
    host = (partes.hostname or "").removeprefix("www.")
    caminho = partes.path.casefold()
    if (host == "legislacao.fazenda.sp.gov.br" and ("respostasdeconsultas" in caminho or "/rc" in caminho)
            or host == "normas.receita.fazenda.gov.br" and "sijut2consulta/consulta.action" in caminho):
        return 3
    if (host in {"nfe.fazenda.gov.br", "dfe-portal.svrs.rs.gov.br", "sped.rfb.gov.br"}
            or host == "portal.fazenda.sp.gov.br" and "cbenef" in caminho
            or host == "gov.br" and ("tipi.pdf" in caminho or "classificacao-fiscal-de-mercadorias" in caminho)):
        return 2
    if (host in {"legislacao.fazenda.sp.gov.br", "normas.receita.fazenda.gov.br", "in.gov.br", "planalto.gov.br"}
            or host == "confaz.fazenda.gov.br" and caminho.startswith("/legislacao")
            or host == "fazenda.mg.gov.br" and "legislacao" in caminho
            or host == "gov.br" and caminho.startswith("/receitafederal/pt-br/acesso-a-informacao/legislacao")):
        return 1
    return 4


def _fontes_oficiais(encontradas: list[dict], resolver: Callable[[str], str],
                     dominios: list[str]) -> tuple[tuple[str, ...], int]:
    oficiais = []
    descartadas = 0
    for fonte in encontradas:
        try:
            endereco = resolver(fonte["uri"]) or ""
            url = urlsplit(endereco)
            aceito = (url.scheme == "https" and url.username is None and url.port in (None, 443)
                      and parametros.dominio_oficial(url.hostname or "", dominios))
        except (KeyError, TypeError, ValueError, OSError):
            aceito = False
        if aceito:
            oficiais.append(endereco)
        else:
            descartadas += 1
    return tuple(sorted(dict.fromkeys(oficiais), key=prioridade_fonte)), descartadas


def _chave_cache(pergunta: str, dominios: list[str], identidade: tuple[str, str]) -> str:
    dados = (VERSAO_CACHE, INSTRUCOES_PESQUISA, *identidade, *sorted(dominios), pergunta)
    return hashlib.sha256("\x00".join(dados).encode()).hexdigest()


def _ler_cache(chave: str) -> tuple[str, tuple[str, ...], str] | None:
    with _TRAVA_CACHE:
        entrada = _CACHE.pop(chave, None)
        if entrada and monotonic() - entrada[0] < TTL_CACHE_SEGUNDOS:
            _CACHE[chave] = entrada
            return entrada[1:]
    return None


def _salvar_cache(chave: str, resposta: str, oficiais: tuple[str, ...], consultado_em: str) -> None:
    with _TRAVA_CACHE:
        _CACHE[chave] = (monotonic(), resposta, oficiais, consultado_em)
        _CACHE.move_to_end(chave)
        if len(_CACHE) > MAX_CACHE:
            _CACHE.popitem(last=False)


def _fonte_especifica_na_busca(resposta: str, oficiais: tuple[str, ...]) -> bool:
    return MARCADOR_LACUNA not in resposta.upper() and any(
        prioridade_fonte(url) <= 2 and urlsplit(url).path.strip("/") for url in oficiais
    )


def _separar_impertinentes(oficiais: tuple[str, ...], regra: str, consulta: dict, registro: dict) -> tuple[str, ...]:
    """Tira da lista as normas conhecidas que não tratam da regra e registra o descarte na consulta."""
    fora = [url for url in oficiais if not pertinente(url, regra)]
    if fora:
        consulta["fontes_impertinentes"] = list(dict.fromkeys((*consulta.get("fontes_impertinentes", []), *fora)))
        registro["fontes_descartadas"] += len(fora)
    return tuple(url for url in oficiais if url not in fora)


def pesquisar(dados: dict, buscar: Callable[[str], tuple[str, list[dict]]], *,
              resolver: Callable[[str], str] | None = None, hoje: date | None = None,
              identidade_cache: tuple[str, str] | None = None) -> dict:
    """Executa as perguntas e acrescenta as fontes oficiais a dados['fontes_legais']."""
    config = parametros.carregar()
    dominios = config["dominios_oficiais"]
    resolver = resolver or url_final
    data = (hoje or date.today()).isoformat()
    registro = {"consultado_em": data, "perguntas": [], "fontes_descartadas": 0, "versao_cache": VERSAO_CACHE,
                "metricas": {"chamadas": 0, "complementos": 0, "reusos_cache": 0, "duracao_ms": 0}}
    metricas = registro["metricas"]
    inicio = perf_counter()
    for pendencia in perguntas(dados):
        pergunta = pendencia["pergunta"]
        chave = _chave_cache(pergunta, dominios, identidade_cache) if identidade_cache and dados.get("emissao") else None
        cache = _ler_cache(chave) if chave else None
        consulta = {"itens": pendencia["itens"], "regra": pendencia["regra"], "pergunta": pergunta}
        consultado_em = data
        try:
            if cache is not None:
                resposta, oficiais, consultado_em = cache
                especifica = True
                metricas["reusos_cache"] += 1
            else:
                metricas["chamadas"] += 1
                resposta, encontradas = buscar(pergunta)
                oficiais, descartadas = _fontes_oficiais(encontradas, resolver, dominios)
                registro["fontes_descartadas"] += descartadas
                oficiais = _separar_impertinentes(oficiais, pendencia["regra"], consulta, registro)
                especifica = _fonte_especifica_na_busca(resposta, oficiais)
                if not especifica and metricas["complementos"] < MAX_COMPLEMENTOS:
                    metricas["complementos"] += 1
                    metricas["chamadas"] += 1
                    try:
                        complemento, novas = buscar(
                            pergunta + " Pesquisa complementar: localize o ato primário e o dispositivo exato, "
                            "confira a redação histórica e procure expressamente exceções, alterações e revogação."
                        )
                        fontes_novas, descartadas = _fontes_oficiais(novas, resolver, dominios)
                        registro["fontes_descartadas"] += descartadas
                        fontes_novas = _separar_impertinentes(fontes_novas, pendencia["regra"], consulta, registro)
                        oficiais = tuple(sorted(dict.fromkeys((*oficiais, *fontes_novas)), key=prioridade_fonte))
                        especifica = _fonte_especifica_na_busca(complemento, fontes_novas)
                        if especifica:
                            resposta = complemento
                    except ValueError as exc:
                        consulta["erro_complemento"] = str(exc)
                resposta = resposta[:2400]
                if chave and especifica:
                    _salvar_cache(chave, resposta, oficiais, data)
        except ValueError as exc:  # ParecerIndisponivel: a pesquisa é complementar, o parecer segue
            registro["perguntas"].append({**consulta, "erro": str(exc)})
            continue
        for endereco in oficiais:
            codigo = "web-" + hashlib.sha256(endereco.encode()).hexdigest()[:10]
            existente = next((f for f in dados.setdefault("fontes_legais", []) if f.get("codigo") == codigo), None)
            if existente:
                existente["itens"] = sorted(set(existente["itens"]) | set(pendencia["itens"]))
                existente.setdefault("vinculos_pesquisa", []).append(
                    {"regra": pendencia["regra"], "itens": pendencia["itens"]}
                )
                existente["resumo"] = (
                    "Resumo da pesquisa (gerado por IA): página retornada para mais de uma consulta. "
                    "Confira separadamente o dispositivo aplicável a cada item."
                )
                continue
            dados["fontes_legais"].append({
                "codigo": codigo, "dispositivo": f"Página oficial localizada por pesquisa web ({urlsplit(endereco).hostname})",
                "url": endereco, "resumo": ("Resumo da pesquisa (gerado por IA; confira o texto vigente): " + resposta)[:900],
                "consultado_em": consultado_em, "itens": list(pendencia["itens"]),
                "origem": "pesquisa_web", "geral": False, "prioridade_pesquisa": prioridade_fonte(endereco),
                "vinculos_pesquisa": [{"regra": pendencia["regra"], "itens": pendencia["itens"]}],
            })
        registro["perguntas"].append({
            **consulta, "fontes_oficiais": list(oficiais), "consultado_em": consultado_em, "cache": cache is not None,
            "estado_cobertura": "candidatos_a_conferir" if especifica else "cobertura_insuficiente",
        })
    metricas["duracao_ms"] = round((perf_counter() - inicio) * 1000)
    dados["pesquisa_web"] = registro
    return registro
