"""Contrato comum da memória de cálculo numérica da NF-e."""

from decimal import Decimal
from typing import TypedDict


class Operando(TypedDict):
    campo: str
    rotulo: str
    valor: str | None
    origem_xml: str | None


class EvidenciaCalculo(TypedDict):
    formula: str
    operandos: list[Operando]
    esperado: str | None
    observado: str | None
    diferenca: str | None
    diferenca_pct_base: str | None
    tolerancia: str | None
    unidade: str
    dentro_da_tolerancia: bool
    diferenca_nao_nula: bool


def operando(campo: str, valor: str | None, origem_xml: str | None) -> Operando:
    """Registra o valor recebido. Origem nula identifica uma premissa do cálculo."""
    if valor is not None and len(valor) > 80:
        valor = valor[:80] + "…"
    return {"campo": campo, "rotulo": campo, "valor": valor, "origem_xml": origem_xml}


def evidencia_calculo(
    formula: str, operandos: list[Operando], *, esperado: Decimal | None = None,
    observado: Decimal | None = None, tolerancia: Decimal | None = None,
    base: Decimal | None = None,
) -> EvidenciaCalculo:
    """Serializa valores decimais e a diferença observada menos a esperada."""
    diferenca = observado - esperado if observado is not None and esperado is not None else None
    percentual = diferenca * 100 / base if diferenca is not None and base else None
    return {
        "formula": formula,
        "operandos": operandos,
        "esperado": format(esperado, "f") if esperado is not None else None,
        "observado": format(observado, "f") if observado is not None else None,
        "diferenca": format(diferenca, "+f") if diferenca is not None else None,
        "diferenca_pct_base": format(percentual, "+.4f") if percentual is not None else None,
        "tolerancia": format(tolerancia, "f") if tolerancia is not None else None,
        "unidade": "R$",
        "dentro_da_tolerancia": (
            diferenca is not None and tolerancia is not None and abs(diferenca) <= tolerancia
        ),
        "diferenca_nao_nula": diferenca is not None and diferenca != 0,
    }
