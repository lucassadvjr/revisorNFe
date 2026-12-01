"""Retrato do motor nas fixtures. Diferença aqui = mudança de comportamento: confira e, se intencional,
regrave com `python tools/atualizar_golden.py` e revise o diff de tests/golden/fixtures.json."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "tools"))

from atualizar_golden import DESTINO, retrato  # noqa: E402


def test_retrato_das_fixtures_inalterado():
    esperado = json.loads(DESTINO.read_text(encoding="utf-8"))
    atual = json.loads(json.dumps(retrato(), ensure_ascii=False))
    diferentes = sorted(k for k in esperado.keys() | atual.keys() if esperado.get(k) != atual.get(k))
    assert not diferentes, "Combinações alteradas: " + ", ".join(diferentes[:10])
