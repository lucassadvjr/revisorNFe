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


def test_convenio_e_protocolo_inteiros_apontam_para_a_clausula_primeira():
    assert artigo_do_dispositivo("Convênio ICMS 36/2016") == "Conv-ICMS-36-2016-claprimeira"
    assert artigo_do_dispositivo("Protocolo ICMS 35/2018") == "Prot-ICMS-35-2018-claprimeira"


def test_texto_qualquer_nao_vira_convenio():
    assert artigo_do_dispositivo("Convênio de cooperação") is None


def test_corpus_g11_liga_os_atos_novos():
    """Decretos, anexos VIII/XIX e o Convênio 36/2016 trazidos na coleta G11 ficam vinculados."""
    from revisor_fiscal.rag.vincular_cbenef import main
    import json, tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as pasta:
        saida = Path(pasta) / "base.json"
        main(["--saida", str(saida)])
        ligados = {f["cbenef"]: f["dispositivo"] for f in json.loads(saida.read_text(encoding="utf-8"))}
    assert "art. 1-A" in ligados["SP058830"]
    assert "Anexo XIX" in ligados["SP059003"] and "Anexo VIII" in ligados["SP059004"]
    assert "Convênio ICMS 36/2016" in ligados["SP058825"]
    assert "SP099090" not in ligados  # genérico: sem dispositivo próprio
