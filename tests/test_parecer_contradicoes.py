"""A04: o parecer da IA não pode contradizer o motor (estado da regra, erro, alerta, valores e fontes)."""
import json

import pytest

from revisor_fiscal import llm_analyzer as L

PIS = "PIS/COFINS (CST × NCM)"
IBS = "IBS/CBS (classificação e redução)"


def _f(regra, conclusao, **campos):
    f = {"item": 1, "regra": regra, "evidencia": "", "criterio": "", "interpretacao": "", "conclusao": conclusao,
         "certeza": "falta_dado", "para_concluir": "", "fontes": [], "cenarios": []}
    f.update(campos)
    return f


def _r(*fundamentos):
    return json.dumps({"parecer": "x", "fontes_citadas": [], "fundamentos": list(fundamentos)})


def _d(regra, estado, **extra):
    return {"itens": [{"numero": 1, "aliquota": "12", "base_icms": "100.00", "cobertura": {regra: estado}}],
            "erros": [], "alertas": [], "fontes_legais": [], **extra}


def test_controle_pendencia_e_compatibilidade_legitimas_sao_aceitas():
    L._ler_parecer(_r(_f(PIS, "Pendente de comprovação: falta a ficha do produto.")), _d(PIS, "inconclusivo"))
    L._ler_parecer(_r(_f(PIS, "Compatível nas verificações executadas.", evidencia="Base de R$ 100.00 e 12%.")),
                   _d(PIS, "verificado"))


@pytest.mark.parametrize("estado", ["cobertura_insuficiente", "ambiguo", "condicional", "a_verificar",
                                    "depende_da_regra", "pendente", "referências candidatas"])
def test_parecer_nao_conclui_compativel_em_estado_sem_conformidade(estado):
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(_r(_f(IBS, "Compatível nas verificações executadas.")), _d(IBS, estado))


@pytest.mark.parametrize("conclusao", ["Item regular, sem pendências.", "Sem divergência: enquadramento correto.",
                                       "Tributação adequada.", "Item em conformidade."])
def test_regra_inconclusiva_nao_recebe_conclusao_positiva(conclusao):
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(_r(_f(PIS, conclusao)), _d(PIS, "inconclusivo"))


@pytest.mark.parametrize("conclusao", ["Compatível nas verificações executadas.", "Item em conformidade."])
def test_parecer_nao_aprova_o_erro_que_o_proprio_fundamento_cita(conclusao):
    dados = _d(PIS, "verificado", erros=["Item 1: CST 06 incompatível com NCM tributado."])
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(_r(_f(PIS, conclusao, apontamentos=["erros-1"])), dados)


def test_parecer_nao_aprova_alerta_bloqueante_sem_decisao():
    dados = _d(PIS, "verificado", alertas=["Item 1: CST 06 com NCM fora da lista."])
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(_r(_f(PIS, "Compatível nas verificações executadas.", apontamentos=["alertas-1"])), dados)


@pytest.mark.parametrize("campo,texto", [
    ("conclusao", "Pendente: o PIS seria R$ 99,99."), ("interpretacao", "Redução de 60,00%."),
    ("para_concluir", "Recolher R$ 77,77."), ("criterio", "Alíquota de 9,25%."), ("evidencia", "Alíquota de 18%."),
])
def test_valores_e_percentuais_inventados_recusados_em_qualquer_campo(campo, texto):
    f = _f(PIS, "Pendente de comprovação.")
    f[campo] = texto
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(_r(f), _d(PIS, "inconclusivo"))


def test_percentual_inteiro_que_existe_no_item_e_aceito():
    L._ler_parecer(_r(_f(PIS, "Pendente de comprovação.", evidencia="Alíquota de 12% no XML.")), _d(PIS, "inconclusivo"))


def test_valor_inventado_em_cenario_recusado():
    f = _f(PIS, "Pendente de comprovação.",
           cenarios=[{"premissa": "Se o produto é tributado", "conclusao": "crédito de R$ 55,55", "entrada": "",
                      "confirmar": "Ficha técnica"}])
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(_r(f), _d(PIS, "inconclusivo"))


@pytest.mark.parametrize("campo", ["criterio", "interpretacao"])
def test_fundamento_sem_fonte_nao_cita_dispositivo_legal(campo):
    f = _f(PIS, "Pendente de comprovação.")
    f[campo] = "Art. 313-Z-99 do RICMS/SP e Convênio ICMS 999/2030."
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(_r(f), _d(PIS, "inconclusivo"))


def test_parecer_legado_nao_aprova_nota_com_erro():
    dados = {"itens": [{"numero": 1}], "erros": ["Item 1: vICMS diverge."], "alertas": [], "fontes_legais": []}
    with pytest.raises(L.ParecerInconsistente):
        L._ler_parecer(json.dumps({"parecer": "Nota aprovada, sem divergências.", "fontes_citadas": []}), dados)
