"""Art. 3º do Anexo II (cesta básica, tabela completa da Sefaz) e acordos de ST com PR e MG (Confaz, 16/12/2026)."""
from datetime import date

import pytest

from revisor_fiscal import acordos_st
from revisor_fiscal.cesta import inciso_art3


@pytest.mark.parametrize("ncm,descricao,inciso", [
    ("10063021", "ARROZ AGULHINHA TIO JOAO 5KG", "XXVI"),
    ("10063021", "FEIJAO BROTO LEGAL 1KG CARIOCA", "XXVII"),   # NCM errado; o inciso não exige NCM
    ("11010010", "FARINHA DE TRIGO SOL 1KG", "XVII"),
    ("15171000", "MARGARINA VEG.CREM.C/SAL QUALY", "IX"),
    ("16010000", "LINGUICA TIPO CALAB PERD", "XXIII"),
    ("03043100", "FILE TILAPIA S/P RESFRIADO", "VIII"),
    ("19053100", "BISCOITO MAISENA 400G", "XX"),
    ("19021100", "MACARRAO ADRIA 500G ESPAGUETE", "XIX"),
    ("09012100", "CAFE PILAO 500G TRADICIONAL", "III"),
    ("17019900", "ACUCAR REFINADO UNIAO 1KG", "V"),
    ("25010020", "SAL CISNE 1KG REFINADO", "XXII"),
    ("22090000", "VINAGRE CASTELO 750ML", "XXIII"),
])
def test_inciso_do_art3(ncm, descricao, inciso):
    assert inciso_art3(ncm, descricao)[0] == inciso


@pytest.mark.parametrize("ncm,descricao", [
    ("20096100", "SUCO AURORA UVA TINTO"),
    ("03061790", "CAMARAO CINZA FRESCO"),          # crustáceo: exceção do inciso VIII
    ("19053100", "BISC RECHEADO CHOCOLATE"),        # inciso XX exclui recheados e com cacau
    ("19022000", "MASSA RAVIOLI CARNE"),            # recheada
    ("04061090", "PHILADELPHIA ORIGINAL"),
    ("15091000", "OLEO DE OLIVA EXTRA VIRGEM"),     # exceto o de oliva
])
def test_fora_do_art3(ncm, descricao):
    assert inciso_art3(ncm, descricao) is None


def test_st_pr_mg_mapeados_por_segmento_e_direcao():
    tabela = acordos_st.carregar()
    assert {"PR", "MG"} <= set(tabela["ufs_mapeadas"])
    novembro = date(2026, 11, 20)
    assert acordos_st.classificar("1700100", "MG", novembro)["estado"] == "acordo"          # Prot. 28/2009
    assert acordos_st.classificar("2105700", "MG", novembro)["estado"] == "acordo"          # Prot. 31/2009
    assert acordos_st.classificar("2105700", "PR", novembro)["estado"] == "sem_acordo"      # Prot. 66/2026 revogou
    assert acordos_st.classificar("2105700", "PR", date(2025, 6, 1))["estado"] == "acordo"  # Prot. 70/2011, na época
