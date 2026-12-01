"""Aritmética do IBS e da CBS destacados na NF-e (Reforma Tributária do Consumo).

Confere somente o leiaute: valor = base × alíquota (a efetiva, pAliqEfet, quando há gRed), vIBS = vIBSUF + vIBSMun e a soma dos itens
contra IBSCBSTot. Fonte: NT 2025.002 (grupos IBSCBS e IBSCBSTot), Portal Nacional da NF-e.
Limites: a composição da base (exclusões do período de transição), cClassTrib, diferimento,
redução de alíquota e crédito presumido não são avaliados; em 2026 os valores são informativos.
Pendente: validar a base com a LC 214/2025 e com o contador antes de transformar em regra de mérito.
"""
import re
from decimal import Decimal, ROUND_HALF_UP

from .models import Item, Nota

FONTE = "https://www.nfe.fazenda.gov.br/portal/principal.aspx"
CENTAVO = Decimal("0.01")
_NUMERO = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,4})?")
PARES = (("IBS UF", "pIBSUF", "vIBSUF", "IBSUF"), ("IBS município", "pIBSMun", "vIBSMun", "IBSMun"),
         ("CBS", "pCBS", "vCBS", "CBS"))


def _dec(valor: str | None) -> Decimal | None:
    return Decimal(valor) if valor is not None and _NUMERO.fullmatch(valor) else None


def conferir_ibscbs(item: Item) -> dict[str, object] | None:
    """Recalcula cada parcela pela base do grupo; None quando o item não traz o grupo IBSCBS."""
    campos = item.ibscbs
    if not campos or "vBC" not in campos:
        return None
    base = _dec(campos.get("vBC"))
    if base is None:
        return {"estado": "inconclusivo", "motivo": "vBC do IBS/CBS ausente ou inválido."}
    parcelas, divergentes = {}, []
    for nome, aliquota, valor, sufixo in PARES:
        p, v = _dec(campos.get(aliquota)), _dec(campos.get(valor))
        if p is None or v is None:
            continue
        efetiva = _dec(campos.get(f"pAliqEfet{sufixo}"))  # gRed: redução de alíquota da esfera
        aplicada = efetiva if efetiva is not None else p
        calculado = (base * aplicada / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        parcelas[nome] = {"aliquota": str(aplicada), "xml": str(v), "calculado": str(calculado)}
        if efetiva is not None:
            parcelas[nome]["aliquota_cheia"] = str(p)
            parcelas[nome]["reducao"] = campos.get(f"pRedAliq{sufixo}", "")
        if abs(v - calculado) > CENTAVO:
            divergentes.append(f"{nome} XML R$ {v} × calculado R$ {calculado}")
    uf, municipio, total = (_dec(campos.get(c)) for c in ("vIBSUF", "vIBSMun", "vIBS"))
    if total is not None and uf is not None and abs(total - uf - (municipio or 0)) > CENTAVO:
        divergentes.append(f"vIBS R$ {total} × vIBSUF + vIBSMun R$ {uf + (municipio or 0)}")
    if not parcelas:
        return {"estado": "inconclusivo", "motivo": "Alíquotas ou valores do IBS/CBS ausentes."}
    return {"estado": "divergente" if divergentes else "verificado", "base": str(base),
            "parcelas": parcelas, "divergencias": divergentes, "fonte": FONTE}


def conferir_totais_ibscbs(nota: Nota) -> list[str]:
    """Soma dos itens contra IBSCBSTot (vBCIBSCBS, vIBS, vCBS), com tolerância de R$ 0,01."""
    alertas = []
    for total, campo in (("vBCIBSCBS", "vBC"), ("vIBS", "vIBS"), ("vCBS", "vCBS")):
        declarado = _dec(nota.totais.get(f"IBSCBSTot.{total}"))
        if declarado is None:
            continue
        soma = sum((_dec(i.ibscbs.get(campo)) or Decimal(0) for i in nota.itens), Decimal(0))
        if abs(declarado - soma) > CENTAVO:
            alertas.append(f"IBSCBSTot/{total} R$ {declarado:.2f} difere da soma dos itens R$ {soma:.2f}. "
                           "Valores informativos em 2026; confira com o fornecedor.")
    return alertas
