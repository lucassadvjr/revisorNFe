import json

import pytest

from revisor_fiscal import llm_analyzer
from revisor_fiscal.llm_analyzer import AnalisadorGemini, AnalisadorOllama, ParecerIndisponivel


@pytest.mark.parametrize("codigo", ["fonte-local", "fonte-inventada"])
def test_parecer_aceita_apenas_referencias_disponiveis(monkeypatch, codigo):
    class Resposta:
        status = 200

        def read(self, limite):
            return json.dumps({
                "done": True,
                "response": json.dumps({"parecer": "Confira o documento.", "fontes_citadas": [codigo]}),
            }).encode()

    class Conexao:
        def __init__(self, host, porta, *, timeout):
            assert host == "127.0.0.1"

        def request(self, metodo, rota, corpo, headers):
            assert (metodo, rota) == ("POST", "/api/generate")
            contexto = json.loads(json.loads(corpo)["prompt"])
            assert contexto["fontes_legais"] == [{"codigo": "fonte-local"}]
            assert "hash_xml" not in contexto

        def getresponse(self):
            return Resposta()

        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPConnection", Conexao)
    dados = {"fontes_legais": [{"codigo": "fonte-local"}], "itens": [], "hash_xml": "privado"}
    analisador = AnalisadorOllama("modelo")
    if codigo == "fonte-local":
        assert analisador.gerar_contextual(dados) == ("Confira o documento.", ["fonte-local"])
    else:
        with pytest.raises(ParecerIndisponivel, match="fontes ausentes"):
            analisador.gerar_contextual(dados)


@pytest.mark.parametrize(("status", "codigo", "erro"), [
    (200, "fonte-local", None),
    (200, "fonte-inventada", "fontes ausentes"),
    (429, "fonte-local", "HTTP 429"),
])
def test_gemini_envia_contexto_e_valida_resposta(monkeypatch, status, codigo, erro):
    class Conexao:
        def __init__(self, host, *, timeout):
            assert host == "generativelanguage.googleapis.com"
            self.status = status

        def request(self, metodo, rota, corpo, headers):
            assert metodo == "POST"
            assert rota == "/v1beta/models/gemini-3.5-flash-lite:generateContent"
            assert headers["x-goog-api-key"] == "chave-de-teste"
            assert b"chave-de-teste" not in corpo
            requisicao = json.loads(corpo)
            assert requisicao["generationConfig"]["responseMimeType"] == "application/json"
            assert requisicao["generationConfig"]["temperature"] == 0
            contexto = json.loads(requisicao["contents"][0]["parts"][0]["text"])
            assert contexto["fontes_legais"] == [{"codigo": "fonte-local"}]
            assert "hash_xml" not in contexto
            assert contexto["itens"][0]["descricao"] == "descrição privada [dado suprimido]"
            assert contexto["itens"][0]["valor_icms"] == "12.34"

        def getresponse(self):
            return self

        def read(self, limite):
            parecer = json.dumps({"parecer": "Confira a operação.", "fontes_citadas": [codigo]})
            candidato = {"finishReason": "STOP", "content": {"parts": [{"text": parecer}]}}
            return json.dumps({"candidates": [candidato]}).encode()

        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPSConnection", Conexao)
    item = dict(numero=1, ncm="16010000", cest=None, cfop="5102", cst="00", csosn=None,
                cbenef=None, descricao="descrição privada contato@example.invalid", valor_icms="12.34")
    dados = {"fontes_legais": [{"codigo": "fonte-local"}], "itens": [item], "hash_xml": "privado"}
    analisador = AnalisadorGemini("chave-de-teste")
    if erro is None:
        assert analisador.gerar_contextual(dados) == ("Confira a operação.", ["fonte-local"])
    else:
        with pytest.raises(ParecerIndisponivel, match=erro):
            analisador.gerar_contextual(dados)

