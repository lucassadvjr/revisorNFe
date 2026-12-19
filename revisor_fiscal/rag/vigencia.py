"""Vigência de cada trecho recuperado pelo RAG na data de emissão (auditoria A02, 19/12/2026).

O corpus guarda o texto consolidado de cada artigo, com as anotações de alteração ("Redação ... dada pelo Decreto Nº
X DE dd/mm/aaaa", "Acrescentado ...", "Revogado ..."), e a vigência da norma inteira (``inicio``/``fim`` do arquivo
``.meta.json``). O filtro do Qdrant confere só a vigência da norma. Este módulo, puro, confere o trecho:
- ``fora``: a norma começa depois da emissão, termina antes dela, o texto traz alteração datada depois da emissão
  (o texto consolidado ainda não existia) ou, no art. 39 do Anexo II do RICMS/SP, a janela de ``vigencias.json`` não
  cobre a emissão;
- ``nao_comprovada``: falta início válido, ou o fim está aberto sem consulta posterior à emissão que confirme que o
  texto não mudou depois;
- ``vigente``: nenhum dos casos acima.
Nunca presume vigência quando falta informação. Fonte das anotações: texto consolidado do RICMS/SP (Decreto
45.490/2000) no corpus local, transcrito do LegisWeb (``corpus/README.md``).
Trabalho pendente: guardar as redações anteriores de cada dispositivo (exige nova coleção no Qdrant, com autorização)
para recuperar o texto vigente na emissão, em vez de só excluir o texto posterior.
"""
from __future__ import annotations

import re
from datetime import date

from ..vigencias import vigencia_cobre

# Anotação de alteração: parêntese (com até um nível interno) que começa por Redação/Acrescentado/...; toda data
# dd/mm/aaaa dentro dela conta (ato, publicação ou efeitos), para não perder a anotação com a data no meio.
_ANOTACAO = re.compile(
    r"\((?:[^()]{0,40}\b)?(?:reda[cç][aã]o|acrescentad[oa]|inclu[ií]d[oa]|renumerad[oa]|alterad[oa]|revogad[oa])\b"
    r"((?:[^()]|\([^()]{0,80}\)){0,300}?)\)", re.IGNORECASE)
_DATA = re.compile(r"(?<!\d)(\d{2})/(\d{2})/(\d{4})(?!\d)")
_ART39_ANEXO_II = re.compile(r"^RICMS-SP-AnexoII-art39(?:-p\d+)?$")


def datas_de_redacao(texto: str) -> list[date]:
    """Datas das anotações de alteração do texto, em ordem crescente (datas inválidas são ignoradas)."""
    datas = set()
    for dia, mes, ano in (d for corpo in _ANOTACAO.findall(texto or "") for d in _DATA.findall(corpo)):
        try:
            datas.add(date(int(ano), int(mes), int(dia)))
        except ValueError:
            continue
    return sorted(datas)


def _data(valor) -> date | None:
    if not isinstance(valor, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor.strip()):
        return None
    try:
        return date.fromisoformat(valor.strip())
    except ValueError:
        return None


def classificar_vigencia(payload: dict, emissao: date) -> tuple[str, str]:
    """Devolve (estado, motivo) do trecho na emissão: ``vigente``, ``nao_comprovada`` ou ``fora``."""
    inicio, fim = _data(payload.get("inicio")), _data(payload.get("fim"))
    if inicio is None:
        return "nao_comprovada", "Vigência não comprovada: o trecho não informa a data de início."
    if inicio > emissao:
        return "fora", f"Norma com início em {inicio:%d/%m/%Y}, depois da emissão."
    if fim is not None and fim < emissao:
        return "fora", f"Norma com fim em {fim:%d/%m/%Y}, antes da emissão."
    codigo = str(payload.get("codigo") or "")
    if _ART39_ANEXO_II.match(codigo) and not vigencia_cobre("art39", emissao):
        return "fora", "Benefício do art. 39 do Anexo II sem janela vigente na emissão (vigencias.json, regra art39)."
    posteriores = [d for d in datas_de_redacao(str(payload.get("texto") or "")) if d > emissao]
    if posteriores:
        return "fora", (f"Redação alterada em {posteriores[-1]:%d/%m/%Y}, depois da emissão: o texto consolidado "
                        "não é o vigente na data da nota.")
    consulta = _data(payload.get("consultado_em"))
    if fim is None and (consulta is None or consulta < emissao):
        return "nao_comprovada", ("Vigência não comprovada: texto consolidado sem fim registrado e sem consulta "
                                  "posterior à emissão que confirme a redação.")
    return "vigente", ""
