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


def test_vicmsop_confere_com_base_e_aliquota():
    """C21 da matriz de cruzamentos: vICMSOp = vBC × pICMS, além das duas contas do diferimento."""
    from revisor_fiscal.diferimento import conferir_diferimento
    campos = {"vICMSOp": "18.00", "pDif": "50.00", "vICMSDif": "9.00", "vICMS": "9.00"}
    assert conferir_diferimento(campos, vbc="100.00", aliquota="18.00")["estado"] == "verificado"
    errado = conferir_diferimento({**campos, "vICMSOp": "20.00", "vICMSDif": "10.00", "vICMS": "10.00"},
                                  vbc="100.00", aliquota="18.00")
    assert errado["estado"] == "divergente" and errado["vICMSOp_calculado"] == "18.00"
    assert conferir_diferimento(campos)["estado"] == "verificado"  # sem vBC/pICMS: só as contas do diferimento
