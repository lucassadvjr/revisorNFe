"""Calibração da nota mínima da busca: maior corte que ainda mantém a fração pedida dos trechos certos."""
import pytest

from revisor_fiscal.rag.avaliacao import calibrar


def test_corte_mantem_recall_pedido_e_mede_ruido():
    certos = [0.50, 0.45, 0.40, 0.35, 0.30, 0.28, 0.26, 0.24, 0.22, 0.10]
    errados = [0.33, 0.29, 0.27, 0.25, 0.23, 0.21, 0.20, 0.15, 0.12, 0.05]
    r = calibrar(certos, errados, recall=0.9)
    assert r["corte"] == 0.22                      # 9 de 10 certos ficam
    assert r["recall"] == 0.9 and r["ruido_mantido"] == 0.5   # 5 de 10 errados passam
    r = calibrar(certos, errados, recall=0.5)
    assert r["corte"] == 0.30 and r["ruido_mantido"] == 0.1


def test_sem_dados_recusa():
    with pytest.raises(ValueError):
        calibrar([], [0.1])