def test_contexto_preserva_ficha_e_declaracao():
    import json
    from revisor_fiscal.llm_analyzer import _preparar_contexto

    dados = {"ind_final": "0", "contexto_declarado": {"atividade": "atacadista"},
             "itens": [{"numero": 3, "aliquota": "18", "reducao": "66.67",
                        "ficha_declarada": "Secagem natural"}]}
    assert json.loads(_preparar_contexto(dados)) == dados

def test_parecer_recusa_fonte_de_outro_item():
    import json
    from revisor_fiscal.llm_analyzer import _ler_parecer
    dados = {"itens": [{"numero": 1, "cobertura": {"ICMS em reais": "verificado"}}],
             "fontes_legais": [{"codigo": "A", "itens": [2]}]}
    parecer = {"parecer": "Conferência", "fontes_citadas": ["A"], "fundamentos": [
        {"item": 1, "regra": "ICMS em reais", "conclusao": "Valor conferido.", "fontes": ["A"]}]}
    with pytest.raises(ParecerIndisponivel):
        _ler_parecer(json.dumps(parecer), dados)
    parecer["fontes_citadas"] = []
    parecer["fundamentos"][0]["fontes"] = []
    texto, _ = _ler_parecer(json.dumps(parecer), dados)
    assert "Item 1 · ICMS em reais (verificado)" in texto

def test_omissao_de_item_e_apontamento():
    dados = {"itens": [{"numero": n, "cobertura": {"ICMS": "verificado"}} for n in (1, 2)],
             "alertas": ["Item 2: Conferir composição."]}
    resposta = {"parecer": "Revisão", "fontes_citadas": [], "fundamentos": [
        {"item": 1, "regra": "ICMS", "conclusao": "Conferido.", "fontes": []}]}
    with pytest.raises(ParecerIndisponivel, match="pendentes"):
        llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    resposta["fundamentos"].append({**resposta["fundamentos"][0], "item": 2})
    parcial, _ = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert "Item 2 · alertas-1" in parcial
    assert "Conferir composição." in parcial
    assert "Pendente de conferência" in parcial
    resposta["fundamentos"][1]["apontamentos"] = ["alertas-1"]
    assert llm_analyzer._ler_parecer(json.dumps(resposta), dados)[0]


def test_deduplica_mesmo_achado_e_preserva_divergencia_confirmada():
    alerta = "Item 1: Conferir composição."
    dados = {"itens": [{"numero": 1, "cobertura": {"ICMS": "verificado"}}],
             "alertas": [alerta], "decisoes_alertas": {alerta: "divergente"}}
    fundamento = {"item": 1, "regra": "ICMS", "conclusao": "Pendente de conferência.",
                  "fontes": [], "apontamentos": ["alertas-1"], "evidencia": "Composição declarada."}
    resposta = {"parecer": "Revisão", "fontes_citadas": [], "fundamentos": [
        fundamento,
        {**fundamento, "conclusao": "O caso segue em aberto."},
        {**fundamento, "evidencia": "Ficha sem composição."},
    ]}
    texto, _ = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert texto.count("Item 1 · ICMS") == 2
    assert texto.count("Decisão registrada pelo revisor: divergente.") == 2
    assert "Ficha sem composição." in texto
    assert "O caso segue em aberto." not in texto


