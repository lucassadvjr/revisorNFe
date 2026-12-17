"""cBenef de emitente goiano (IN 1.518/2022-GSE): código, CST, vigência e dispensa do Simples."""
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.cbenef_go import carregar, validar_cbenef_go
from revisor_fiscal.models import Item, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

RAIZ = Path(__file__).resolve().parents[1]
TABELA = carregar()
ITEM = Item(numero=1, descricao="ARROZ TIPO 1 5KG", ncm="10063021", cest=None, cst="20", csosn=None,
            cbenef="GO821019", cfop="5102", grupo_icms="ICMS20")
EMISSAO = date(2026, 11, 20)


def test_catalogo_oficial_carregado():
    assert TABELA["codigos"]["GO821019"]["csts"] == ["20", "70"]
    assert TABELA["csts_sem_cbenef"] == ["00", "10", "51", "60"]


def test_codigo_compativel_passa():
    assert validar_cbenef_go(ITEM, EMISSAO, "3", TABELA) == []


def test_cst_incompativel_e_codigo_de_outra_uf():
    assert any("CST 00" in e for e in validar_cbenef_go(replace(ITEM, cst="00"), EMISSAO, "3", TABELA))
    assert any("outra UF" in e for e in validar_cbenef_go(replace(ITEM, cbenef="SP020030"), EMISSAO, "3", TABELA))
    assert any("não consta" in e for e in validar_cbenef_go(replace(ITEM, cbenef="GO999999"), EMISSAO, "3", TABELA))


def test_codigo_revogado_e_codigo_ainda_nao_vigente():
    revogado = replace(ITEM, cbenef="GO811023", cst="40")
    assert validar_cbenef_go(revogado, date(2023, 3, 1), "3", TABELA) == []
    assert any("revogado" in e for e in validar_cbenef_go(revogado, EMISSAO, "3", TABELA))
    futuro = replace(ITEM, cbenef="GO890005", cst="40")
    assert any("vigência" in e for e in validar_cbenef_go(futuro, date(2024, 1, 10), "3", TABELA))


def test_ausencia_literal_e_dispensa_do_simples():
    assert validar_cbenef_go(replace(ITEM, cst="00", cbenef=None), EMISSAO, "3", TABELA) == []
    assert any("ausente" in e for e in validar_cbenef_go(replace(ITEM, cbenef=None), EMISSAO, "3", TABELA))
    assert validar_cbenef_go(replace(ITEM, cbenef=None), EMISSAO, "1", TABELA) == []        # Simples dispensado
    assert validar_cbenef_go(replace(ITEM, cst="90", cbenef="SEM CBENEF"), EMISSAO, "3", TABELA) == []
    assert any("SEM CBENEF" in e for e in validar_cbenef_go(replace(ITEM, cbenef="SEM CBENEF"), EMISSAO, "3", TABELA))
    assert validar_cbenef_go(ITEM, date(2022, 12, 1), "3", TABELA) == []                    # antes da tabela


def test_revisao_de_nota_go_para_sp_confere_o_cbenef_goiano():
    nota = ler_nfe(RAIZ / "exemplo.xml")
    item = replace(nota.itens[0], cst="20", grupo_icms="ICMS20", cbenef="GO811023")
    nota_go = replace(nota, uf_emitente="GO", crt="3", itens=(item,))
    resultado = revisar(nota_go, Regime.NORMAL, Regime.LUCRO_REAL)
    assert any("GO811023" in e for e in resultado.erros)
    assert not any("Tabela cBenef SP fora da análise para emitente de GO" in a for a in resultado.avisos_cobertura)
