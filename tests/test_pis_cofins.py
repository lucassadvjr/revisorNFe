"""PIS e COFINS: leitura dos grupos, aritmética, coerência, totais e crédito na entrada."""
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.pis_cofins import conferir_pis_cofins, conferir_totais_pis_cofins, credito_entrada
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

FIXTURE = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"
ALIQ = {"grupo": "PISAliq", "CST": "01", "vBC": "932.79", "aliquota": "1.65", "valor": "15.39"}
ALIQ_COFINS = {"grupo": "COFINSAliq", "CST": "01", "vBC": "932.79", "aliquota": "7.60", "valor": "70.89"}
ITEM = Item(1, "FIGO SECO", "08042020", None, "20", None, None, "5102", v_prod="1060.00", base_icms="1060.00",
            valor_icms="127.21", pis=ALIQ, cofins=ALIQ_COFINS)


def test_parser_le_grupos_aliquota_quantidade_e_nao_tributado():
    import re
    xml = FIXTURE.read_text(encoding="utf-8")
    xml = re.sub(r"<PIS>.*?</PIS>", "<PIS><PISQtde><CST>03</CST><qBCProd>15.0000</qBCProd><vAliqProd>0.0370</vAliqProd>"
                 "<vPIS>0.56</vPIS></PISQtde></PIS>", xml, count=1, flags=re.S)
    xml = re.sub(r"<COFINS>.*?</COFINS>", "<COFINS><COFINSNT><CST>06</CST></COFINSNT></COFINS>", xml, count=1, flags=re.S)
    item = ler_nfe(BytesIO(xml.encode())).itens[0]
    assert item.pis == {"grupo": "PISQtde", "CST": "03", "qBCProd": "15.0000", "vAliqProd": "0.0370", "valor": "0.56"}
    assert item.cofins == {"grupo": "COFINSNT", "CST": "06"}
    conferencia = conferir_pis_cofins(item)
    assert conferencia["PIS"]["estado"] == "verificado" and conferencia["PIS"]["calculado"] == "0.56"
    assert conferencia["cst_igual"] is False and conferencia["estado"] == "divergente"


def test_aritmetica_e_composicao_da_base():
    conferencia = conferir_pis_cofins(replace(ITEM, v_prod="1060.00"))
    assert conferencia["estado"] == "verificado"
    assert conferencia["composicao_base"] == "valor do item menos o ICMS destacado"
    errado = conferir_pis_cofins(replace(ITEM, pis={**ALIQ, "valor": "16.00"}))
    assert errado["estado"] == "divergente" and errado["PIS"]["diferenca"] == "0.61"


def test_nao_tributado_com_valor_e_divergente():
    conferencia = conferir_pis_cofins(replace(ITEM, pis={"grupo": "PISNT", "CST": "06", "valor": "1.00"},
                                              cofins={"grupo": "COFINSNT", "CST": "06"}))
    assert conferencia["PIS"]["estado"] == "divergente" and conferencia["COFINS"]["estado"] == "verificado"


def test_revisao_aponta_codigos_e_totais():
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 20), "3",
                (replace(ITEM, pis={**ALIQ, "valor": "16.00"}, cofins={**ALIQ_COFINS, "CST": "02"}),),
                ind_final="0", totais={"vPIS": "15.39", "vCOFINS": "70.89"})
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    codigos = {codigo_de(a) for a in resultado.alertas}
    assert {"PIS_COFINS_DIVERGE", "PIS_COFINS_CST_DIFERENTE", "PIS_COFINS_TOTAL_DIVERGE"} <= codigos
    assert resultado.itens[0]["cobertura"]["PIS/COFINS (cálculo)"] == "divergente"
    titulos = [p["titulo"] for p in resultado.memoria_calculo["itens"][0]["passos"]]
    assert "PIS (CST 01)" in titulos and "COFINS (CST 02)" in titulos
    assert conferir_totais_pis_cofins(replace(nota, totais={"vPIS": "16.00", "vCOFINS": "70.89"})) == []


def _item_dict(**campos):
    base = {"v_prod": "1060.00", "valor_icms": "127.21", "pis": ALIQ, "cofins": ALIQ_COFINS}
    return {**base, **campos}


