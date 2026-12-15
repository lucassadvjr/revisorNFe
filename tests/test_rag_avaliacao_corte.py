"""A avaliação via Qdrant usa a mesma nota mínima do recuperador em produção."""
from revisor_fiscal.rag.avaliacao import buscador_qdrant
from revisor_fiscal.rag.recuperador import nota_minima


class _Vet:
    modelo = "nvidia/nemotron-3.5-embed-1b"

    def gerar(self, textos, tarefa):
        return [[0.1] for _ in textos]


class _Cliente:
    def __init__(self):
        self.consultas = []

    def buscar_lote(self, colecao, consultas):
        self.consultas = consultas
        return [[{"payload": {"codigo": "art-1"}}] for _ in consultas]


def test_aplica_nota_minima_do_modelo():
    cliente = _Cliente()
    buscador_qdrant(cliente, _Vet())(["pergunta"])
    assert cliente.consultas[0]["score_threshold"] == nota_minima(_Vet.modelo)


def test_sem_corte_quando_pedido():
    cliente = _Cliente()
    buscador_qdrant(cliente, _Vet(), minimo=None)(["pergunta"])
    assert "score_threshold" not in cliente.consultas[0]
