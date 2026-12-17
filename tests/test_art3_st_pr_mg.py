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
    eletronico = acordos_st.classificar("2105700", "MG", novembro)                           # Prot. 31/2009, por NCM
    assert eletronico["estado"] == "nao_mapeado" and "31/2009" in eletronico["ato"]
    assert acordos_st.classificar("2105700", "PR", novembro)["estado"] == "sem_acordo"      # Prot. 66/2026 revogou
    # Prot. 70/2011 e 27/2013 só valem de SP para PR: a entrada vinda do PR não tem retenção por acordo.
    assert acordos_st.classificar("2105700", "PR", date(2025, 6, 1))["estado"] == "sem_acordo"


@pytest.mark.parametrize("descricao", ["LING. CALABRESA SADIA 400G", "SFP126 SALSICHA FGO PERD 12PT"])
def test_abreviacao_e_codigo_interno_no_inicio(descricao):
    assert inciso_art3("16010000", descricao)[0] == "XXIII"


def test_art39_declarado_com_carga_12_fecha_sem_hipotese():
    from dataclasses import replace
    from pathlib import Path
    from revisor_fiscal.cadastro import Contexto
    from revisor_fiscal.cesta import conferir_art39
    from revisor_fiscal.models import Regime
    from revisor_fiscal.parser import ler_nfe
    nota = ler_nfe(Path(__file__).parents[1] / "exemplo.xml")
    nota = replace(nota, uf_emitente="SP", uf_destinatario="SP", ind_final="0")
    item = replace(nota.itens[0], ncm="20052000", descricao="BATATA PALHA 100G", cbenef="SP020390", cfop="5102",
                   cst="20", aliquota="18", reducao="33.33")
    mensagens = conferir_art39(nota, item, Regime.LUCRO_REAL, Contexto())
    assert not any(m.startswith("Hipótese SP020390") for m in mensagens)
