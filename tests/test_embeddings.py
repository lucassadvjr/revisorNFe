import json
from dataclasses import replace
from pathlib import Path

import pytest

from revisor_fiscal import embeddings
from revisor_fiscal.embeddings import EmbeddingsIndisponiveis, EmbeddingsOllama
from revisor_fiscal.historico import Historico
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe


@pytest.mark.parametrize("vetores", [[[1, 0]], [[0, 0]]])
def test_cliente_valida_vetor_local(monkeypatch, vetores):
    class Conexao:
        def __init__(self, host, porta, *, timeout):
            assert host == "127.0.0.1"

        def request(self, metodo, rota, corpo, __):
            assert (metodo, rota) == ("POST", "/api/embed")
            assert json.loads(corpo)["input"] == ["arroz"]

        def getresponse(self):
            return self

        status = 200

        def read(self, limite):
            return json.dumps({"embeddings": vetores}).encode()

        def close(self):
            pass

    monkeypatch.setattr(embeddings, "HTTPConnection", Conexao)
    modelo = EmbeddingsOllama("modelo-local")
    if vetores[0][0]:
        assert modelo.gerar(["arroz"]) == vetores
    else:
        with pytest.raises(EmbeddingsIndisponiveis, match="inválido"):
            modelo.gerar(["arroz"])


def test_historico_compara_apenas_vetores_do_mesmo_modelo(tmp_path):
    nota = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
    item = nota.itens[0]
    nota = replace(nota, itens=(replace(item, descricao="carne suína"),))
    nova = replace(nota, itens=(replace(item, descricao="linguiça defumada"),))
    caminho = tmp_path / "historico.sqlite3"
    banco = Historico(caminho)
    emitente, destinatario = Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL
    dados = {"modo_analise": "real", "hash_xml": "anterior", "regime_emitente": emitente, "regime_destinatario": destinatario}
    banco.salvar(dados, nota.emissao.isoformat(), nota.uf_emitente, nota=nota,
                 modelo_embeddings="modelo-a", embeddings={item.numero: [1, 0]})
    banco = Historico(caminho)
    casos = banco.semelhantes(nova, emitente, destinatario, "novo",
                              modelo_embeddings="modelo-a", embeddings={item.numero: [1, 0]})
    assert len(casos) == 1 and casos[0]["metodo"] == "semantico"
    assert casos[0]["similaridade"] == 1
    assert not banco.semelhantes(nova, emitente, destinatario, "novo",
                                 modelo_embeddings="modelo-b", embeddings={item.numero: [1, 0]})
    assert not banco.semelhantes(nova, emitente, destinatario, "anterior",
                                 modelo_embeddings="modelo-a", embeddings={item.numero: [1, 0]})
    casos = banco.semelhantes(nota, emitente, destinatario, "novo")
    assert len(casos) == 1 and casos[0]["metodo"] == "lexical"

def test_subposicao_e_decisao_do_item(tmp_path):
    nota = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
    item = replace(nota.itens[0], ncm="07122000", descricao="cebola seca")
    nota = replace(nota, itens=(item,))
    banco = Historico(tmp_path / "casos.db")
    regime = Regime.NORMAL
    alerta = f"Item {item.numero}: conferir benefício"
    dados = {"modo_analise": "real", "hash_xml": "origem", "regime_emitente": regime, "regime_destinatario": regime, "alertas": [alerta]}
    rid = banco.salvar(dados, nota.emissao.isoformat(), nota.uf_emitente, nota=nota)
    banco.conferir(rid, [alerta], True, "divergente")
    def buscar(ncm, descricao):
        consulta = replace(nota, itens=(replace(item, ncm=ncm, descricao=descricao),))
        return banco.semelhantes(consulta, regime, regime, "outro")
    caso, = buscar("07122099", "cebola seca")
    assert caso["ncm_historico"] == "07122000" and "subposição" in caso["correspondencia"]
    assert caso["conferencias"] == [{"alerta": "conferir benefício", "decisao": "divergente", "codigo": "NAO_CLASSIFICADO"}]
    assert not buscar("07122099", "alho fresco")
    assert not buscar("07123000", "cebola seca")
    banco.conferir(rid, [alerta], False)
    assert buscar("07122099", "cebola seca")[0]["conferencias"] == []