@pytest.mark.parametrize("regra,decisao,origem,concluida", [
    ("CEST", "correto", "revisor", True),
    ("CEST", "correto", "ia", True),
    ("CEST", "anterior", "revisor", False),
    ("Incidência e responsabilidade pela ST em MG", "correto", "revisor", False),
])
def test_gemini_respeita_conferencia_documental_registrada(monkeypatch, regra, decisao, origem, concluida):
    alerta = "Item 1: Confira a ficha do produto."
    dados = {
        "itens": [{"numero": 1, "cobertura": {regra: "inconclusivo"}}],
        "alertas": [alerta],
        "alertas_confirmados": [alerta],
        "decisoes_alertas": {alerta: decisao},
        "respostas_conferencia": {alerta: "Ficha técnica conferida."},
        "alertas_decididos_pela_ia": [alerta] if origem == "ia" else [],
    }

    class Conexao:
        status = 200

        def __init__(self, host, timeout):
            assert host == "generativelanguage.googleapis.com"

        def request(self, metodo, rota, corpo, headers):
            assert metodo == "POST" and rota.endswith(":generateContent")
            pedido = json.loads(corpo)
            contexto = json.loads(pedido["contents"][0]["parts"][0]["text"])
            assert contexto["conferencias_registradas_pelo_revisor"][alerta] == {
                "decisao": decisao, "origem": origem, "fundamento_informado": "Ficha técnica conferida.",
            }

        def getresponse(self):
            return self

        def read(self, limite):
            parecer = {"parecer": "Inconclusivo.", "fontes_citadas": [], "fundamentos": [{
                "item": 1, "regra": regra, "apontamentos": ["alertas-1"], "fontes": [],
                "interpretacao": "A ficha continua pendente.", "conclusao": "Enquadramento inconclusivo.",
                "certeza": "falta_dado", "para_concluir": "Apresente a ficha técnica.",
            }]}
            return json.dumps({"candidates": [{"finishReason": "STOP",
                               "content": {"parts": [{"text": json.dumps(parecer)}]}}]}).encode()

        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPSConnection", Conexao)
    texto, fontes = AnalisadorGemini("chave-de-teste").gerar_contextual(dados)
    assert fontes == []
    if concluida:
        autor = "pela pesquisa da IA" if origem == "ia" else "pelo revisor"
        assert f"Decisão registrada {autor}: correto." in texto
        assert "Ficha técnica conferida." in texto
        assert "inconclusivo" not in texto and "Para concluir:" not in texto
        assert "continua pendente" not in texto
    elif regra == "CEST":
        assert "Enquadramento fiscal inconclusivo" in texto
        assert "Para concluir:" in texto
    else:
        assert "Pendente de comprovação" in texto
        assert "Anexo VII do RICMS/MG" in texto


def test_retomada_de_grupos():
    from revisor_fiscal.lotes_parecer import gerar_por_grupos
    class Modelo:
        provedor = modelo = "teste"
        chamadas = []
        def gerar_contextual(self, dados):
            numeros = [i["numero"] for i in dados["itens"]]
            self.chamadas.append(numeros)
            if len(self.chamadas) == 2:
                raise ParecerIndisponivel("tempo excedido")
            return str(numeros), []
    modelo = Modelo()
    dados = {"itens": [{"numero": n} for n in range(4)]}
    with pytest.raises(ParecerIndisponivel):
        gerar_por_grupos(dados, modelo, lambda: None)
    assert dados["progresso_parecer"]["itens_concluidos"] == [0, 1]
    dados = json.loads(json.dumps(dados))
    gerar_por_grupos(dados, modelo, lambda: None)
    assert dados["progresso_parecer"]["itens_concluidos"] == [0, 1, 2, 3]
    assert modelo.chamadas == [[0, 1], [2, 3], [2, 3]]

@pytest.mark.parametrize("regra", ["CEST", "Correspondência cBenef na edição"])
def test_conclusao_catalogo_sem_fonte_fica_pendente(regra):
    regra_fonte = "NCM_CEST" if regra == "CEST" else "CBENEF"
    dados = {"itens": [{"numero": 3, "ncm": "21069090", "cobertura": {regra: "localizado"}}],
             "fontes_legais": [{"codigo": "F1", "itens": [3], "ncm": "21069090", "regra": regra_fonte}]}
    fundamento = {"item": 3, "regra": regra, "conclusao": "Benefício confirmado.", "fontes": []}
    resposta = {"parecer": "Benefício confirmado.", "fontes_citadas": [], "fundamentos": [fundamento]}
    texto, refs = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert "inconclusivo" in texto and "Benefício confirmado" not in texto and refs == []
    assert "Certeza: Falta dado para concluir" in texto
    fundamento["fontes"] = resposta["fontes_citadas"] = ["F1"]
    fundamento["conclusao"] = "Conferir composição conforme F1."
    texto, refs = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert fundamento["conclusao"] in texto and refs == ["F1"]

