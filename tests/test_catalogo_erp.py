from revisor_fiscal.catalogo_erp import CatalogoERP, ProdutoERP, importar_relatorio

GTIN_A = "7891000100103"  # dígito verificador correto
RELATORIO = f"""
                                         Relatório de Figura Fiscal                      02/12/2026 21:48:50
                                                                                        Página 1 de 2
Codigo Interno             Produto                GTIN                    NCM                         EX   CEST Código   CEST
                           ADOCANTE LIQ ZEROCAL
10377                                             {GTIN_A}           21069090
                           200ML
1203568                    POKE TERRAIZ P         2000001005149           19059090
45273                                             7891330017713           18069000                         1700401        Chocolates
39013                      2.8MM 30M POE VIP D 7899298650577           69041000
Bluesoft ERP                                                                        Usuário: fulano
"""


def test_importa_codigo_gtin_ncm_e_cest_ignorando_cabecalhos_e_nomes_quebrados():
    produtos = importar_relatorio(RELATORIO)
    assert [(p.codigo, p.gtin, p.ncm, p.cest) for p in produtos] == [
        ("10377", GTIN_A, "21069090", ""), ("1203568", "2000001005149", "19059090", ""),
        ("45273", "7891330017713", "18069000", "1700401"), ("39013", "7899298650577", "69041000", "")]


def test_localiza_pelo_gtin_valido_e_compara_ncm_e_cest():
    catalogo = CatalogoERP(importar_relatorio(RELATORIO))
    assert catalogo.total == 4 and catalogo.com_gtin_valido == 3  # 2000001005149 (faixa interna da loja) fica fora
    ok = catalogo.conferir_item({"gtin": GTIN_A, "ncm": "21069090", "cest": ""})
    assert ok["estado"] == "compativel" and ok["produto"] == "10377"
    errado = catalogo.conferir_item({"gtin": GTIN_A, "ncm": "21069010", "cest": ""})
    assert errado["estado"] == "divergente" and errado["ncm"]["erp"] == "21069090"


def test_gtin_interno_ou_ausente_nao_e_localizado():
    catalogo = CatalogoERP(importar_relatorio(RELATORIO))
    assert catalogo.conferir_item({"gtin": "2000001005149", "ncm": "19059090"})["estado"] == "sem_gtin_valido"
    assert catalogo.conferir_item({"gtin": "SEM GTIN"})["estado"] == "sem_gtin_valido"
    assert catalogo.conferir_item({"gtin": "7898951850293", "ncm": "1"})["estado"] == "nao_encontrado"


def test_cest_faltando_de_um_lado_nao_gera_divergencia_e_ncm_concentrado_vira_observacao():
    base = [ProdutoERP(str(i), "", "69041000") for i in range(9)] + [ProdutoERP("99", GTIN_A, "69041000", "")]
    catalogo = CatalogoERP(base)
    r = catalogo.conferir_item({"gtin": GTIN_A, "ncm": "69041000", "cest": "1700401"})
    assert r["estado"] == "compativel" and r["cest"]["faltando"] == "erp"
    assert "concentra" in r["observacoes"][0]
    assert CatalogoERP([ProdutoERP("1", GTIN_A, "21069090"), ProdutoERP("2", GTIN_A, "21069090")]
                       ).conferir_item({"gtin": GTIN_A})["estado"] == "ambiguo"
