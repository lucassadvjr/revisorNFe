"""Limites do ICMS desonerado (vICMSDeson, motDesICMS e indDeduzDeson) declarados no item.

O cálculo do valor desonerado muda conforme a UF e o benefício (por dentro, por fora, com ou sem a
alíquota do destino), por isso o motor não recalcula vICMSDeson. Ele confere só o que vale para
qualquer metodologia, pelo leiaute do MOC 7.0 (Anexo I, campos N27a, N28 e N28b; NT 2023.004):
- a desoneração só existe nos grupos com CST 20, 30, 40, 41, 50, 70 e 90;
- vICMSDeson e motDesICMS andam juntos;
- motDesICMS usa um código da tabela do leiaute;
- vICMSDeson não é negativo nem passa do valor da operação (vProd + frete + seguro + outras − desconto);
- indDeduzDeson, quando informado, vale 0 ou 1.
Fonte: https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf.
Pendente: a tabela de motivos por CST e a fórmula de cada UF (o Gemini pesquisa a regra quando o
limite falha); URL registrada em 13/12/2026 sem abertura nesta sessão (rede sem acesso ao portal).
"""
from decimal import Decimal, InvalidOperation

from .models import Item

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
CST_COM_DESONERACAO = frozenset({"20", "30", "40", "41", "50", "70", "90"})
MOTIVOS = frozenset({"1", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "16", "90"})


def _dec(valor: str | None) -> Decimal | None:
    try:
        numero = Decimal(valor) if valor else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def conferir_desoneracao(item: Item) -> dict[str, object] | None:
    """Estado dos limites da desoneração; None quando o item não declara vICMSDeson nem motDesICMS."""
    if item.v_icms_deson is None and item.mot_des_icms is None:
        return None
    valor = _dec(item.v_icms_deson)
    motivos: list[str] = []
    if item.cst and item.cst not in CST_COM_DESONERACAO:
        motivos.append(f"o CST {item.cst} não tem campo de desoneração no leiaute.")
    if item.csosn:
        motivos.append(f"o CSOSN {item.csosn} (Simples) não tem campo de desoneração no leiaute.")
    if item.v_icms_deson is not None and valor is None:
        motivos.append("vICMSDeson ilegível.")
    if valor and item.mot_des_icms is None:
        motivos.append("vICMSDeson informado sem motDesICMS.")
    if item.mot_des_icms is not None and item.v_icms_deson is None:
        motivos.append("motDesICMS informado sem vICMSDeson.")
    if item.mot_des_icms is not None and item.mot_des_icms not in MOTIVOS:
        motivos.append(f"motDesICMS {item.mot_des_icms} fora da tabela do leiaute.")
    if item.ind_deduz_deson not in (None, "0", "1"):
        motivos.append(f"indDeduzDeson {item.ind_deduz_deson} diferente de 0 e 1.")
    operacao = None
    if (prod := _dec(item.v_prod)) is not None:
        operacao = (prod + sum((_dec(v) or Decimal(0) for v in (item.v_frete, item.v_seg, item.v_outro)), Decimal(0))
                    - (_dec(item.v_desc) or Decimal(0)))
    if valor is not None and valor < 0:
        motivos.append("vICMSDeson negativo.")
    elif valor is not None and operacao is not None and valor > operacao:
        motivos.append(f"vICMSDeson R$ {valor:.2f} maior que o valor da operação R$ {operacao:.2f}.")
    return {
        "estado": "divergente" if motivos else "verificado",
        "CST": item.cst or item.csosn, "vICMSDeson": item.v_icms_deson, "motDesICMS": item.mot_des_icms,
        "indDeduzDeson": item.ind_deduz_deson,
        "valor_operacao": f"{operacao:.2f}" if operacao is not None else None,
        "motivos": motivos, "motivo": " ".join(motivos), "fonte": FONTE,
    }


def alertas_desoneracao(conferencia: dict[str, object]) -> list[str]:
    """Uma mensagem por limite violado."""
    if conferencia.get("estado") != "divergente":
        return []
    return [f"ICMS desonerado: {motivo} Confirme com o fornecedor o benefício e a conta da UF "
            "(MOC 7.0, Anexo I, N27a a N28b)." for motivo in conferencia["motivos"]]  # type: ignore[union-attr]
