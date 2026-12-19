"""Medição de lote e trava de regressão de 'sem conclusão' (tools/medir_lote.py)."""
import json
import shutil
from pathlib import Path

from tools.medir_lote import comparar, medir

RAIZ = Path(__file__).resolve().parents[1]


def _lote(tmp_path: Path) -> Path:
    shutil.copy(RAIZ / "exemplo.xml", tmp_path / "a.xml")
    return tmp_path


def test_medir_resume_lote(tmp_path):
    m = medir(_lote(tmp_path))
    assert m["notas"] == 1 and m["itens"] >= 1
    assert set(m["taxas"]) == {"comprovados", "presumidos", "nao_avaliados", "sem_conclusao"}
    assert isinstance(m["bloqueantes"], dict)
    json.dumps(m)


def test_comparar_reprova_aumento_de_sem_conclusao():
    base = {"taxas": {"sem_conclusao": 18.0}}
    assert comparar(base, {"taxas": {"sem_conclusao": 18.4}}) == []
    assert comparar(base, {"taxas": {"sem_conclusao": 19.0}})
