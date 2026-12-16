"""Tabela fiscal da loja: importação, consulta, uso no DIFAL e no art. 426-A, premissas e painel."""
import json
from datetime import date
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from painel import ConfiguracaoIA, PainelHTTP
from revisor_fiscal import tabela_loja
from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.lotes_parecer import _registro_parametros
from revisor_fiscal.parametros import carregar as carregar_parametros

CSV = ("tipo;chave;aliquota_interna;carga_efetiva;st;iva_st;vigencia_inicio;vigencia_fim;observacao\n"
       "NCM;85;18;;nao;;;;eletrônicos\n"
       "NCM;8518;12;;;;;;fones\n"
       "CEST;2105700;18;;sim;40,00;2026-01-01;;fone com ST\n"
       "CEST;2105700;18;;sim;35;2025-01-01;2025-12-31;vigência antiga\n"
       "NCM;0402;18;7;nao;;;;leite em pó\n").encode()


@pytest.fixture
def tabela(tmp_path, monkeypatch):
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "tabela-fiscal-loja.json")
    tabela_loja.salvar(tabela_loja.ler_csv(CSV, "planilha do contador 12/2026"))
    yield tabela_loja.carregar()
    tabela_loja.remover()


def test_le_csv_e_resume(tabela):
    assert len(tabela["linhas"]) == 5 and tabela["fonte"] == "planilha do contador 12/2026"
    resumo = tabela_loja.resumo(tabela)
    assert (resumo["ncm"], resumo["cest"], resumo["com_st"], resumo["com_iva"]) == (3, 2, 2, 2)
    assert len(resumo["sha256"]) == 64


@pytest.mark.parametrize("csv,mensagem", [
    (b"", "CSV de até"),
    (b"a;b\n1;2\n", "Cabeçalho"),
    (b"tipo;chave;aliquota_interna\nXYZ;85;18\n", "tipo deve ser"),
    (b"tipo;chave;aliquota_interna\nCEST;123;18\n", "chave CEST"),
    (b"tipo;chave;aliquota_interna\nNCM;85;\n", "obrigatória"),
    (b"tipo;chave;aliquota_interna\nNCM;85;50\n", "fora do intervalo"),
    (b"tipo;chave;aliquota_interna;st\nNCM;85;18;talvez\n", "st deve ser"),
    (b"tipo;chave;aliquota_interna;st;iva_st\nNCM;85;18;nao;30\n", "fora da ST"),
    (b"tipo;chave;aliquota_interna;vigencia_inicio\nNCM;85;18;01/01/2026\n", "AAAA-MM-DD"),
    (b"tipo;chave;aliquota_interna\nNCM;85;18\nNCM;85;12\n", "repetido"),
    (b"tipo;chave;aliquota_interna\n", "não tem linhas"),
])
def test_rejeita_csv_invalido(csv, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        tabela_loja.ler_csv(csv, "fonte")
    with pytest.raises(ValueError, match="fonte"):
        tabela_loja.ler_csv(CSV, " ")


def test_consulta_cest_tem_precedencia_e_respeita_vigencia(tabela):
    cest = tabela_loja.consultar("85183000", "2105700", date(2026, 11, 20))
    assert (cest["tipo"], cest["iva_st"]) == ("CEST", "40.00")
    assert tabela_loja.consultar("85183000", "2105700", date(2025, 6, 1))["iva_st"] == "35.00"
    ncm = tabela_loja.consultar("85183000", None, date(2026, 11, 20))
    assert (ncm["chave"], ncm["aliquota_interna"]) == ("8518", "12.00")
    assert tabela_loja.consultar("85171231", None)["chave"] == "85"
    assert tabela_loja.consultar("22030000", None) is None
    assert "planilha do contador" in ncm["referencia"]


def _dados(finalidade, uf="MG", **item):
    base = {"numero": 1, "descricao": "FONE", "ncm": "85183000", "cest": "2105700", "cfop": "6102", "cst": "00",
            "origem": "0", "aliquota": "12.00", "v_prod": "1000.00", "base_icms": "1000.00", "valor_icms": "120.00",
            "q_com": "1", "u_com": "PC"}
    return {"status": "revisada", "uf_emitente": uf, "uf_destinatario": "SP", "finalidade_compra": finalidade,
            "regime_destinatario": "lucro_real", "emissao": "2026-11-20T10:00:00-03:00", "itens": [{**base, **item}]}


def test_entrada_usa_tabela_no_426a_e_no_difal(tabela):
    orientacao = orientar_entrada(_dados("revenda"))
    item = orientacao["itens"][0]
    assert item["st_entrada"]["ia"] == "150.43" and item["st_entrada"]["iva_utilizado"] == "50.24"
    assert "Tabela da loja indica ST em SP" in item["st_entrada"]["texto"] and item["cfop_entrada"] == "2.403"
    assert item["tabela_loja"]["chave"] == "2105700" and orientacao["tabela_loja"]["linhas"] == 5
    difal = orientar_entrada(_dados("uso_consumo", cest=None))["itens"][0]["difal"]
    assert difal["difal"] == "0.00" and "pela tabela da loja" in difal["texto"]
    fora = orientar_entrada(_dados("revenda", ncm="85171231", cest="2105800"))["itens"][0]
    assert fora["st_entrada"] is None and any("fora da ST em SP" in d for d in fora["detalhes"])
    assert fora["cfop_entrada"] == "2.102"
    interna = orientar_entrada(_dados("revenda", uf="SP", cfop="5102", aliquota="18.00"))["itens"][0]
    assert any("fornecedor paulista não reteve" in d for d in interna["detalhes"])


def test_sem_tabela_cest_nao_gera_orientacao_de_recolhimento(tmp_path, monkeypatch):
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "ausente.json")
    item = orientar_entrada(_dados("revenda", ncm="40111000", cest="0100100"))["itens"][0]
    assert item["st_entrada"] is None
    assert item["cfop_entrada"] == "2.102"
    assert any("Enquadramento em ST a confirmar" in texto for texto in item["detalhes"])
    assert all("GARE" not in texto for texto in item["detalhes"])
    assert item["tabela_loja"] is None
    sem = _registro_parametros(carregar_parametros())
    assert "tabela_loja" not in sem


