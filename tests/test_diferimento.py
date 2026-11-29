from dataclasses import replace
from pathlib import Path

import pytest

from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar


@pytest.mark.parametrize("valor,estado,codigo", [
    ("9.00", "verificado", None),
    ("8.00", "divergente", "DIFERIMENTO_DIVERGENTE"),
    (None, "inconclusivo", "DIFERIMENTO_INCONCLUSIVO"),
    ("9,00", "inconclusivo", "DIFERIMENTO_FORMATO"),
])
def test_diferimento_cst51(valor, estado, codigo):
    nota = ler_nfe(Path(__file__).parent / "fixtures/xml_sinteticos/cst_51.xml")
    item = nota.itens[0]
    assert set(item.diferimento) == {"vICMSOp", "pDif", "vICMSDif", "vICMS"}
    campos = dict(vICMSOp="18.00", pDif="50.00", vICMSDif="9.00", vICMS=valor)
    nota = replace(nota, itens=(replace(item, diferimento=campos),))
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False)
    assert resultado.itens[0]["cobertura"]["Diferimento ICMS"] == estado
    assert {a["codigo"] for a in resultado.achados if a["codigo"].startswith("DIFERIMENTO_")} == (
        {codigo} if codigo else set()
    )
