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


def test_indices_de_reuso_separam_produto_igual_de_fiscal_igual(tmp_path):
    from dataclasses import asdict
    from revisor_fiscal.models import Regime

    nota = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
    nota = replace(nota, cnpj_emitente="12345678000190",
                   itens=tuple(replace(i, codigo_produto=f"SKU{i.numero}") for i in nota.itens))
    regime = Regime.LUCRO_REAL
    dados = {
        "modo_analise": "real", "hash_xml": "origem", "regime_emitente": str(regime),
        "regime_destinatario": str(regime), "cnpj_emitente": nota.cnpj_emitente,
        "uf_emitente": nota.uf_emitente, "uf_destinatario": nota.uf_destinatario,
        "emissao": nota.emissao.isoformat(), "itens": [asdict(i) for i in nota.itens],
        "achados": [], "alertas": [f"Item {nota.itens[0].numero}: confirmar"],
    }
    banco = Historico(tmp_path / "impressoes.sqlite3")
    revisao = banco.salvar(dados, nota.emissao.isoformat(), nota.uf_emitente, nota=nota)
    banco.conferir(revisao, dados["alertas"], True, "correto")

    iguais = banco.semelhantes(
        nota, regime, regime, "nova-nota", contexto_resultado=dados,
    )

    assert iguais
    assert iguais[0]["metodo"] == "impressao"
    assert iguais[0]["decisao_pendente_de_confirmacao"] is True

    alterada = replace(nota, itens=(replace(nota.itens[0], reducao="38.89"), *nota.itens[1:]))
    diferentes = banco.semelhantes(
        alterada, regime, regime, "outra-nota", contexto_resultado=dados,
    )
    primeiro_item = next(caso for caso in diferentes if caso["item"] == 1)
    assert primeiro_item["metodo"] == "impressao"
    assert primeiro_item["decisao_pendente_de_confirmacao"] is False
    assert primeiro_item["diferencas_xml"]["reducao"]["atual"] == "38.89"


def test_migracao_indexa_itens_historicos_sem_alterar_json(tmp_path):
    import json
    import sqlite3
    from dataclasses import asdict

    nota = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
    dados = {"modo_analise": "real", "hash_xml": "legado", "cnpj_emitente": nota.cnpj_emitente,
             "uf_destinatario": nota.uf_destinatario, "itens": [asdict(i) for i in nota.itens]}
    caminho = tmp_path / "legado.sqlite3"
    with sqlite3.connect(caminho) as db:
        db.execute("CREATE TABLE revisoes (id INTEGER PRIMARY KEY, criada_em TEXT NOT NULL, emissao TEXT NOT NULL, uf_emitente TEXT NOT NULL, resultado TEXT NOT NULL)")
        db.execute("INSERT INTO revisoes VALUES (1, '2026-11-30', ?, ?, ?)",
                   (nota.emissao.isoformat(), nota.uf_emitente, json.dumps(dados)))

    Historico(caminho)

    with sqlite3.connect(caminho) as db:
        assert db.execute("SELECT count(*) FROM itens_analisados WHERE revisao_id=1").fetchone()[0] == len(nota.itens)
        assert db.execute("SELECT cnpj_emitente, modo_analise FROM revisoes WHERE id=1").fetchone() == (nota.cnpj_emitente, "real")
        assert json.loads(db.execute("SELECT resultado FROM revisoes WHERE id=1").fetchone()[0]) == dados

def test_fts_busca_descricao_sem_acentos(tmp_path):
    nota = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
    item = replace(nota.itens[0], descricao="linguiça curada")
    original = replace(nota, itens=(item,))
    consulta = replace(nota, itens=(replace(item, descricao="linguica curada"),))
    banco = Historico(tmp_path / "texto.sqlite3")
    assert banco.fts_disponivel
    banco.salvar({"modo_analise": "real", "hash_xml": "base",
                  "regime_emitente": Regime.NORMAL, "regime_destinatario": Regime.NORMAL,
                  "itens": []}, nota.emissao.isoformat(), nota.uf_emitente, nota=original)

    casos = banco.semelhantes(consulta, Regime.NORMAL, Regime.NORMAL, "nova")

    assert len(casos) == 1
    assert casos[0]["metodo"] == "lexical"


def test_migracao_de_embeddings_json_para_blob_float32(tmp_path):
    import sqlite3
    caminho = tmp_path / "embeddings-legados.sqlite3"
    with sqlite3.connect(caminho) as db:
        db.execute("CREATE TABLE embeddings_itens (revisao_id INTEGER, numero INTEGER, modelo TEXT, vetor TEXT, PRIMARY KEY(revisao_id,numero,modelo))")
        db.execute("INSERT INTO embeddings_itens VALUES (1, 2, 'modelo-a', '[0.25, 0.75]')")

    Historico(caminho)

    with sqlite3.connect(caminho) as db:
        dimensao, blob = db.execute("SELECT dimensao, vetor FROM embeddings_itens_f32 WHERE revisao_id=1 AND numero=2").fetchone()
    import struct
    assert dimensao == 2
    assert struct.unpack("<2f", blob) == (0.25, 0.75)
