"""Acordos de ST de alimentos (segmento 17) com MG, PR, AP e SC na redação dos Protocolos ICMS 8, 10, 11 e 12/2026."""
from datetime import date

import pytest

from revisor_fiscal import acordos_st

FONTE = "https://www.normaslegais.com.br/legislacao/despacho-confaz-10-2026.htm"


def test_excecoes_do_texto_expande_lista_e_faixas():
    texto = "com exceção aos CEST - 17.001.02, 17.016.01 a 17.018.01, 17.019.03 17.020.01 e 17.117.00, destinadas"
    assert acordos_st.excecoes_do_texto(texto) == ["1700102", "1701601-1701801", "1701903", "1702001", "1711700"]


def test_excecoes_do_texto_corrige_faixa_encadeada():
    """O Protocolo 10/2026 traz '17.042.00 a 17.044.00 a 17.046.16': vale a faixa externa."""
    assert acordos_st.excecoes_do_texto("CEST - 17.042.00 a 17.044.00 a 17.046.16 e 17.117.00, destinadas") == [
        "1704200-1704616", "1711700"]


def test_excecao_por_faixa_e_codigo_tira_o_cest_do_acordo():
    tabela = {"ufs_mapeadas": [], "acordos": [{"ato": "P", "ufs": ["MG"], "segmentos": ["17"],
              "excecoes": ["1700102", "1701601-1701801"], "inicio": "2026-03-01", "fim": None, "fonte": FONTE}]}
    dia = date(2026, 6, 1)
    assert acordos_st.classificar("1700102", "MG", dia, tabela)["estado"] == "excluido"
    assert acordos_st.classificar("1701700", "MG", dia, tabela)["estado"] == "excluido"
    assert acordos_st.classificar("1701802", "MG", dia, tabela)["estado"] == "acordo"


def test_validar_recusa_excecao_malformada():
    ruim = {"acordos": [{"ato": "P", "ufs": ["MG"], "segmentos": ["17"], "excecoes": ["17001"],
                         "inicio": "2026-03-01", "fonte": FONTE}]}
    with pytest.raises(ValueError):
        acordos_st.validar(ruim)


@pytest.mark.parametrize("uf,ato", [("MG", "28/2009"), ("PR", "108/2013"), ("AP", "114/2011"), ("SC", "119/2012")])
def test_tabela_traz_acordo_de_alimentos_vigente(uf, ato):
    tabela = acordos_st.carregar()
    resultado = acordos_st.classificar("1704800", uf, date(2026, 11, 20), tabela)
    assert resultado["estado"] == "acordo" and ato in resultado["ato"]
    assert acordos_st.classificar("1711700", uf, date(2026, 11, 20), tabela)["estado"] == "excluido"
    # PR e MG têm as redações anteriores (levantamento de 16/12/2026); AP e SC só a de 03/2026.
    esperado = "acordo" if uf in ("MG", "PR") else "nao_mapeado"
    assert acordos_st.classificar("1704800", uf, date(2026, 2, 28), tabela)["estado"] == esperado


def test_sc_nao_exclui_17_001_02():
    """A lista de SC começa em 17.005.00; MG exclui 17.001.02."""
    tabela = acordos_st.carregar()
    assert acordos_st.classificar("1700102", "SC", date(2026, 11, 20), tabela)["estado"] == "acordo"
    assert acordos_st.classificar("1700102", "MG", date(2026, 11, 20), tabela)["estado"] == "excluido"
