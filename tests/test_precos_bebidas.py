"""Tabela completa da Portaria SRE 27/2026 (preço final da ST de bebidas) e identificação única da linha."""
from datetime import date
from decimal import Decimal

from revisor_fiscal.precos_bebidas import carregar, identificar

DEZ = date(2026, 12, 10)


def test_tabela_completa_e_iva_do_capitulo_ii():
    dados = carregar()
    assert len(dados["itens"]) == 1829
    assert dados["iva_st"]["III"]["saida_industria_atacado"]["cerveja_cerveja_sem_alcool_chope"] == "140"


def test_identifica_bohemia_lata_350():
    linha = identificar("0302103", "CERV BOHEMIA LATA 350ML", DEZ)
    assert (linha["item"], linha["preco"]) == ("1.47", Decimal("4.60"))
    assert "Portaria SRE 27/2026" in linha["ato"] and "Anexo III" in linha["ato"]


def test_identifica_guarana_pet_pela_faixa_de_volume():
    assert identificar("0301001", "REFRIG GUARANA ANTARCTICA PET 600ML", DEZ)["item"] == "2.19"
    assert identificar("0301001", "REFRIG GUARANA ANTARCTICA PET 2L", DEZ)["item"] == "2.22"


def test_pack_com_linha_propria_nao_usa_preco_da_unidade():
    """'PACK**' tem linha própria e só vale para pack sem GTIN nas unidades: a identificação automática não decide."""
    assert identificar("0301001", "REFRIG GUARANA ANTARCTICA PET 1L PACK 2", DEZ) is None


def test_item_acrescentado_pela_sre_42_so_vale_desde_outubro():
    assert identificar("0301001", "REFRIGERANTE BLUE BEV PET 1L", date(2026, 9, 30)) is None
    assert identificar("0301001", "REFRIGERANTE BLUE BEV PET 1L", date(2026, 10, 1))["preco"] == Decimal("3.40")


def test_fora_da_vigencia_ou_marca_generica_nao_identifica():
    assert identificar("0302103", "CERV BOHEMIA LATA 350ML", date(2027, 1, 2)) is None
    assert identificar("0301001", "REFRIGERANTE MARCA DESCONHECIDA PET 2L", DEZ) is None