def test_grupos_executam_em_paralelo_e_conservam_ordem():
    from threading import Barrier, Event
    from revisor_fiscal.lotes_parecer import gerar_por_grupos

    barreira = Barrier(2, timeout=5)
    segundo_salvo = Event()
    class Modelo:
        modelo = provedor = "teste"
        def gerar_contextual(self, dados):
            inicio = dados["itens"][0]["numero"]
            barreira.wait()
            if inicio == 1:
                assert segundo_salvo.wait(5)
            return str(inicio), [str(inicio)]

    dados = {"itens": [{"numero": n} for n in range(1, 5)]}
    gravacoes = []
    def salvar():
        gravacoes.append(list(dados["progresso_parecer"]["itens_concluidos"]))
        segundo_salvo.set()

    parecer, fontes = gerar_por_grupos(dados, Modelo(), salvar)
    assert gravacoes == [[3, 4], [1, 2, 3, 4]]
    assert parecer == "1\n\n3" and fontes == ["1", "3"]

def test_limite_da_api_preserva_grupo_em_voo_e_interrompe_fila():
    from threading import Barrier, Event
    from revisor_fiscal.lotes_parecer import gerar_por_grupos

    iniciados = Barrier(2, timeout=5)
    falha_registrada = Event()
    chamadas = []
    dados = {"itens": [{"numero": n} for n in range(1, 9)]}

    class Modelo:
        provedor = modelo = "teste"
        def gerar_contextual(self, grupo):
            numeros = tuple(i["numero"] for i in grupo["itens"])
            chamadas.append(numeros)
            if not falha_registrada.is_set():
                iniciados.wait()
                if numeros == (1, 2):
                    raise ParecerIndisponivel("HTTP 429")
                assert falha_registrada.wait(5)
            return str(numeros), []

    def salvar():
        if dados["progresso_parecer"]["grupos_com_falha"]:
            falha_registrada.set()

    with pytest.raises(ParecerIndisponivel, match="429"):
        gerar_por_grupos(dados, Modelo(), salvar)
    assert sorted(chamadas) == [(1, 2), (3, 4)]
    progresso = dados["progresso_parecer"]
    assert progresso["grupos_com_falha"] == [{"itens": [1, 2], "motivo": "HTTP 429"}]
    assert progresso["itens_concluidos"] == [3, 4]
    gerar_por_grupos(dados, Modelo(), salvar)
    assert chamadas.count((3, 4)) == 1
    assert dados["progresso_parecer"]["itens_concluidos"] == list(range(1, 9))


