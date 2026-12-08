from decimal import Decimal

from revisor_fiscal.figuras_bluesoft import figuras_compativeis, ler_nome, nome_sugerido_st

D = Decimal


def test_le_figura_st_com_mva_cst_e_reducao_do_nome_longo():
    f = ler_nome("ST MVA 64,95% CST 10 - ST MVA 64,95% CST 10 RED 00,00%")
    assert (f.familia, f.cst, f.mva, f.reducao, f.pis_cofins, f.avisos) == ("ST_MVA", "10", D("64.95"), D("0.00"), False, ())
    g = ler_nome("ST MVA 41,44% CST 70 PC 10% - ST MVA 41,44% CST 70 RED 33,33% PIS COFINS 10%")
    assert (g.cst, g.mva, g.reducao, g.pis_cofins) == ("70", D("41.44"), D("33.33"), True)


def test_le_tributada_com_conta_de_carga_e_variante_de_compra():
    t = ler_nome("TB 12% CST 20 18% RED 33,33% - TRIB 12% CST 20 18% RED 33,33%")
    assert (t.familia, t.aliquota_efetiva, t.aliquota_cheia, t.reducao, t.avisos) == ("TRIBUTADA", D("12"), D("18"), D("33.33"), ())
    c = ler_nome("TB 25% CST 00 COMPRA 12% CST 20 - TRIB 25% CST 00 RED. COMPRA 12% CST 20")
    assert (c.cst, c.compra_cst, c.compra_aliquota, c.avisos) == ("00", "20", D("12"), ())
    errada = ler_nome("TB 9% CST 20 18% RED 33,33% - TRIB 9% CST 20 18% RED 33,33%")
    assert "não confere" in errada.avisos[0]


def test_outras_familias_e_complemento():
    assert ler_nome("IST CST 40 - ISENTO 0% CST 40").familia == "ISENTA"
    assert ler_nome("DIFERIDO 0% CST 51 - DIFERIDO 0% CST 51").familia == "DIFERIDA"
    pauta = ler_nome("ST PAUTA 18% CST 10 - ST PAUTA 18% CST 10 BEBIDAS")
    assert (pauta.familia, pauta.pauta, pauta.cst) == ("ST_PAUTA", D("18"), "10")
    assert ler_nome("USO CONSUMO ST - USO CONSUMO ST").familia == "USO_CONSUMO"
    assert ler_nome("ATIVO IMOBILIZADO TB - ATIVO IMOBILIZADO TB").familia == "ATIVO_IMOBILIZADO"
    assert "fora dos padrões" in ler_nome("NOME LIVRE QUALQUER").avisos[0]


def test_nome_incoerente_gera_aviso():
    assert any("%%" in a for a in ler_nome("ST MVA 43,02% CST 10 RED 00,00%% - ST MVA 43,02% CST 10 RED 00,00%%").avisos)
    assert any("mais de um CST" in a for a in ler_nome("ST PAUTA 18% CST 70 - ST PAUTA 18% CST 10 SORVETES").avisos)
    assert any("sem redução" in a for a in ler_nome("ST MVA 50,00% CST 70 - ST MVA 50,00% CST 70").avisos)


FIGURAS = [ler_nome(n) for n in (
    "ST MVA 64,95% CST 10 - ST MVA 64,95% CST 10 RED 00,00%",
    "ST MVA 41,44% CST 70 - ST MVA 41,44% CST 70 RED 33,33%",
    "ST MVA 41,44% CST 10 - ST MVA 41,44% CST 10 RED 00,00%", "IST CST 40 - ISENTO 0% CST 40")]


def test_item_st_encontra_a_figura_com_mesmo_cst_e_mva():
    r = figuras_compativeis(FIGURAS, {"cst": "10", "mva_st": "64.95", "reducao": None, "reducao_st": None})
    assert r["estado"] == "encontrada" and r["figuras"][0]["nome"].startswith("ST MVA 64,95% CST 10")


def test_reducao_da_figura_st_e_comparada_primeiro_com_a_da_base_de_st():
    r = figuras_compativeis(FIGURAS, {"cst": "70", "mva_st": "41.44", "reducao": "33.33", "reducao_st": "33.33"})
    assert r["estado"] == "encontrada" and r["figuras"][0]["reducao_coincide_com"] == ["pRedBC", "pRedBCST"]
    so_st = figuras_compativeis(FIGURAS, {"cst": "70", "mva_st": "41.44", "reducao_st": "33.33"})
    assert so_st["estado"] == "encontrada" and so_st["figuras"][0]["reducao_coincide_com"] == ["pRedBCST"]
    diferente = figuras_compativeis(FIGURAS, {"cst": "70", "mva_st": "41.44", "reducao": "20"})
    assert diferente["estado"] == "reducao_diferente"


def test_reducao_so_na_base_propria_pede_confirmacao():
    r = figuras_compativeis(FIGURAS, {"cst": "70", "mva_st": "41.44", "reducao": "33.33"})
    assert r["estado"] == "reducao_so_na_base_propria" and r["figuras"][0]["reducao_coincide_com"] == ["pRedBC"]
    assert "pRedBCST" in r["resumo"]


def test_mva_inexistente_sugere_o_nome_de_figura_nova_e_item_sem_st_nao_se_aplica():
    r = figuras_compativeis(FIGURAS, {"cst": "70", "mva_st": "55.55", "reducao": "33.33"})
    assert r["estado"] == "inexistente" and r["sugestao_nome"] == "ST MVA 55,55% CST 70 RED 33,33%"
    assert figuras_compativeis(FIGURAS, {"cst": "00"})["estado"] == "nao_se_aplica"
    assert nome_sugerido_st("10", D("64.95")) == "ST MVA 64,95% CST 10"