@pytest.mark.parametrize("regime,finalidade,item,trecho", [
    ("lucro_real", "revenda", {}, "PIS R$ 15,39 e COFINS R$ 70,89"),
    ("lucro_presumido", "revenda", {}, "cumulativo"),
    ("simples_nacional", "revenda", {}, "Simples Nacional"),
    ("lucro_real", "revenda", {"pis": {"CST": "06"}}, "alíquota zero (CST 06"),
    ("lucro_real", "revenda", {"pis": {"CST": "04"}}, "monofásica"),
    ("lucro_real", "revenda", {"pis": {"CST": "02"}}, "confirme com o contador"),
    ("lucro_real", "uso_consumo", {}, "uso e consumo"),
    ("lucro_real", "ativo", {}, "depreciação"),
    ("regime_normal", "revenda", {}, "Se a loja for do Lucro Real"),
    ("lucro_real", "revenda", {"pis": {}, "cofins": {}}, "XML sem grupo de PIS/COFINS"),
])
def test_credito_pis_cofins_na_entrada(regime, finalidade, item, trecho):
    assert trecho in credito_entrada(_item_dict(**item), regime, finalidade)["texto"]


def test_credito_estimado_exclui_icms_da_base():
    credito = credito_entrada(_item_dict(), "lucro_real", "revenda")
    assert (credito["base"], credito["pis"], credito["cofins"]) == ("932.79", "15.39", "70.89")


# --- CST × NCM ---------------------------------------------------------------------------------------
from revisor_fiscal.pis_cofins import MAPA_NCM, alertas_cst_ncm, conferir_cst_ncm, regra_ncm

EMISSAO = date(2026, 11, 20)


def _com_cst(ncm: str, cst: str, valor: str = "15.39") -> Item:
    grupo = {"grupo": "PISAliq", "CST": cst, "vBC": "932.79", "aliquota": "1.65", "valor": valor}
    return replace(ITEM, ncm=ncm, pis=grupo, cofins={**grupo, "grupo": "COFINSAliq"})


@pytest.mark.parametrize("ncm,regra", [
    ("08042020", "L10865_28_III"), ("07133319", "L10925_1_V"), ("10063021", "L10925_1_V"),
    ("02071400", "L10925_1_XIX"), ("03029000", None), ("04069010", "L10925_1_XII"),
    ("22030000", "L13097_14"), ("22011000", "L13097_14_EX"), ("33049910", "L10147_1_I_B"),
    ("33061000", "L10925_1_XXVII_XXVIII"), ("34011190", "SABONETE"), ("30049046", None),
    ("19053100", None), ("0804", None), ("", None),
])
def test_mapa_escolhe_prefixo_mais_longo_e_respeita_exclusoes(ncm, regra):
    assert (regra_ncm(ncm) or {}).get("id") == regra


def test_mapa_tem_fonte_oficial_e_vigencia():
    assert MAPA_NCM["vigencia_legal_fim"] == "2026-12-31"
    assert all(r["fonte"].startswith("https://www.planalto.gov.br/") for r in MAPA_NCM["regras"])


@pytest.mark.parametrize("ncm,cst,estado,codigo", [
    ("08042020", "06", "verificado", None),
    ("08042020", "01", "divergente", "PIS_COFINS_NCM_ZERO"),
    ("33049910", "04", "verificado", None),
    ("33049910", "02", "verificado", None),
    ("33049910", "01", "divergente", "PIS_COFINS_NCM_MONOFASICO"),
    ("22030000", "06", "inconclusivo", "PIS_COFINS_NCM_CONDICAO"),
    ("04069010", "01", "verificado", None),  # descrição (FIGO SECO) fora da lista de queijos: tributação esperada
    ("04069010", "06", "inconclusivo", "PIS_COFINS_NCM_CONDICAO"),
    ("19053100", "01", "sem correspondência no recorte", None),
    ("19053100", "06", "sem correspondência no recorte", None),
])
def test_cst_contra_tratamento_do_ncm(ncm, cst, estado, codigo):
    item = _com_cst(ncm, cst)
    conferencia = conferir_cst_ncm(item, EMISSAO, "3")
    assert conferencia["estado"] == estado
    alertas = alertas_cst_ncm(item, conferencia)
    assert [codigo_de(a) for a in alertas] == ([codigo] if codigo else [])


