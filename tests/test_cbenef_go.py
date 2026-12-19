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


# --- IN 1.563/2023-GSE: vICMSDeson; RCTE Anexo IX art. 1º §§ 3º e 3º-A: PROTEGE ---
from revisor_fiscal.cbenef_go import alertas_deson_go, erros_deson_go, exigencia_protege

ISENTO = replace(ITEM, cst="40", cbenef="GO811002", aliquota=None, reducao=None, origem="0",
                 cfop="6102", v_prod="88.00", grupo_icms="ICMS40")
REDUZIDO = replace(ITEM, cfop="6102", origem="0", aliquota="12.00", reducao="50.00", v_prod="100.00")


def test_deson_ausente_e_erro_para_isencao_e_reducao():
    assert any("vICMSDeson" in e for e in erros_deson_go(ISENTO, EMISSAO, "3", "1", TABELA))
    assert any("vICMSDeson" in e for e in erros_deson_go(REDUZIDO, EMISSAO, "3", "1", TABELA))


def test_deson_dispensado_simples_devolucao_nao_incidencia_e_antes_da_vigencia():
    assert erros_deson_go(ISENTO, EMISSAO, "1", "1", TABELA) == []
    assert erros_deson_go(ISENTO, EMISSAO, "3", "4", TABELA) == []
    assert erros_deson_go(replace(ISENTO, cst="41", cbenef="GO800001"), EMISSAO, "3", "1", TABELA) == []
    assert erros_deson_go(ISENTO, date(2023, 6, 30), "3", "1", TABELA) == []


def test_deson_confere_a_formula_oficial():
    # isenção: 88 / (1 - 0,12) * 0,12 = 12,00
    assert alertas_deson_go(replace(ISENTO, v_icms_deson="12.00"), EMISSAO, "3", "1", TABELA) == []
    assert any("12.00" in a for a in alertas_deson_go(replace(ISENTO, v_icms_deson="5.00"), EMISSAO, "3", "1", TABELA))
    # redução: 100 * (1 - 0,12 * 0,5) / 0,88 - 100 = 6,82
    assert alertas_deson_go(replace(REDUZIDO, v_icms_deson="6.82"), EMISSAO, "3", "1", TABELA) == []
    assert any("6.82" in a for a in alertas_deson_go(replace(REDUZIDO, v_icms_deson="12.00"), EMISSAO, "3", "1", TABELA))
    # origem importada: 4%
    assert alertas_deson_go(replace(ISENTO, origem="1", v_prod="96.00", v_icms_deson="4.00"),
                            EMISSAO, "3", "1", TABELA) == []


def test_protege_por_dispositivo_e_vigencia():
    assert exigencia_protege("RCTE, Anexo IX, Art 8º, Inciso VIII", EMISSAO)[0] == "15"
    assert exigencia_protege("RCTE, Anexo IX, Art 11, Inciso LV", EMISSAO)[0] == "10"
    assert exigencia_protege("RCTE, Anexo IX, Art 11, Inciso XII", EMISSAO)[0] == "5"
    assert exigencia_protege("RCTE, Anexo IX, Art 11, Inciso LXXIX", EMISSAO)[0] == "7"
    assert exigencia_protege("RCTE, Anexo IX, Art 11, Inciso LXXIX", date(2025, 1, 10)) is None
    assert exigencia_protege("RCTE, Anexo IX, Art 8º, Inciso XXXIII", EMISSAO) is None
    assert exigencia_protege("RCTE, Art 79, Inciso I, alínea \"a\"", EMISSAO) is None


def test_revisao_go_aponta_deson_ausente_e_avisa_protege():
    nota = ler_nfe(RAIZ / "exemplo.xml")
    item = replace(nota.itens[0], cst="20", grupo_icms="ICMS20", cbenef="GO821005", aliquota="12.00",
                   reducao="50.00", cfop="6102", v_icms_deson=None)
    resultado = revisar(replace(nota, uf_emitente="GO", crt="3", itens=(item,)), Regime.NORMAL, Regime.LUCRO_REAL)
    assert any("vICMSDeson ausente" in e for e in resultado.erros)
    assert any("PROTEGE GOIÁS" in a and "15%" in a for a in resultado.alertas)


# --- Anexo IX: benefício restrito à saída interna usado em GO→SP; IPI no Preço NF (RCTE art. 14, I) ---
from revisor_fiscal.cbenef_go import alertas_interna_go, carregar_anexo_ix

ANEXO_IX = carregar_anexo_ix()


