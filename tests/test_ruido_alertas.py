"""Alertas pendentes pedem decisão sobre a nota; limites da ferramenta ficam em avisos_cobertura."""
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.cest import CatalogoCEST
from revisor_fiscal.models import Item, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.validators import alertas_cest, indica_st

RAIZ = Path(__file__).resolve().parents[1]
ITEM = Item(1, "ALHO", "07032090", None, "20", None, None, "5102")


def test_avisos_da_ferramenta_nao_entram_em_alertas_pendentes():
    nota = ler_nfe(RAIZ / "exemplo.xml")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False,
                        catalogo_cest=CatalogoCEST.carregar(RAIZ / "cest-confaz.json"), hoje=date(2026, 11, 30))
    codigos_cobertura = {codigo_de(a) for a in resultado.avisos_cobertura}
    assert {"VIGENCIA_A_VENCER", "CEST_SNAPSHOT_PENDENTE", "CEST_CATALOGO_PARCIAL"} <= codigos_cobertura
    assert not codigos_cobertura & {codigo_de(a) for a in resultado.alertas}
    assert {a["severidade"] for a in resultado.achados} == {"erro", "alerta", "cobertura"}


def test_sem_st_e_sem_candidato_nao_gera_alerta_de_cest():
    dados = {}
    assert not indica_st(ITEM)
    assert alertas_cest(ITEM, [], [], dados) == []
    assert dados["candidatos_cest"] == []


def test_candidato_sem_st_cita_obrigacao_independente_da_st():
    alerta, = alertas_cest(ITEM, ["r"], ["1707900 (Anexo XVII, item 79.0)"], {})
    assert codigo_de(alerta) == "CEST_AUSENTE_CANDIDATOS"
    assert "1707900" in alerta and "mesmo sem ST" in alerta


def test_item_com_st_sem_cest_tem_codigo_proprio():
    alerta, = alertas_cest(replace(ITEM, cfop="5405", cst="60"), [], [], {})
    assert codigo_de(alerta) == "CEST_AUSENTE_ST"


def test_cest_informado_sem_correspondencia_gera_um_unico_alerta():
    alertas = alertas_cest(replace(ITEM, cest="9999999"), [], [], {})
    assert len(alertas) == 1
    assert codigo_de(alertas[0]) == "CEST_SEM_CORRESPONDENCIA"


def test_candidatos_cest_citam_cada_codigo_uma_vez():
    alerta, = alertas_cest(ITEM, ["r"], ["2300200 (Anexo XXII, item 2.0)", "2300200 (Anexo não identificado, item 2.0)",
                                         "0301300 (Anexo IV, item 13.0)"], {})
    assert alerta.count("2300200") == 1 and "Anexo XXII" in alerta and "0301300" in alerta


def test_contexto_do_fornecedor_aparece_uma_vez_por_nota():
    from revisor_fiscal.cadastro import Contexto
    nota = ler_nfe(Path(__file__).parent / "fixtures" / "predbc_invertido.xml")
    nota = replace(nota, itens=tuple(replace(i, cbenef="SP020390") for i in nota.itens))
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False,
                        contexto=Contexto("4721102", "varejista"), hoje=date(2026, 11, 30))
    codigos = [codigo_de(a) for a in resultado.alertas]
    assert codigos.count("CONTEXTO_ATIVIDADE") == 1 and codigos.count("CONTEXTO_CNAE") == 1
    assert "Atividade efetiva declarada: varejista." in resultado.alertas
    assert codigos.count("ART39_IMPEDIMENTO_ATIVIDADE") == 3
