"""Conferência documental de preços de referência do ICMS-ST em SP."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re
import unicodedata

from .models import Item, Nota
from .validators import validar_grupo_icms

FONTE = "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-27-de-2026.aspx"
ATO = "Portaria SRE 27/2026, art. 1º, Anexo I, Capítulo I, Tabela 1"
ATO_IVA = "Portaria SRE 27/2026, art. 2º, III, e Anexo I, Capítulo II, art. 1º, I, a"
INICIO = date(2026, 7, 1)
FIM = date(2026, 12, 31)
VERSAO = "2026-11-30"
CENTAVO = Decimal("0.01")
PERCENTUAL_LIMITE_OPERACAO = Decimal("0.90")  # Art. 2º, III.
UNIDADES_PACK = frozenset({"PACK", "PCT", "PAC", "FD", "FARDO"})
UNIDADES_AVULSAS = frozenset({"UN", "UND"})


@dataclass(frozen=True)
class Referencia:
    """Linha verificada da portaria e descrição de identificação usada no recorte."""

    linha: str
    cest: str
    descricao: str
    preco: Decimal
    unidades_por_pack: int


REFERENCIAS = (
    Referencia("1.43", "0301002", "COCA COLA ZERO LATA 350 ML PACK 6", Decimal("26.73"), 6),
    Referencia("1.44", "0301001", "COCA COLA ZERO PET 600 ML PACK 6", Decimal("35.75"), 6),
)


def _normalizar(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[A-Z0-9]+", sem_acentos.upper()))


def _decimal(texto: str | None, casas: int = 2) -> Decimal | None:
    if texto is None or not re.fullmatch(rf"[0-9]{{1,13}}(?:\.[0-9]{{1,{casas}}})?", texto):
        return None
    return Decimal(texto)


def _referencia_operacao(nota: Nota, item: Item) -> dict[str, str]:
    dados = {"emissao": nota.emissao.isoformat() if nota.emissao else ""}
    if (nota.uf_emitente, nota.uf_destinatario, nota.finalidade_nfe) != ("SP", "SP", "1") or item.cfop not in {"5401", "5403"}:
        return {**dados, "motivo": "Recorte local: saída interna normal com CFOP 5401 ou 5403.", "fora_recorte": "sim"}
    if (item.cst not in {"10", "30", "70"} and item.csosn not in {"201", "202", "203"}) or validar_grupo_icms(item):
        return {**dados, "motivo": "O grupo ICMS deve indicar retenção de ST na operação atual."}
    if item.ncm != "22021000":
        return {**dados, "motivo": "NCM fora do recorte local de refrigerantes.", "fora_recorte": "sim"}
    if nota.emissao is None or not INICIO <= nota.emissao <= FIM:
        return {**dados, "motivo": "Edição local sem cobertura para a data de emissão.", "fora_recorte": "sim"}

    candidatos = [
        ref for ref in REFERENCIAS
        if item.cest == ref.cest and _normalizar(item.descricao) == ref.descricao
    ]
    if len(candidatos) != 1:
        return {**dados, "motivo": "Marca, embalagem, descrição e CEST precisam identificar uma única linha do recorte.", "fora_recorte": "sim"}
    ref = candidatos[0]
    dados.update(
        fonte=FONTE, ato=ATO, linha=ref.linha, vigencia_inicio=INICIO.isoformat(),
        vigencia_fim=FIM.isoformat(), consulta_em=VERSAO, produto=ref.descricao,
        preco=f"{ref.preco:.2f}", unidade_preco="pack", unidades_por_pack=str(ref.unidades_por_pack),
        q_com=item.q_com or "", u_com=item.u_com or "", q_trib=item.q_trib or "", u_trib=item.u_trib or "",
    )

    packs = _decimal(item.q_com, 4)
    if (item.u_com or "").upper() not in UNIDADES_PACK or packs is None or packs <= 0 or packs % 1:
        return {**dados, "motivo": "A quantidade comercial deve identificar packs inteiros na unidade declarada."}
    tributavel = _decimal(item.q_trib, 4)
    unidade_trib = (item.u_trib or "").upper()
    if unidade_trib in UNIDADES_PACK:
        esperado_trib = packs
    elif unidade_trib in UNIDADES_AVULSAS:
        esperado_trib = packs * ref.unidades_por_pack
    else:
        return {**dados, "motivo": "Unidade tributável insuficiente para confirmar a conversão de packs."}
    if tributavel != esperado_trib:
        return {**dados, "motivo": "Quantidade tributável incompatível com o número de unidades por pack."}

    valor = _decimal(item.v_prod)
    if valor is None or valor <= 0:
        return {**dados, "motivo": "Valor da operação ausente ou inválido no XML."}
    if any(texto is not None and _decimal(texto, casas) != 0 for texto, casas in (
        (item.reducao_st, 4), (item.v_desc, 2), (item.v_frete, 2),
        (item.v_seg, 2), (item.v_outro, 2), (item.v_ipi, 2), (item.v_icms_deson, 2),
    )):
        return {**dados, "motivo": "O recorte exige revisão manual quando há redução, desconto ou encargos."}

    base = (packs * ref.preco).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    limite = base * PERCENTUAL_LIMITE_OPERACAO
    return {**dados, "quantidade_packs": str(int(packs)), "valor_operacao": f"{valor:.2f}",
            "limite_operacao": f"{limite:.3f}", "valor_pmpf": f"{base:.2f}"}


def conferir_pmpf(nota: Nota, item: Item) -> dict[str, str] | None:
    """Compara vBCST à referência para packs integrais em saídas internas do recorte."""
    if item.modalidade_base_st not in {"0", "5"}:
        return None
    dados = {"estado": "inconclusivo", "base_xml": item.base_icms_st or "", **_referencia_operacao(nota, item)}
    if "motivo" in dados:
        return dados
    base_xml = _decimal(item.base_icms_st)
    if base_xml is None:
        return {**dados, "motivo": "vBCST ausente ou inválido no XML."}
    if item.mva_st is not None and _decimal(item.mva_st, 4) != 0:
        return {**dados, "motivo": "A MVA declarada exige conferir a modalidade da base de ST."}
    if Decimal(dados["valor_operacao"]) >= Decimal(dados["limite_operacao"]):
        return {**dados, "motivo": "Valor da operação alcança 90% do preço de referência. Confira IVA-ST e o art. 2º, III."}
    base = Decimal(dados["valor_pmpf"])
    diferenca = base_xml - base
    return {
        **dados, "estado": "divergente" if abs(diferenca) > CENTAVO else "verificado",
        "base_referencia": f"{base:.2f}", "diferenca": f"{diferenca:.2f}", "tolerancia": f"{CENTAVO:.2f}",
    }


def conferir_iva_refrigerante(nota: Nota, item: Item, atividade: str) -> dict[str, str]:
    """Compara o IVA declarado ao percentual de referência na hipótese do art. 2º, III."""
    if item.modalidade_base_st != "4":
        return {"estado": "inconclusivo", "motivo": "Modalidade de MVA não declarada no XML."}
    dados = {"estado": "inconclusivo", **_referencia_operacao(nota, item)}
    if "motivo" in dados:
        return dados
    if atividade not in {"fabricante", "atacadista"} or nota.ind_final != "0":
        return {**dados, "motivo": "Confirme a atividade efetiva do substituto e a saída para revenda."}
    if Decimal(dados["valor_operacao"]) < Decimal(dados["limite_operacao"]):
        return {**dados, "motivo": "O valor fica abaixo de 90% da referência. Confira se outra hipótese autoriza o IVA-ST."}
    margem = _decimal(item.mva_st, 4)
    if margem is None or margem > 999:
        return {**dados, "motivo": "pMVAST ausente ou inválido no XML."}
    return {**dados, "estado": "verificado" if margem == 66 else "divergente",
            "ato_iva": ATO_IVA, "margem_xml": item.mva_st, "margem_referencia": "66.00",
            "atividade_declarada": atividade}
