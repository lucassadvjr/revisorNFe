from revisor_fiscal.fundamentos_deterministicos import contexto_interpretativo, gerar_fundamentos
from revisor_fiscal.lotes_parecer import gerar_por_grupos


def _dados():
    item = {
        "numero": 1,
        "grupo_icms": "ICMS20",
        "cst": "20",
        "csosn": None,
        "cfop": "5102",
        "conferencia_icms": {"estado": "verificado", "vBC": "100.00", "pICMS": "18.00",
                             "vICMS": "18.00", "calculado": "18.00", "diferenca": "0.00",
                             "tolerancia": "0.01"},
        "cobertura": {
            "Grupo e código ICMS": "verificado",
            "ICMS em reais": "verificado",
            "Base do ICMS": "inconclusivo",
            "ICMS-ST": "fora do recorte",
            "Formato do CFOP": "verificado",
            "CFOP × operação": "verificado",
            "Correspondência cBenef na edição": "localizado",
            "CEST": "consulta não realizada",
        },
    }
    return {
        "uf_emitente": "SP", "uf_destinatario": "SP", "itens": [item],
        "erros": ["Item 1: ICMS destacado R$ 18.01, calculado R$ 18.00; diferença R$ 0.01."],
        "alertas": ["Item 1: cBenef exige conferência do produto."],
        "achados": [
            {"codigo": "ICMS_DIVERGENTE", "regra": "ICMS_PROPRIO", "item": 1,
             "severidade": "erro", "mensagem": "Item 1: ICMS destacado R$ 18.01, calculado R$ 18.00; diferença R$ 0.01."},
            {"codigo": "CBENEF_DIVERGENTE", "regra": "CBENEF", "item": 1,
             "severidade": "alerta", "mensagem": "Item 1: cBenef exige conferência do produto."},
        ],
    }


def test_motor_redige_fundamentos_de_cobertura_deterministica():
    texto = gerar_fundamentos(_dados())
    assert "ICMS em reais (verificado)" in texto
    assert "Evidência: vBC=100.00, pICMS=18.00, vICMS=18.00" in texto
    assert "Critério:" in texto and "Conclusão:" in texto
    assert "cBenef" not in texto


def test_contexto_ia_conserva_apenas_itens_e_apontamentos_interpretativos():
    contexto = contexto_interpretativo(_dados())
    assert list(contexto["itens"][0]["cobertura"]) == [
        "Correspondência cBenef na edição", "CEST"]
    assert contexto["erros"] == []
    assert contexto["alertas"] == ["Item 1: cBenef exige conferência do produto."]
    assert [a["regra"] for a in contexto["achados"]] == ["CBENEF"]


def test_motor_mostra_decisao_do_revisor_em_achado_deterministico():
    dados = _dados()
    alerta = "Item 1: Base do ICMS inconclusiva."
    dados["achados"].append({"regra": "BASE_ICMS", "item": 1, "severidade": "alerta", "mensagem": alerta})
    dados["decisoes_alertas"] = {alerta: "divergente"}
    texto = gerar_fundamentos(dados)
    assert "Base do ICMS (inconclusivo)" in texto
    assert "Conclusão: Decisão registrada pelo revisor: divergente." in texto


def test_parecer_sem_pendencia_interpretativa_nao_chama_ia():
    dados = _dados()
    dados["itens"][0]["cobertura"] = {
        nome: estado for nome, estado in dados["itens"][0]["cobertura"].items()
        if nome not in {"Correspondência cBenef na edição", "CEST"}
    }
    dados["erros"] = [dados["erros"][0]]
    dados["alertas"] = []
    dados["achados"] = [dados["achados"][0]]

    texto, fontes = gerar_por_grupos(dados, None, lambda: None)

    assert "ICMS em reais (verificado)" in texto
    assert "ICMS_DIVERGENTE" not in texto
    assert fontes == []
    assert dados["parecer_usa_ia"] is False
    assert dados["parametros_parecer"]["sha256"]
