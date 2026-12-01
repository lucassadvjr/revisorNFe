"""Rede de segurança: toda mensagem que o motor emite nas fixtures tem código estável em regras.py."""
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.cbenef import carregar_edicoes
from revisor_fiscal.cest import CatalogoCEST
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import NAO_CLASSIFICADO, classificar
from revisor_fiscal.reviewer import revisar

RAIZ = Path(__file__).resolve().parents[1]
XMLS = sorted((RAIZ / "tests" / "fixtures").rglob("*.xml")) + [RAIZ / "exemplo.xml"]
CATALOGO = CatalogoCEST.carregar(RAIZ / "cest-confaz.json")
EDICOES = carregar_edicoes(RAIZ / "cbenef-sp-20260901.json")


@pytest.mark.parametrize("contexto", [Contexto(), Contexto("4639701", "atacadista"), Contexto("", "varejista")])
@pytest.mark.parametrize("caminho", XMLS, ids=lambda c: c.name)
def test_mensagens_das_fixtures_tem_codigo(caminho, contexto):
    nota = ler_nfe(caminho)
    if not nota.em_escopo:
        pytest.skip("fora do escopo")
    emitente = nota.regime_emitente_xml() if nota.crt else Regime.LUCRO_REAL
    for destinatario in (Regime.A_CONFIRMAR, Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL):
        resultado = revisar(nota, emitente, destinatario, demonstracao=False, catalogo_cest=CATALOGO,
                            edicoes_cbenef=EDICOES, contexto=contexto, hoje=date(2026, 11, 30))
        sem_codigo = [m for m in resultado.erros + resultado.alertas + resultado.avisos_cobertura
                      if classificar(m)[0] == NAO_CLASSIFICADO]
        assert sem_codigo == []
