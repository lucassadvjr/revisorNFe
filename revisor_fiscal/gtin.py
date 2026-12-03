"""Validação de GTIN (função pura)."""
import re


def _digitos(valor: object) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def gtin_valido(valor: object) -> bool:
    """GTIN-8/12/13/14 com dígito verificador correto e fora das faixas de uso restrito (códigos internos de loja).

    Os relatórios do ERP mostram códigos internos no campo GTIN (ex.: 2000001005149, 375658). Os prefixos
    GS1 02x e 2xx são de circulação restrita e não identificam o produto fora da empresa.
    """
    digitos = _digitos(valor)
    if len(digitos) not in (8, 12, 13, 14) or set(digitos) == {"0"}:
        return False
    completo = digitos.zfill(14)
    soma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(completo[:-1]))
    if (10 - soma % 10) % 10 != int(completo[-1]):
        return False
    nucleo = completo[1:]
    return not (nucleo[0] == "2" or nucleo[:2] == "02")
