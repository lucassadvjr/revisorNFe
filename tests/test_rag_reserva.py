"""RAG fase 2: cópia local de reserva do índice do Qdrant (docs/rag-qdrant.md, etapa 6)."""
from datetime import date

import pytest

from revisor_fiscal.rag.cache import CacheLocal, ClienteComReserva
from revisor_fiscal.rag.qdrant import QdrantIndisponivel

DIA = date(2026, 12, 1).toordinal()


def _ponto(pid, vetor, uf="SP", modelo="m1", inicio=0, fim=99_999_999, codigo=None):
    return {"id": pid, "vector": vetor, "payload": {
        "codigo": codigo or pid, "uf_destinatario": uf, "modelo_embeddings": modelo,
        "inicio_dia": inicio, "fim_dia": fim, "texto": f"texto {pid}"}}


class Remoto:
    """Qdrant falso: alias aponta para uma coleção; scroll pagina de 2 em 2."""

    def __init__(self, colecao="legislacao_v1", pontos=None, fora=False):
        self.colecao, self.pontos, self.fora = colecao, pontos or [], fora
        self.scrolls = 0
        self.buscas = 0

    def colecao_do_alias(self, alias):
        if self.fora:
            raise QdrantIndisponivel("fora")
        return self.colecao

    def percorrer(self, colecao):
        self.scrolls += 1
        assert colecao == self.colecao
        yield from self.pontos

    def buscar_lote(self, colecao, consultas):
        self.buscas += 1
        if self.fora:
            raise QdrantIndisponivel("O Qdrant não respondeu a tempo.")
        return [[{"id": "remoto", "score": 0.9, "payload": {"codigo": "REMOTO"}}] for _ in consultas]


def _filtro(uf="SP", modelo="m1", dia=DIA):
    return {"must": [
        {"key": "uf_destinatario", "match": {"any": [uf, "*"]}},
        {"key": "modelo_embeddings", "match": {"value": modelo}},
        {"key": "inicio_dia", "range": {"lte": dia}},
        {"key": "fim_dia", "range": {"gte": dia}},
    ]}


def test_sincroniza_so_quando_a_versao_do_alias_muda(tmp_path):
    remoto = Remoto(pontos=[_ponto("a", [1.0, 0.0]), _ponto("b", [0.0, 1.0])])
    cache = CacheLocal(tmp_path / "rag.sqlite3")
    assert cache.versao() is None
    assert cache.sincronizar(remoto, "legislacao") is True
    assert cache.versao() == "legislacao_v1" and cache.total() == 2
    assert cache.sincronizar(remoto, "legislacao") is False
    assert remoto.scrolls == 1
    remoto.colecao, remoto.pontos = "legislacao_v2", [_ponto("c", [1.0, 1.0])]
    assert cache.sincronizar(remoto, "legislacao") is True
    assert cache.versao() == "legislacao_v2" and cache.total() == 1


def test_falha_na_sincronizacao_preserva_a_copia_anterior(tmp_path):
    cache = CacheLocal(tmp_path / "rag.sqlite3")
    cache.sincronizar(Remoto(pontos=[_ponto("a", [1.0, 0.0])]), "legislacao")

    class Quebra(Remoto):
        def percorrer(self, colecao):
            yield _ponto("x", [1.0, 0.0])
            raise QdrantIndisponivel("caiu no meio")

    with pytest.raises(QdrantIndisponivel):
        cache.sincronizar(Quebra(colecao="legislacao_v2"), "legislacao")
    assert cache.versao() == "legislacao_v1" and cache.total() == 1


def test_busca_local_aplica_filtros_e_ordena_por_cosseno(tmp_path):
    cache = CacheLocal(tmp_path / "rag.sqlite3")
    cache.sincronizar(Remoto(pontos=[
        _ponto("perto", [1.0, 0.1]), _ponto("longe", [0.2, 1.0]),
        _ponto("mg", [1.0, 0.0], uf="MG"), _ponto("nacional", [0.9, 0.0], uf="*"),
        _ponto("outro-modelo", [1.0, 0.0], modelo="m2"),
        _ponto("vencido", [1.0, 0.0], fim=DIA - 1), _ponto("futuro", [1.0, 0.0], inicio=DIA + 1),
    ]), "legislacao")
    [resultado] = cache.buscar_lote("legislacao", [
        {"query": [1.0, 0.0], "filter": _filtro(), "limit": 3, "score_threshold": 0.5}])
    assert [p["payload"]["codigo"] for p in resultado] == ["nacional", "perto", "longe"][:len(resultado)]
    assert [p["payload"]["codigo"] for p in resultado][:2] == ["nacional", "perto"]
    assert all(p["score"] >= 0.5 for p in resultado)
    assert resultado == sorted(resultado, key=lambda p: -p["score"])


