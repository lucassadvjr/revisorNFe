"""Regressões da consolidação: rotas, snapshot, ingestão atômica e custo."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.models import Item, Nota
from revisor_fiscal.rag.cache import CacheLocal
from revisor_fiscal.rag.ingestao import Trecho, ingerir, ler_corpus

RAIZ = Path(__file__).resolve().parents[1]
BASE = Trecho("A", "Ato A", "https://appasp.economia.go.gov.br/x", "Texto A", "2026-01-01", None, "*")
DIA = date(2026, 12, 18)
MODELO = "teste"


class Vetores:
    modelo = MODELO

    def __init__(self, resposta=None):
        self.resposta = resposta
        self.chamadas = []

    def gerar(self, textos, tarefa):
        self.chamadas.append((list(textos), tarefa))
        return self.resposta if self.resposta is not None else [[1.0, 0.0] for _ in textos]


class Cluster:
    def __init__(self, anterior=()):
        self.pontos = {"legislacao_v1": list(anterior)} if anterior else {}
        self.alias = "legislacao_v1" if anterior else None
        self.log = []

    def listar_colecoes(self):
        return set(self.pontos)

    def aliases(self):
        return {"legislacao": self.alias} if self.alias else {}

    def criar_colecao(self, nome, dimensao):
        self.log.append("criar")
        self.pontos[nome] = []

    def gravar(self, nome, pontos):
        self.log.append("gravar")
        self.pontos[nome] = pontos

    def contar_pontos(self, nome):
        return len(self.pontos[nome])

    def percorrer_payloads(self, nome):
        yield from self.pontos[nome]

    def apontar_alias(self, alias, nome):
        self.log.append("alias")
        self.alias = nome


def test_corpus_inteiro_recursivo_e_go():
    trechos = ler_corpus(RAIZ / "corpus")
    codigos = {t.codigo for t in trechos}
    assert len(codigos) == len(trechos) > 2000
    assert {"GO-IN-1563-2023-art2", "GO-IN-1518-2022-art1",
            "GO-IN-001-2019-art1", "GO-IN-128-2026-art3",
            "GO-RCTE-AnexoVIII-art39"} <= codigos


def test_duplicados_entre_pastas_recusados(tmp_path):
    from revisor_fiscal.rag.ingestao import ler_corpus_pastas
    import json
    from dataclasses import asdict

    pastas = [tmp_path / p for p in ("a", "b")]
    for pasta in pastas:
        pasta.mkdir()
        (pasta / "a.json").write_text(json.dumps([asdict(BASE)]), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicados"):
        ler_corpus_pastas(pastas)


@pytest.mark.parametrize("dados", [
    [], [[1, 0]], [[1, 0], [1]], [[float("nan"), 0], [1, 0]],
    [[float("inf"), 0], [1, 0]], [[0, 0], [1, 0]], [[True, False], [1, 0]],
    [["1", 0], [1, 0]],
])
def test_vetores_invalidos_nao_criam_colecao(dados):
    cliente = Cluster()
    with pytest.raises(ValueError, match="vetores"):
        ingerir([BASE, replace(BASE, codigo="B")], cliente, Vetores(dados), 2)
    assert cliente.log == []


def test_recusa_corpus_vazio_duplicado_e_colecao_existente():
    cliente = Cluster()
    vetor = Vetores()
    for trechos in ([], [BASE, BASE]):
        with pytest.raises(ValueError):
            ingerir(trechos, cliente, vetor, 2)
    cliente.pontos["legislacao_v2"] = []
    with pytest.raises(ValueError, match="existe"):
        ingerir([BASE], cliente, vetor, 2)
    assert vetor.chamadas == cliente.log == []


def test_prepara_antes_de_ativar_sem_trocar_alias():
    from revisor_fiscal.rag.ingestao import ativar_colecao
    cliente = Cluster()
    assert ingerir([BASE], cliente, Vetores(), 2) == "legislacao_v2"
    assert cliente.alias is None and cliente.log == ["criar", "gravar"]
    ativar_colecao([BASE], cliente, MODELO, 2)
    assert cliente.alias == "legislacao_v2"


@pytest.mark.parametrize("alteracao", ["faltando", "payload", "id", "adicional", "modelo"])
def test_ativacao_recusa_dados_incompletos_ou_divergentes(alteracao):
    from revisor_fiscal.rag.ingestao import ativar_colecao
    cliente = Cluster()
    ingerir([BASE], cliente, Vetores(), 2)
    pontos = cliente.pontos["legislacao_v2"]
    if alteracao == "faltando":
        pontos.clear()
    elif alteracao == "adicional":
        pontos.append({"id": "outro", "payload": BASE.payload(MODELO)})
    elif alteracao == "payload":
        pontos[0]["payload"]["texto"] = "outro texto"
    elif alteracao == "id":
        pontos[0]["id"] = "outro-id"
    else:
        pontos[0]["payload"]["modelo_embeddings"] = "outro"
    with pytest.raises(ValueError):
        ativar_colecao([BASE], cliente, MODELO, 2)
    assert cliente.alias is None


@pytest.mark.parametrize("anterior", ["codigo_ausente", "modelo_diferente"])
def test_ativacao_preserva_acervo_e_modelo_do_alias(anterior):
    from revisor_fiscal.rag.ingestao import ativar_colecao
    trecho = replace(BASE, codigo="antigo") if anterior == "codigo_ausente" else BASE
    modelo = "outro" if anterior == "modelo_diferente" else MODELO
    cliente = Cluster([{"id": "old", "payload": trecho.payload(modelo)}])
    ingerir([BASE], cliente, Vetores(), 2)
    with pytest.raises(ValueError):
        ativar_colecao([BASE], cliente, MODELO, 2)
    assert cliente.alias == "legislacao_v1"


def test_ativacao_aditiva_conserva_colecao_anterior():
    from revisor_fiscal.rag.ingestao import ativar_colecao
    cliente = Cluster([{"id": "old", "payload": BASE.payload(MODELO)}])
    trechos = [BASE, replace(BASE, codigo="B")]
    ingerir(trechos, cliente, Vetores(), 2)
    ativar_colecao(trechos, cliente, MODELO, 2)
    assert cliente.alias == "legislacao_v2"
    assert len(cliente.pontos["legislacao_v1"]) == 1


class Remoto:
    def __init__(self, pontos):
        self.pontos = pontos

    def colecao_do_alias(self, alias):
        return "v1"

    def percorrer(self, nome):
        return iter(self.pontos)


def _ponto(codigo, origem=None, destino="*", consulta=None, fim=None):
    payload = replace(BASE, codigo=codigo, uf_destinatario=destino, fim=fim).payload(MODELO)
    # Simula os pontos anteriores à migração, sem os novos campos quando ausentes.
    payload.pop("uf_emitente", None)
    payload.pop("consultado_dia", None)
    if origem is not None:
        payload["uf_emitente"] = origem
    if consulta:
        payload["consultado_dia"] = consulta.toordinal()
    return {"id": codigo, "vector": [1.0, 0.0], "payload": payload}


@pytest.mark.parametrize("origem,destino,esperados", [
    ("GO", "SP", {"nacional", "SP", "origemGO"}),
    ("SP", "SP", {"nacional", "SP"}),
    ("GO", "GO", {"nacional", "origemGO", "internoGO"}),
    ("SP", "GO", {"nacional"}),
    ("MG", "SP", {"nacional", "SP"}),
])
def test_filtro_rota_cache_e_legado(tmp_path, origem, destino, esperados):
    from revisor_fiscal.rag.recuperador import filtro_da_rota
    cache = CacheLocal(tmp_path / "cache.sqlite")
    cache.sincronizar(Remoto([
        _ponto("nacional"), _ponto("SP", destino="SP"),
        _ponto("origemGO", origem="GO"), _ponto("internoGO", origem="GO", destino="GO"),
        _ponto("vencido", origem="GO", fim="2026-12-17"),
        _ponto("fora_snapshot", origem="GO", consulta=date(2026, 12, 17)),
    ]), "legislacao")
    [resp] = cache.buscar_lote("legislacao", [
        {"query": [1, 0], "filter": filtro_da_rota(origem, destino, DIA, MODELO), "limit": 20}])
    assert {r["payload"]["codigo"] for r in resp} == esperados


def test_metadados_da_origem_e_horizonte():
    from revisor_fiscal.rag.ingestao import validar
    trecho = replace(BASE, uf_emitente="GO", consultado_em="2026-12-18")
    payload = validar(trecho).payload(MODELO)
    assert payload["uf_emitente"] == "GO"
    assert payload["consultado_dia"] == DIA.toordinal()
    for dados in ({"uf_emitente": "XX"}, {"consultado_em": "2025-12-31"}, {"consultado_em": "abc"}):
        with pytest.raises(ValueError):
            validar(replace(BASE, **dados))


def test_recuperador_deduplica_consultas_sem_perder_itens():
    from revisor_fiscal.rag.recuperador import RecuperadorLegislacao

    class Busca:
        def buscar_lote(self, nome, consultas):
            assert len(consultas) == 2
            assert consultas[0]["query"] == consultas[1]["query"]
            return [[{"score": 0.9, "payload": BASE.payload(MODELO)}], []]

    item = Item(numero=1, descricao="produto", ncm="22021000", cest="0301001",
                cst="10", csosn=None, cbenef=None, cfop="5403")
    nota = Nota(modelo="55", uf_emitente="GO", uf_destinatario="GO", destinatario_empresa=True,
                emissao=DIA, crt="3", itens=(item, replace(item, numero=2)))
    vetores = Vetores()
    fontes = RecuperadorLegislacao(Busca(), vetores).buscar(nota)
    assert len(vetores.chamadas[0][0]) == 1
    assert fontes[0]["itens"] == [1, 2]