def test_anexo_ix_marca_beneficios_somente_internos():
    assert ANEXO_IX["codigos"]["GO811053"]["somente_interna"] is True      # art. 6º LIV, cesta básica
    assert "GO812012" not in ANEXO_IX["codigos"]                           # "saídas interna e interestadual"


def test_beneficio_interno_em_operacao_interestadual_gera_alerta():
    item = replace(ISENTO, cbenef="GO811053")
    assert any("saída interna" in a for a in alertas_interna_go(item, ANEXO_IX))
    assert alertas_interna_go(replace(item, cfop="5102"), ANEXO_IX) == []
    assert alertas_interna_go(ISENTO, ANEXO_IX) == []


def test_deson_aceita_preco_com_ipi_quando_cabivel():
    # (88 + 10 de IPI) / 0,88 * 0,12 = 13,36: uso/consumo inclui o IPI; revenda não (RCTE art. 14, I)
    com_ipi = replace(ISENTO, v_ipi="10.00", v_icms_deson="13.36")
    assert alertas_deson_go(com_ipi, EMISSAO, "3", "1", TABELA) == []
    assert alertas_deson_go(replace(com_ipi, v_icms_deson="12.00"), EMISSAO, "3", "1", TABELA) == []


def test_anexo_ix_incorpora_o_fechamento_da_coleta():
    assert "GO811013" in ANEXO_IX["codigos"]      # art. 6º XIV: CONFIRMADO, interestadual NÃO
    assert "GO811038" not in ANEXO_IX["codigos"]  # art. 6º XXXIX: interestadual VERIFICAR


# --- Auditoria A01: data da obrigação x início da tabela (RCTE art. 167-C § 13; Decreto 10.226/2023) ---
def test_catalogo_separa_obrigatoriedade_do_inicio_da_tabela():
    obrig = TABELA["obrigatoriedade"]
    assert obrig["inicio"] == "2023-07-01"
    assert "167-C" in obrig["fonte"] and obrig["_pendente"]
    assert TABELA["inicio_tabela"] == "2023-01-01"
    assert "167-C" in TABELA["dispensa"]["fonte"]


def test_ausencia_so_e_erro_a_partir_da_obrigatoriedade():
    sem_codigo = replace(ITEM, cbenef=None)
    assert validar_cbenef_go(sem_codigo, date(2023, 3, 1), "3", TABELA) == []
    assert validar_cbenef_go(sem_codigo, date(2023, 6, 30), "3", TABELA) == []
    assert any("ausente" in e for e in validar_cbenef_go(sem_codigo, date(2023, 7, 1), "3", TABELA))
    assert validar_cbenef_go(sem_codigo, date(2023, 7, 1), "4", TABELA) == []               # MEI dispensado


def test_codigo_declarado_antes_da_obrigatoriedade_continua_conferido():
    assert any("CST 00" in e for e in validar_cbenef_go(replace(ITEM, cst="00"), date(2023, 3, 1), "3", TABELA))
    assert any("não consta" in e
               for e in validar_cbenef_go(replace(ITEM, cbenef="GO999999"), date(2023, 3, 1), "3", TABELA))


def test_codigo_declarado_antes_da_tabela_vira_alerta_e_nao_erro():
    from revisor_fiscal.cbenef_go import alertas_cbenef_go
    invalido = replace(ITEM, cbenef="GO999999")
    assert validar_cbenef_go(invalido, date(2022, 12, 1), "3", TABELA) == []
    alertas = alertas_cbenef_go(invalido, date(2022, 12, 1), "3", TABELA)
    assert len(alertas) == 1 and "não consta" in alertas[0] and "01/01/2023" in alertas[0]
    assert alertas_cbenef_go(ITEM, date(2022, 12, 1), "3", TABELA) == []
    assert alertas_cbenef_go(replace(ITEM, cbenef=None), date(2022, 12, 1), "3", TABELA) == []
    assert alertas_cbenef_go(invalido, EMISSAO, "3", TABELA) == []                           # vira erro, não alerta


def test_revisao_antes_da_tabela_mostra_alerta_do_codigo_declarado():
    nota = ler_nfe(RAIZ / "exemplo.xml")
    item = replace(nota.itens[0], cst="20", grupo_icms="ICMS20", cbenef="GO999999")
    nota_go = replace(nota, uf_emitente="GO", crt="3", itens=(item,), emissao=date(2022, 12, 1))
    resultado = revisar(nota_go, Regime.NORMAL, Regime.LUCRO_REAL)
    assert not any("GO999999" in e for e in resultado.erros)
    assert any("GO999999" in str(a) for a in resultado.alertas)
