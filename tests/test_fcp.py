from dataclasses import replace
from pathlib import Path

import pytest

from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar


@pytest.mark.parametrize("valor,estado,codigo", [
    ("2.00", "verificado", None),
    ("3.00", "divergente", "FCP_DIVERGENTE"),
    (None, "inconclusivo", "FCP_INCONCLUSIVO"),
    ("2,00", "inconclusivo", "FCP_FORMATO"),
])
def test_fcp_xml_e_achados(valor, estado, codigo):
    caminho = Path(__file__).parent / "fixtures/xml_sinteticos/tributos_especiais.xml"
    nota = ler_nfe(caminho)
    item = nota.itens[0]
    campos = dict(item.fcp)
    assert campos["vBCFCP"] == "100.00"
    for tag in ("pDif", "pFCPDif", "vFCPDif", "vFCPEfet"):
        campos.pop(tag, None)
    if valor is None:
        campos.pop("vFCP")
    else:
        campos["vFCP"] = valor
    nota = replace(nota, itens=(replace(item, fcp=campos),))
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False)
    assert resultado.itens[0]["cobertura"]["FCP próprio"] == estado
    if codigo:
        assert codigo in {a["codigo"] for a in resultado.achados}


def test_fcp_st_desconta_fcp_proprio():
    from revisor_fiscal.fcp import conferir_fcp

    evidencia = conferir_fcp({"vBCFCPST": "200.00", "pFCPST": "2.00",
                              "vFCPST": "3.00", "vFCP": "1.00"}, "10", None)
    assert evidencia["FCP-ST"]["calculado"] == "3.00"
    assert evidencia["FCP-ST"]["estado"] == "verificado"


def test_percentual_de_fcp_acima_de_dois_pontos_vira_alerta_pesquisavel():
    from revisor_fiscal.fcp import alertas_percentual_fcp
    from revisor_fiscal.pesquisa_ia import CODIGOS_PESQUISAVEIS
    from revisor_fiscal.regras import codigo_de
    assert alertas_percentual_fcp({"pFCP": "2.00", "pFCPST": "1.5000"}) == []
    (alerta,) = alertas_percentual_fcp({"pFCP": "2.00", "pFCPST": "4.0000", "pFCPSTRet": "x"})
    assert alerta.startswith("FCP: pFCPST 4.0000% acima de 2 pontos")
    assert codigo_de(alerta) == "FCP_PERCENTUAL" and "FCP_PERCENTUAL" in CODIGOS_PESQUISAVEIS
