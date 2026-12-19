"""Supressão de identificadores no texto enviado a provedores de IA na nuvem (auditoria A23, 19/12/2026).

Função pura, só biblioteca padrão. Suprime:
- CNPJ (numérico ou alfanumérico) com máscara; CNPJ e CPF sem máscara só quando o dígito verificador confere, para
  não apagar GTIN-14, valores e outros números longos;
- CPF com máscara; chave de acesso (44 dígitos, inteira, com prefixo ``NFe`` ou em grupos separados por espaço/ponto);
- inscrição estadual e municipal rotuladas; telefone com hífen; CEP com hífen; placa rotulada; UUID (chave PIX
  aleatória); agência e conta rotuladas; e-mail.

Mantém NCM, CEST, CFOP, cBenef, GTIN e valores. Fonte do cálculo dos dígitos: Receita Federal (módulo 11 do CNPJ/CPF).
Limitações (trabalho pendente): nomes e endereços em texto livre (xProd, infCpl) não são reconhecíveis por expressão
regular; GTIN-14 cujo dígito por acaso coincida com o de um CNPJ também é suprimido (cerca de 1 em 100).
"""
from __future__ import annotations

import re

MARCA = "[dado suprimido]"


def _dv_modulo11(base: str, pesos: list[int]) -> str:
    resto = sum((ord(c) - 48) * p for c, p in zip(base, pesos)) % 11
    return "0" if resto < 2 else str(11 - resto)


def cnpj_valido(numero: str) -> bool:
    """CNPJ de 14 posições (numérico ou alfanumérico) com dígitos verificadores corretos."""
    if not re.fullmatch(r"[0-9A-Z]{12}\d{2}", numero) or len(set(numero)) == 1:
        return False
    primeiro = _dv_modulo11(numero[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    segundo = _dv_modulo11(numero[:12] + primeiro, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return numero[12:] == primeiro + segundo


def cpf_valido(numero: str) -> bool:
    """CPF de 11 dígitos com dígitos verificadores corretos."""
    if not re.fullmatch(r"\d{11}", numero) or len(set(numero)) == 1:
        return False
    primeiro = _dv_modulo11(numero[:9], list(range(10, 1, -1)))
    segundo = _dv_modulo11(numero[:9] + primeiro, list(range(11, 1, -1)))
    return numero[9:] == primeiro + segundo


_SEMPRE = re.compile(
    r"(?<![\w@.+%-])(?:"
    r"[A-Z0-9]{2}\.[A-Z0-9]{3}\.[A-Z0-9]{3}/[A-Z0-9]{4}-\d{2}"            # CNPJ com máscara
    r"|\d{3}\.\d{3}\.\d{3}-\d{2}"                                          # CPF com máscara
    r"|[\w.+%-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){0,8}\.[A-Z]{2,24}"          # e-mail (partes limitadas: sem ReDoS)
    r"|(?:NF-?e\s*)?(?:\d{4}[ .]){10}\d{4}"                                # chave em grupos de 4
    r"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"       # UUID (PIX aleatório)
    r"|\(?\d{2}\)?[ ]?9?\d{4}-\d{4}"                                       # telefone com hífen
    r"|\d{5}-\d{3}"                                                        # CEP com hífen
    r")(?![\w@])",
    re.IGNORECASE,
)
_CHAVE = re.compile(r"(?:(?<=NFe)|(?<=NF-e)|(?<!\w))\d{44}(?!\w)", re.IGNORECASE)
# Rótulo + valor no formato do próprio documento: valores em reais, datas e NCM depois do rótulo ficam intactos.
_FIM = r"(?![\w/]|[.,-]\d)"
_ROTULADOS = (
    re.compile(r"(?P<rotulo>\b(?:I\.?[EM]\.?|inscri[cç][aã]o\s+(?:estadual|municipal))\s*(?:n[ºo°]\.?\s*)?[:=]?\s*)"
               r"(?P<valor>(?!\d{4}\.\d{2}\.\d{2}\b)\d[\d./-]{6,20}\d)" + _FIM, re.IGNORECASE),
    re.compile(r"(?P<rotulo>\bplaca\s*[:=]?\s*)(?P<valor>[A-Z]{3}-?\d[A-Z0-9]\d{2})" + _FIM, re.IGNORECASE),
    re.compile(r"(?P<rotulo>\bag(?:[eê]ncia)?\.?\s*[:=]?\s*)(?P<valor>\d{3,5}(?:-[\dX])?)" + _FIM, re.IGNORECASE),
    re.compile(r"(?P<rotulo>\b(?:c/?c|conta\s+corrente)\.?\s*[:=]?\s*)(?P<valor>\d{3,12}(?:-[\dX])?)" + _FIM, re.IGNORECASE),
)


def _rotulado(m: re.Match) -> str:
    """IE e IM têm de 8 a 14 dígitos; fora disso o número rotulado fica (pode ser valor ou código)."""
    digitos = sum(c.isdigit() for c in m["valor"])
    if m.re is _ROTULADOS[0] and not 8 <= digitos <= 14:
        return m[0]
    return m["rotulo"] + MARCA


_LONGOS = re.compile(r"(?<![\w.,/-])(?:[0-9A-Z]{12}\d{2}|\d{11})(?![\w/-]|[.,]\d)")


def anonimizar(texto: str) -> str:
    """Devolve o texto com os identificadores reconhecíveis trocados por ``[dado suprimido]``."""
    if not texto:
        return texto
    texto = _CHAVE.sub(MARCA, texto)
    texto = _SEMPRE.sub(MARCA, texto)
    for padrao in _ROTULADOS:
        texto = padrao.sub(_rotulado, texto)

    def longo(m: re.Match) -> str:
        valor = m[0]
        return MARCA if (cnpj_valido(valor.upper()) if len(valor) == 14 else cpf_valido(valor)) else valor
    return _LONGOS.sub(longo, texto)
