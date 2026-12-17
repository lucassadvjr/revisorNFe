"""Matriz CST × grupo × campos (reproduções da matriz de cruzamentos de 17/12/2026, seção 4)."""
from revisor_fiscal.integridade import alertas_cfop_cst
from revisor_fiscal.models import Item
from revisor_fiscal.prova import resumo_provas
from revisor_fiscal.validators import conferir_campos_grupo_icms


def _item(**campos) -> Item:
    base = dict(numero=1, descricao="P", ncm="22021000", cest=None, cst="00", csosn=None, cbenef=None, cfop="5102",
                grupo_icms="ICMS00", aliquota="18.00", base_icms="100.00", valor_icms="18.00")
    return Item(**{**base, **campos})


ST = dict(base_icms_st="150.00", aliquota_st="18.00", icms_st="9.00", modalidade_base_st="4")


def test_reducao_propria_no_grupo_sem_reducao_e_erro_estrutural():
    erros, _ = conferir_campos_grupo_icms(_item(cst="10", grupo_icms="ICMS10", reducao="33.33", **ST))
    assert any("pRedBC" in e for e in erros)
    assert conferir_campos_grupo_icms(_item()) == ([], [])


def test_cst20_com_reducao_zero_ou_ausente_vira_pendencia():
    for reducao in ("0.00", None):
        erros, alertas = conferir_campos_grupo_icms(_item(cst="20", grupo_icms="ICMS20", reducao=reducao))
        assert not erros and any("redução" in a for a in alertas)
    assert conferir_campos_grupo_icms(_item(cst="20", grupo_icms="ICMS20", reducao="33.33")) == ([], [])


def test_cobranca_de_st_sem_o_trio_e_grupo_incompleto():
    erros, _ = conferir_campos_grupo_icms(_item(cst=None, csosn="202", grupo_icms="ICMSSN202",
                                                aliquota=None, base_icms=None, valor_icms=None))
    assert any("vBCST" in e for e in erros)
    assert conferir_campos_grupo_icms(_item(cst="10", grupo_icms="ICMS10", **ST)) == ([], [])


def test_cst_com_cobranca_de_st_e_cfop_de_venda_sem_st():
    assert any("5102" in a for a in alertas_cfop_cst(_item(cst="10", grupo_icms="ICMS10", **ST)))
    assert alertas_cfop_cst(_item(cst="10", grupo_icms="ICMS10", cfop="5401", **ST)) == []


def test_item_sem_nenhuma_prova_nao_conta_como_comprovado():
    resumo = resumo_provas([{"numero": 1, "provas": []}], set())
    assert resumo["comprovados"] == 0 and resumo["nao_avaliados"] == 1


def test_st_cobrada_e_retida_nao_se_confundem():
    """C05 da matriz: ST desta saída (vICMSST) num grupo de retenção anterior, e vice-versa."""
    erros, _ = conferir_campos_grupo_icms(_item(cst="60", grupo_icms="ICMS60", aliquota=None, base_icms=None,
                                                valor_icms=None, icms_st="9.00"))
    assert any("retenção anterior" in e for e in erros)
    erros, _ = conferir_campos_grupo_icms(_item(cst="10", grupo_icms="ICMS10", icms_st_retido="5.00", **ST))
    assert any("vICMSSTRet" in e for e in erros)