def test_busca_local_sem_copia_avisa(tmp_path):
    with pytest.raises(QdrantIndisponivel, match="cópia local"):
        CacheLocal(tmp_path / "rag.sqlite3").buscar_lote("legislacao", [{"query": [1.0], "filter": _filtro()}])


def test_cliente_com_reserva_usa_remoto_e_cai_para_copia_local(tmp_path):
    cache = CacheLocal(tmp_path / "rag.sqlite3")
    remoto = Remoto(pontos=[_ponto("local", [1.0, 0.0])])
    cliente = ClienteComReserva(remoto, cache)
    cliente.sincronizar("legislacao")
    consulta = [{"query": [1.0, 0.0], "filter": _filtro(), "limit": 2}]
    assert cliente.buscar_lote("legislacao", consulta)[0][0]["payload"]["codigo"] == "REMOTO"
    assert cliente.usou_reserva is False
    remoto.fora = True
    assert cliente.buscar_lote("legislacao", consulta)[0][0]["payload"]["codigo"] == "local"
    assert cliente.usou_reserva is True


def test_cliente_com_reserva_sem_copia_repassa_o_erro_do_remoto(tmp_path):
    cliente = ClienteComReserva(Remoto(fora=True), CacheLocal(tmp_path / "rag.sqlite3"))
    with pytest.raises(QdrantIndisponivel, match="não respondeu"):
        cliente.buscar_lote("legislacao", [{"query": [1.0], "filter": _filtro()}])


def test_sincronizar_com_remoto_fora_mantem_a_copia(tmp_path):
    cache = CacheLocal(tmp_path / "rag.sqlite3")
    cache.sincronizar(Remoto(pontos=[_ponto("a", [1.0, 0.0])]), "legislacao")
    cliente = ClienteComReserva(Remoto(fora=True), cache)
    assert cliente.sincronizar("legislacao") is False
    assert cache.total() == 1


def test_cliente_rest_resolve_alias_e_percorre_paginas(monkeypatch):
    from revisor_fiscal.rag.qdrant import ClienteQdrant
    pedidos = []
    paginas = {None: ([_ponto("a", [1.0])], "b"), "b": ([_ponto("b", [0.5])], None)}

    def pedir(metodo, caminho, corpo=None):
        pedidos.append((metodo, caminho, corpo))
        if caminho == "/aliases":
            return {"result": {"aliases": [{"alias_name": "outro", "collection_name": "x"},
                                           {"alias_name": "legislacao", "collection_name": "legislacao_v3"}]}}
        pontos, proximo = paginas[corpo.get("offset")]
        return {"result": {"points": pontos, "next_page_offset": proximo}}

    cliente = ClienteQdrant("https://c.cloud.qdrant.io:6333", "k")
    monkeypatch.setattr(cliente, "_pedir", pedir)
    assert cliente.colecao_do_alias("legislacao") == "legislacao_v3"
    assert [p["id"] for p in cliente.percorrer("legislacao_v3")] == ["a", "b"]
    assert pedidos[1][1] == "/collections/legislacao_v3/points/scroll"
    assert pedidos[1][2]["with_vector"] is True and pedidos[1][2]["with_payload"] is True
    with pytest.raises(QdrantIndisponivel, match="alias"):
        cliente.colecao_do_alias("inexistente")


def test_erros_de_rede_do_qdrant_viram_mensagem_legivel(monkeypatch):
    import socket
    from revisor_fiscal.rag import qdrant

    class Conexao:
        def __init__(self, *a, **k):
            pass

        def request(self, *a):
            raise self.erro

        def close(self):
            pass

    for erro, trecho in ((socket.gaierror(-2, "Name or service not known"), "confira a URL"),
                         (ConnectionRefusedError(), "recusou a conexão")):
        Conexao.erro = erro
        monkeypatch.setattr(qdrant, "HTTPSConnection", Conexao)
        with pytest.raises(QdrantIndisponivel, match=trecho):
            qdrant.ClienteQdrant("https://c.cloud.qdrant.io", "k").colecao_do_alias("legislacao")


def test_porta_padrao_https_443_e_local_6333():
    """Qdrant Cloud responde na 443; firewalls e proxies corporativos costumam bloquear a 6333."""
    from revisor_fiscal.rag.qdrant import ClienteQdrant
    assert ClienteQdrant("https://x.cloud.qdrant.io", "k")._porta == 443
    assert ClienteQdrant("https://x.cloud.qdrant.io:6333", "k")._porta == 6333
    assert ClienteQdrant("http://localhost", "")._porta == 6333
