"""Memória de produto compartilhada no Turso (API HTTP do libSQL), com o histórico local como cópia."""
import json

import pytest

from revisor_fiscal.historico import Historico
from revisor_fiscal.turso import ClienteTurso, do_ambiente


class FalsoTurso:
    """Imita o endpoint /v2/pipeline guardando a tabela em memória."""

    def __init__(self, falhar: bool = False):
        self.linhas: dict[tuple[str, str], tuple] = {}
        self.pedidos: list[dict] = []
        self.falhar = falhar

    def __call__(self, url: str, corpo: bytes, cabecalhos: dict) -> bytes:
        if self.falhar:
            raise OSError("sem rede")
        pedido = json.loads(corpo)
        self.pedidos.append({"url": url, "cabecalhos": cabecalhos, **pedido})
        resultados = []
        for req in pedido["requests"]:
            if req["type"] != "execute":
                resultados.append({"type": "ok", "response": {"type": "close"}})
                continue
            sql = req["stmt"]["sql"]
            args = [a.get("value") for a in req["stmt"].get("args", [])]
            rows = []
            if sql.startswith("INSERT"):
                self.linhas[(args[0], args[1])] = tuple(args)
            elif sql.startswith("SELECT"):
                rows = [[{"type": "text", "value": v} for v in linha[:5]] for linha in self.linhas.values()]
            resultados.append({"type": "ok", "response": {"type": "execute", "result": {"cols": [], "rows": rows}}})
        return json.dumps({"results": resultados}).encode()


def test_cliente_converte_url_e_envia_token():
    falso = FalsoTurso()
    cliente = ClienteTurso("libsql://banco-org.turso.io", "tok", transporte=falso)
    cliente.executar("SELECT 1")
    assert falso.pedidos[0]["url"] == "https://banco-org.turso.io/v2/pipeline"
    assert falso.pedidos[0]["cabecalhos"]["Authorization"] == "Bearer tok"


def test_do_ambiente_exige_url_e_token(monkeypatch):
    monkeypatch.delenv("TURSO_DATABASE_URL", raising=False)
    monkeypatch.delenv("TURSO_AUTH_TOKEN", raising=False)
    assert do_ambiente() is None
    monkeypatch.setenv("TURSO_DATABASE_URL", "libsql://x.turso.io")
    assert do_ambiente() is None
    monkeypatch.setenv("TURSO_AUTH_TOKEN", "t")
    assert isinstance(do_ambiente(), ClienteTurso)


def test_decisao_vai_para_o_turso_e_volta_em_outra_maquina(tmp_path):
    falso = FalsoTurso()
    loja_a = Historico(tmp_path / "a.sqlite3", remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=falso))
    loja_a.decidir_produto("gtin:7891000100103", "cest", "confirmado", por="ana")
    loja_b = Historico(tmp_path / "b.sqlite3", remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=falso))
    decisoes = loja_b.confirmacoes_produto()
    assert decisoes["gtin:7891000100103"]["cest"]["decisao"] == "confirmado"
    assert decisoes["gtin:7891000100103"]["cest"]["por"] == "ana"


def test_sem_rede_usa_copia_local(tmp_path):
    falso = FalsoTurso()
    caminho = tmp_path / "a.sqlite3"
    Historico(caminho, remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=falso)).decidir_produto(
        "cprod:1:A", "art39", "rejeitado")
    offline = Historico(caminho, remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=FalsoTurso(falhar=True)))
    assert offline.confirmacoes_produto()["cprod:1:A"]["art39"]["decisao"] == "rejeitado"
    offline.decidir_produto("cprod:1:B", "cest", "confirmado")  # grava local mesmo sem rede
    assert "cprod:1:B" in offline.confirmacoes_produto()


def test_erro_da_api_vira_excecao():
    def responde_erro(url, corpo, cab):
        return json.dumps({"results": [{"type": "error", "error": {"message": "no such table"}}]}).encode()
    with pytest.raises(RuntimeError, match="no such table"):
        ClienteTurso("libsql://x.turso.io", "t", transporte=responde_erro).executar("SELECT * FROM nada")


def test_decisao_gravada_sem_rede_e_reenviada_quando_volta(tmp_path):
    caminho = tmp_path / "loja.sqlite3"
    fora = FalsoTurso(falhar=True)
    Historico(caminho, remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=fora)).decidir_produto(
        "gtin:7891000100103", "cest", "confirmado", por="ana")
    nuvem = FalsoTurso()
    de_volta = Historico(caminho, remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=nuvem))
    assert de_volta.sincronizar_remoto() == {"enviadas": 1, "pendentes": 0}
    assert ("gtin:7891000100103", "cest") in nuvem.linhas
    assert de_volta.sincronizar_remoto() == {"enviadas": 0, "pendentes": 0}


def test_baixar_nao_sobrescreve_decisao_local_ainda_nao_enviada(tmp_path):
    nuvem = FalsoTurso()
    nuvem.linhas[("cprod:1:A", "cest")] = ("cprod:1:A", "cest", "rejeitado", "bia", "2026-12-01", "")
    caminho = tmp_path / "loja.sqlite3"
    Historico(caminho, remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=FalsoTurso(falhar=True))
              ).decidir_produto("cprod:1:A", "cest", "confirmado", por="ana")
    nuvem_falha_no_envio = FalsoTurso(falhar=True)
    offline = Historico(caminho, remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=nuvem_falha_no_envio))
    assert offline.confirmacoes_produto()["cprod:1:A"]["cest"]["decisao"] == "confirmado"
    online = Historico(caminho, remoto=ClienteTurso("libsql://x.turso.io", "t", transporte=nuvem))
    assert online.confirmacoes_produto()["cprod:1:A"]["cest"]["decisao"] == "confirmado"
    assert nuvem.linhas[("cprod:1:A", "cest")][2] == "confirmado"
