"""RAG de legislação no Qdrant: ingestão, cliente REST, recuperador e integração no painel (tudo simulado)."""
import json
import threading
from dataclasses import replace
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

import painel
from revisor_fiscal import embeddings
from revisor_fiscal.embeddings import EmbeddingsGemini, EmbeddingsIndisponiveis
from revisor_fiscal.llm_analyzer import AnalisadorGemini, AnalisadorOllama
from revisor_fiscal.models import Item, Nota
from revisor_fiscal.rag.ingestao import Trecho, dividir_por_artigo, ingerir, ler_corpus, main
from revisor_fiscal.rag.qdrant import ClienteQdrant, QdrantIndisponivel
from revisor_fiscal.rag.recuperador import RecuperadorLegislacao, consulta_do_item

META = {"prefixo": "RICMS-SP", "titulo": "RICMS/SP", "url": "https://legislacao.fazenda.sp.gov.br/ricms",
        "inicio": "2000-12-01", "fim": None, "uf_destinatario": "SP"}


class VetorizadorFalso:
    modelo = "falso-1"

    def __init__(self):
        self.chamadas = []

    def gerar(self, textos, tarefa="RETRIEVAL_DOCUMENT"):
        self.chamadas.append((list(textos), tarefa))
        return [[1.0, float(i)] for i, _ in enumerate(textos)]


def _item(numero, descricao="AGUA MINERAL 500ML", ncm="22011000", cest="0300400"):
    return Item(numero=numero, descricao=descricao, ncm=ncm, cest=cest, cst="60", csosn=None, cbenef=None,
                cfop="5405")


def _nota(*itens, emissao=date(2026, 12, 1)):
    return Nota(modelo="55", uf_emitente="SP", uf_destinatario="SP", destinatario_empresa=True,
                emissao=emissao, crt="3", itens=itens or (_item(1),), cnpj_emitente="11222333000181")


def test_divide_texto_legal_por_artigo():
    texto = "Preâmbulo\nArtigo 313-A - Sujeito passivo...\n§ 1º - Parágrafo.\nArt. 314. Outro artigo.\n"
    trechos = dividir_por_artigo(texto, META)
    assert [t.codigo for t in trechos] == ["RICMS-SP-art313-A", "RICMS-SP-art314"]
    assert "§ 1º" in trechos[0].texto and "Preâmbulo" not in trechos[0].texto
    assert trechos[0].dispositivo == "RICMS/SP, art. 313-A"
    com_sufixo = dividir_por_artigo("Artigo 313-Z20 - Eletrônicos.\nArt. 313-AA. Outro.", META)
    assert [t.codigo for t in com_sufixo] == ["RICMS-SP-art313-Z20", "RICMS-SP-art313-AA"]


def test_artigo_longo_vira_partes_numeradas():
    trechos = dividir_por_artigo("Artigo 1 - " + "x" * 9000, META)
    assert [t.codigo for t in trechos] == ["RICMS-SP-art1-p1", "RICMS-SP-art1-p2", "RICMS-SP-art1-p3"]
    linhas = "Artigo 2 - Caput\n" + "\n".join(f"{i} - inciso " + "y" * 90 for i in range(80))
    partes = dividir_por_artigo(linhas, META)
    assert len(partes) == 3 and all(len(t.texto) <= 4100 for t in partes)
    assert partes[1].texto.startswith("[RICMS/SP, art. 2, continuação]\n") and " - inciso " in partes[1].texto.split("\n")[1]


