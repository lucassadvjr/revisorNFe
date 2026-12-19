"""Triagem da ST interna de Goiás, não determinação de incidência.

RCTE, Anexo VIII, arts. 39 e 40, II, a–c; Apêndice II, redação do Decreto
10.799/2025 (DOE 21/10/2025). As margens e vigências estão em mva-st-go.json.
A MVA só prevalece na hipótese do art. 40, na falta do preço do art. 39.
Recorte documental: GO→GO, regime normal, retenção declarada, revenda,
CEST/NCM/descrição compatíveis, nos recortes habilitados. Não prova a ausência de preço
sugerido, regime especial ou encargos fora do XML. Pendentes: demais
mercadorias, pautas, acordos interestaduais, reduções e alíquota de ST.
"""
from decimal import Decimal, ROUND_HALF_UP
import re
import unicodedata

from .models import Item, Nota
from .mva_go import referencia_mva_go
from .prova import prova

FONTE_BASE = ("https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/"
              "ANEXO_08_Substituicao_Tributaria.htm")
_CENTAVO = Decimal("0.01")
_PARCELAS = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,2})?")
_PERCENTUAL = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,4})?")
_DESCRICOES = {
    ("2006400", "82121020"): (r"aparelhos? de barbear\b", r"\b(?:eletric[ao]s?|bateria|maquina|espuma|gel|kit|industrial)\b"),
    ("2006400", "82122010"): (r"laminas? de barbear\b", r"\b(?:eletric[ao]s?|bateria|maquina|espuma|gel|kit|industrial)\b"),
    ("0900500", "85395200"): (r"lampadas? (?:de )?led\b", r"\b(?:fita|luminaria|refletor|painel|soquete|tubo|kit|sem led|nao led)\b"),
}


def _texto(valor: str) -> str:
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", valor.casefold())
                            if not unicodedata.combining(c)).split())


def conferir_st_mva_go(nota: Nota, item: Item) -> dict[str, object] | None:
    """Compara a MVA interna de referência e, independentemente, a vBCST declarada.

    Só usa a MVA se a modalidade declarada for 4 e o recorte do Apêndice II
    puder ser identificado. Mesmo um resultado compatível é presumido.
    """
    if ((nota.uf_emitente, nota.uf_destinatario) != ("GO", "GO")
            or nota.modelo != "55" or nota.emissao is None
            or nota.crt != "3" or nota.finalidade_nfe != "1" or nota.tipo_operacao != "1"
            or nota.destino_operacao != "1" or nota.ind_final != "0"
            or not nota.destinatario_empresa or nota.ind_ie_destinatario != "1"
            or (item.cst, item.grupo_icms) != ("10", "ICMS10")
            or item.cfop not in {"5401", "5403"} or item.origem != "0"
            or item.csosn is not None or item.cbenef or item.reducao is not None
            or item.v_icms_deson is not None or item.mot_des_icms is not None or item.diferimento
            or item.modalidade_base_st != "4"):
        return None
    referencia = referencia_mva_go(item.cest, item.ncm, nota.emissao)
    identidade = _DESCRICOES.get((item.cest, item.ncm))
    # Sorvetes: art. 40, § 12, II, exige verificar preço sugerido / valor da operação.
    # Os dados dessa condição não são comprovados no XML; manter só como referência.
    if referencia is None or referencia.condicao != "art39_sem_preco" or identidade is None:
        return None
    descricao = _texto(item.descricao)
    if not re.match(identidade[0], descricao) or re.search(identidade[1], descricao):
        return None
    observacoes = _texto(" ".join(filter(None, (nota.informacoes_complementares, nota.informacoes_fisco))))
    if re.search(r"\b(?:tare|regime especial|franqui\w*|preco sugerido|preco tabelado|pauta|pmpf)\b", observacoes):
        return None
    parcelas = {"vProd": item.v_prod, "vFrete": item.v_frete, "vSeg": item.v_seg,
                "vOutro": item.v_outro, "vIPI": item.v_ipi}
    if (any(not _PARCELAS.fullmatch(valor or "") for valor in (item.v_prod, item.base_icms_st))
            or any(valor is not None and not _PARCELAS.fullmatch(valor) for valor in parcelas.values())
            or not _PERCENTUAL.fullmatch(item.mva_st or "")
            or item.v_desc is not None and (not _PARCELAS.fullmatch(item.v_desc) or Decimal(item.v_desc) != 0)
            or item.reducao_st is not None and (not _PERCENTUAL.fullmatch(item.reducao_st) or Decimal(item.reducao_st) != 0)):
        return None
    margem = Decimal(item.mva_st)
    base_xml = Decimal(item.base_icms_st)
    operacao = sum((Decimal(valor or "0") for valor in parcelas.values()), Decimal(0))
    if operacao <= 0:
        return None
    base = (operacao * (1 + margem / 100)).quantize(_CENTAVO, rounding=ROUND_HALF_UP)
    diferenca = base_xml - base
    mva_estado = "verificado" if margem == referencia.mva_interna else "divergente"
    base_estado = "verificado" if abs(diferenca) <= _CENTAVO else "divergente"
    limite = ("Referência condicionada à falta de preço aplicável do art. 39; confirmar classificação, "
              "regime especial e encargos externos ao XML. Não afirma incidência da ST.")
    return {
        "estado": "verificado" if mva_estado == base_estado == "verificado" else "divergente",
        "mva_estado": mva_estado, "base_estado": base_estado,
        "mva_referencia": str(referencia.mva_interna), "mva_xml": item.mva_st,
        "base_operacao": f"{operacao:.2f}", "base_calculada": f"{base:.2f}", "base_xml": item.base_icms_st,
        "diferenca_base": f"{diferenca:.2f}", "tolerancia": str(_CENTAVO), "parcelas": parcelas,
        "fonte_mva": referencia.fonte, "fonte_base": FONTE_BASE,
        "dispositivo_mva": referencia.dispositivo,
        "dispositivo_base": "RCTE, Anexo VIII, art. 40, II, a–c, observado o art. 39",
        "inicio": referencia.inicio.isoformat(), "fim": referencia.fim.isoformat() if referencia.fim else None,
        "consultado_em": referencia.consultado_em.isoformat(),
        "limite": limite, "prova": prova("presumido", limite),
    }


def alertas_st_mva_go(conferencia: dict[str, object]) -> list[str]:
    """Emite indícios independentes sobre margem de referência e base recomposta."""
    alertas = []
    if conferencia["mva_estado"] == "divergente":
        alertas.append(f"MVA-ST interna de GO diverge da referência: XML {conferencia['mva_xml']}%, "
                       f"tabela {conferencia['mva_referencia']}%. Confirme a hipótese do art. 40 e regimes especiais.")
    if conferencia["base_estado"] == "divergente":
        alertas.append(f"Base ST por MVA declarada em GO diverge: XML R$ {conferencia['base_xml']}, "
                       f"recomposição R$ {conferencia['base_calculada']}. Confirme encargos e modalidade da base.")
    return alertas
