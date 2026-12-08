"""Cenários de conclusão sugeridos pela IA: contexto, esquema, validação, reserva, parecer e painel."""
import json
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from painel import ConfiguracaoIA, PainelHTTP
from revisor_fiscal import llm_analyzer
from revisor_fiscal.cenarios import formato, ler_cenarios, montar_contexto, sugerir_cenarios
from revisor_fiscal.llm_analyzer import (AnalisadorComReserva, FalhaTemporaria, ParecerInconsistente,
                                         _ler_parecer)

OPCOES = ["A ficha confirma a descrição prevista no inciso.", "A descrição da ficha difere da prevista no inciso.",
          "Ainda não tenho documentação suficiente."]
PEDIDO = {
    "alertas": [{"texto": "Art. 39: confira a ficha do produto.", "opcoes": OPCOES, "itens": [2, 3]}],
    "itens": [{"numero": 2, "descricao": "FIGO SECO", "ncm": "08042020", "v_prod": "1060.00", "segredo": "x"},
              {"numero": 3, "descricao": "UVA PASSA", "ncm": "08062000", "v_prod": "5175.00"},
              {"numero": 9, "descricao": "FORA", "v_prod": "1.00"}],
    "nota": {"uf_emitente": "SP", "regime_destinatario": "lucro_real", "campo_estranho": 1},
    "decisoes": {"Item 1: outro": "correto"},
}


def _cenario(**campos):
    base = {"premissa": "A ficha descreve fruta seca sem adição de açúcar", "decisao": "correto",
            "fundamento": OPCOES[0], "conclusao": "O benefício do art. 39 se aplica.",
            "entrada": "Sem crédito de PIS/COFINS (CST 06).", "confirmar": "Ficha técnica do produto.",
            "sustentacao": "hipótese sem evidência"}
    return {**base, **campos}


def _resposta(*cenarios, alerta="A1"):
    return json.dumps({"respostas": [{"alerta": alerta, "cenarios": list(cenarios),
                                      "dados_faltantes": ["Ficha técnica do fabricante"]}]})


def test_contexto_filtra_campos_e_itens_e_valida_tamanhos():
    contexto = montar_contexto(PEDIDO)
    assert [i["numero"] for i in contexto["itens"]] == [2, 3] and "segredo" not in contexto["itens"][0]
    assert contexto["nota"] == {"uf_emitente": "SP", "regime_destinatario": "lucro_real"}
    assert contexto["alertas"][0]["id"] == "A1" and contexto["decisoes_ja_registradas"]
    por_texto = montar_contexto({**PEDIDO, "alertas": [{"texto": "Item 9: x", "opcoes": []}]})
    assert [i["numero"] for i in por_texto["itens"]] == [9]
    for invalido in ({}, {"alertas": []}, {"alertas": [{"texto": ""}]}, {"alertas": [{"texto": "a", "opcoes": [1]}]},
                     {"alertas": [{"texto": "a", "itens": ["2"]}]}, {"alertas": [{"texto": "a"}] * 21}):
        with pytest.raises(ValueError):
            montar_contexto(invalido)


def test_esquema_restringe_decisao_fundamento_e_quantidade():
    esquema = formato(montar_contexto(PEDIDO))
    alerta = esquema["properties"]["respostas"]["items"]
    cenario = alerta["properties"]["cenarios"]
    assert cenario["maxItems"] == 3 and cenario["minItems"] == 1
    assert cenario["items"]["properties"]["decisao"]["enum"] == ["correto", "divergente", "pendente"]
    assert set(cenario["items"]["properties"]["fundamento"]["enum"]) == {*OPCOES, ""}
    assert alerta["properties"]["alerta"]["enum"] == ["A1"]


def test_le_ate_tres_cenarios_e_limpa_fundamento_fora_das_opcoes():
    contexto = montar_contexto(PEDIDO)
    texto = _resposta(_cenario(), _cenario(premissa="A ficha indica açúcar adicionado", decisao="divergente",
                                            fundamento="inventado"),
                      _cenario(premissa="Sem ficha disponível", decisao="pendente", fundamento=OPCOES[2]))
    lido = ler_cenarios(texto, contexto)["Art. 39: confira a ficha do produto."]
    assert [c["decisao"] for c in lido["cenarios"]] == ["correto", "divergente", "pendente"]
    assert lido["cenarios"][1]["fundamento"] == "" and lido["dados_faltantes"] == ["Ficha técnica do fabricante"]


