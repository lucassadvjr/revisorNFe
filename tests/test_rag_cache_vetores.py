"""Vetores de embeddings guardados em disco: a ingestão retoma sem gastar cota com textos já vetorizados."""
import pytest

from revisor_fiscal.rag.vetores_em_disco import VetorizadorComCache


class Contador:
    modelo = "m1"

    def __init__(self, falhar_em=None):
        self.pedidos, self.falhar_em = [], falhar_em

    def gerar(self, textos, tarefa=""):
        self.pedidos.append(list(textos))
        if self.falhar_em is not None and len(self.pedidos) == self.falhar_em:
            raise RuntimeError("cota")
        return [[float(len(t)), 1.0] for t in textos]


def test_segunda_rodada_nao_repete_textos(tmp_path):
    caminho = tmp_path / "vetores.jsonl"
    base = Contador()
    assert VetorizadorComCache(base, caminho, lote=2).gerar(["a", "bb", "ccc"]) == [[1.0, 1.0], [2.0, 1.0], [3.0, 1.0]]
    outra = Contador()
    assert VetorizadorComCache(outra, caminho, lote=2).gerar(["bb", "dddd", "a"]) == [[2.0, 1.0], [4.0, 1.0], [1.0, 1.0]]
    assert outra.pedidos == [["dddd"]]


def test_falha_no_meio_preserva_lotes_concluidos(tmp_path):
    caminho = tmp_path / "vetores.jsonl"
    with pytest.raises(RuntimeError):
        VetorizadorComCache(Contador(falhar_em=2), caminho, lote=2).gerar(["a", "b", "c", "d"])
    retomada = Contador()
    VetorizadorComCache(retomada, caminho, lote=2).gerar(["a", "b", "c", "d"])
    assert retomada.pedidos == [["c", "d"]]


def test_modelo_e_tarefa_diferentes_nao_reaproveitam(tmp_path):
    caminho = tmp_path / "vetores.jsonl"
    VetorizadorComCache(Contador(), caminho).gerar(["a"], "RETRIEVAL_DOCUMENT")
    consulta = Contador()
    VetorizadorComCache(consulta, caminho).gerar(["a"], "RETRIEVAL_QUERY")
    assert consulta.pedidos == [["a"]]
    assert VetorizadorComCache(Contador(), caminho).modelo == "m1"