def test_cst_ncm_fora_do_recorte():
    item = _com_cst("08042020", "01")
    assert conferir_cst_ncm(item, EMISSAO, "1")["estado"] == "fora do recorte"
    assert conferir_cst_ncm(item, date(2027, 1, 4), "3")["estado"] == "fora do recorte"
    assert conferir_cst_ncm(replace(item, pis={}, cofins={}), EMISSAO, "3") is None


@pytest.mark.parametrize("ncm", ["03043100", "03046100", "03038990"])
def test_pescado_zero_cst_ncm_e_vigencia(ncm: str) -> None:
    """A alíquota zero federal cobre posições de pescado, com fonte por emissão."""
    item = replace(ITEM, ncm=ncm, pis={"grupo": "PISNT", "CST": "06"}, cofins={"grupo": "COFINSNT", "CST": "06"})
    estrutura = conferir_pis_cofins(item)
    assert estrutura["estado"] == "verificado"
    assert estrutura["PIS"]["tipo_verificacao"] == "estrutural"
    assert estrutura["COFINS"]["tratamento_declarado"] == "alíquota zero"
    assert conferir_cst_ncm(item, date(2013, 3, 7), "3")["estado"] == "fora do recorte"
    assert "mpv609" in conferir_cst_ncm(item, date(2013, 3, 8), "3")["fonte"]
    assert "mpv609" in conferir_cst_ncm(item, date(2013, 7, 9), "3")["fonte"]
    assert "l10.925" in conferir_cst_ncm(item, date(2013, 7, 10), "3")["fonte"]
    assert conferir_cst_ncm(item, EMISSAO, "3")["estado"] == "verificado"
    assert conferir_cst_ncm(item, None, "3")["estado"] == "fora do recorte"


def test_cofins_incompativel_nao_fica_mascarada_pelo_pis_zero() -> None:
    """A comparação legal utiliza os dois CSTs declarados."""
    item = replace(ITEM, ncm="03043100", pis={"grupo": "PISNT", "CST": "06"})
    evidencia = conferir_cst_ncm(item, EMISSAO, "3")
    assert evidencia["estado"] == "divergente"
    assert evidencia["contribuicoes_tributadas"] == ["COFINS"]
    assert [codigo_de(a) for a in alertas_cst_ncm(item, evidencia)] == ["PIS_COFINS_NCM_ZERO"]


def test_calculo_zero_nao_valida_cst_incompativel_com_grupo() -> None:
    """Valor de zero coerente aritmeticamente não prova validade estrutural."""
    from revisor_fiscal.pis_cofins import alertas_pis_cofins
    item = replace(ITEM, pis={**ALIQ, "CST": "06", "aliquota": "0.00", "valor": "0.00"},
                   cofins={"grupo": "COFINSNT", "CST": "06"})
    conferencia = conferir_pis_cofins(item)
    assert conferencia["PIS"]["tipo_verificacao"] == "estrutural"
    assert conferencia["PIS"]["estado"] == "divergente"
    assert [codigo_de(a) for a in alertas_pis_cofins(conferencia)] == ["PIS_COFINS_GRUPO_CST"]


def test_revisao_aponta_cst_ncm_e_credito_fica_duvidoso():
    nota = Nota("55", "SP", "SP", True, EMISSAO, "3", (_com_cst("08042020", "01"),), ind_final="0",
                totais={"vPIS": "15.39", "vCOFINS": "15.39"})
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert "PIS_COFINS_NCM_ZERO" in {codigo_de(a) for a in resultado.alertas}
    assert resultado.itens[0]["cobertura"]["PIS/COFINS (CST × NCM)"] == "divergente"
    credito = credito_entrada(resultado.itens[0], "lucro_real", "revenda")
    assert credito["texto"].startswith("crédito duvidoso") and "pis" not in credito
    sem_mapa = credito_entrada({**_item_dict(), "ncm": "19053100"}, "lucro_real", "revenda")
    assert "não consta do mapa local" in sem_mapa["texto"]


