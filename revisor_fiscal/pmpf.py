"""Conferência documental de preços de referência do ICMS-ST em SP."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re
import unicodedata

from .embalagem import identificar_apresentacao
from .models import Item, Nota
from .precos_bebidas import carregar as carregar_precos, identificar as identificar_preco
from .validators import validar_grupo_icms

FONTE = "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-27-de-2026.aspx"
ATO = "Portaria SRE 27/2026, art. 1º, Anexo I, Capítulo I, Tabela 1"
ATO_IVA = "Portaria SRE 27/2026, art. 2º, III, e Anexo I, Capítulo II, art. 1º, I, a"
ATO_CONTINGENCIA = "Portaria SRE 27/2026, art. 2º, IV, e Capítulo II dos Anexos I a III"
INICIO = date(2026, 7, 1)
FIM = date(2026, 12, 31)
VERSAO = "2026-11-30"
CENTAVO = Decimal("0.01")
PERCENTUAL_LIMITE_OPERACAO = Decimal("0.90")  # Art. 2º, III.
UNIDADES_PACK = frozenset({"PACK", "PCT", "PAC", "FD", "FARDO"})
UNIDADES_AVULSAS = frozenset({"UN", "UND"})
# Linha achada por palavras da marca na tabela completa: igualdade confirma; diferença pode ser submarca de linha
# genérica (ex.: Malzbier Brahma em "Outras - AMBEV (6)") e fica para conferência humana.
ORIGEM_AUTOMATICA = "tabela completa (identificação automática)"


@dataclass(frozen=True)
class Referencia:
    """Linha verificada da portaria e descrição de identificação usada no recorte."""

    linha: str
    cest: str
    descricao: str
    preco: Decimal
    unidades_por_pack: int


@dataclass(frozen=True)
class ReferenciaUnidade:
    """Linha com preço por unidade, identificada como na portaria: CEST, embalagem, faixa de volume e marca.

    `marcas` são palavras que precisam estar todas na descrição do XML; `excluir` afasta variantes com linha própria.
    """

    linha: str
    tabela: str
    cest: str
    ncm: str
    embalagem: str
    volume_min: int
    volume_max: int
    marcas: tuple[str, ...]
    preco: Decimal
    excluir: tuple[str, ...] = ("ZERO", "CERO", "SEM ACUCAR", "PACK")


REFERENCIAS = (
    Referencia("1.43", "0301002", "COCA COLA ZERO LATA 350 ML PACK 6", Decimal("26.73"), 6),
    Referencia("1.44", "0301001", "COCA COLA ZERO PET 600 ML PACK 6", Decimal("35.75"), 6),
)
# Conferidas em 12/12/2026 no portal da SEFAZ-SP (nota real Ambev de 11/12/2026). As linhas de "PACK**" ficam de
# fora: valem só para pack cujas unidades não têm GTIN próprio.
ANEXO_REFRIGERANTES = "Anexo I, Capítulo I, Tabela 2 (AMBEV)"
ANEXO_CERVEJAS = "Anexo III, Capítulo I, Tabela 1 (AMBEV)"
REFERENCIAS_UNIDADE = (
    ReferenciaUnidade("2.19", ANEXO_REFRIGERANTES, "0301001", "22021000", "PET", 401, 660,
                      ("GUARANA", "ANTARCTICA"), Decimal("5.91")),
    ReferenciaUnidade("2.21", ANEXO_REFRIGERANTES, "0301001", "22021000", "PET", 1201, 1750,
                      ("GUARANA", "ANTARCTICA"), Decimal("8.17")),
    ReferenciaUnidade("2.34", ANEXO_REFRIGERANTES, "0301001", "22021000", "PET", 401, 660,
                      ("H2OH",), Decimal("5.46"), excluir=("PACK",)),  # nota (12): todos os sabores
    ReferenciaUnidade("1.125", ANEXO_CERVEJAS, "0302103", "22030000", "LATA", 311, 360,
                      ("CORONA",), Decimal("6.83")),
    ReferenciaUnidade("1.165", ANEXO_CERVEJAS, "0302103", "22030000", "LATA", 311, 360,
                      ("ORIGINAL",), Decimal("5.69")),  # "OUTRAS AMBEV", nota (6) inclui Antarctica Original
)


def _normalizar(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[A-Z0-9]+", sem_acentos.upper()))


def _decimal(texto: str | None, casas: int = 2) -> Decimal | None:
    if texto is None or not re.fullmatch(rf"[0-9]{{1,13}}(?:\.[0-9]{{1,{casas}}})?", texto):
        return None
    return Decimal(texto)


def _volume_ml(descricao: str) -> int | None:
    """350ML, 600 ML, 1,5L ou 'PET 1,5' (litros sem unidade) → mililitros."""
    texto = unicodedata.normalize("NFKD", descricao).upper()
    if achado := re.search(r"(\d+(?:[.,]\d+)?)\s*(ML|L)\b", texto):
        numero = Decimal(achado[1].replace(",", "."))
        return int(numero if achado[2] == "ML" else numero * 1000)
    if achado := re.search(r"\b(?:PET|LATA|LT|VIDRO)\s+(\d[.,]\d{1,2})\b", texto):
        return int(Decimal(achado[1].replace(",", ".")) * 1000)
    return None


def _embalagem(descricao: str) -> str | None:
    palavras = set(_normalizar(descricao).split())
    if palavras & {"LATA", "LT"}:
        return "LATA"
    return "PET" if "PET" in palavras else None


def _linha_unidade(item: Item, emissao: date = INICIO) -> ReferenciaUnidade | None:
    """Uma única linha por CEST, NCM, embalagem, faixa de volume e marca; ambiguidade não decide."""
    descricao = f" {_normalizar(item.descricao)} "
    volume, embalagem = _volume_ml(item.descricao), _embalagem(item.descricao)
    candidatas = [
        r for r in REFERENCIAS_UNIDADE
        if r.cest == item.cest and r.ncm == item.ncm and r.embalagem == embalagem and volume is not None
        and r.volume_min <= volume <= r.volume_max and all(f" {m} " in descricao for m in r.marcas)
        and not any(f" {x} " in descricao for x in r.excluir)
    ]
    if candidatas:
        return candidatas[0] if len(candidatas) == 1 else None
    return _linha_da_tabela_completa(item, emissao)


def _linha_da_tabela_completa(item: Item, emissao: date) -> ReferenciaUnidade | None:
    """Fallback para as 1829 linhas da Portaria SRE 27/2026 (precos-bebidas-sp.json).

    Pendente: notas de rodapé de sabores e linhas genéricas ("Demais marcas") seguem para conferência humana.
    """
    linha = identificar_preco(item.cest, item.descricao, emissao, volume_ml=_volume_ml(item.descricao),
                              aceitar_coletiva=True)  # A conferência usa qTrib em unidades.
    if linha is None:
        return None
    volume = _volume_ml(item.descricao) or 0
    return ReferenciaUnidade(linha["item"], f"Anexo {linha['anexo']}, Capítulo I, {linha['tabela']}", linha["cest"],
                             item.ncm or "", linha["embalagem"], volume, volume, (linha["marca"],), linha["preco"])


def _iva_referencia(item: Item, contingencia: bool = False) -> tuple[Decimal, str]:
    """IVA-ST da saída de indústria/atacado do Capítulo II do anexo da linha (refrigerante 66% como padrão).

    Na contingência de 2027 (art. 2º, IV) não há linha de preço: o anexo sai do NCM (2203.00.00 → Anexo III).
    """
    if contingencia:
        anexo = "III" if item.ncm == "22030000" else "I"
        base = 140 if anexo == "III" else 66
        iva = carregar_precos()["iva_st"]["III"]["saida_industria_atacado"]["cerveja_cerveja_sem_alcool_chope"] \
            if anexo == "III" else carregar_precos()["iva_st"]["I"]["saida_industria_atacado"]["refrigerantes"]
        return Decimal(iva or base), ATO_CONTINGENCIA + f" (Anexo {anexo})"
    ref = _linha_unidade(item)
    anexo = ref.tabela.split(",")[0].removeprefix("Anexo ") if ref else "I"
    if anexo == "III":
        iva = carregar_precos()["iva_st"]["III"]["saida_industria_atacado"]["cerveja_cerveja_sem_alcool_chope"]
        return Decimal(iva), "Portaria SRE 27/2026, art. 2º, III, e Anexo III, Capítulo II, art. 1º"
    return Decimal(66), ATO_IVA


def _valor_operacao_maximo(item: Item) -> Decimal | None:
    """vProd + encargos do item (vOutro, IPI, frete, seguro): maior valor possível da operação para o art. 2º, III."""
    total = _decimal(item.v_prod)
    if total is None:
        return None
    for texto in (item.v_outro, item.v_ipi, item.v_frete, item.v_seg):
        if texto is not None:
            parcela = _decimal(texto)
            if parcela is None:
                return None
            total += parcela
    return total


def _referencia_por_unidade(nota: Nota, item: Item, dados: dict[str, str]) -> dict[str, str]:
    ref = _linha_unidade(item, nota.emissao or INICIO)
    if ref is None:
        return {**dados, "motivo": "Marca, embalagem, descrição e CEST precisam identificar uma única linha do recorte.", "fora_recorte": "sim"}
    dados = {**dados, "fonte": FONTE, "ato": f"Portaria SRE 27/2026, {ref.tabela}", "linha": ref.linha,
             "vigencia_inicio": INICIO.isoformat(), "vigencia_fim": FIM.isoformat(), "consulta_em": "2026-12-12",
             "produto": " + ".join(ref.marcas), "origem_linha": ORIGEM_AUTOMATICA if ref.volume_min == ref.volume_max
             else "curada", "preco": f"{ref.preco:.2f}", "unidade_preco": "unidade",
             "q_com": item.q_com or "", "u_com": item.u_com or "", "q_trib": item.q_trib or "", "u_trib": item.u_trib or ""}
    unidades = _decimal(item.q_trib, 4)
    if (item.u_trib or "").upper() not in UNIDADES_AVULSAS or unidades is None or unidades <= 0 or unidades % 1:
        return {**dados, "motivo": "A quantidade tributável deve estar em unidades inteiras para aplicar o preço por unidade."}
    if any(texto is not None and _decimal(texto, casas) != 0 for texto, casas in (
        (item.reducao_st, 4), (item.v_desc, 2), (item.v_icms_deson, 2),
    )):
        return {**dados, "motivo": "O recorte exige revisão manual quando há redução, desconto ou desoneração."}
    valor = _valor_operacao_maximo(item)
    if valor is None or valor <= 0:
        return {**dados, "motivo": "Valor da operação ausente ou inválido no XML."}
    base = (unidades * ref.preco).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    return {**dados, "unidades": str(int(unidades)), "valor_operacao": f"{valor:.2f}",
            "limite_operacao": f"{base * PERCENTUAL_LIMITE_OPERACAO:.3f}", "valor_pmpf": f"{base:.2f}"}


def _referencia_operacao(nota: Nota, item: Item) -> dict[str, str]:
    dados = {"emissao": nota.emissao.isoformat() if nota.emissao else ""}
    if (nota.uf_emitente, nota.uf_destinatario, nota.finalidade_nfe) != ("SP", "SP", "1") or item.cfop not in {"5401", "5403"}:
        return {**dados, "motivo": "Recorte local: saída interna normal com CFOP 5401 ou 5403.", "fora_recorte": "sim"}
    if (item.cst not in {"10", "30", "70"} and item.csosn not in {"201", "202", "203"}) or validar_grupo_icms(item):
        return {**dados, "motivo": "O grupo ICMS deve indicar retenção de ST na operação atual."}
    if item.ncm not in {"22021000", "22030000"}:
        return {**dados, "motivo": "NCM fora do recorte local de refrigerantes e cervejas.", "fora_recorte": "sim"}
    if nota.emissao is not None and nota.emissao > FIM:
        # Pendente: se sair portaria com nova pesquisa de preços para 2027, ela substitui esta contingência.
        return {**dados, "contingencia": "sim", "ato": ATO_CONTINGENCIA, "fonte": FONTE, "motivo": (
            "A partir de 01/01/2027, sem nova portaria de preços, a base da ST de bebidas é o preço praticado + encargos "
            "+ IVA-ST do Capítulo II (Portaria SRE 27/2026, art. 2º, IV). Base por preço tabelado ou pauta pede "
            "conferência; confirme se saiu nova pauta.")}
    if nota.emissao is None or not INICIO <= nota.emissao <= FIM:
        return {**dados, "motivo": "Edição local sem cobertura para a data de emissão.", "fora_recorte": "sim"}
    if _linha_unidade(item, nota.emissao) is not None or item.ncm == "22030000":
        return _referencia_por_unidade(nota, item, dados)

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
    resultado = {
        **dados, "estado": "divergente" if abs(diferenca) > CENTAVO else "verificado",
        "base_referencia": f"{base:.2f}", "diferenca": f"{diferenca:.2f}", "tolerancia": f"{CENTAVO:.2f}",
    }
    if resultado["estado"] == "divergente" and dados.get("origem_linha") == ORIGEM_AUTOMATICA:
        resultado.update(estado="inconclusivo", motivo=(
            f"vBCST difere da linha {dados['linha']} achada automaticamente (R$ {base:.2f}). Confira se o produto "
            "não é submarca, sabor ou variante com linha própria ou genérica."))
    return resultado


def conferir_iva_refrigerante(nota: Nota, item: Item, atividade: str) -> dict[str, str]:
    """Compara o IVA declarado ao percentual de referência na hipótese do art. 2º, III (ou IV, a partir de 2027)."""
    if item.modalidade_base_st != "4":
        return {"estado": "inconclusivo", "motivo": "Modalidade de MVA não declarada no XML."}
    dados = {"estado": "inconclusivo", **_referencia_operacao(nota, item)}
    contingencia = dados.pop("contingencia", None) == "sim"
    if contingencia:
        dados.pop("motivo")
    if "motivo" in dados:
        return dados
    if atividade not in {"fabricante", "atacadista"} or nota.ind_final != "0":
        return {**dados, "motivo": "Confirme a atividade efetiva do substituto e a saída para revenda."}
    if not contingencia and Decimal(dados["valor_operacao"]) < Decimal(dados["limite_operacao"]):
        return {**dados, "motivo": "O valor fica abaixo de 90% da referência. Confira se outra hipótese autoriza o IVA-ST."}
    margem = _decimal(item.mva_st, 4)
    if margem is None or margem > 999:
        return {**dados, "motivo": "pMVAST ausente ou inválido no XML."}
    referencia, ato_iva = _iva_referencia(item, contingencia)
    return {**dados, "estado": "verificado" if margem == referencia else "divergente",
            "ato_iva": ato_iva, "margem_xml": item.mva_st, "margem_referencia": f"{referencia:.2f}",
            "atividade_declarada": atividade}


MODALIDADES_BCST = {
    "0": "preço tabelado ou máximo sugerido", "1": "lista negativa (valor)", "2": "lista positiva (valor)",
    "3": "lista neutra (valor)", "4": "margem de valor agregado (%)", "5": "pauta (valor)", "6": "valor da operação",
}  # MOC 7.0, Anexo I, campo N18 (modBCST); o código 6 entrou pela NT 2019.001.
MODALIDADES_POR_REFERENCIA = frozenset({"0", "5"})
NCM_RECORTE_IVA = frozenset({"22021000", "22030000"})


def recalcular_por_iva(valor_operacao: Decimal, iva_percentual: Decimal, aliquota_st: Decimal,
                       icms_proprio: Decimal, aliquota_fcp_st: Decimal = Decimal(0)) -> dict[str, str]:
    """Memória determinística da base ST por IVA-ST: base = valor × (1 + IVA); ST = max(0, base × alíq − próprio).

    Não decide se o IVA se aplica: o percentual deve vir de fonte verificada para a data de emissão.
    """
    base = (valor_operacao * (1 + iva_percentual / 100)).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    presumido = (base * aliquota_st / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    st = max(Decimal("0.00"), presumido - icms_proprio)
    fcp = (base * aliquota_fcp_st / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    return {"valor_operacao": f"{valor_operacao:.2f}", "iva_st": f"{iva_percentual:.2f}", "base_st": f"{base:.2f}",
            "icms_presumido": f"{presumido:.2f}", "icms_proprio": f"{icms_proprio:.2f}", "icms_st": f"{st:.2f}",
            "fcp_st": f"{fcp:.2f}", "st_mais_fcp": f"{st + fcp:.2f}"}


def indicio_modalidade_st(nota: Nota, item: Item) -> dict[str, str] | None:
    """Art. 2º, III, da Portaria SRE 27/2026 sem linha de preço na tabela local: compara o valor da operação
    com a base ST declarada, usada apenas como referência implícita (não prova o preço oficial).

    Proporção ≥ 90% é indício de que a base por preço de referência não se aplica e o IVA-ST deve ser conferido.
    Recorte: saída interna SP com CFOP 5401/5403, NCM 2202.10.00 ou 2203.00.00, modBCST 0 ou 5 e emissão
    na vigência local. Pendente: preço oficial da linha, condição do substituto e IVA-ST do segmento.
    """
    if item.modalidade_base_st not in MODALIDADES_POR_REFERENCIA or item.ncm not in NCM_RECORTE_IVA:
        return None
    if (nota.uf_emitente, nota.uf_destinatario) != ("SP", "SP") or item.cfop not in {"5401", "5403"}:
        return None
    if nota.emissao is None or not INICIO <= nota.emissao <= FIM or _linha_unidade(item, nota.emissao) is not None:
        return None
    base_xml, valor = _decimal(item.base_icms_st), _valor_operacao_maximo(item)
    if base_xml is None or base_xml <= 0 or valor is None or valor <= 0:
        return None
    proporcao = valor / base_xml
    dados = {"estado": "inconclusivo" if proporcao >= PERCENTUAL_LIMITE_OPERACAO else "verificado",
             "ato": "Portaria SRE 27/2026, art. 2º, III", "fonte": FONTE, "modBCST": item.modalidade_base_st,
             "modalidade": MODALIDADES_BCST[item.modalidade_base_st], "valor_operacao": f"{valor:.2f}",
             "composicao_valor": "vProd + vOutro + vIPI + vFrete + vSeg do item",
             "referencia_implicita": f"{base_xml:.2f}", "origem_referencia": "vBCST declarado (preço oficial não verificado)",
             "proporcao": f"{proporcao * 100:.2f}", "limite": f"{PERCENTUAL_LIMITE_OPERACAO * 100:.2f}"}
    apresentacao = identificar_apresentacao(item.descricao, item.q_com, item.q_trib)
    dados["apresentacao"] = apresentacao
    dados["motivo_inconclusao"] = (
        f"Sem linha da tabela local para {apresentacao['tipo'] or 'embalagem não identificada'} "
        f"{apresentacao['volume_ml'] or '?'} mL (NCM {item.ncm}, CEST {item.cest}): preço oficial e IVA-ST a confirmar.")
    unidades = _decimal(item.q_trib, 4)
    if unidades and unidades > 0:
        dados["referencia_unitaria_implicita"] = f"{base_xml / unidades:.4f}"
    return dados
