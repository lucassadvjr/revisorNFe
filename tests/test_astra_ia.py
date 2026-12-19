import json

import pytest

from revisor_fiscal.pesquisa_ia import validar


@pytest.mark.parametrize("alteracao", [
    {"indice": False}, {"indice": 0.0}, {"indice": []}, {"decisao": []},
    {"justificativa": ["texto"]}, {"evidencias": ["web", "inventada"]},
    {"evidencias": ["web", 1]}, {"dado_faltante": {}},
])
def test_malformada_nao_decide(alteracao):
    assert executar([alteracao]) == "inconclusivo"


def test_indice_duplicado_ou_fora_do_lote():
    with pytest.raises(ValueError):
        executar([{}, {}])
    assert executar([{}, {"indice": 1}]) == "inconclusivo"
    assert executar([{}, {"indice": -1}]) == "inconclusivo"


def executar(alteracoes):
    alerta = dict(alerta="teste", evidencias=[], codigo="CREDITO_SIMPLES_DIVERGE", severidade="alerta")
    base = dict(indice=0, decisao="correto", justificativa="teste", evidencias=["web"], dado_faltante="")
    bruto = json.dumps({"decisoes": [base | item for item in alteracoes]})
    return validar([alerta], bruto, [{"url": "https://legislacao.fazenda.sp.gov.br"}])[0]["decisao"]

@pytest.mark.parametrize("refs", [["motor"], ["xml"], ["xml", "motor"], ["web"], ["motor", "xml", "web"]])
def test_fonte_generica_nao_resolve(refs):
    alerta = dict(alerta="teste", evidencias=[{"id": "motor"}, {"id": "xml"}],
                  codigo="CREDITO_SIMPLES_DIVERGE", severidade="alerta")
    bruto = json.dumps({"decisoes": [dict(indice=0, decisao="divergente", justificativa="OK",
                                         evidencias=refs, dado_faltante="")]})
    assert validar([alerta], bruto, [{"url": "https://www.gov.br/saude/"}])[0]["decisao"] == "inconclusivo"


def test_contexto_da_pesquisa(monkeypatch):
    from revisor_fiscal import pesquisa_ia as ia
    alerta = dict(alerta="teste", pergunta="teste", evidencias=[], codigo="teste", severidade="alerta")
    monkeypatch.setattr(ia, "montar_pacote", lambda *_: ([alerta], []))

    class Provedor:
        def completar(self, sistema, usuario, esquema):
            assert "empresas de São Paulo" not in sistema
            assert json.loads(usuario)["operacao"] == contexto
            return '{"decisoes":[]}'

    for uf, dia in [("GO", "2023-01-01"), ("SP", "2026-12-01")]:
        contexto = dict(uf_emitente="SP", uf_destinatario=uf, emissao=dia)
        ia.pesquisar(Provedor(), dict(contexto, cnpj="privado"), ["teste"])


URL = "https://legislacao.fazenda.sp.gov.br/Paginas/art391.aspx"
CIT = dict(url=URL, dispositivo="art. 391", vigencia="2026-01-01",
           excerto="Nas operações com mercadoria da posição 8509.40 aplica-se a regra prevista neste artigo do regulamento.")


def _divergente(justificativa, operacao=None, citacoes=(CIT,)):
    alerta = dict(alerta="teste", evidencias=[{"id": "motor", "texto": "m"}, {"id": "xml", "texto": "{}"}],
                  codigo="CREDITO_SIMPLES_DIVERGE", severidade="alerta", emissao="2026-10-01",
                  ancoras={"ncm": "85094010"})
    bruto = json.dumps({"decisoes": [dict(indice=0, decisao="divergente", justificativa=justificativa,
                                         evidencias=["xml", "motor"], citacoes=list(citacoes), dado_faltante="")]})
    return validar([alerta], bruto, [{"url": URL}], operacao)[0]["decisao"]


def test_divergente_sem_citacao_nao_vale():
    """A34: justificativa sem citação de norma válida não sustenta divergência."""
    assert _divergente("A nota está errada conforme a legislação vigente.", citacoes=()) == "inconclusivo"


def test_divergente_de_outra_uf_nao_vale():
    """A33: justificativa baseada em UF alheia à operação não se aplica à nota."""
    op = {"uf_emitente": "SP", "uf_destinatario": "SP", "emissao": "2026-10-01"}
    assert _divergente("Pelo RICMS de SP, o CFOP 5102 diverge.", op) == "divergente"
    assert _divergente("Pelo RICMS do PR, o CFOP 5102 diverge.", op) == "inconclusivo"
    assert _divergente("Pelo RICMS do PR, o CFOP 5102 diverge.", None) == "divergente"
