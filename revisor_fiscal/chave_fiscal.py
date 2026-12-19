"""Chave fiscal do item (auditoria A22).

Decisões, fontes e fundamentos valem para um perfil fiscal, não para um NCM: dois produtos com o mesmo NCM e
CEST, cBenef, CST/CSOSN, CFOP ou origem distintos podem ter tratamentos diferentes (Conv. ICMS 142/2018, art. 3º e
Anexos — o CEST distingue segmentos dentro do mesmo NCM; RICMS/SP Anexo II art. 39 — cada inciso descreve um produto).
Pendente: chavear as confirmações do revisor (``confirmacoes.py``, hoje GTIN x tema) exige migrar o registro salvo.
"""
from collections.abc import Mapping
import hashlib
import json
import re

CAMPOS_ITEM = ("ncm", "cest", "cbenef", "inciso_art39", "cst", "csosn", "cfop", "origem")
CAMPOS_NOTA = ("uf_emitente", "uf_destinatario", "ind_final", "regime_destinatario")

_CEST_PONTUADO = re.compile(r"(?<![\d.])(\d{2})\.(\d{3})\.(\d{2})(?![\d]|\.\d)")
_CEST_ROTULADO = re.compile(r"\bCEST\s*(?:n[º°o.]\s*)?:?\s*(\d{7})(?!\d)", re.IGNORECASE)
_UFS = "AC|AL|AM|AP|BA|CE|DF|ES|GO|MA|MG|MS|MT|PA|PB|PE|PI|PR|RJ|RN|RO|RR|RS|SC|SE|SP|TO"
_CBENEF = re.compile(rf"(?<![A-Z0-9])((?:{_UFS})\d{{6}})(?![A-Z0-9])")
# Grafias soltas de 7 dígitos (1704600, 17 046 00, 17.046-00), só para comparar com CESTs conhecidos.
_CEST_SOLTO = re.compile(r"(?<![\d.,/-])(\d{2})[ .-]?(\d{3})[ .-]?(\d{2})(?![\d]|[.,/-]\d)")


def _valor(origem: object, campo: str) -> str:
    bruto = origem.get(campo) if isinstance(origem, Mapping) else getattr(origem, campo, None)
    texto = str(getattr(bruto, "value", bruto) or "").strip().upper()
    return re.sub(r"\D", "", texto) if campo in ("ncm", "cest") else texto


def chave_fiscal(item: object, nota: object | None = None) -> str:
    """SHA-256 (16 hex) do perfil fiscal do item; número, descrição e valores ficam de fora."""
    perfil = {c: _valor(item, c) for c in CAMPOS_ITEM}
    if nota is not None:
        perfil |= {c: _valor(nota, c) for c in CAMPOS_NOTA}
    return hashlib.sha256(json.dumps(perfil, sort_keys=True).encode()).hexdigest()[:16]


def cests_citados(texto: str, soltos: bool = False) -> set[str]:
    """CESTs citados no texto: grafia oficial ``17.046.00`` ou ``CEST 1704600``.

    Com ``soltos``, também sequências de 7 dígitos com ou sem espaço/ponto/hífen — só serve para comparar com
    CESTs já conhecidos (um número de 7 dígitos qualquer casaria).
    """
    citados = {"".join(m.groups()) for m in _CEST_PONTUADO.finditer(texto)} | set(_CEST_ROTULADO.findall(texto))
    if soltos:
        citados |= {"".join(m.groups()) for m in _CEST_SOLTO.finditer(texto)}
    return citados


def cbenefs_citados(texto: str) -> set[str]:
    """Códigos cBenef (sigla de UF e seis dígitos) citados no texto."""
    return set(_CBENEF.findall(texto.upper()))


def cita_outro_codigo(texto: str, cest: str | None, cbenef: str | None) -> bool:
    """O texto trata de outro CEST ou cBenef e não do declarado no item?

    Só vale quando o item declara o código: sem CEST, um texto sobre o CEST do NCM pode ser justamente a resposta.
    """
    cest = re.sub(r"\D", "", cest or "")
    cbenef = (cbenef or "").strip().upper()
    if cest and (citados := cests_citados(texto)) and cest not in citados:
        return True
    return bool(cbenef and (citados := cbenefs_citados(texto)) and cbenef not in citados)
