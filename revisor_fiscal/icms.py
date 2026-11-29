"""Conferência do ICMS próprio destacado nos CST 00, 10, 20 e 70."""
import re
from decimal import Decimal, ROUND_HALF_UP
from .models import Item

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"


def conferir_icms(item: Item, finalidade: str | None) -> dict[str, str]:
    """Compara vICMS com a base própria declarada do XML, conforme N17-20."""
    evidencia = {"regra": "MOC N17-20", "fonte": FONTE}
    if item.cst in {"40", "41"}:
        return {"regra": "MOC N06 (ICMS40)", "fonte": FONTE, "estado": "não aplicável",
                "motivo": "O grupo ICMS40 para CST 40 ou 41 não prevê pICMS nem pRedBC do ICMS próprio."}
    if item.cst not in {"00", "10", "20", "70"} or finalidade not in ("1", None):
        return {**evidencia, "estado": "fora do recorte", "motivo": "A conferência abrange CST 00, 10, 20 e 70 em NF-e normal (finNFe 1)."}
    valores = {"vBC": item.base_icms, "pICMS": item.aliquota, "vICMS": item.valor_icms}
    limites = {"vBC": (13, 2), "pICMS": (3, 4), "vICMS": (13, 2)}
    faltas = []
    if finalidade is None:
        faltas.append("finNFe")
    for nome, valor in valores.items():
        inteiros, casas = limites[nome]
        if not re.fullmatch(rf"[0-9]{{1,{inteiros}}}(?:\.[0-9]{{1,{casas}}})?", valor or ""):
            faltas.append(nome)
    if faltas:
        return {**evidencia, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(faltas)}
    centavo = Decimal("0.01")
    esperado = (Decimal(item.base_icms) * Decimal(item.aliquota) / 100).quantize(centavo, rounding=ROUND_HALF_UP)
    diferenca = Decimal(item.valor_icms) - esperado
    return {**evidencia, **valores, "calculado": str(esperado), "diferenca": f"{diferenca:.2f}",
            "tolerancia": "0.01", "estado": "verificado" if abs(diferenca) <= centavo else "divergente"}
