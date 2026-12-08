"""Conferência aritmética do IPI destacado pelo fornecedor (grupo O da NF-e).

Fonte: MOC 7.0, Anexo I, grupo O (IPI): IPITrib para CST 00, 49, 50 e 99, com vIPI = vBC × pIPI
ou qUnid × vUnid; IPINT para CST 01 a 05 e 51 a 55, sem valores
(https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf).
Na nota de venda do fornecedor o CST é de saída (50 a 55 ou 99).

Crédito: o IPI destacado só gera crédito para estabelecimento industrial ou equiparado (RIPI/2010,
Decreto 7.212/2010); para o comércio ele integra o custo e, em uso e consumo ou ativo (indFinal=1),
também a base do ICMS. Limites: não confere a alíquota da TIPI nem o enquadramento (cEnq) e não
avalia a composição da base (valor da operação com frete e despesas, RIPI, art. 190).
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .models import Item

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
CST_TRIBUTADO = frozenset({"00", "49", "50", "99"})
CST_NAO_TRIBUTADO = frozenset({"01", "02", "03", "04", "05", "51", "52", "53", "54", "55"})
CST_SAIDA = frozenset({"50", "51", "52", "53", "54", "55", "99"})
CENTAVO = Decimal("0.01")


def _dec(valor: str | None) -> Decimal | None:
    try:
        numero = Decimal(valor) if valor else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def conferir_ipi(item: Item) -> dict[str, str] | None:
    """Estado da conferência do IPI do item; None quando o XML não traz o grupo IPI."""
    ipi = item.ipi
    if not ipi:
        return None
    cst, grupo = ipi.get("CST", ""), ipi.get("grupo", "")
    resultado = {"CST": cst, "grupo": grupo, "fonte": FONTE, "motivos": []}
    esperado = "IPITrib" if cst in CST_TRIBUTADO else "IPINT" if cst in CST_NAO_TRIBUTADO else None
    if esperado is None:
        resultado["motivos"].append(f"CST do IPI {cst or 'ausente'} fora da tabela.")
    elif grupo != esperado:
        resultado["motivos"].append(f"CST do IPI {cst} pede o grupo {esperado}, mas o XML traz {grupo or 'nenhum'}.")
    if cst and item.cfop[:1] in "56" and cst not in CST_SAIDA:
        resultado["motivos"].append(f"CST do IPI {cst} é de entrada, mas a nota é de saída do fornecedor (CFOP {item.cfop}).")
    if grupo == "IPITrib":
        valor = _dec(ipi.get("vIPI"))
        if ipi.get("pIPI") is not None:
            base, aliquota = _dec(ipi.get("vBC")), _dec(ipi.get("pIPI"))
            operandos, formula = (base, aliquota), "vBC × pIPI"
            calculado = (base * aliquota / 100) if None not in operandos else None
        else:
            quantidade, unitario = _dec(ipi.get("qUnid")), _dec(ipi.get("vUnid"))
            operandos, formula = (quantidade, unitario), "qUnid × vUnid"
            calculado = (quantidade * unitario) if None not in operandos else None
        resultado["formula"] = formula
        if calculado is None or valor is None:
            resultado["motivos"].append(f"Operandos ausentes ou inválidos para {formula} = vIPI.")
            resultado["estado"] = "divergente" if resultado["motivos"][:-1] else "inconclusivo"
            return resultado
        calculado = calculado.quantize(CENTAVO, ROUND_HALF_UP)
        resultado.update(calculado=str(calculado), vIPI=str(valor), diferenca=f"{valor - calculado:.2f}")
        if abs(valor - calculado) > CENTAVO:
            resultado["motivos"].append(f"vIPI R$ {valor} difere de {formula} = R$ {calculado}.")
    resultado["estado"] = "divergente" if resultado["motivos"] else "verificado"
    return resultado


def alertas_ipi(conferencia: dict[str, str] | None) -> list[str]:
    """Mensagens de divergência do IPI."""
    if not conferencia:
        return []
    return [f"IPI: {motivo}" for motivo in conferencia["motivos"]
            if conferencia["estado"] == "divergente" or "ausentes" in motivo]
