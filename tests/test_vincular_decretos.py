"""cBenef cujo dispositivo é decreto estadual avulso (Tabela cBenef SP) liga ao trecho do decreto no corpus."""
from revisor_fiscal.rag.vincular_cbenef import artigo_do_dispositivo


def test_decreto_inteiro_aponta_para_o_artigo_1():
    assert artigo_do_dispositivo("Decreto 63.208/18") == "Decreto-SP-63208-2018-art1"
    assert artigo_do_dispositivo("Decreto 46.082/01") == "Decreto-SP-46082-2001-art1"


def test_artigo_do_decreto():
    assert artigo_do_dispositivo("Artigo 1º-A do Decreto 63.208/18") == "Decreto-SP-63208-2018-art1-A"
    assert artigo_do_dispositivo("Artigo 11 do Decreto 53.051/08") == "Decreto-SP-53051-2008-art11"


def test_ricms_continua_igual():
    assert artigo_do_dispositivo("Artigo 9 do Anexo I do RICMS") == "RICMS-SP-AnexoI-art9"