@pytest.mark.parametrize("status", [200, 429])
@pytest.mark.parametrize("provedor", ["freellm", "eazydata"])
def test_chat_contrato_e_retentar(monkeypatch, status, provedor):
    from unittest.mock import Mock

    conexao = Mock()
    resposta = conexao.getresponse.return_value
    resposta.status = status
    parecer = {"parecer": "Conferir documento.", "fontes_citadas": []}
    resposta.read.return_value = json.dumps({"choices": [{
        "finish_reason": "stop", "message": {"content": json.dumps(parecer)}
    }]}).encode()
    abrir = Mock(return_value=conexao)
    monkeypatch.setattr(llm_analyzer, "HTTPSConnection" if provedor == "eazydata" else "HTTPConnection", abrir)
    monkeypatch.delenv("FREELLM_PORT", raising=False)
    cliente = (llm_analyzer.AnalisadorEazyData("teste") if provedor == "eazydata"
               else llm_analyzer.AnalisadorFreeLLM("teste"))
    if status == 429:
        with pytest.raises(llm_analyzer.FalhaTemporaria, match="429"):
            cliente.gerar_contextual({"itens": [], "fontes_legais": []})
    else:
        assert cliente.gerar_contextual({"itens": [], "fontes_legais": []}) == ("Conferir documento.", [])
    if provedor == "eazydata":
        abrir.assert_called_once_with("eazydata.org", timeout=120)
    else:
        abrir.assert_called_once_with("127.0.0.1", 31415, timeout=120)
    metodo, rota, corpo, headers = conexao.request.call_args.args
    assert (metodo, rota) == ("POST", "/v1/chat/completions")
    assert headers["Authorization"] == "Bearer teste"
    assert json.loads(corpo)["model"] == ("deepseek-v4-1-flash" if provedor == "eazydata" else "auto")
    assert json.loads(corpo)["temperature"] == 0
    conexao.close.assert_called_once()


def _dados_com_valores():
    return {"itens": [{"numero": 1, "aliquota": "12", "base_icms": "100.00", "valor_icms": "12.00",
                       "cobertura": {"ICMS em reais": "verificado"}}],
            "alertas": ["Item 1: Diferença de R$ 0,03 a conferir."], "fontes_legais": []}


def _resposta(evidencia):
    return json.dumps({"parecer": "Conferido.", "fontes_citadas": [], "fundamentos": [
        {"item": 1, "regra": "ICMS em reais", "evidencia": evidencia, "criterio": "MOC.",
         "conclusao": "Confere.", "fontes": [], "apontamentos": ["alertas-1"]}]})


@pytest.mark.parametrize("evidencia", [
    "vBC 100.00 × pICMS 12 = 12.00.",            # valores do próprio item
    "vBC R$ 100,00 e vICMS R$ 12,00.",           # grafia pt-BR
    "Diferença de R$ 0,03 informada no alerta.", # valor do apontamento do item
    "Item 1 do XML, emissão em 2026.",           # sem parte decimal: não é checado
])
def test_evidencia_com_numeros_do_item_e_aceita(evidencia):
    assert llm_analyzer._ler_parecer(_resposta(evidencia), _dados_com_valores())[0]


def test_evidencia_com_numero_inventado_e_recusada():
    with pytest.raises(llm_analyzer.ParecerInconsistente, match="99.99"):
        llm_analyzer._ler_parecer(_resposta("O vICMS é 99.99."), _dados_com_valores())


def test_reune_fundamentos_do_motor_e_da_ia_sem_repetir():
    from revisor_fiscal.lotes_parecer import _reunir_fundamentos

    base = "Item 1 · Base do ICMS (divergente) · dados do motor.\nConclusão: Diferença na base."
    cfop = "Item 2 · CFOP (verificado) · dados do motor.\nConclusão: Código conferido."
    cest = "Item 1 · CEST (inconclusivo) · documentos ausentes.\nConclusão: Pendente de comprovação."
    nota = "Nota · Integridade (alerta) · MOC.\nConclusão: Conferir o protocolo."
    texto = _reunir_fundamentos(f"{base}\n{cfop}\n{nota}", f"{cest}\n{base}")
    assert texto.count(base) == 1
    assert texto.index(base) < texto.index(cest) < texto.index(cfop)
    assert nota in texto


def test_conclusao_da_base_nomeia_campo_e_diferenca():
    from revisor_fiscal.fundamentos_deterministicos import gerar_fundamentos

    dados = {"itens": [{"numero": 1, "cobertura": {"Base do ICMS": "divergente"},
                       "conferencia_base_icms": {"vBC": "120.40", "calculado": "189.20",
                                                 "diferenca": "-68.80", "tolerancia": "0.04"}}]}
    texto = gerar_fundamentos(dados)
    assert "Conclusão: Divergência identificada. vBC no XML: R$ 120,40. Calculado: R$ 189,20." in texto
    assert "Diferença (XML menos cálculo): R$ -68,80. Limite usado: R$ 0,04." in texto


