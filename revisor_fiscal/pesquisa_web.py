"""Pesquisa web para itens sem fonte legal específica, antes do parecer.

Pergunta ao Gemini com Google Search sobre o fundamento de cada pendência interpretativa sem
fonte vinculada. Só viram fontes citáveis as páginas de domínios oficiais (conferidos pelo host
da URL final, depois do redirecionamento da busca). O resumo é do modelo: é marcado como tal e o
parecer recomenda conferir o texto vigente. Limites: até MAX_PERGUNTAS por parecer; sem cache
entre notas; disponível só com o Gemini configurado.
"""
import hashlib
from collections.abc import Callable
from datetime import date
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from . import parametros
from .regras import REGRAS

INSTRUCOES_PESQUISA = (Path(__file__).resolve().parent.parent / "PESQUISA_FISCAL.md").read_text(
    encoding="utf-8-sig",
).strip()
MAX_PERGUNTAS = 4
REGRAS_PESQUISAVEIS = {"NCM_CEST", "CBENEF", "CESTA_ART3", "ART39", "ST_ENTRADA", "MG_ST_ENTRADA", "PMPF"}
FONTES_UF = {"MG": "SEF/MG", "SP": "SEFAZ/SP"}
MATERIAL_MG = ("Consulte o Anexo VII do RICMS/MG e, se a operação for interestadual, "
               "identifique o acordo aplicável e a responsabilidade pela retenção. ")


def fonte_especifica(fonte: dict, regra: str, item: dict) -> bool:
    """Confere se a referência local foi vinculada à questão que está em análise."""
    if fonte.get("geral") or fonte.get("origem") == "pesquisa_web":
        return False
    ncm, beneficio = fonte.get("ncm"), fonte.get("cbenef")
    if not (ncm or beneficio) or (ncm and ncm != item.get("ncm")) or (beneficio and beneficio != item.get("cbenef")):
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
            f"para ICMS na rota {origem} → {destino}. "
            f"Produto: {str(item.get('descricao') or '')[:160]} (NCM {item.get('ncm')}"
            f"{', ' + codigo if codigo else ''}, CST/CSOSN {item.get('cst') or item.get('csosn')}, CFOP {item.get('cfop')}). "
            f"Finalidade: {dados.get('finalidade_compra') or 'não informada'}. "
            f"Regimes declarados: emitente {dados.get('regime_emitente') or 'não informado'}, "
            f"destinatário {dados.get('regime_destinatario') or 'não informado'}. "
            f"Ponto a esclarecer: {REGRAS[regra].descricao}. "
            + (MATERIAL_MG if regra == "MG_ST_ENTRADA" else "")
            + f"Use somente fontes oficiais ({autoridades or 'SEFAZ competente'}, CONFAZ, Planalto, Receita Federal). "
              "Responda em até cinco linhas, com ato, dispositivo, condições e vigência. "
              "Se faltar evidência, diga qual verificação resta.")})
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


def pesquisar(dados: dict, buscar: Callable[[str], tuple[str, list[dict]]], *,
              resolver: Callable[[str], str] = url_final, hoje: date | None = None) -> dict:
    """Executa as perguntas e acrescenta as fontes oficiais a dados['fontes_legais']."""
    config = parametros.carregar()
    registro = {"consultado_em": (hoje or date.today()).isoformat(), "perguntas": [], "fontes_descartadas": 0}
    for pendencia in perguntas(dados):
        try:
            resposta, encontradas = buscar(pendencia["pergunta"])
        except ValueError as exc:  # ParecerIndisponivel: a pesquisa é complementar, o parecer segue
            registro["perguntas"].append({"itens": pendencia["itens"], "regra": pendencia["regra"], "erro": str(exc)})
            continue
        oficiais = []
        for fonte in encontradas:
            try:
                endereco = resolver(fonte["uri"]) or ""
                url = urlsplit(endereco)
                aceito = (url.scheme in {"http", "https"} and url.username is None
                          and url.port in (None, 443 if url.scheme == "https" else 80)
                          and parametros.dominio_oficial(url.hostname or "", config["dominios_oficiais"]))
            except (KeyError, TypeError, ValueError, OSError):
                aceito = False
            if not aceito:
                registro["fontes_descartadas"] += 1
                continue
            oficiais.append(endereco)
        oficiais = sorted(dict.fromkeys(oficiais), key=prioridade_fonte)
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
                "consultado_em": registro["consultado_em"], "itens": list(pendencia["itens"]),
                "origem": "pesquisa_web", "geral": False, "prioridade_pesquisa": prioridade_fonte(endereco),
                "vinculos_pesquisa": [{"regra": pendencia["regra"], "itens": pendencia["itens"]}],
            })
        registro["perguntas"].append({"itens": pendencia["itens"], "regra": pendencia["regra"],
                                      "pergunta": pendencia["pergunta"],
                                      "fontes_oficiais": oficiais})
    dados["pesquisa_web"] = registro
    return registro