@pytest.mark.parametrize("texto,mensagem", [
    ("não é json", "formato esperado"),
    (_resposta(_cenario(), alerta="A9"), "desconhecido"),
    (_resposta(*[_cenario(premissa=f"p{i}") for i in range(4)]), "1 a 3"),
    (_resposta(), "1 a 3"),
    (_resposta(_cenario(decisao="talvez")), "decisão"),
    (_resposta(_cenario(confirmar="")), "confirmação"),
    (_resposta(_cenario(), _cenario()), "equivalentes"),
    (_resposta(_cenario(conclusao="Carga de 7,25% sobre R$ 999,99.")), "valores ausentes"),
    (json.dumps({"respostas": []}), "nenhum alerta"),
])
def test_rejeita_resposta_inconsistente(texto, mensagem):
    with pytest.raises(ParecerInconsistente, match=mensagem):
        ler_cenarios(texto, montar_contexto(PEDIDO))


def test_valores_presentes_nos_dados_sao_aceitos():
    lido = ler_cenarios(_resposta(_cenario(conclusao="Valor do item R$ 1.060,00 conferido.")), montar_contexto(PEDIDO))
    assert lido


class Provedor:
    def __init__(self, nome, respostas):
        self.provedor, self.modelo, self.respostas, self.chamadas = nome, "m", list(respostas), []

    def _completar(self, instrucoes, prompt, formato, ler):
        self.chamadas.append((instrucoes, json.loads(prompt), formato))
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return ler(resposta)


def test_sugerir_usa_reserva_so_em_falha_temporaria():
    principal = Provedor("freellm", [FalhaTemporaria("fora do ar")])
    reserva = Provedor("gemini", [_resposta(_cenario())])
    resultado = sugerir_cenarios(AnalisadorComReserva(principal, reserva), PEDIDO)
    assert resultado["origem"] == "freellm · m" and "nada é gravado" in resultado["aviso"]
    assert len(resultado["por_alerta"]["Art. 39: confira a ficha do produto."]["cenarios"]) == 1
    instrucoes, prompt, _ = reserva.chamadas[0]
    assert "mutuamente excludentes" in instrucoes and prompt["alertas"][0]["itens"] == [2, 3]
    inconsistente = Provedor("freellm", [_resposta(_cenario(), alerta="A9")])
    with pytest.raises(ParecerInconsistente):
        sugerir_cenarios(AnalisadorComReserva(inconsistente, Provedor("gemini", [])), PEDIDO)


def test_parecer_traz_cenarios_quando_inconclusivo():
    dados = {"itens": [{"numero": 1, "cobertura": {"CEST": "inconclusivo"}}], "erros": [], "alertas": [],
             "fontes_legais": []}
    assert "cenarios" in llm_analyzer._formato(dados)["properties"]["fundamentos"]["items"]["required"]
    fundamento = {"item": 1, "regra": "CEST", "evidencia": "", "criterio": "", "conclusao": "Pendente.", "fontes": [],
                  "cenarios": [{"premissa": "O produto é pão de forma", "conclusao": "CEST 17.046.00 aplicável.",
                                "entrada": "Mercadoria com ST.", "confirmar": "Ficha do produto."},
                               {"premissa": "O produto é bolo", "conclusao": "Outro CEST.", "entrada": "",
                                "confirmar": "Ficha."}]}
    texto, _ = _ler_parecer(json.dumps({"parecer": "x", "fontes_citadas": [], "fundamentos": [fundamento]}), dados)
    assert "Cenário 1: Se O produto é pão de forma: CEST 17.046.00 aplicável. Entrada: Mercadoria com ST. " \
           "Para confirmar: Ficha do produto." in texto
    assert "Cenário 2: Se O produto é bolo: Outro CEST. Para confirmar: Ficha." in texto
    with pytest.raises(ParecerInconsistente, match="mais de 3"):
        _ler_parecer(json.dumps({"parecer": "x", "fontes_citadas": [], "fundamentos": [
            {**fundamento, "cenarios": fundamento["cenarios"] * 2}]}), dados)


def test_endpoint_de_cenarios(tmp_path):
    configuracao = ConfiguracaoIA()
    handler = partial(PainelHTTP, configuracao=configuracao, demonstracao=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=3)

        def postar(corpo, tipo="application/json"):
            cliente.request("POST", "/api/cenarios", corpo, {"Content-Type": tipo})
            resposta = cliente.getresponse()
            return resposta.status, json.loads(resposta.read())
        try:
            status, dados = postar(json.dumps(PEDIDO))
            assert status == 400 and "Configure" in dados["mensagem"]
            configuracao.analisador = Provedor("ollama", [_resposta(_cenario()), _resposta(_cenario(), alerta="A9")])
            assert postar("{}", "text/plain")[0] == 400
            assert postar("{x")[0] == 400
            status, dados = postar(json.dumps(PEDIDO))
            assert status == 200 and dados["origem"] == "ollama · m"
            assert "instrucoes_revisor" in configuracao.analisador.chamadas[0][1]["nota"]
            assert postar(json.dumps(PEDIDO))[0] == 502
            assert postar(json.dumps({"alertas": []}))[0] == 400
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()
