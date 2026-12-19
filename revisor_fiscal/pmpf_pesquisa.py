"""Pauta de bebidas em tempo real: a IA pesquisa a linha da portaria quando o recorte local não a tem.

Fonte: portarias SRE da SEFAZ-SP sobre PMPF de cerveja, chope, refrigerantes e outras bebidas (em 2026, Portaria
SRE 27/2026 e alterações). Vigência: a informada pela própria linha, que precisa cobrir a data de emissão.

Travas (simplificação local, revisada em 12/12/2026):
- A IA recebe só descrição, NCM, CEST, embalagem, volume e data. Nunca vê vBCST, quantidades nem valores da nota:
  um preço que, multiplicado pelas unidades do XML, fecha a base no centavo é evidência independente.
- A busca precisa ter retornado página de legislacao.fazenda.sp.gov.br, e a URL citada pela IA precisa ser desse site.
- CEST, embalagem e faixa de volume da linha precisam bater com o item; a vigência precisa cobrir a emissão.
- Alteração posterior que revoga ou muda a linha antes da emissão vence: o item fica para conferência.
- Preço que não fecha a base não vira divergência: a IA pode ter errado a linha. Fica inconclusivo com o valor achado.
- Linha de "PACK**" (sem GTIN unitário) não é aceita por esta rota.
"""
from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Callable
from urllib.parse import urlsplit

from .json_ia import JsonIAInvalido, ler_json_ia
from .pmpf import _embalagem, _volume_ml

SITE_OFICIAL = "legislacao.fazenda.sp.gov.br"
URL_OFICIAL = "https://legislacao.fazenda.sp.gov.br/"
NCM_BEBIDAS = frozenset({"22021000", "22030000"})
CENTAVO = Decimal("0.01")
INSTRUCAO = (
    "Pesquise na legislação da SEFAZ-SP (legislacao.fazenda.sp.gov.br) a portaria SRE de preços médios ponderados "
    "a consumidor final (PMPF) de cerveja, chope, refrigerantes e outras bebidas vigente na data indicada, e a linha "
    "que corresponde ao produto abaixo. Procure também portarias SRE posteriores que alterem ou revoguem essa linha. "
    "Não use linhas de PACK** (unidades sem GTIN próprio). Não calcule nada. Se não encontrar a linha exata, responda "
    "com o JSON e preco vazio. Responda com um bloco ```json``` com as chaves: ato, url, anexo, linha, cest, descricao, "
    "embalagem (LATA, PET ou VIDRO), volume_min_ml, volume_max_ml, preco (por unidade, ponto decimal), unidade "
    "('unidade'), vigencia_inicio, vigencia_fim (AAAA-MM-DD), alteracoes (lista de {ato, url, efeito: 'revoga' ou "
    "'altera', desde: AAAA-MM-DD, preco})."
)


def _cest_fmt(cest: str) -> str:
    return f"{cest[:2]}.{cest[2:5]}.{cest[5:]}" if len(cest) == 7 else cest


def _oficial(url: object) -> bool:
    if not isinstance(url, str):
        return False
    partes = urlsplit(url)
    return partes.scheme == "https" and (partes.hostname or "").removeprefix("www.") == SITE_OFICIAL


def _json(texto: str) -> dict | None:
    achado = re.search(r"```json\s*(\{.*?\})\s*```", texto, flags=re.S) or re.search(r"(\{.*\})", texto, flags=re.S)
    try:
        return ler_json_ia(achado[1]) if achado else None
    except JsonIAInvalido:
        return None


def _data(texto: object) -> date | None:
    try:
        return date.fromisoformat(str(texto)[:10])
    except ValueError:
        return None


def pergunta(item: dict, emissao: str) -> str:
    """Pergunta sem nenhum valor ou quantidade da nota."""
    volume = _volume_ml(item.get("descricao") or "")
    return (f"{INSTRUCAO}\nData de emissão: {emissao}. Produto: {item.get('descricao')}. NCM {item.get('ncm')}. "
            f"CEST {_cest_fmt(item.get('cest') or '')}. Embalagem: {_embalagem(item.get('descricao') or '') or 'não identificada'}. "
            f"Volume: {volume or 'não identificado'} ml.")