def test_corpus_le_json_e_txt_e_recusa_duplicados_e_http(tmp_path):
    (tmp_path / "ricms.txt").write_text("Artigo 1 - Texto.", encoding="utf-8")
    (tmp_path / "ricms.meta.json").write_text(json.dumps(META), encoding="utf-8")
    pronto = {"codigo": "CONV-142-cl8", "dispositivo": "Conv. ICMS 142/2018, cl. 8ª", "texto": "MVA...",
              "url": "https://www.confaz.fazenda.gov.br/x", "inicio": "2019-01-01", "fim": None,
              "uf_destinatario": "*"}
    (tmp_path / "conv.json").write_text(json.dumps([pronto]), encoding="utf-8")
    assert {t.codigo for t in ler_corpus(tmp_path)} == {"RICMS-SP-art1", "CONV-142-cl8"}

    (tmp_path / "dup.json").write_text(json.dumps([pronto]), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicados"):
        ler_corpus(tmp_path)
    (tmp_path / "dup.json").write_text(json.dumps([{**pronto, "codigo": "Y", "url": "http://x"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="HTTPS"):
        ler_corpus(tmp_path)


def test_txt_sem_metadados_e_recusado(tmp_path):
    (tmp_path / "solto.txt").write_text("Artigo 1 - x", encoding="utf-8")
    with pytest.raises(ValueError, match="meta.json"):
        ler_corpus(tmp_path)


def test_ingestao_grava_colecao_versionada_e_nao_troca_alias():
    class Cliente:
        def __init__(self):
            self.log = []

        def listar_colecoes(self):
            return set()

        def contar_pontos(self, nome):
            return len(self.log[1][2])

        def criar_colecao(self, nome, dimensao):
            self.log.append(("criar", nome, dimensao))

        def gravar(self, nome, pontos):
            self.log.append(("gravar", nome, pontos))

        def apontar_alias(self, alias, colecao):
            self.log.append(("alias", alias, colecao))

    cliente, vetorizador = Cliente(), VetorizadorFalso()
    trechos = dividir_por_artigo("Artigo 1 - A.\nArtigo 2 - B.", {**META, "fim": "2030-12-31"})
    assert ingerir(trechos, cliente, vetorizador, 3) == "legislacao_v3"
    assert cliente.log[0] == ("criar", "legislacao_v3", 2)
    pontos = cliente.log[1][2]
    assert pontos[0]["payload"]["modelo_embeddings"] == "falso-1"
    assert pontos[0]["payload"]["fim_dia"] == date(2030, 12, 31).toordinal()
    assert pontos[0]["id"] != pontos[1]["id"]
    assert len(cliente.log) == 2
    assert vetorizador.chamadas[0][1] == "RETRIEVAL_DOCUMENT"


def test_cli_valida_sem_enviar_e_exige_variaveis(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.txt").write_text("Artigo 1 - x", encoding="utf-8")
    (tmp_path / "a.meta.json").write_text(json.dumps(META), encoding="utf-8")
    assert main(["--pasta", str(tmp_path), "--versao", "1", "--validar"]) == 0
    assert "1 trechos válidos" in capsys.readouterr().out
    for variavel in ("QDRANT_URL", "QDRANT_CHAVE_ESCRITA", "GEMINI_API_KEY"):
        monkeypatch.delenv(variavel, raising=False)
    with pytest.raises(SystemExit):
        main(["--pasta", str(tmp_path), "--versao", "1"])
    assert "QDRANT_CHAVE_ESCRITA" in capsys.readouterr().err


@pytest.fixture
def qdrant_local():
    """Servidor HTTP local que imita os endpoints usados do Qdrant."""
    pedidos = []

    class Manipulador(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _responder(self, status, corpo):
            dados = json.dumps(corpo).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def do_GET(self):
            pedidos.append(("GET", self.path, None, self.headers.get("api-key")))
            self._responder(200, {"result": {"aliases": [{"alias_name": "legislacao"}]}})

        def _corpo(self):
            return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

        def do_POST(self):
            corpo = self._corpo()
            pedidos.append(("POST", self.path, corpo, self.headers.get("api-key")))
            if self.headers.get("api-key") != "leitura":
                return self._responder(403, {})
            if self.path.endswith("/points/query/batch"):
                return self._responder(200, {"result": [
                    {"points": [{"id": "x", "score": 0.8, "payload": {"codigo": "A"}}]} for _ in corpo["searches"]]})
            self._responder(200, {"result": True})

        do_PUT = do_POST

    servidor = HTTPServer(("127.0.0.1", 0), Manipulador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_port}", pedidos
    servidor.shutdown()


def test_cliente_rest_busca_em_lote_e_envia_chave(qdrant_local):
    url, pedidos = qdrant_local
    cliente = ClienteQdrant(url, "leitura")
    resultado = cliente.buscar_lote("legislacao", [{"query": [1, 0], "limit": 2}, {"query": [0, 1], "limit": 2}])
    assert [r[0]["payload"]["codigo"] for r in resultado] == ["A", "A"]
    assert pedidos[-1][1] == "/collections/legislacao/points/query/batch"
    assert pedidos[-1][2]["searches"][0]["with_payload"] is True


def test_cliente_rest_troca_alias_existente(qdrant_local):
    url, pedidos = qdrant_local
    ClienteQdrant(url, "leitura").apontar_alias("legislacao", "legislacao_v2")
    acoes = pedidos[-1][2]["actions"]
    assert acoes == [{"delete_alias": {"alias_name": "legislacao"}},
                     {"create_alias": {"collection_name": "legislacao_v2", "alias_name": "legislacao"}}]


def test_cliente_rest_chave_recusada_e_servidor_fora(qdrant_local):
    url, _ = qdrant_local
    with pytest.raises(QdrantIndisponivel, match="chave"):
        ClienteQdrant(url, "errada").buscar_lote("legislacao", [{"query": [1]}])
    with pytest.raises(QdrantIndisponivel):
        ClienteQdrant("http://127.0.0.1:9", "leitura", timeout=1).buscar_lote("legislacao", [{"query": [1]}])


def test_cliente_rest_exige_https_fora_da_maquina():
    with pytest.raises(ValueError, match="HTTPS"):
        ClienteQdrant("http://cluster.cloud.qdrant.io:6333", "k")
    ClienteQdrant("https://cluster.cloud.qdrant.io:6333", "k")


class ClienteBusca:
    def __init__(self, resultados):
        self.resultados = resultados
        self.consultas = None

    def buscar_lote(self, colecao, consultas):
        self.consultas = (colecao, consultas)
        return self.resultados


def _ponto(codigo, score, **extra):
    return {"id": codigo, "score": score, "payload": {
        "codigo": codigo, "dispositivo": f"Disp {codigo}", "url": "https://x.gov.br", "texto": "T" * 5000,
        "inicio": "2020-01-01", "fim": None, "uf_destinatario": "SP", **extra}}


def test_recuperador_filtra_por_uf_vigencia_e_modelo_e_agrupa_por_trecho():
    nota = _nota(_item(1), _item(2, "CERVEJA LATA", "22030000", None))
    cliente = ClienteBusca([[_ponto("A", 0.9), _ponto("B", 0.7)], [_ponto("A", 0.6), _ponto("BASE", 0.95)]])
    vetorizador = VetorizadorFalso()
    fontes = RecuperadorLegislacao(cliente, vetorizador).buscar(nota, {"BASE"})

    assert [f["codigo"] for f in fontes] == ["A", "B"]
    a = fontes[0]
    assert a["itens"] == [1, 2] and a["similaridade"] == 0.9 and a["origem"] == "rag"
    # A02: fim aberto sem consulta posterior à emissão leva o aviso de vigência não comprovada à frente do resumo.
    assert len(a["resumo"]) < 1500 and "Trecho recuperado" in a["resumo"]
    assert a["aviso_vigencia"].startswith("Vigência não comprovada")
    colecao, consultas = cliente.consultas
    assert colecao == "legislacao" and len(consultas) == 2
    filtro = consultas[0]["filter"]["must"]
    dia = date(2026, 12, 1).toordinal()
    assert {"key": "uf_destinatario", "match": {"any": ["SP", "*"]}} in filtro
    assert {"key": "modelo_embeddings", "match": {"value": "falso-1"}} in filtro
    assert {"key": "inicio_dia", "range": {"lte": dia}} in filtro
    assert {"key": "fim_dia", "range": {"gte": dia}} in filtro
    assert vetorizador.chamadas[0][1] == "RETRIEVAL_QUERY"


def test_consulta_leva_so_dados_do_produto():
    consulta = consulta_do_item(_item(1))
    assert consulta == "AGUA MINERAL 500ML | NCM 22011000 | CEST 0300400 | CFOP 5405 | CST 60"
    assert "11222333000181" not in consulta


def test_recuperador_sem_emissao_nao_consulta():
    cliente = ClienteBusca([])
    assert RecuperadorLegislacao(cliente, VetorizadorFalso()).buscar(_nota(emissao=None)) == []
    assert cliente.consultas is None


def test_embeddings_gemini_lote_tarefa_e_validacao(monkeypatch):
    enviados = []

    class Conexao:
        def __init__(self, host, timeout):
            assert host == "generativelanguage.googleapis.com"

        def request(self, metodo, rota, corpo, cabecalhos):
            assert rota == "/v1beta/models/gemini-embedding-001:batchEmbedContents"
            assert cabecalhos["x-goog-api-key"] == "chave"
            enviados.append(json.loads(corpo))

        def getresponse(self):
            return self

        status = 200

        def read(self, _):
            n = len(enviados[-1]["requests"])
            return json.dumps({"embeddings": [{"values": [1.0, 0.0, 0.0]}] * n}).encode()

        def close(self):
            pass

    monkeypatch.setattr(embeddings, "HTTPSConnection", Conexao)
    vetores = EmbeddingsGemini("chave", dimensao=3).gerar(["a"] * 150, "RETRIEVAL_QUERY")
    assert len(vetores) == 150 and [len(e["requests"]) for e in enviados] == [100, 50]
    assert enviados[0]["requests"][0]["taskType"] == "RETRIEVAL_QUERY"
    assert enviados[0]["requests"][0]["outputDimensionality"] == 3
    with pytest.raises(EmbeddingsIndisponiveis, match="inválidos"):
        EmbeddingsGemini("chave", dimensao=4).gerar(["a"])


def test_painel_so_ativa_rag_com_variaveis_e_gemini(monkeypatch):
    monkeypatch.delenv("QDRANT_URL", raising=False)
    monkeypatch.delenv("QDRANT_CHAVE_LEITURA", raising=False)
    gemini = AnalisadorGemini("chave")
    assert painel._recuperador_legislacao(gemini) is None
    monkeypatch.setenv("QDRANT_URL", "https://c.cloud.qdrant.io:6333")
    monkeypatch.setenv("QDRANT_CHAVE_LEITURA", "leitura")
    assert painel._recuperador_legislacao(None) is None
    assert painel._recuperador_legislacao(AnalisadorOllama("m")) is None
    recuperador = painel._recuperador_legislacao(gemini)
    assert recuperador.vetorizador._chave == "chave"
    monkeypatch.setenv("QDRANT_URL", "http://c.cloud.qdrant.io")
    assert painel._recuperador_legislacao(gemini) is None


def test_parecer_aceita_citar_trecho_rag_e_recusa_codigo_inventado():
    from revisor_fiscal.llm_analyzer import ParecerInconsistente, _ler_parecer
    dados = {"itens": [{"numero": 1}], "fontes_legais": [
        {"codigo": "RICMS-SP-art313-A", "itens": [1], "origem": "rag"}]}
    texto, citadas = _ler_parecer(json.dumps({"parecer": "Ver art. 313-A.", "fontes_citadas": ["RICMS-SP-art313-A"]}), dados)
    assert citadas == ["RICMS-SP-art313-A"]
    with pytest.raises(ParecerInconsistente):
        _ler_parecer(json.dumps({"parecer": "x", "fontes_citadas": ["RICMS-SP-art999"]}), dados)


@pytest.mark.parametrize("falha", [False, True])
def test_revisao_no_painel_soma_trechos_ou_avisa_sem_travar(tmp_path, monkeypatch, falha):
    from functools import partial
    from http.client import HTTPConnection
    from http.server import ThreadingHTTPServer
    from threading import Thread
    from revisor_fiscal.historico import Historico

    class Recuperador:
        def buscar(self, nota, presentes):
            if falha:
                raise QdrantIndisponivel("O Qdrant não respondeu a tempo.")
            return [{"codigo": "RICMS-SP-art1", "dispositivo": "RICMS/SP, art. 1", "url": "https://x.gov.br",
                     "resumo": "Trecho", "itens": [1], "origem": "rag", "geral": False}]

    monkeypatch.setattr(painel, "_recuperador_legislacao", lambda analisador: Recuperador())
    handler = partial(painel.PainelHTTP, historico=Historico(tmp_path / "r.sqlite3"), demonstracao=False)
    xml = (Path(__file__).parent / "fixtures" / "predbc_invertido.xml").read_bytes()
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        Thread(target=servidor.serve_forever, daemon=True).start()
        conexao = HTTPConnection("127.0.0.1", servidor.server_port, timeout=10)
        conexao.request("POST", "/api/revisar?emitente=auto&destinatario=lucro_real", xml,
                        {"Content-Type": "application/xml"})
        resposta = conexao.getresponse()
        corpo = json.loads(resposta.read())
        servidor.shutdown()
    assert resposta.status == 200, corpo
    if falha:
        assert "Qdrant" in corpo["aviso_rag"]
        assert not any(f.get("origem") == "rag" for f in corpo.get("fontes_legais", []))
    else:
        assert any(f["codigo"] == "RICMS-SP-art1" for f in corpo["fontes_legais"])


def test_vinculo_cbenef_usa_o_dispositivo_da_tabela_oficial():
    from revisor_fiscal.rag.vincular_cbenef import artigo_do_dispositivo, vincular
    assert artigo_do_dispositivo("Artigo 071 do Anexo II do RICMS, § 1º") == "RICMS-SP-AnexoII-art71"
    assert artigo_do_dispositivo("Artigo 313-Z20 do RICMS") == "RICMS-SP-art313-Z20"
    assert artigo_do_dispositivo("Artigo 7º, I do RICMS") == "RICMS-SP-art7"
    assert artigo_do_dispositivo("Decreto 65.255/2020") == "Decreto-SP-65255-2020-art1"  # liga só se estiver no corpus
    anexo = dividir_por_artigo("Artigo 9º (BANCO DE ALIMENTOS) - Saída...",
                               {**META, "prefixo": "RICMS-SP-AnexoI", "titulo": "RICMS/SP, Anexo I"})
    corpo = dividir_por_artigo("Artigo 313-Z20 - Eletrônicos " + "z" * 5000, META)
    codigos = {
        "SP010090": {"descricao_abreviada": "Isenção · BANCO DE ALIMENTOS", "dispositivo": "Artigo 009 do Anexo I do RICMS"},
        "SP053132": {"descricao_abreviada": "Diferimento · X", "dispositivo": "Artigo 313-Z20 do RICMS"},
        "SP070010": {"descricao_abreviada": "Não incidência · Y", "dispositivo": "Artigo 7º, I do RICMS"},
        "SP040100": {"descricao_abreviada": "Receita bruta", "dispositivo": "Decreto 1/2000"},
    }
    fontes, sem_vinculo = vincular(codigos, anexo + corpo)
    assert {f["cbenef"]: f["dispositivo"] for f in fontes} == {
        "SP010090": "RICMS/SP, Anexo I, art. 9 — cBenef SP010090",
        "SP053132": "RICMS/SP, art. 313-Z20 — cBenef SP053132"}
    assert sem_vinculo == ["SP040100", "SP070010"]


def test_arquivo_de_vinculos_cbenef_esta_atualizado_e_importa(tmp_path):
    from revisor_fiscal.base_legal import BaseLegal
    from revisor_fiscal.rag.vincular_cbenef import main as gerar
    raiz = Path(__file__).resolve().parents[1]
    gerar(["--saida", str(tmp_path / "v.json")])
    assert (tmp_path / "v.json").read_text(encoding="utf-8") == (raiz / "base-legal-cbenef-sp.json").read_text(encoding="utf-8")
    base = BaseLegal(tmp_path / "b.sqlite3")
    base.importar(raiz / "base-legal-cbenef-sp.json")
    item = _item(1)
    nota = replace(_nota(replace(item, cbenef="SP020030")), uf_emitente="SP")
    codigos = {f["codigo"] for f in base.buscar(nota)}
    assert "cbenef-SP020030" in codigos and "cbenef-SP020390" not in codigos


def test_nota_minima_depende_do_modelo_de_embeddings():
    """nemotron (NVIDIA) dá similaridades mais baixas que o Gemini: trecho certo ~0,45, relacionados 0,23–0,34."""
    from revisor_fiscal.rag.recuperador import nota_minima
    assert nota_minima("gemini-embedding-001") == 0.55
    assert nota_minima("nvidia/nemotron-3.5-embed-1b") == 0.37