def test_resposta_truncada_divide_o_grupo_em_vez_de_interromper():
    from revisor_fiscal.llm_analyzer import RespostaTruncada
    from revisor_fiscal.lotes_parecer import gerar_por_grupos

    class Modelo:
        modelo = provedor = "teste"
        def gerar_contextual(self, dados):
            numeros = [i["numero"] for i in dados["itens"]]
            if len(numeros) > 1:
                raise RespostaTruncada("limite de saída")
            return f"Item {numeros[0]}", []

    dados = {"itens": [{"numero": 1}, {"numero": 2}]}
    parecer, _ = gerar_por_grupos(dados, Modelo(), lambda: None, concorrencia=1)
    assert parecer == "Item 1\n\nItem 2"


@pytest.mark.parametrize("motivo,classe", [("MAX_TOKENS", "RespostaTruncada"), ("SAFETY", "ParecerIndisponivel")])
def test_gemini_distingue_truncamento(monkeypatch, motivo, classe):
    from revisor_fiscal import llm_analyzer

    class Conexao:
        def __init__(self, *args, **kwargs):
            self.status = 200
        def request(self, *args):
            pass
        def getresponse(self):
            return self
        def read(self, limite):
            return json.dumps({"candidates": [{"finishReason": motivo, "content": {"parts": []}}]}).encode()
        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPSConnection", Conexao)
    with pytest.raises(llm_analyzer.ParecerIndisponivel) as erro:
        llm_analyzer.AnalisadorGemini("chave").gerar_contextual({"itens": [{"numero": 1}]})
    assert type(erro.value).__name__ == classe


def test_conclusao_catalogo_sem_fonte_usa_decisao_do_revisor():
    alerta = "CEST não informado. Há registros candidatos para este NCM: 1707900."
    dados = {"itens": [{"numero": 3, "cobertura": {"CEST": "referências candidatas"}}], "fontes_legais": [],
             "alertas": [f"Item 3: {alerta}"], "decisoes_alertas": {f"Item 3: {alerta}": "correto"},
             "respostas_conferencia": {f"Item 3: {alerta}": "Ficha confirma o CEST informado."}}
    fundamento = {"item": 3, "regra": "CEST", "conclusao": "Ficha confirma o CEST 1707900.", "fontes": [],
                  "evidencia": "", "criterio": "", "apontamentos": ["alertas-1"]}
    resposta = {"parecer": "x", "fontes_citadas": [], "fundamentos": [fundamento]}
    texto, _ = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert "Decisão registrada pelo revisor: correto" in texto
    assert "Ficha confirma" in texto and "inconclusivo" not in texto


def _resposta_conclusao(conclusao):
    return json.dumps({"parecer": "Conferido.", "fontes_citadas": [], "fundamentos": [
        {"item": 1, "regra": "ICMS em reais", "evidencia": "vICMS 12.00.", "criterio": "MOC.",
         "conclusao": conclusao, "fontes": [], "apontamentos": ["alertas-1"]}]})


@pytest.mark.parametrize("estado", ["divergente", "inconclusivo"])
def test_parecer_nao_conclui_compativel_em_regra_divergente_ou_inconclusiva(estado):
    dados = _dados_com_valores()
    dados["itens"][0]["cobertura"]["ICMS em reais"] = estado
    with pytest.raises(llm_analyzer.ParecerInconsistente, match=estado):
        llm_analyzer._ler_parecer(_resposta_conclusao("Compatível nas verificações executadas."), dados)


