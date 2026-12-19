"""Referências fiscais literais e seleção de fontes sob orçamento fixo."""
from dataclasses import replace
from datetime import date

import pytest

from revisor_fiscal.models import Item, Nota
from revisor_fiscal.rag.ingestao import Trecho
from revisor_fiscal.rag.recuperador import consulta_do_item, filtro_da_rota

DIA = date(2026, 12, 17)
MODELO = "m"
BASE = Trecho("A", "Norma", "https://appasp.economia.go.gov.br/x", "Revoga o GO811023.",
              "2026-01-01", None, "*", uf_emitente="GO")
ITEM = Item(1, "ALIMENTO", "19059090", "1706000", "20", None, "GO811023", "6102")


@pytest.mark.parametrize("texto,esperado", [
    ("GO811023, GO822010; GO811023", ["GO811023", "GO822010"]),
    ("go811023", ["GO811023"]), ("XGO811023 / GO8110230 / GO81102", []),
    ("AB811023 e 12345678901234", []), ("(SP040200); (MG123456)", ["MG123456", "SP040200"]),
])
def test_payload_extrai_so_codigos_literais(texto, esperado):
    t = replace(BASE, texto=texto)
    assert t.payload(MODELO).get("codigos_cbenef", []) == esperado


def test_contexto_editorial_nao_cria_mencao_legal():
    assert replace(BASE, texto="Sem código", contexto_busca="GO811023").payload(MODELO).get("codigos_cbenef", []) == []


@pytest.mark.parametrize("item,campos", [
    (ITEM, ["CST 20", "cBenef GO811023"]),
    (replace(ITEM, cst=None, csosn="201", cbenef=None), ["CSOSN 201"]),
    (replace(ITEM, cst="20x", csosn="123456789", cbenef="12345678901234"), []),
    (replace(ITEM, cst="70", cbenef="  go811023 "), ["CST 70", "cBenef GO811023"]),
])
def test_consulta_inclui_apenas_codigos_fiscais_validos(item, campos):
    texto = consulta_do_item(item)
    assert texto == "ALIMENTO | NCM 19059090 | CEST 1706000 | CFOP 6102" + "".join(" | " + c for c in campos)


def test_match_de_lista_com_mesma_semantica_qdrant():
    from revisor_fiscal.rag.cache import _atende
    payload = {"codigos_cbenef": ["GO811023", "GO822010"]}
    assert _atende(payload, {"key": "codigos_cbenef", "match": {"value": "GO811023"}})
    assert not _atende(payload, {"key": "codigos_cbenef", "match": {"value": "GO81102"}})
    assert _atende(payload, {"key": "codigos_cbenef", "match": {"any": ["GO822010", "GO111111"]}})
    assert not _atende({}, {"key": "codigos_cbenef", "match": {"value": "GO811023"}})


def _ponto(t, score):
    return {"payload": t.payload(MODELO), "score": score}


def test_busca_exata_usa_mesmo_vetor_e_filtros_e_nao_duplica():
    from revisor_fiscal.rag.recuperador import buscar_com_reserva_origem
    geral = replace(BASE, codigo="G", texto="Outro assunto", uf_emitente="*")
    origem = replace(BASE, codigo="O", texto="Outro assunto")
    consulta = {"query": [1., 0.], "filter": filtro_da_rota("GO", "SP", DIA, MODELO),
                "limit": 4, "score_threshold": .37}

    class Cliente:
        def buscar_lote(self, nome, fila):
            assert len(fila) == 3
            assert fila[2]["query"] == consulta["query"]
            assert fila[2]["filter"]["must"] == consulta["filter"]["must"] + [
                {"key": "codigos_cbenef", "match": {"value": "GO811023"}}]
            assert "score_threshold" not in fila[2]
            return [[_ponto(geral, .9)], [_ponto(origem, .8)], [_ponto(BASE, .1)]]

    [resp] = buscar_com_reserva_origem(Cliente(), "c", [consulta], ["GO"], ["GO811023"])
    assert [p["payload"]["codigo"] for p in resp] == ["A", "G", "O"]
    assert resp[0]["criterio_busca"] == "cbenef_literal"
    assert consulta["score_threshold"] == .37


@pytest.mark.parametrize("origem,destino,emissao,esperado", [
    ("GO", "SP", "2026-12-17", True), ("GO", "SP", "2025-12-31", False),
    ("SP", "SP", "2026-12-17", False), ("GO", "MG", "2026-12-17", False),
])
def test_avaliacao_exata_respeita_vigencia_e_rota(origem,destino,emissao,esperado):
    from revisor_fiscal.rag.avaliacao import buscar_contextual_local, VetorizadorLexical
    # A é GO→SP; B compartilha palavras, mas só traz outro código.
    a = replace(BASE, uf_destinatario="SP")
    b = replace(BASE, codigo="B", texto="Benefício fiscal código GO811024", uf_emitente="*")
    [resposta] = buscar_contextual_local([{"pergunta": "Código GO811023 benefício fiscal", "origem": origem,
                                          "destino": destino, "emissao": emissao}], [a, b], VetorizadorLexical(), 1)
    assert ("A" in resposta) == esperado


def test_codigo_exato_no_item_nao_inferencia_da_descricao():
    from revisor_fiscal.rag.recuperador import RecuperadorLegislacao
    class Vet:
        modelo = MODELO
        def gerar(self, textos, tarefa):
            assert len(textos) == 2
            return [[1., 0.]] * 2
    class Cliente:
        def buscar_lote(self, nome, consultas):
            assert len(consultas) == 5  # duas globais/GO + uma exata
            return [[] for _ in consultas]
    item2 = replace(ITEM, numero=2, descricao="ALIMENTO GO811023", cbenef=None)
    nota = Nota("55", "GO", "SP", True, DIA, "3", (ITEM, item2))
    assert RecuperadorLegislacao(Cliente(), Vet()).buscar(nota) == []


def test_limite_de_fontes_prioriza_itens_ainda_sem_referencia():
    from revisor_fiscal.rag.recuperador import selecionar_fontes
    fontes = [{"codigo": f"A{i}", "similaridade": .99 - i/100, "itens": [1]} for i in range(20)]
    fontes += [{"codigo": "B", "similaridade": .5, "itens": [2]},
               {"codigo": "C", "similaridade": .4, "itens": [3, 4]}]
    resp = selecionar_fontes(fontes, 20)
    assert len(resp) == 20 and len({f["codigo"] for f in resp}) == 20
    assert {n for f in resp for n in f["itens"]} == {1, 2, 3, 4}
    assert fontes[0]["codigo"] == "A0"


def test_selecao_estavel_e_respeita_limite():
    from revisor_fiscal.rag.recuperador import selecionar_fontes
    fontes = [{"codigo": "B", "similaridade": .5, "itens": [1]},
              {"codigo": "A", "similaridade": .5, "itens": [2]}]
    assert selecionar_fontes(fontes, 0) == []
    assert selecionar_fontes(fontes, 1)[0]["codigo"] == "A"
    assert selecionar_fontes(list(reversed(fontes)), 1)[0]["codigo"] == "A"