def _validar(linha: dict | None, fontes: list[str], item: dict, emissao: date) -> str | None:
    """Motivo de recusa, ou None se a linha atende a todas as travas."""
    if linha is None:
        return "A pesquisa não devolveu a linha em formato legível."
    if not any(_oficial(f) for f in fontes):
        achadas = "; ".join(f for f in fontes if f) or "nenhuma página"
        return f"A busca não retornou página de {URL_OFICIAL} (páginas retornadas: {achadas})."
    if not _oficial(linha.get("url")):
        return f"A URL citada pela IA ({linha.get('url') or 'ausente'}) não é de {URL_OFICIAL}."
    if re.sub(r"\D", "", str(linha.get("cest"))) != item.get("cest"):
        return f"A linha encontrada tem CEST {linha.get('cest')}, diferente do item."
    if str(linha.get("embalagem", "")).upper() != _embalagem(item.get("descricao") or ""):
        return "A embalagem da linha não corresponde à do item."
    volume = _volume_ml(item.get("descricao") or "")
    minimo, maximo = linha.get("volume_min_ml"), linha.get("volume_max_ml")
    if type(minimo) is not int or type(maximo) is not int:  # A21: bool, fração e texto não são faixa em ml
        return "A linha não informa a faixa de volume em mililitros inteiros."
    if volume is None or not minimo <= volume <= maximo:
        return "O volume do item fica fora da faixa da linha."
    inicio, fim = _data(linha.get("vigencia_inicio")), _data(linha.get("vigencia_fim"))
    if not inicio or not fim or not inicio <= emissao <= fim:
        return "A vigência da linha não cobre a data de emissão."
    if str(linha.get("unidade", "unidade")) != "unidade" or "PACK" in str(linha.get("descricao", "")).upper():
        return "Só linhas com preço por unidade são aceitas por esta rota."
    alteracoes = linha.get("alteracoes")
    if alteracoes is not None and not isinstance(alteracoes, list):
        return "A lista de alterações da linha veio em formato inválido."
    if not isinstance(linha.get("linha"), (str, int)) or isinstance(linha.get("linha"), bool):
        return "A linha não informa o número em formato legível."
    if not isinstance(linha.get("preco"), str) or not re.fullmatch(r"\d{1,6}(?:\.\d{1,4})?", linha["preco"]):
        return "O preço da linha não está no formato decimal esperado (ex.: 4.50)."
    for alteracao in alteracoes or []:
        desde = _data(alteracao.get("desde")) if isinstance(alteracao, dict) else None
        if desde and desde <= emissao and _oficial(alteracao.get("url")):
            return (f"A {alteracao.get('ato')} {'revoga' if alteracao.get('efeito') == 'revoga' else 'altera'} "
                    f"a linha desde {desde:%d/%m/%Y}; confira a redação vigente na emissão.")
    return None


