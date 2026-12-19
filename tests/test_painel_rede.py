"""Modo de rede (Radmin VPN): painel em um IP da rede privada, com a mesma senha e sessão do modo Render."""
import json
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from painel import PainelHTTP, _TentativasRender, configurar_rede

HOST = "26.1.2.3:8771"


def test_configurar_rede_valida_ip_e_senha():
    assert configurar_rede("26.1.2.3", 8771, "senha-forte-1") == ("26.1.2.3", "26.1.2.3:8771")
    with pytest.raises(ValueError, match="IP"):
        configurar_rede("radmin.local", 8771, "senha-forte-1")
    with pytest.raises(ValueError, match="IP"):
        configurar_rede("0.0.0.0", 8771, "senha-forte-1")
    with pytest.raises(ValueError, match="REVISOR_SENHA_REDE"):
        configurar_rede("26.1.2.3", 8771, "curta")


def test_rede_exige_senha_e_aceita_http(monkeypatch):
    monkeypatch.setattr(PainelHTTP, "tentativas_render", _TentativasRender())
    handler = partial(PainelHTTP, host_render=HOST, senha_render="senha-forte-1", esquema_render="http")
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=3)
        try:
            cliente.request("GET", "/api/historico", headers={"Host": "outro:8771"})
            resposta = cliente.getresponse(); resposta.read()
            assert resposta.status == 403

            headers = {"Host": HOST}
            cliente.request("GET", "/api/historico", headers=headers)
            resposta = cliente.getresponse(); resposta.read()
            assert resposta.status == 401

            post = {**headers, "Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://{HOST}"}
            cliente.request("POST", "/login", "senha=senha-forte-1&destino=%2F", headers=post)
            resposta = cliente.getresponse(); resposta.read()
            assert resposta.status == 303
            cookie = resposta.getheader("Set-Cookie")
            assert "HttpOnly" in cookie and "Secure" not in cookie  # HTTP na VPN: Secure impediria o cookie

            cliente.request("GET", "/api/historico", headers={**headers, "Cookie": cookie.split(";", 1)[0]})
            resposta = cliente.getresponse()
            assert resposta.status == 200 and "revisoes" in json.loads(resposta.read())

            cliente.request("POST", "/login", "senha=senha-forte-1", headers={**post, "Origin": f"https://{HOST}"})
            resposta = cliente.getresponse(); resposta.read()
            assert resposta.status == 403
        finally:
            cliente.close()
            servidor.shutdown()
