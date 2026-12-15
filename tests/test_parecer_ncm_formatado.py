"""A trava de números do parecer aceita NCM/CEST do item escritos com pontos (1601.00, 1601.00.00, 17.077.00)."""
from decimal import Decimal

from revisor_fiscal.llm_analyzer import _numeros, _numeros_permitidos


def _dados():
    return {"itens": [{"numero": 2, "ncm": "16010000", "cest": "1707700", "cfop": "5405"}]}


def test_ncm_e_cest_com_pontos_sao_permitidos():
    permitidos = _numeros_permitidos(_dados(), 2)
    for texto in ("NCM 1601.00", "NCM 1601.00.00", "CEST 17.077.00", "posição 16.01"):
        assert _numeros(texto) <= permitidos, texto


def test_valor_inventado_continua_barrado():
    assert Decimal("1602.00") not in _numeros_permitidos(_dados(), 2)