def test_premissas_do_parecer_registram_a_tabela(tabela, tmp_path, monkeypatch):
    com = _registro_parametros(carregar_parametros())
    assert com["tabela_loja"]["sha256"] == tabela["sha256"]
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "ausente.json")
    assert _registro_parametros(carregar_parametros())["sha256"] != com["sha256"]


def test_endpoint_importa_consulta_e_remove(tmp_path, monkeypatch):
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "tabela-fiscal-loja.json")
    handler = partial(PainelHTTP, configuracao=ConfiguracaoIA(), demonstracao=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=3)

        def chamar(metodo, corpo=None):
            cliente.request(metodo, "/api/tabela-loja", corpo, {"Content-Type": "application/json"} if corpo else {})
            resposta = cliente.getresponse()
            return resposta.status, json.loads(resposta.read())
        try:
            status, dados = chamar("GET")
            assert status == 200 and dados["tabela"] is None and dados["modelo"].startswith("tipo;chave")
            status, dados = chamar("POST", json.dumps({"fonte": "Bluesoft", "csv": CSV.decode()}))
            assert status == 200 and dados["tabela"]["linhas"] == 5
            assert chamar("GET")[1]["tabela"]["fonte"] == "Bluesoft"
            status, dados = chamar("POST", json.dumps({"fonte": "x", "csv": "tipo;chave\n"}))
            assert status == 400 and "Cabeçalho" in dados["mensagem"]
            assert chamar("POST", json.dumps({"remover": True}))[1]["tabela"] is None
            assert chamar("GET")[1]["tabela"] is None
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()


def test_linha_de_comando_usa_tabela_em_memoria(tmp_path, capsys):
    from main import main
    arquivo = tmp_path / "tabela.csv"
    arquivo.write_bytes(CSV)
    try:
        assert main(["--real", "--xml", "exemplo.xml", "--finalidade", "revenda", "--tabela-loja", str(arquivo),
                     "--fonte-tabela-loja", "contador"]) in (0, 1)
        saida = json.loads(capsys.readouterr().out)
        assert saida["orientacao_entrada"]["tabela_loja"]["fonte"] == "contador"
    finally:
        tabela_loja.usar(None)


def test_limites_citam_a_alicota_conforme_haja_tabela(tabela, tmp_path, monkeypatch):
    assert "alíquota interna da tabela da loja" in orientar_entrada(_dados("revenda"))["limites"]
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "ausente.json")
    assert "presumida de 18%" in orientar_entrada(_dados("revenda"))["limites"]