# --- Transferência e bebidas frias (Lei 13.097/2015) -----------------------------------------------------
@pytest.mark.parametrize("cfop", ["5152", "6152", "5409", "6409", "5151", "6408"])
def test_transferencia_sem_tributacao_e_verificada(cfop):
    """Transferência entre estabelecimentos não é receita: CST 49 (ou outro sem tributação) é compatível."""
    item = replace(_com_cst("22021000", "49", "0.00"), cfop=cfop)
    conferencia = conferir_cst_ncm(item, EMISSAO, "3")
    assert conferencia["estado"] == "verificado" and "transferência" in conferencia["motivo"]
    assert alertas_cst_ncm(item, conferencia) == []


def test_transferencia_tributada_nao_e_silenciada():
    item = replace(_com_cst("22021000", "01"), cfop="5152")
    assert conferir_cst_ncm(item, EMISSAO, "3")["estado"] != "verificado"


@pytest.mark.parametrize("cfop,cst,estado,codigo", [
    ("5101", "02", "verificado", None),
    ("6401", "01", "verificado", None),
    ("5401", "06", "divergente", "PIS_COFINS_NCM_BEBIDA_FRIA"),
    ("6101", "04", "divergente", "PIS_COFINS_NCM_BEBIDA_FRIA"),
    ("5405", "06", "inconclusivo", "PIS_COFINS_NCM_CONDICAO"),  # revenda: atacadista (tributa) ou varejista (zero)
])
def test_bebida_fria_vendida_pela_industria(cfop, cst, estado, codigo):
    item = replace(_com_cst("22030000", cst), cfop=cfop)
    conferencia = conferir_cst_ncm(item, EMISSAO, "3")
    assert conferencia["estado"] == estado
    alertas = alertas_cst_ncm(item, conferencia)
    assert [codigo_de(a) for a in alertas] == ([codigo] if codigo else [])
    if codigo == "PIS_COFINS_NCM_BEBIDA_FRIA":
        assert "art. 28" in alertas[0] and "varejista" in alertas[0]


# --- Condição pela descrição (Lei 10.925/2004, art. 1º, XI, XII e XVI) ------------------------------------
@pytest.mark.parametrize("ncm,descricao,cst,estado", [
    ("04012010", "LEITE A PAST INTEGRAL 1L", "06", "verificado"),
    ("04039000", "LEITE FERMENTADO YAKULT 80G", "06", "verificado"),
    ("04039000", "DANONE IOG. C/ POLPA MORANGO", "06", "verificado"),     # iogurte = leite fermentado (decisão do usuário)
    ("04039000", "IOGURTE NATURAL DESNATADO", "01", "inconclusivo"),      # tributado: confira com o fornecedor
    ("04015010", "CREME DE LEITE NESTLE 200G", "01", "verificado"),       # creme de leite fora do inciso XI
    ("04069010", "REQUEIJAO CREMOSO DANONE 200G", "06", "verificado"),
    ("04061010", "QJO MUSSARELA FATIADA", "06", "verificado"),
    ("04061010", "PHILADELPHIA ORIGINAL POTE", "06", "inconclusivo"),     # cream cheese não está na lista
    ("04061010", "PHILADELPHIA ORIGINAL POTE", "01", "verificado"),
    ("19059090", "PaoBisnaguinha 300g", "01", "verificado"),              # não é pão comum (Ex 01)
    ("19059090", "PAO FRANCES CONGELADO", "01", "inconclusivo"),
    ("19059090", "PAO FRANCES CONGELADO", "06", "verificado"),
    ("22030000", "CERV HEINEKEN LT 350ML", "02", "verificado"),           # bebida fria tributada na revenda
])
def test_condicao_lida_na_descricao(ncm, descricao, cst, estado):
    item = replace(_com_cst(ncm, cst), descricao=descricao, cfop="5403")
    assert conferir_cst_ncm(item, EMISSAO, "3")["estado"] == estado
