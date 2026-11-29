"""Conferência aritmética de FCP conforme o MOC, Anexo I."""
from decimal import Decimal, ROUND_HALF_UP
import re

GRUPOS = {
    "FCP próprio": ("vBCFCP", "pFCP", "vFCP"),
    "FCP-ST": ("vBCFCPST", "pFCPST", "vFCPST"),
    "FCP-ST retido": ("vBCFCPSTRet", "pFCPSTRet", "vFCPSTRet"),
}
TAGS = tuple(tag for grupo in GRUPOS.values() for tag in grupo) + (
    "pFCPDif", "vFCPDif", "vFCPEfet",
)


def conferir_fcp(campos: dict[str, str], cst: str | None,
                 base_icms: str | None) -> dict[str, dict]:
    """Compara os valores declarados com a fórmula, com tolerância de um centavo."""
    resultado = {}
    for nome, (base, taxa, valor) in GRUPOS.items():
        if not any(tag in campos for tag in (base, taxa, valor)):
            continue
        valores = {tag: campos.get(tag) for tag in (base, taxa, valor)}
        if nome == "FCP próprio" and cst == "00":
            valores = {"vBC": base_icms, taxa: campos.get(taxa), valor: campos.get(valor)}
            base = "vBC"
        if nome == "FCP-ST":
            valores["vFCP"] = campos.get("vFCP", "0")
        faltas = [tag for tag, dado in valores.items() if dado is None]
        invalidos = [f"{tag}={dado[:32]!r}" for tag, dado in valores.items()
                     if dado is not None and not re.fullmatch(r"[0-9]{1,13}(?:\.[0-9]{1,4})?", dado)]
        evidencia = {"campos": valores}
        if faltas or invalidos:
            resultado[nome] = dict(evidencia, estado="inconclusivo", ausentes=faltas, invalidos=invalidos)
            continue
        if nome == "FCP próprio" and any(tag in campos for tag in ("pFCPDif", "vFCPDif", "vFCPEfet")):
            resultado[nome] = dict(evidencia, estado="inconclusivo", motivo="Conferir FCP diferido e validar com contador.")
            continue
        esperado = (Decimal(valores[base]) * Decimal(valores[taxa]) / 100
                    - Decimal(valores.get("vFCP", "0") if nome == "FCP-ST" else "0"))
        esperado = esperado.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        diferenca = Decimal(valores[valor]) - esperado
        resultado[nome] = dict(evidencia, calculado=str(esperado), diferenca=str(diferenca),
                              estado="verificado" if abs(diferenca) <= Decimal("0.01") else "divergente")
    return resultado
