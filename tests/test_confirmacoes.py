"""Fila de confirmação por produto (revisor_fiscal/confirmacoes.py) e cruzamento de sinais do CEST."""
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.cest import CatalogoCEST
from revisor_fiscal.confirmacoes import aplicar, chave_produto, fila
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.semantica import Semantica, chave_texto
from revisor_fiscal.validators import conferir_enquadramento_cest

RAIZ = Path(__file__).resolve().parents[1]
PRESUMIDO = {"tema": "cest", "grau": "presumido", "base": "palavras"}


def test_chave_prefere_gtin_valido_e_cai_no_codigo_do_fornecedor():
    assert chave_produto("7891000100103", "123", "A1") == "gtin:7891000100103"
    assert chave_produto("2000001005149", "123", "A1") == "cprod:123:A1"   # GTIN de uso restrito
    assert chave_produto("", "", "") is None


def test_confirmacao_do_contador_promove_e_rejeicao_refuta():
    confirmado = aplicar([PRESUMIDO], {"cest": {"decisao": "confirmado", "por": "contador", "em": "2026-12-17"}})
    assert confirmado[0]["grau"] == "comprovado_norma" and "contador" in confirmado[0]["base"]
    rejeitado = aplicar([PRESUMIDO], {"cest": {"decisao": "rejeitado", "por": "contador", "em": "2026-12-17"}})
    assert rejeitado[0]["grau"] == "refutado"
    assert aplicar([PRESUMIDO], {}) == [PRESUMIDO]


def test_fila_agrupa_o_mesmo_produto_e_ordena_por_ocorrencias():
    entradas = [{"chave": "gtin:1", "descricao": "A", "provas": [PRESUMIDO]},
                {"chave": "gtin:1", "descricao": "A", "provas": [PRESUMIDO]},
                {"chave": "gtin:2", "descricao": "B", "provas": [PRESUMIDO]},
                {"chave": "gtin:3", "descricao": "C", "provas": [{**PRESUMIDO, "grau": "comprovado_norma"}]},
                {"chave": None, "descricao": "D", "provas": [PRESUMIDO]}]
    resultado = fila(entradas)
    assert [(f["chave"], f["ocorrencias"]) for f in resultado] == [("gtin:1", 2), ("gtin:2", 1)]


def test_cest_declarado_comprovado_quando_ncm_palavras_e_semantica_concordam():
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json")
    emissao = date(2026, 11, 20)
    item = replace(ler_nfe(RAIZ / "exemplo.xml").itens[0], ncm="19022000", cest="1704802", cfop="5102", cst="00",
                   descricao="MASSA RAVIOLI TOMATE E MUSSARELA 250G", icms_st=None, icms_st_retido=None)
    sem_sinal = conferir_enquadramento_cest(item, catalogo, emissao)
    assert sem_sinal["prova"]["grau"] == "presumido"
    linhas = [r for r in catalogo.buscar("19022000", None) if r.vigencia_em(emissao) is True]
    vetores = {chave_texto(r.descricao): ([1.0, 0.0] if r.cest == "1704802" else [0.0, 1.0]) for r in linhas}
    semantica = Semantica("m", vetores, {item.descricao: [1.0, 0.05]})
    cruzado = conferir_enquadramento_cest(item, catalogo, emissao, semantica=semantica)
    assert cruzado["prova"]["grau"] == "comprovado_norma"
    assert "concordam" in cruzado["prova"]["base"]
