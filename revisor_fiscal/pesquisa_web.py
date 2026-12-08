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
from urllib.parse import urlsplit

from . import parametros

MAX_PERGUNTAS = 4
REGRAS_PESQUISAVEIS = {"NCM_CEST", "CBENEF", "CESTA", "ART39", "ST_ENTRADA", "PMPF"}


def perguntas(dados: dict) -> list[dict]:
    """Uma pergunta por (regra, NCM, código) pendente sem fonte específica vinculada ao item."""
    especificas = {numero for fonte in dados.get("fontes_legais", []) if not fonte.get("geral")
                   for numero in fonte.get("itens", [])}
    itens = {item["numero"]: item for item in dados.get("itens", [])}
    vistas, saida = set(), []
    for achado in dados.get("achados", []):
        if achado.get("regra") not in REGRAS_PESQUISAVEIS or achado.get("severidade") == "cobertura":
            continue
        numero = achado.get("item")
        item = itens.get(numero)
        if item is None or numero in especificas:
            continue
        chave = (achado["regra"], item.get("ncm"), item.get("cbenef"), item.get("cest"))
        if chave in vistas:
            next(p for p in saida if p["chave"] == chave)["itens"].append(numero)
            continue
        vistas.add(chave)
        codigo = " · ".join(filter(None, (item.get("cbenef") and f"cBenef {item['cbenef']}",
                                          item.get("cest") and f"CEST {item['cest']}")))
        saida.append({"chave": chave, "itens": [numero], "pergunta": (
            f"Qual dispositivo legal vigente em {dados.get('emissao', 'data da emissão')} fundamenta, no ICMS de "
            f"São Paulo, o tratamento de: {item.get('descricao')} (NCM {item.get('ncm')}"
            f"{', ' + codigo if codigo else ''}, CST {item.get('cst') or item.get('csosn')}, CFOP {item.get('cfop')})? "
            f"Ponto a esclarecer: {achado.get('mensagem')} Responda em português, em até 5 linhas, citando artigo, "
            "anexo e norma, e use somente fontes oficiais (Sefaz-SP, Confaz, Planalto, Receita Federal).")})
        if len(saida) == MAX_PERGUNTAS:
            break
    return saida


def url_final(uri: str, abrir=HTTPSConnection) -> str:
    """Segue até 3 redirecionamentos com HEAD para revelar o endereço real da fonte."""
    for _ in range(3):
        partes = urlsplit(uri)
        if partes.scheme not in ("https", "http") or not partes.hostname:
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
            uri = destino
        except OSError:
            return uri
        finally:
            conexao.close()
    return uri


def pesquisar(dados: dict, buscar: Callable[[str], tuple[str, list[dict]]], *,
              resolver: Callable[[str], str] = url_final, hoje: date | None = None) -> dict:
    """Executa as perguntas e acrescenta as fontes oficiais a dados['fontes_legais']."""
    config = parametros.carregar()
    registro = {"consultado_em": (hoje or date.today()).isoformat(), "perguntas": [], "fontes_descartadas": 0}
    for pendencia in perguntas(dados):
        try:
            resposta, encontradas = buscar(pendencia["pergunta"])
        except ValueError as exc:  # ParecerIndisponivel: a pesquisa é complementar, o parecer segue
            registro["perguntas"].append({"itens": pendencia["itens"], "erro": str(exc)})
            continue
        oficiais = []
        for fonte in encontradas:
            endereco = resolver(fonte["uri"])
            host = urlsplit(endereco).hostname or ""
            if not parametros.dominio_oficial(host, config["dominios_oficiais"]):
                registro["fontes_descartadas"] += 1
                continue
            oficiais.append(endereco)
        for endereco in dict.fromkeys(oficiais):
            codigo = "web-" + hashlib.sha256(endereco.encode()).hexdigest()[:10]
            existente = next((f for f in dados.setdefault("fontes_legais", []) if f.get("codigo") == codigo), None)
            if existente:
                existente["itens"] = sorted(set(existente["itens"]) | set(pendencia["itens"]))
                continue
            dados["fontes_legais"].append({
                "codigo": codigo, "dispositivo": f"Página oficial localizada por pesquisa web ({urlsplit(endereco).hostname})",
                "url": endereco, "resumo": ("Resumo da pesquisa (gerado por IA; confira o texto vigente): " + resposta)[:900],
                "inicio": registro["consultado_em"], "fim": None, "itens": list(pendencia["itens"]),
                "origem": "pesquisa_web", "geral": False,
            })
        registro["perguntas"].append({"itens": pendencia["itens"], "pergunta": pendencia["pergunta"],
                                      "fontes_oficiais": list(dict.fromkeys(oficiais))})
    dados["pesquisa_web"] = registro
    return registro
