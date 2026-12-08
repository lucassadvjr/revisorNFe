"""Entrada em SP de mercadoria vinda de outra UF: DIFAL e ICMS-ST devido na entrada.

DIFAL (uso e consumo ou ativo): RICMS/SP, art. 117, com base dupla desde 14/03/2022 (Lei 17.470/2021,
Decreto 66.559/2022): base = (V − ICMS de origem) ÷ (1 − alíquota interna); DIFAL = base × alíquota
interna − ICMS de origem. V é a base sujeita ao imposto na origem (art. 37, VI). Remetente do Simples
sem destaque: usa-se a alíquota interestadual que seria aplicada (Resposta à Consulta 14518/2016).
Fonte: https://legislacao.fazenda.sp.gov.br/Paginas/RC25312_2022.aspx

ICMS-ST na entrada (art. 426-A): mercadoria sujeita à ST em SP, vinda sem retenção, tem o imposto
recolhido pelo destinatário na entrada: IA = VA × (1 + IVA-ST) × ALQ − IC, com VA = valor da entrada
com frete, seguro, impostos e encargos, e IC = imposto da operação anterior (GARE código 063-2).
Fontes: https://legislacao.fazenda.sp.gov.br/Paginas/art426a.aspx e RC26528/2022.

Limites: alíquota interna presumida de 18% (art. 52, I) quando não informada — produtos com 7%, 12%
ou 25% (arts. 52 a 56) e reduções de base internas mudam o resultado; não verifica se a mercadoria
está na ST em SP nem o IVA-ST; dispensas do art. 426-A (industrialização, mesmo titular) e benefícios
de outra UF sem convênio (art. 426-C) ficam para o contador.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .memoria_calculo import moeda, pct

ALIQUOTA_INTERNA_PADRAO = Decimal(18)
ORIGENS_4 = frozenset({"1", "2", "3", "8"})
CENTAVO = Decimal("0.01")
FONTE_DIFAL = "https://legislacao.fazenda.sp.gov.br/Paginas/RC25312_2022.aspx"
FONTE_426A = "https://legislacao.fazenda.sp.gov.br/Paginas/art426a.aspx"


def _dec(valor: object) -> Decimal | None:
    try:
        numero = Decimal(str(valor)) if valor not in (None, "") else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def _valor_entrada(item: dict) -> Decimal | None:
    """Produto + frete + seguro + outras + IPI − desconto."""
    produto = _dec(item.get("v_prod"))
    if produto is None:
        return None
    parcelas = (item.get("v_frete"), item.get("v_seg"), item.get("v_outro"), item.get("v_ipi"))
    return produto + sum((_dec(v) or 0 for v in parcelas), Decimal(0)) - (_dec(item.get("v_desc")) or 0)


CST_SEM_IMPOSTO_ORIGEM = frozenset({"40", "41", "50", "51"})


def _origem(item: dict) -> tuple[Decimal, Decimal, str] | None:
    """(V, ICMS de origem, descrição) a partir do destaque ou, para o Simples sem destaque, da alíquota
    interestadual que seria aplicada. Isenção, não incidência, suspensão e diferimento não têm estimativa."""
    if item.get("cst") in CST_SEM_IMPOSTO_ORIGEM:
        return None
    base, imposto = _dec(item.get("base_icms")), _dec(item.get("valor_icms"))
    if base is not None and imposto is not None and base > 0:
        return base, imposto, "ICMS destacado na origem"
    if not item.get("csosn") and item.get("cst") not in ("60",):
        return None
    valor = _valor_entrada(item)
    if valor is None:
        return None
    aliquota = Decimal(4 if item.get("origem") in ORIGENS_4 else 12)
    return valor, (valor * aliquota / 100).quantize(CENTAVO, ROUND_HALF_UP), f"sem destaque: alíquota interestadual de {aliquota}%"


def difal_contribuinte(item: dict, aliquota_interna: Decimal = ALIQUOTA_INTERNA_PADRAO) -> dict[str, str] | None:
    """Estimativa do DIFAL devido pela loja paulista (base dupla). None sem valores."""
    origem = _origem(item)
    if origem is None:
        if item.get("cst") in CST_SEM_IMPOSTO_ORIGEM:
            return {"difal": None, "fonte": FONTE_DIFAL, "texto": (
                f"DIFAL não estimado: item sem ICMS na origem (CST {item['cst']}). Confirme se a isenção, a não "
                "incidência ou a suspensão alcança o diferencial em SP (RICMS/SP, art. 117) antes de recolher.")}
        return None
    valor, icms_origem, descricao = origem
    taxa = aliquota_interna / 100
    base = ((valor - icms_origem) / (1 - taxa)).quantize(CENTAVO, ROUND_HALF_UP)
    difal = max((base * taxa).quantize(CENTAVO, ROUND_HALF_UP) - icms_origem, Decimal(0))
    texto = (f"DIFAL estimado {moeda(difal)}: base dupla ({moeda(valor)} − {moeda(icms_origem)}) ÷ "
             f"(1 − {aliquota_interna:.0f}%) = {moeda(base)}; {moeda(base)} × {aliquota_interna:.0f}% − "
             f"{moeda(icms_origem)} ({descricao}). Alíquota interna de {aliquota_interna:.0f}% presumida; "
             "confira a do produto (RICMS/SP, arts. 52 a 56) e recolha pelo art. 117."
             + (" Base reduzida na origem: confirme a base do diferencial com o contador."
                if item.get("cst") in ("20", "70") or item.get("reducao") else ""))
    return {"valor_origem": str(valor), "icms_origem": str(icms_origem), "base": str(base),
            "aliquota_interna": f"{aliquota_interna:.2f}", "difal": str(difal), "texto": texto, "fonte": FONTE_DIFAL}


def st_na_entrada(item: dict, aliquota_interna: Decimal = ALIQUOTA_INTERNA_PADRAO) -> dict[str, str] | None:
    """Operandos do art. 426-A para mercadoria sem ST retido; o IVA-ST fica a informar."""
    valor = _valor_entrada(item)
    if valor is None:
        return None
    simples = bool(item.get("csosn"))
    imposto = Decimal(0) if simples else (_dec(item.get("valor_icms")) or Decimal(0))
    deducao = ("remetente do Simples: confira a dedução admitida no § 3º" if simples else f"IC {moeda(imposto)}")
    texto = (f"Se a mercadoria estiver na ST em SP: entrada com CFOP 2.403 e ICMS-ST recolhido na entrada "
             f"(RICMS/SP, art. 426-A; GARE 063-2): IA = VA × (1 + IVA-ST) × {aliquota_interna:.0f}% − IC, com "
             f"VA {moeda(valor)} e {deducao}. Informe o IVA-ST do produto para calcular.")
    return {"va": str(valor.quantize(CENTAVO, ROUND_HALF_UP)), "ic": str(imposto),
            "aliquota_interna": f"{aliquota_interna:.2f}", "texto": texto, "fonte": FONTE_426A}


FONTE_MVA = "https://www.sefaz.pe.gov.br/Servicos/Substituicao-Tributaria/Paginas/Formula-da-MVA-Ajustada.aspx"


def mva_equivalentes(item: dict) -> dict[str, str] | None:
    """Leituras do pMVAST em operação interestadual com ST retido: como ajustada e como original.

    MVA ajustada = [(1 + MVA original) × (1 − ALQ inter) ÷ (1 − ALQ intra)] − 1 (fórmula dos acordos de ST;
    exemplo da SEFAZ-SP na RC 26528/2022: original 42% → ajustada 52,39% com 12% e 18%). O XML não diz qual
    das duas o fornecedor usou: o resultado serve para comparar com o IVA-ST do segmento em SP.
    """
    mva, inter, intra = (_dec(item.get(c)) for c in ("mva_st", "aliquota", "aliquota_st"))
    if None in (mva, inter, intra) or not (0 < inter < intra < 100):
        return None
    fator = (1 - inter / 100) / (1 - intra / 100)
    original = ((1 + mva / 100) / fator - 1) * 100
    ajustada = ((1 + mva / 100) * fator - 1) * 100
    duas = Decimal("0.01")
    texto = (f"pMVAST {pct(mva)} com alíquotas {pct(inter)} (interestadual) e {pct(intra)} (interna): se for a MVA "
             f"ajustada, a original equivalente é {pct(original.quantize(duas, ROUND_HALF_UP))}; se for a original, a "
             f"ajustada seria {pct(ajustada.quantize(duas, ROUND_HALF_UP))}. Compare com o IVA-ST do segmento em SP.")
    return {"pMVAST": f"{mva:.2f}", "original_se_ajustada": str(original.quantize(duas, ROUND_HALF_UP)),
            "ajustada_se_original": str(ajustada.quantize(duas, ROUND_HALF_UP)), "texto": texto, "fonte": FONTE_MVA}
