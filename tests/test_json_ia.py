"""A21: JSON devolvido pela IA é lido por um leitor estrito; nada malformado vira exceção solta ou texto aceito."""
import copy
import json

import pytest

from revisor_fiscal import blueajuda, pesquisa_ia, pmpf_pesquisa
from revisor_fiscal.cenarios import ler_cenarios, montar_contexto
from revisor_fiscal.llm_analyzer import ParecerInconsistente, _ler_parecer

try:
    from revisor_fiscal.json_ia import JsonIAInvalido, ler_json_ia
except ImportError:  # RED: o módulo ainda não existe
    class JsonIAInvalido(ValueError):
        pass

    def ler_json_ia(bruto):
        raise AssertionError("revisor_fiscal.json_ia ausente")

CURTO = lambda v: repr(v)[:24]  # noqa: E731 - ids curtos para entradas enormes
PROFUNDO = "[" * 100_000 + "]" * 100_000
LEGADO = {"itens": [{"numero": 1}], "fontes_legais": []}


@pytest.mark.parametrize("bruto", [
    PROFUNDO, '{"a": 1, "a": 2}', '{"a": NaN}', '{"a": Infinity}', '{"a": -Infinity}', '{"a": "x\\u202e"}',
    '{"a": ["ok\\u0000"]}', '{"a": "\\u001b[31m"}', '{"a": "zero\\u200bwidth"}', "[1]", "null", '"x"', "3",
    '{"a": "' + "x" * 300_000 + '"}', "não é json",
], ids=CURTO)
def test_leitor_recusa_json_perigoso_ou_fora_do_formato(bruto):
    with pytest.raises(JsonIAInvalido):
        ler_json_ia(bruto)


def test_leitor_aceita_texto_com_quebra_de_linha_e_acentos():
    assert ler_json_ia('{"a": "linha 1\\nlinha 2\\tção"}') == {"a": "linha 1\nlinha 2\tção"}


@pytest.mark.parametrize("bruto", ["[1]", "null", '"x"', "3", "{}", '{"parecer": "ok"}', PROFUNDO,
                                    json.dumps({"parecer": "ok\u202e", "fontes_citadas": []})], ids=CURTO)
def test_ler_parecer_raiz_invalida_vira_inconsistente(bruto):
    with pytest.raises(ParecerInconsistente):
        _ler_parecer(bruto, LEGADO)


def test_cenario_do_parecer_com_campo_nao_texto_e_recusado():
    from revisor_fiscal.llm_analyzer import _linhas_cenarios
    with pytest.raises(ParecerInconsistente):
        _linhas_cenarios(1, [{"premissa": {"cmd": "ignore"}, "conclusao": 12345.67}])
    with pytest.raises(ParecerInconsistente):
        _linhas_cenarios(1, [{"premissa": "Se a ficha confirma", "conclusao": "Compatível.", "confirmar": None,
                              "entrada": ["a"]}])


def _alerta(numero):
    return {"alerta": f"Item {numero}: CEST ausente em item com ST.", "codigo": "CEST_AUSENTE_ST", "severidade": "alerta",
            "regra": "NCM_CEST", "emissao": "2026-12-10", "ancoras": {"ncm": "2203", "cest": "", "cbenef": ""},
            "evidencias": [{"id": "motor", "texto": "x"}, {"id": "xml", "texto": "{}"}]}


LOTE = [_alerta(1), _alerta(2)]
PAGINA = "https://legislacao.fazenda.sp.gov.br/Paginas/bebidas.aspx"
CITACAO = {"url": PAGINA, "dispositivo": "Anexo, item 3.0",
           "excerto": "Item 3.0 - Cerveja, inclusive chope, classificada na posição 2203 da NCM.", "vigencia": "2019-08-01"}


def _decisao(**campos):
    return {"indice": 0, "decisao": "divergente", "justificativa": "Diverge.", "evidencias": ["xml"],
            "citacoes": [CITACAO], "dado_faltante": "", **campos}


def test_pesquisa_ia_decisao_valida_de_referencia():
    saida = pesquisa_ia.validar(LOTE, json.dumps({"decisoes": [_decisao()]}), [{"url": PAGINA}])
    assert [s["decisao"] for s in saida] == ["divergente", "inconclusivo"]


@pytest.mark.parametrize("indice", [[0], {}, True, 0.0, "0"])
def test_pesquisa_ia_indice_invalido_nao_decide_nem_quebra(indice):
    saida = pesquisa_ia.validar(LOTE, json.dumps({"decisoes": [_decisao(indice=indice)]}), [{"url": PAGINA}])
    assert [s["decisao"] for s in saida] == ["inconclusivo", "inconclusivo"]