@pytest.mark.parametrize("conclusao", [
    "Pendente de comprovação: falta o pedido de compra.",
    "Divergência identificada: o vICMS difere do calculado.",
    "Não compatível com a regra; confira o XML.",
])
def test_parecer_aceita_conclusao_que_preserva_a_pendencia(conclusao):
    dados = _dados_com_valores()
    dados["itens"][0]["cobertura"]["ICMS em reais"] = "inconclusivo"
    assert llm_analyzer._ler_parecer(_resposta_conclusao(conclusao), dados)[0]


def test_parecer_aceita_compativel_em_regra_verificada():
    # A04: o alerta citado precisa estar decidido como correto; alerta bloqueante pendente impede "compatível".
    dados = dict(_dados_com_valores(), decisoes_alertas={"Item 1: Diferença de R$ 0,03 a conferir.": "correto"})
    assert llm_analyzer._ler_parecer(_resposta_conclusao("Compatível nas verificações executadas."), dados)[0]
    with pytest.raises(llm_analyzer.ParecerInconsistente, match="sem decisão"):
        llm_analyzer._ler_parecer(_resposta_conclusao("Compatível nas verificações executadas."), _dados_com_valores())


def test_decisao_correto_do_revisor_resolve_regra_inconclusiva_no_parecer():
    dados = _dados_com_valores()
    dados["itens"][0]["cobertura"]["ICMS em reais"] = "inconclusivo"
    achados = llm_analyzer._apontamentos(dados)
    numero, texto = achados["alertas-1"]
    dados["decisoes_alertas"] = {f"Item {numero}: {texto}": "correto"}
    texto_parecer, _ = llm_analyzer._ler_parecer(_resposta_conclusao("Compatível por confirmação do revisor."), dados)
    assert "Decisão registrada pelo revisor: correto" in texto_parecer


def test_decisao_correto_nao_apaga_divergencia_do_motor():
    dados = _dados_com_valores()
    dados["itens"][0]["cobertura"]["ICMS em reais"] = "divergente"
    numero, texto = llm_analyzer._apontamentos(dados)["alertas-1"]
    dados["decisoes_alertas"] = {f"Item {numero}: {texto}": "correto"}
    with pytest.raises(llm_analyzer.ParecerInconsistente):
        llm_analyzer._ler_parecer(_resposta_conclusao("Compatível nas verificações executadas."), dados)


def test_contexto_inclui_decisao_de_nota_anterior_como_historico():
    dados = _dados_com_valores()
    dados["sugestoes_memoria"] = [{"alerta": "Item 1: x", "decisao": "correto", "resposta": "ficha ok",
                                   "criada_em": "2026-12-01", "origem": {"revisao": 7}}]
    contexto = json.loads(llm_analyzer._preparar_contexto(dados))
    assert contexto["sugestoes_decisoes_anteriores"][0]["revisao_origem"] == 7