def pesquisar_item(item: dict, uf_emitente: str, uf_destinatario: str, buscar: Callable[[str], tuple[str, list[dict]]],
                   *, resolver: Callable[[str], str]) -> None:
    """Completa `item['conferencia_pmpf']` pela pesquisa quando o recorte local não tem a linha."""
    pmpf = item.get("conferencia_pmpf") or {}
    if (pmpf.get("estado") != "inconclusivo" or not pmpf.get("fora_recorte") or item.get("ncm") not in NCM_BEBIDAS
            or (uf_emitente, uf_destinatario) != ("SP", "SP") or not item.get("cest")):
        return
    emissao = _data(pmpf.get("emissao"))
    if emissao is None:
        return
    try:
        texto, encontradas = buscar(pergunta(item, emissao.isoformat()))
        fontes = [resolver(f.get("uri", "")) for f in encontradas if isinstance(f, dict)]
    except ValueError as exc:  # ParecerIndisponivel e afins: a pesquisa é complementar
        pmpf["pesquisa"] = {"motivo": f"Pesquisa indisponível: {exc}"}
        return
    linha = _json(texto)
    motivo = _validar(linha, fontes, item, emissao)
    registro = {"consultado_em": date.today().isoformat(), "fontes": [f for f in fontes if _oficial(f)], "linha": linha}
    if motivo:
        pmpf["pesquisa"] = {**registro, "motivo": motivo}
        pmpf["motivo"] = f"{pmpf.get('motivo', '')} Pesquisa da IA: {motivo}".strip()
        return
    try:
        preco = Decimal(str(linha["preco"]))
        unidades = Decimal(str(item.get("q_trib")))
        base_xml = Decimal(str(item.get("base_icms_st")))
    except (KeyError, InvalidOperation):
        pmpf["pesquisa"] = {**registro, "motivo": "Preço, unidades ou base ausentes para fechar a conta."}
        return
    if preco <= 0 or unidades <= 0 or unidades % 1 or (item.get("u_trib") or "").upper() not in {"UN", "UND"}:
        pmpf["pesquisa"] = {**registro, "motivo": "A conta exige preço positivo e quantidade tributável em unidades inteiras."}
        return
    base = (unidades * preco).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    ato = f"{linha.get('ato')}, {linha.get('anexo')}"
    if abs(base - base_xml) <= CENTAVO:
        pmpf.pop("fora_recorte", None)
        pmpf.update(estado="verificado", origem="pesquisa_ia", fonte=linha["url"], ato=ato, linha=str(linha.get("linha")),
                    preco=f"{preco:.2f}", unidade_preco="unidade", unidades=str(int(unidades)),
                    base_referencia=f"{base:.2f}", diferenca=f"{base_xml - base:.2f}", tolerancia=f"{CENTAVO:.2f}",
                    motivo="Linha encontrada pela pesquisa da IA; o preço, obtido sem conhecer a nota, fecha a base do XML.",
                    pesquisa={**registro, "base_pesquisada": f"{base:.2f}"})
        return
    pmpf["pesquisa"] = {**registro, "base_pesquisada": f"{base:.2f}"}
    pmpf["motivo"] = (f"A pesquisa achou a linha {linha.get('linha')} da {ato} a R$ {preco:.2f}/unidade "
                      f"(base R$ {base:.2f}), diferente da base do XML (R$ {base_xml:.2f}). Confira a linha na portaria.")


def aplicar(dados: dict, buscar: Callable[[str], tuple[str, list[dict]]], *, resolver: Callable[[str], str]) -> dict:
    """Pesquisa cada item elegível uma única vez (a retomada reaproveita) e atualiza cobertura e CEST."""
    resumo = {"pesquisados": 0, "confirmados": 0}
    for item in dados.get("itens") or []:
        pmpf = item.get("conferencia_pmpf") or {}
        if not isinstance(item, dict) or "pesquisa" in pmpf:
            continue
        pesquisar_item(item, dados.get("uf_emitente", ""), dados.get("uf_destinatario", ""), buscar, resolver=resolver)
        if "pesquisa" not in pmpf:
            continue
        resumo["pesquisados"] += 1
        if pmpf.get("origem") == "pesquisa_ia":
            resumo["confirmados"] += 1
            item.setdefault("cobertura", {})["Base ICMS-ST por PMPF"] = "verificado (pesquisa da IA)"
            cest = item.get("diagnostico_cest")
            if isinstance(cest, dict) and cest.get("estado") == "cobertura_insuficiente":
                cest.update(estado="validado", esperado=item.get("cest"), fonte=pmpf["fonte"],
                            dispositivo=f"{pmpf['ato']}, item {pmpf['linha']}",
                            resumo=f"CEST {item.get('cest')} confirmado pela linha {pmpf['linha']} da {pmpf['ato']}, "
                                   "localizada pela pesquisa da IA.")
    dados["pesquisa_pauta"] = resumo
    return resumo
