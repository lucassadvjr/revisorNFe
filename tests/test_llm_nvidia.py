"""Provedor NVIDIA (integrate.api.nvidia.com, API Chat Completions) para pareceres e instruções livres."""
import json
from pathlib import Path

import pytest

from revisor_fiscal import llm_analyzer
from revisor_fiscal.llm_analyzer import ParecerIndisponivel

RAIZ = Path(__file__).resolve().parents[1]


def _fake(monkeypatch, status=200, conteudo='{"ok": true}', finish="stop"):
    chamadas = []

    class Resposta:
        def __init__(self):
            self.status = status

        def read(self, *_):
            return json.dumps({"choices": [{"finish_reason": finish,
                                            "message": {"content": conteudo, "reasoning_content": "pensando"}}]}).encode()

    class Conexao:
        def __init__(self, host, timeout=None):
            chamadas.append({"host": host})

        def request(self, metodo, caminho, corpo, cabecalhos):
            chamadas[-1].update(metodo=metodo, caminho=caminho, corpo=json.loads(corpo), cabecalhos=cabecalhos)

        def getresponse(self):
            return Resposta()

        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPSConnection", Conexao)
    return chamadas


def test_envia_ao_endpoint_da_nvidia_com_modelo_e_raciocinio(monkeypatch):
    chamadas = _fake(monkeypatch)
    cliente = llm_analyzer.AnalisadorNvidia("nvapi-teste")
    assert cliente.completar("sistema", "usuario", {"type": "object"}) == '{"ok": true}'
    [c] = chamadas
    assert c["host"] == "integrate.api.nvidia.com" and c["caminho"] == "/v1/chat/completions"
    assert c["cabecalhos"]["Authorization"] == "Bearer nvapi-teste"
    assert c["corpo"]["model"] == "qwen/qwen4-35b-a3b" and c["corpo"]["stream"] is False
    assert c["corpo"]["chat_template_kwargs"] == {"enable_thinking": True}
    assert c["corpo"]["max_tokens"] >= 4096


def test_remove_bloco_de_raciocinio_do_conteudo(monkeypatch):
    _fake(monkeypatch, conteudo='<think>17*23...</think>\n{"ok": true}')
    assert llm_analyzer.AnalisadorNvidia("nvapi-teste").completar("s", "u", {}) == '{"ok": true}'


def test_raciocinio_pode_ser_desligado(monkeypatch):
    chamadas = _fake(monkeypatch)
    monkeypatch.setenv("NVIDIA_THINKING", "0")
    llm_analyzer.AnalisadorNvidia("nvapi-teste", "meta/llama-3.3-70b-instruct").completar("s", "u", {})
    assert chamadas[0]["corpo"]["chat_template_kwargs"] == {"enable_thinking": False}
    assert chamadas[0]["corpo"]["model"] == "meta/llama-3.3-70b-instruct"


def test_chave_recusada_cita_a_variavel(monkeypatch):
    _fake(monkeypatch, status=401)
    with pytest.raises(ParecerIndisponivel, match="NVIDIA_API_KEY"):
        llm_analyzer.AnalisadorNvidia("nvapi-teste").completar("s", "u", {})


@pytest.mark.parametrize("chave", ["", "com espaço"])
def test_recusa_chave_invalida(chave):
    with pytest.raises(ValueError, match="NVIDIA"):
        llm_analyzer.AnalisadorNvidia(chave)


def test_painel_oferece_o_provedor():
    import painel
    assert "nvidia" in painel.PROVEDORES_EXTERNOS
    html = (RAIZ / "web" / "index.html").read_text(encoding="utf-8")
    assert '<option value="nvidia">' in html


def test_painel_monta_nvidia_pela_variavel(monkeypatch):
    import painel
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-ambiente")
    analisador = painel._analisador_externo("nvidia")
    assert isinstance(analisador, llm_analyzer.AnalisadorNvidia) and analisador.modelo == "qwen/qwen4-35b-a3b"