def test_parecer_tecnico_tem_interpretacao_certeza_e_o_que_falta():
    import json
    from revisor_fiscal.llm_analyzer import _ler_parecer, _formato
    dados = {"itens": [{"numero": 1, "ncm": "19059090", "aliquota": "18",  # A04: o 18% citado existe no item
                        "cobertura": {"ICMS em reais": "verificado", "CEST": "referências candidatas"}}],
             "fontes_legais": [{"codigo": "A", "itens": [1], "ncm": "19059090", "regra": "NCM_CEST"}]}
    obrigatorios = _formato(dados)["properties"]["fundamentos"]["items"]["required"]
    assert {"interpretacao", "certeza", "para_concluir"} <= set(obrigatorios)
    resposta = {"parecer": "Revisão", "fontes_citadas": ["A"], "fundamentos": [
        # O modelo exagera: chama de comprovado um enquadramento sem conta conferida.
        {"item": 1, "regra": "CEST", "evidencia": "NCM 19059090.", "criterio": "Convênio 142/2018.",
         "interpretacao": "Biscoito se enquadra no segmento de alimentos.", "conclusao": "Provável CEST 17.",
         "certeza": "comprovado", "para_concluir": "Ficha técnica do produto.", "fontes": ["A"]},
        {"item": 1, "regra": "ICMS em reais", "evidencia": "vBC 100 x 18%.", "criterio": "Conta.",
         "interpretacao": "", "conclusao": "Confere.", "certeza": "comprovado", "para_concluir": "", "fontes": []}]}
    texto, _ = _ler_parecer(json.dumps(resposta), dados)
    assert "Interpretação: Biscoito se enquadra" in texto
    assert "Certeza: Interpretação com fonte" in texto  # rebaixado: o motor não comprovou o CEST
    assert "Para concluir: Ficha técnica do produto." in texto
    assert "Certeza: Comprovado pela nota" in texto  # a conta conferida mantém comprovado
    # Sem fonte e sem dizer o que falta: certeza mínima e texto padrão do que falta.
    # A04: sem fonte vinculada, o critério também não pode citar convênio ou artigo.
    resposta["fundamentos"][0].update(fontes=[], para_concluir="", certeza="fundamentado",
                                      criterio="Segmento de alimentos do anexo de CEST.")
    resposta["fontes_citadas"] = []
    texto, _ = _ler_parecer(json.dumps(resposta), dados)
    assert "Certeza: Falta dado para concluir" in texto and "Para concluir: Documento ou fonte oficial" in texto


def test_fundamentos_do_motor_indicam_certeza():
    from revisor_fiscal.fundamentos_deterministicos import gerar_fundamentos
    texto = gerar_fundamentos({"itens": [{"numero": 1, "cobertura": {"ICMS em reais": "verificado"}}]})
    assert "Certeza: Comprovado pela nota" in texto


def test_parecer_mg_preserva_pendencia_st_e_acao():
    regra = "Incidência e responsabilidade pela ST em MG"
    dados = {"uf_emitente": "SP", "uf_destinatario": "MG", "modo_analise": "conferencia_documental",
             "itens": [{"numero": 1, "cobertura": {regra: "inconclusivo"}}]}
    resposta = {"parecer": "Resumo", "fontes_citadas": [], "fundamentos": [{
        "item": 1, "regra": regra, "evidencia": "CEST informado", "fontes": [],
        "conclusao": "A guia é devida.", "criterio": "Regra genérica.",
        "certeza": "comprovado", "cenarios": [{"premissa": "X", "conclusao": "Cobrar."}],
    }]}
    texto, _ = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert "Pendente de comprovação" in texto and "acordo vigente" in texto
    assert "A guia é devida" not in texto and "Cenário" not in texto
    assert "Falta dado para concluir" in texto
    contexto = json.loads(llm_analyzer._preparar_contexto(dados))
    assert contexto["uf_destinatario"] == "MG"
    assert "premissa_alimentacao_humana" not in contexto


def test_parecer_nao_chama_de_comprovado_enquadramento_presumido_pelo_motor():
    from revisor_fiscal.llm_analyzer import _ler_parecer
    dados = {"itens": [{"numero": 1, "ncm": "19059090",
                        "cobertura": {"CEST": "referências candidatas"},
                        "provas": [{"tema": "cest", "grau": "presumido", "base": "descrição do produto"}]}],
             "fontes_legais": [{"codigo": "A", "itens": [1], "ncm": "19059090", "regra": "NCM_CEST"}]}
    resposta = {"parecer": "Revisão", "fontes_citadas": ["A"], "fundamentos": [
        {"item": 1, "regra": "CEST", "evidencia": "NCM 19059090.", "criterio": "Convênio 142/2018.",
         "interpretacao": "Biscoito.", "conclusao": "CEST 17.", "certeza": "comprovado",
         "para_concluir": "Ficha técnica.", "fontes": ["A"]}]}
    texto, _ = _ler_parecer(json.dumps(resposta), dados)
    assert "Certeza: Comprovado pela nota" not in texto
    assert "Enquadramento presumido pelo motor (descrição do produto)" in texto
