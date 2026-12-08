"""Validação de GTIN (função pura)."""
import re


def _digitos(valor: object) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def digito_verificador_ok(digitos: str) -> bool:
    """Dígito verificador GS1 (módulo 10) de um GTIN-8/12/13/14 já só com dígitos."""
    if len(digitos) not in (8, 12, 13, 14) or not digitos.isdecimal():
        return False
    completo = digitos.zfill(14)
    soma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(completo[:-1]))
    return (10 - soma % 10) % 10 == int(completo[-1])


def uso_restrito(digitos: str) -> bool:
    """Prefixos GS1 02x e 2xx: circulação restrita (códigos internos de loja)."""
    nucleo = digitos.zfill(14)[1:]
    return nucleo[0] == "2" or nucleo[:2] == "02"


def gtin_valido(valor: object) -> bool:
    """GTIN-8/12/13/14 com dígito verificador correto e fora das faixas de uso restrito (códigos internos de loja).

    Os relatórios do ERP mostram códigos internos no campo GTIN (ex.: 2000001005149, 375658). Os prefixos
    GS1 02x e 2xx são de circulação restrita e não identificam o produto fora da empresa.
    """
    digitos = _digitos(valor)
    if set(digitos) == {"0"} or not digito_verificador_ok(digitos):
        return False
    return not uso_restrito(digitos)
