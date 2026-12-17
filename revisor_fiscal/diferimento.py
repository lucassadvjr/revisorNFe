"""Conferência aritmética do ICMS diferido (CST 51)."""
from decimal import Decimal, ROUND_HALF_UP
import re


def conferir_diferimento(campos: dict[str, str | None], *, vbc: str | None = None, aliquota: str | None = None) -> dict:
    """Compara valores declarados conforme N16c-10 e N17-10 do MOC.

    Com vBC e pICMS do grupo, confere também vICMSOp = vBC × pICMS (matriz de cruzamentos, C21). Pendente: casos
    em que a UF admite vICMSOp com redução de base ou carga diversa; nesses, a divergência é pendência a confirmar.
    """
    ausentes = [tag for tag, valor in campos.items() if valor is None]
    invalidos = [
        f"{tag}={valor[:32]!r}" for tag, valor in campos.items()
        if valor is not None and not re.fullmatch(
            r"[0-9]{1,3}\.[0-9]{2,4}" if tag == "pDif" else r"[0-9]{1,13}\.[0-9]{2}", valor
        )
    ]
    if ausentes or invalidos:
        return dict(estado="inconclusivo", campos=campos, ausentes=ausentes, invalidos=invalidos)
    operacao, percentual, diferido, devido = (Decimal(campos[t]) for t in ("vICMSOp", "pDif", "vICMSDif", "vICMS"))
    centavo = Decimal("0.01")
    esperado_dif = (operacao * percentual / 100).quantize(centavo, rounding=ROUND_HALF_UP)
    esperado_icms = operacao - diferido
    confere = abs(diferido - esperado_dif) <= centavo and devido == esperado_icms
    extra: dict[str, str] = {}
    if vbc is not None and aliquota is not None and re.fullmatch(r"[0-9]{1,13}\.[0-9]{2}", vbc) \
            and re.fullmatch(r"[0-9]{1,3}\.[0-9]{2,4}", aliquota):
        esperado_op = (Decimal(vbc) * Decimal(aliquota) / 100).quantize(centavo, rounding=ROUND_HALF_UP)
        extra["vICMSOp_calculado"] = str(esperado_op)
        confere = confere and abs(operacao - esperado_op) <= centavo
    return dict(estado="verificado" if confere else "divergente", campos=campos,
                vICMSDif_calculado=str(esperado_dif), vICMS_calculado=str(esperado_icms), **extra)
