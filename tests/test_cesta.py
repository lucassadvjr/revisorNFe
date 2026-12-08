import pytest
from dataclasses import replace
from datetime import date

from revisor_fiscal.cesta import MAPA_ART39, classificar_inciso_art39, conferir_cesta
from revisor_fiscal.models import Item, Nota, Regime


def test_mapa_art39_versionado_preserva_enquadramentos_legados():
    assert MAPA_ART39["versao"] == 1
    assert MAPA_ART39["fonte"].startswith("https://")
    assert "validar com contador" in MAPA_ART39["incisos"]["II"]["pendente"].lower()
    casos = {
        "03019999": "I", "04029999": "II", "07108000": "III", "08081000": "IV",
        "09021000": "V", "11010010": "VI", "12010090": "VII", "15171000": "VIII",
        "16010000": "IX", "17019900": "X", "18069000": "XI", "19059090": "XII",
        "20079990": "XIII", "21069090": "XIV", "22090000": "XV", "22029900": "XVI",
        "20091000": None, "04032000": None, "99999999": None,
    }
    assert {ncm: classificar_inciso_art39(ncm) for ncm in casos} == casos


def test_cebola_e_hipotese_alternativa():
    item = Item(3, "CEBOLA PIC.", "07122000", None, "20", None, "SP020030", "5102", "18", "66.67")
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 24), "3", (item,), "0")
    def alertas(n, i, regime=Regime.LUCRO_REAL):
        return " ".join(conferir_cesta(n, i, regime))
    assert "SP020390" in alertas(nota, item)
    assert "6.00%" in alertas(nota, item)
    assert "Impedimento: o XML marca operação com consumidor final (indFinal=1)" in alertas(replace(nota, ind_final="1"), item)
    assert "destinatário foi informado como simples_nacional" in alertas(nota, item, Regime.SIMPLES_NACIONAL)
    assert "ingredientes" in alertas(nota, replace(item, ncm="07032090", descricao="ALHO PIC"))
    assert "sem correspondência" in alertas(nota, replace(item, descricao="Outro"))
    assert "vigência" in alertas(replace(nota, emissao=date(2027, 1, 1)), item)

def test_atacadista_apto_na_triagem():
    from revisor_fiscal.cadastro import Contexto

    item = Item(1, "CEBOLA PIC.", "07122000", None, "20", None, "SP020030", "5102")
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 24), "3", (item,), "0")
    contexto = Contexto(atividade="atacadista")
    alertas = conferir_cesta(nota, item, Regime.LUCRO_REAL, contexto)
    assert not any("impedimento pelo percentual" in alerta for alerta in alertas)
    assert not any("Hipótese SP020390" in alerta for alerta in alertas)

def test_art39_presumido_sem_outro_beneficio():
    from revisor_fiscal.cadastro import Contexto
    from revisor_fiscal.reviewer import revisar

    item = Item(3, "CEBOLA PIC.", "07122000", None, "20", None, None, "5102", "18", "33.33")
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 24), "3", (item,), "0")
    for reducao, esperado in [("33.33", "coincide com"), ("66.67", "difere de")]:
        resultado = revisar(replace(nota, itens=(replace(item, reducao=reducao),)), Regime.LUCRO_REAL,
                            Regime.LUCRO_REAL, contexto=Contexto(atividade="atacadista"), demonstracao=False)
        assert resultado.itens[0]["premissa_art39"]
        if esperado == "coincide com":
            assert esperado in resultado.itens[0]["comparacao_art39"]
            assert not any(esperado in alerta for alerta in resultado.alertas)
        else:
            assert any(esperado in alerta for alerta in resultado.alertas)

def test_carga_da_nota_depende_dos_dois_operandos_xml():
    from revisor_fiscal.reviewer import revisar

    item = Item(3, "CEBOLA PIC.", "07122000", None, "20", None, "SP020030", "5102", "18", "66.67")
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 24), "3", (item,), "0")
    for reducao, carga in [("66.67", "6.00"), ("0", "18.00"), (None, None)]:
        resultado = revisar(replace(nota, itens=(replace(item, reducao=reducao),)),
                            Regime.LUCRO_REAL, Regime.LUCRO_REAL, demonstracao=False)
        assert resultado.itens[0].get("carga_nominal_xml") == carga


def test_icms40_dispensa_aliquota_e_comparacao_de_carga():
    from revisor_fiscal.cadastro import Contexto
    from revisor_fiscal.cesta import conferir_art39
    from revisor_fiscal.icms import conferir_icms

    for cst in ("40", "41"):
        item = Item(1, "ALHO", "07032090", None, cst, None, "SP010360", "5102")
        nota = Nota("55", "SP", "SP", True, date(2026, 11, 24), "3", (item,), "0")
        assert conferir_icms(item, "1")["estado"] == "não aplicável"
        assert conferir_art39(nota, item, Regime.LUCRO_REAL, Contexto()) == []
        alertas = conferir_cesta(nota, replace(item, cbenef="SP020030"), Regime.LUCRO_REAL)
        assert all("pICMS" not in alerta for alerta in alertas)


@pytest.mark.parametrize("descricao", ["Cebola, picada", "CEBOLA-DESIDRATADA", "cebola"])
def test_cebola_reconhecida_com_pontuacao(descricao):
    from dataclasses import replace as _r
    from datetime import date as _d
    from revisor_fiscal.cesta import conferir_cesta
    from revisor_fiscal.models import Item, Nota, Regime
    item = Item(1, descricao, "07122000", None, "20", None, "SP020030", "5102", aliquota="18", reducao="61.11")
    nota = Nota("55", "SP", "SP", True, _d(2026, 11, 20), "3", (item,), ind_final="0")
    assert any(m.startswith("Cebola não consta") for m in conferir_cesta(nota, item, Regime.LUCRO_REAL))
