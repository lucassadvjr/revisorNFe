import json

import pytest

from revisor_fiscal.catalogo_erp import ProdutoERP
from revisor_fiscal.cest import CatalogoCEST, hash_snapshot
from revisor_fiscal.diagnostico_cest import conferir_cest_cadastro, para_csv


@pytest.fixture
def catalogo(tmp_path):
    dados = {"fonte": "teste", "consulta": "2026-11-29", "registros_lidos": 2, "registros_fora_extracao": 0,
             "registros": [
                 {"anexo": "XVII", "item": "1.0", "cest": "1700100", "prefixos": ["19059090"], "descricao": "Produtos de padaria"},
                 {"anexo": "II", "item": "2.0", "cest": "0100200", "prefixos": ["3917"], "descricao": "Tubos de plástico"}]}
    dados["snapshot_sha256"] = hash_snapshot(dados)
    caminho = tmp_path / "cest.json"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return CatalogoCEST.carregar(caminho)


def _p(codigo, ncm, cest="", nome=""):
    return ProdutoERP(codigo, "", ncm, cest, nome or f"PRODUTO {codigo}")


def test_sem_cest_agrupa_por_ncm_com_descricao_do_convenio(catalogo):
    d = conferir_cest_cadastro([_p("1", "19059090"), _p("2", "19059090"), _p("3", "22021000")], catalogo)
    assert d["resumo"]["sem_cest_que_pode_exigir"] == 2 and d["resumo"]["ncms_sem_cest"] == 1
    grupo = d["sem_cest"][0]
    assert grupo["ncm"] == "19059090" and grupo["produtos"] == 2
    assert grupo["candidatos"][0]["descricao"] == "Produtos de padaria" and grupo["prefixo_mais_longo"] == 8


def test_cest_incompativel_mostra_o_ncm_que_o_convenio_associa(catalogo):
    d = conferir_cest_cadastro([_p("1", "69041000", "0100200"), _p("2", "39172900", "0100200")], catalogo)
    assert [x["codigo"] for x in d["cest_incompativel"]] == ["1"]
    assert d["cest_incompativel"][0]["ncm_do_cest"] == ["3917"]


def test_cest_inexistente_e_ncm_invalido(catalogo):
    d = conferir_cest_cadastro([_p("1", "19059090", "9999999"), _p("2", "1905", ""), _p("3", "abcdefgh", "")], catalogo)
    assert d["resumo"]["cest_inexistente_no_snapshot"] == 1 and d["resumo"]["produtos_com_ncm"] == 1


def test_csv_e_fonte(catalogo):
    d = conferir_cest_cadastro([_p("1", "19059090"), _p("2", "69041000", "0100200")], catalogo)
    csv_texto = para_csv(d)
    assert csv_texto.startswith("﻿Situação;NCM") and "Produtos de padaria" in csv_texto and "3917" in csv_texto
    assert d["fonte"]["snapshot_sha256"] == catalogo.snapshot_sha256 and "limites" in d
