"""Autocrítica do Sprint 1: regressões apontadas pela revisão independente de A03, A04 e A23."""
import json
import time

import pytest

from revisor_fiscal import llm_analyzer as L
from revisor_fiscal import pesquisa_ia
from revisor_fiscal.anonimizacao import anonimizar

PAGINA = "https://legislacao.fazenda.sp.gov.br/Paginas/bebidas.aspx"
CITACAO = {"url": PAGINA, "dispositivo": "Anexo, item 3.0",
           "excerto": "Item 3.0 - Cerveja, inclusive chope, classificada na posição 2203 da NCM.", "vigencia": "2019-08-01"}


def _lote():
    item = {"numero": 1, "ncm": "22030000"}
    return [{"alerta": "Item 1: CEST ausente em item com ST.", "codigo": "CEST_AUSENTE_ST", "severidade": "alerta",
             "regra": "NCM_CEST", "emissao": "2026-12-10", "ancoras": pesquisa_ia._ancoras(item),
             "evidencias": [{"id": "motor", "texto": "x"}, {"id": "xml", "texto": "{}"}]}]


def _validar(citacao=CITACAO, lote=None, **decisao):
    bruta = {"indice": 0, "decisao": "correto", "justificativa": "Confere.", "evidencias": ["xml"],
             "citacoes": [citacao], "dado_faltante": "", **decisao}
    return pesquisa_ia.validar(lote or _lote(), json.dumps({"decisoes": [bruta]}), [{"url": citacao["url"]}])[0]


def test_controle_citacao_valida_resolve():
    assert _validar()["decisao"] == "correto"


@pytest.mark.parametrize("decisao", [["correto"], {}, 1, None])
def test_decisao_que_nao_e_texto_fica_inconclusiva_sem_excecao(decisao):
    assert _validar(decisao=decisao)["decisao"] == "inconclusivo"


def test_ancora_escrita_so_no_dispositivo_nao_vale():
    cit = dict(CITACAO, dispositivo="Art. 2203", excerto="Mercadorias sujeitas ao regime de substituição tributária no estado.")
    assert _validar(cit)["decisao"] == "inconclusivo"


def test_excerto_sem_palavras_nao_vale():
    assert _validar(dict(CITACAO, excerto="2203 " + "x" * 40))["decisao"] == "inconclusivo"


def test_numero_que_so_comeca_com_o_ncm_nao_ancora():
    # "22031999" não é prefixo do NCM 22030000: um número de processo ou de lei não ancora o item.
    cit = dict(CITACAO, excerto="Conforme o processo 22031999, cerveja e chope ficam no regime de substituição.")
    assert _validar(cit)["decisao"] == "inconclusivo"


def test_vigencia_com_texto_depois_da_data_nao_vale():
    assert _validar(dict(CITACAO, vigencia="2019-08-01 e depois 2099"))["decisao"] == "inconclusivo"


def test_excerto_parafraseado_do_alerta_nao_vale():
    lote = _lote()
    lote[0]["alerta"] = "Item 1: CEST ausente em item com ST da posição 2203 da NCM (cerveja e chope)."
    cit = dict(CITACAO, excerto="CEST ausente, em item com ST, da posição 2203 da NCM: cerveja e chope!")
    assert _validar(cit, lote)["decisao"] == "inconclusivo"


def _parecer(campo, texto, regra="PIS/COFINS (CST × NCM)", estado="inconclusivo", **item):
    f = {"item": 1, "regra": regra, "evidencia": "", "criterio": "", "interpretacao": "",
         "conclusao": "Pendente de comprovação.", "certeza": "falta_dado", "para_concluir": "", "fontes": [], "cenarios": []}
    f[campo] = texto
    dados = {"itens": [{"numero": 1, "aliquota": "12", "base_icms": "100.00", "cobertura": {regra: estado}, **item}],
             "erros": [], "alertas": [], "fontes_legais": []}
    return L._ler_parecer(json.dumps({"parecer": "x", "fontes_citadas": [], "fundamentos": [f]}), dados)


def test_sequencia_longa_de_digitos_nao_trava_o_parecer():
    inicio = time.perf_counter()
    with pytest.raises(L.ParecerInconsistente):
        _parecer("interpretacao", "1" * 20000 + ",5")
    assert time.perf_counter() - inicio < 2


def test_referencia_a_dispositivo_numerado_nao_e_valor():
    _parecer("para_concluir", "Conferir o anexo 1.2, o item 3.1 e a cláusula 2.1 da ficha técnica.")


def test_percentual_inventado_nao_passa_por_codigo_do_item():
    with pytest.raises(L.ParecerInconsistente):
        _parecer("evidencia", "Alíquota de 18% no XML.", cprod="18", ncm="18069000")


@pytest.mark.parametrize("conclusao", ["Item sem inconsistências.", "Tudo certo, o item está conforme.",
                                       "Não há divergências; item regular.", "Nota ok."])
def test_aprovacao_parafraseada_em_regra_inconclusiva_e_recusada(conclusao):
    with pytest.raises(L.ParecerInconsistente):
        _parecer("conclusao", conclusao)


def test_email_com_sequencia_longa_nao_trava_a_anonimizacao():
    inicio = time.perf_counter()
    anonimizar("1." * 20000 + " " + "-" * 20000)
    assert time.perf_counter() - inicio < 1


@pytest.mark.parametrize("texto", ["conta 1000,00", "conta 1.234,56", "conta 12/2026", "ag. 2026-12-19",
                                   "IE 2106.90.10", "im 1905.90.90", "a conta 2026 fecha"])
def test_rotulo_nao_destroi_valor_data_ou_ncm(texto):
    assert anonimizar(texto) == texto