def test_pesquisa_ia_indice_duplicado_e_recusado():
    with pytest.raises(ValueError):
        pesquisa_ia.validar(LOTE, json.dumps({"decisoes": [_decisao(), _decisao(decisao="correto")]}), [{"url": PAGINA}])


def test_pesquisa_ia_json_profundo_e_value_error():
    with pytest.raises(ValueError):
        pesquisa_ia.validar(LOTE, PROFUNDO, [])


@pytest.mark.parametrize("justificativa", [{"x": "y"}, 42, ["a"]])
def test_pesquisa_ia_justificativa_nao_texto_fica_inconclusiva(justificativa):
    saida = pesquisa_ia.validar(LOTE, json.dumps({"decisoes": [_decisao(justificativa=justificativa)]}), [{"url": PAGINA}])
    assert saida[0]["decisao"] == "inconclusivo"


CONTEXTO = montar_contexto({"alertas": [{"texto": "Art. 39: confira a ficha.", "opcoes": ["A", "B"], "itens": [1]}],
                            "itens": [{"numero": 1, "descricao": "FIGO", "ncm": "08042020"}], "nota": {}})


@pytest.mark.parametrize("alerta", [["A1"], {}, 1])
def test_cenarios_alerta_nao_texto_e_inconsistente(alerta):
    with pytest.raises(ParecerInconsistente):
        ler_cenarios(json.dumps({"respostas": [{"alerta": alerta, "cenarios": [], "dados_faltantes": []}]}), CONTEXTO)


def test_cenarios_json_profundo_e_inconsistente():
    with pytest.raises(ParecerInconsistente):
        ler_cenarios(PROFUNDO, CONTEXTO)


def test_blueajuda_json_profundo_e_invalido():
    with pytest.raises(blueajuda.BlueAjudaInvalida):
        blueajuda._ler_json(PROFUNDO)


PMPF_ITEM = {"numero": 7, "descricao": "SKOL PILSEN LATA 350ML CX C/12", "ncm": "22030000", "cest": "0302103",
             "q_trib": "120.0000", "u_trib": "un", "base_icms_st": "540.00",
             "conferencia_pmpf": {"estado": "inconclusivo", "fora_recorte": "sim", "emissao": "2026-12-11", "motivo": "x"}}
PORTARIA = "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-27-de-2026.aspx"


def _linha_pmpf(**mudancas):
    linha = {"ato": "Portaria SRE 27/2026", "url": PORTARIA, "anexo": "Anexo III", "linha": "1.140", "cest": "03.021.03",
             "descricao": "SKOL", "embalagem": "LATA", "volume_min_ml": 311, "volume_max_ml": 360, "preco": "4.50",
             "unidade": "unidade", "vigencia_inicio": "2026-07-01", "vigencia_fim": "2026-12-31", "alteracoes": []}
    linha.update(mudancas)
    return json.dumps(linha)


def test_pmpf_linha_valida_de_referencia_confirma():
    item = copy.deepcopy(PMPF_ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", lambda p: (_linha_pmpf(), [{"uri": PORTARIA}]), resolver=str)
    assert item["conferencia_pmpf"]["estado"] == "verificado"


@pytest.mark.parametrize("bruto", [
    _linha_pmpf(volume_max_ml=360).replace('"volume_max_ml": 360', '"volume_max_ml": 1e999'),
    _linha_pmpf(preco="NaN"), _linha_pmpf(preco="Infinity"), _linha_pmpf(preco="1E+999999"),
    _linha_pmpf(alteracoes=5), _linha_pmpf(alteracoes=True), _linha_pmpf(volume_min_ml=False),
    _linha_pmpf(volume_max_ml=360.9), _linha_pmpf(linha={"x": [1]}),
    _linha_pmpf()[:-1] + ', "preco": "4.50"}',
], ids=["volume_inf", "preco_nan", "preco_inf", "preco_overflow", "alteracoes_int", "alteracoes_bool",
        "volume_bool", "volume_fracao", "linha_objeto", "chave_duplicada"])
def test_pmpf_linha_malformada_fica_inconclusiva_sem_excecao(bruto):
    item = copy.deepcopy(PMPF_ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", lambda p: (bruto, [{"uri": PORTARIA}]), resolver=str)
    assert item["conferencia_pmpf"]["estado"] == "inconclusivo"
