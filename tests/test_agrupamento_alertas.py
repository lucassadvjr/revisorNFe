"""Agrupamento dos alertas por regra, separando informativos dos que pedem ação."""
from revisor_fiscal.agrupamento import agrupar_alertas


def _achado(codigo: str, item: int | None, mensagem: str, severidade: str = "alerta") -> dict:
    return {"codigo": codigo, "regra": codigo, "item": item, "severidade": severidade,
            "mensagem": mensagem, "fonte": "https://exemplo"}


def test_agrupa_mesmo_codigo_e_lista_itens_ordenados():
    achados = [_achado("IBSCBS_ENQUADRAMENTO_PENDENTE", 3, "Item 3: IBS/CBS pendente"),
               _achado("IBSCBS_ENQUADRAMENTO_PENDENTE", 1, "Item 1: IBS/CBS pendente")]
    grupos = agrupar_alertas(achados)
    assert len(grupos) == 1
    assert grupos[0]["codigo"] == "IBSCBS_ENQUADRAMENTO_PENDENTE"
    assert grupos[0]["itens"] == [1, 3]
    assert grupos[0]["quantidade"] == 2
    assert grupos[0]["tipo"] == "acao"
    assert grupos[0]["exemplo"] == "Item 3: IBS/CBS pendente"


def test_compativel_e_informativo_e_separado_do_sem_correspondencia():
    achados = [_achado("NAO_CLASSIFICADO", 1, "Item 1: Produto compatível com o inciso XIV do art. 3º"),
               _achado("NAO_CLASSIFICADO", 2, "Item 2: Produto sem correspondência verificada")]
    grupos = agrupar_alertas(achados)
    tipos = {g["tipo"]: g["itens"] for g in grupos}
    assert tipos == {"acao": [2], "informativo": [1]}
    assert grupos[0]["tipo"] == "acao"  # os que pedem ação vêm primeiro


def test_ignora_erros_e_cobertura_e_aceita_alerta_da_nota():
    achados = [_achado("CNPJ_INVALIDO", None, "CNPJ inválido", "erro"),
               _achado("CEST_CATALOGO_PARCIAL", None, "recorte", "cobertura"),
               _achado("REGIME_DESTINATARIO_PENDENTE", None, "Regime pendente")]
    grupos = agrupar_alertas(achados)
    assert [g["codigo"] for g in grupos] == ["REGIME_DESTINATARIO_PENDENTE"]
    assert grupos[0]["itens"] == []
    assert grupos[0]["quantidade"] == 1


def test_lista_vazia():
    assert agrupar_alertas([]) == []
