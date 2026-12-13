"""Conferência do ICMS-ST retido anteriormente (CST 60 e CSOSN 500), informado pelo fornecedor.

Campos do MOC 7.0, Anexo I: vBCSTRet (N26), pST (N26a, alíquota suportada pelo consumidor final, que
inclui o FCP-ST), vICMSSubstituto (N26b, ICMS próprio do substituto) e vICMSSTRet (N27); FCP-ST retido em
vBCFCPSTRet/pFCPSTRet/vFCPSTRet (N27a a N27d), introduzidos pela NT 2016.002.
Conta conferida: vICMSSTRet = vBCSTRet × pST − vICMSSubstituto, deduzindo também vFCPSTRet quando pST
inclui o FCP. As duas leituras (com e sem a dedução do FCP) são aceitas, porque os emissores divergem.

Para o varejo paulista esses valores sustentam o ressarcimento e o complemento do ICMS-ST
(Portaria CAT 42/2018), por isso a conta errada no documento de entrada merece conferência.
Fontes: https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf;
https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-42-de-2018.aspx.
Limites: não recalcula a base presumida da etapa anterior nem a MVA; vICMSSubstituto ausente deixa a
conta sem dados (não bloqueia a conclusão, porque o item não gera crédito próprio).
Pendente: validar com o contador o uso dos valores no ressarcimento e o tratamento do FCP-ST retido.
URLs registradas em 13/12/2026 sem abertura nesta sessão (rede sem acesso aos portais); conferir.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .models import Item

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
GRUPOS = frozenset({"ICMS60", "ICMSSN500"})
CENTAVO = Decimal("0.01")


def _dec(valor: str | None) -> Decimal | None:
    try:
        numero = Decimal(valor) if valor else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def conferir_st_retido(item: Item) -> dict[str, object] | None:
    """Estado da conta do ST retido; None fora de CST 60/CSOSN 500 ou sem nenhum campo de retenção."""
    if item.grupo_icms not in GRUPOS and item.cst != "60" and item.csosn != "500":
        return None
    campos = {"vBCSTRet": item.base_st_retido, "pST": item.aliquota_st_retido,
              "vICMSSubstituto": item.icms_substituto, "vICMSSTRet": item.icms_st_retido}
    if all(valor is None for valor in campos.values()):
        return None
    fcp_texto = item.fcp.get("vFCPSTRet")
    resultado: dict[str, object] = {"campos": dict(campos), "fonte": FONTE}
    if fcp_texto is not None:
        resultado["campos"]["vFCPSTRet"] = fcp_texto  # type: ignore[index]
    numeros = {nome: _dec(valor) for nome, valor in campos.items()}
    faltando = [nome for nome, numero in numeros.items() if numero is None]
    if faltando:
        resultado.update(estado="sem dados", ausentes=faltando,
                         motivo="Campos ausentes ou inválidos: " + ", ".join(faltando) + ".")
        return resultado
    bruto = numeros["vBCSTRet"] * numeros["pST"] / 100 - numeros["vICMSSubstituto"]  # type: ignore[operator]
    leituras = {"sem dedução do FCP-ST": bruto}
    if (fcp := _dec(fcp_texto)) is not None and fcp:
        leituras["deduzindo vFCPSTRet"] = bruto - fcp
    calculos = {nome: valor.quantize(CENTAVO, ROUND_HALF_UP) for nome, valor in leituras.items()}
    retido = numeros["vICMSSTRet"]
    escolhida = min(calculos, key=lambda nome: abs(retido - calculos[nome]))  # type: ignore[operator]
    diferenca = retido - calculos[escolhida]  # type: ignore[operator]
    resultado.update(leitura=escolhida, calculado=str(calculos[escolhida]), diferenca=f"{diferenca:.2f}",
                     calculos={nome: str(valor) for nome, valor in calculos.items()},
                     estado="verificado" if abs(diferenca) <= CENTAVO else "divergente")
    return resultado


def alertas_st_retido(conferencia: dict[str, object] | None) -> list[str]:
    """Mensagem única quando a conta do ST retido diverge."""
    if not conferencia or conferencia["estado"] != "divergente":
        return []
    campos = conferencia["campos"]
    return [f"ST retido anteriormente: vICMSSTRet R$ {campos['vICMSSTRet']} difere de vBCSTRet R$ {campos['vBCSTRet']} "  # type: ignore[index]
            f"× pST {campos['pST']}% − vICMSSubstituto R$ {campos['vICMSSubstituto']} = R$ {conferencia['calculado']}. "  # type: ignore[index]
            "Esses valores sustentam o ressarcimento ou o complemento do ICMS-ST (Portaria CAT 42/2018); "
            "peça ao fornecedor os valores corretos da retenção."]
