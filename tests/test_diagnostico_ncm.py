import csv
import io
import json

import pytest

from revisor_fiscal.catalogo_erp import ProdutoERP, importar
from revisor_fiscal.diagnostico_ncm import diagnosticar, para_csv


def _cadastro():
    produtos = []
    for i in range(12):
        produtos.append(ProdutoERP(f"A{i}", "", "19059090", "", f"BISCOITO RECHEADO MARCA{i} 100G"))
        produtos.append(ProdutoERP(f"B{i}", "", "39232190", "", f"SACO LIXO PRETO {i}0 LITROS"))
        produtos.append(ProdutoERP(f"C{i}", "", "22021000", "", f"REFRIGERANTE COLA SABOR{i}"))
    # Base grande de NCMs variados: nenhum dos NCMs acima passa de 10% do cadastro.
    produtos += [ProdutoERP(f"F{i}", "", f"{10000000 + i // 5}", "", f"ITEM{chr(65 + i % 26)}{chr(65 + i // 26)} DIVERSO")
                 for i in range(200)]
    # NCM padrão: concentra mais de 10% do cadastro
    produtos += [ProdutoERP(f"P{i}", "", "69041000", "", f"PRODUTO QUALQUER {i}") for i in range(28)]
    produtos.append(ProdutoERP("X1", "", "69041000", "", "BISCOITO RECHEADO MORANGO"))
    produtos.append(ProdutoERP("X2", "", "39232190", "", "BISCOITO RECHEADO CHOCOLATE"))  # capítulo errado
    produtos.append(ProdutoERP("X3", "", "19059010", "", "BISCOITO RECHEADO BAUNILHA"))  # só o subitem difere
    return produtos


def test_ncm_padrao_lista_todos_os_produtos_e_sugere_pelo_nome():
    d = diagnosticar(_cadastro())
    assert [c["ncm"] for c in d["concentrados"]] == ["69041000"]
    do_padrao = {s["codigo"]: s for s in d["suspeitos"] if s["ncm_atual"] == "69041000"}
    assert len(do_padrao) == 29  # todos, mesmo os sem sugestão
    assert do_padrao["P0"]["ncm_sugerido"] is None and do_padrao["P0"]["confianca"] == "sem sugestão"
    assert do_padrao["X1"]["ncm_sugerido"] == "19059090" and do_padrao["X1"]["confianca"] == "alta"


def test_capitulo_diferente_vem_antes_do_subitem_e_ncm_coerente_nao_aparece():
    d = diagnosticar(_cadastro())
    por_codigo = {s["codigo"]: s for s in d["suspeitos"]}
    assert por_codigo["X2"]["nivel"] == "capitulo" and por_codigo["X2"]["ncm_sugerido"] == "19059090"
    assert por_codigo["X3"]["nivel"] == "subitem"
    assert not any(c.startswith(("A", "B", "C")) for c in por_codigo)
    ordem = [s["nivel"] for s in d["suspeitos"] if s["nivel"]]
    assert ordem == sorted(ordem, key=["capitulo", "posicao", "subitem"].index)


def test_uma_palavra_so_nao_basta_fora_do_ncm_padrao():
    produtos = _cadastro() + [ProdutoERP("Y1", "", "39232190", "", "COLA INDUSTRIAL")]
    assert "Y1" not in {s["codigo"] for s in diagnosticar(produtos)["suspeitos"]}


def test_gtin_invalido_e_duplicado():
    produtos = [ProdutoERP("1", "7891000100103", "19059090", "", "A"), ProdutoERP("2", "7891000100103", "19059090", "", "B"),
                ProdutoERP("3", "1234", "19059090", "", "C"), ProdutoERP("4", "", "19059090", "", "D")]
    d = diagnosticar(produtos, limite_concentracao=2)
    assert d["resumo"]["sem_gtin_valido"] == 2
    assert d["gtin_duplicados"] == [{"gtin": "07891000100103", "produtos": ["1", "2"]}]


def test_csv_abre_no_excel_e_traz_evidencia():
    saida = para_csv(diagnosticar(_cadastro()))
    assert saida.startswith("﻿")
    linhas = list(csv.reader(io.StringIO(saida[1:]), delimiter=";"))
    assert linhas[0][:5] == ["Código", "Produto", "NCM atual", "NCM sugerido", "Confiança"]
    assert any(l[0] == "X2" and "BISCOITO" in l[-1] for l in linhas)


def test_tabela_com_coluna_produto_preenche_o_nome():
    produtos = importar("Código\tProduto\tGTIN\tNCM\tCEST\n10\tBUCHA 6MM\t\t69041000\t\n")
    assert produtos == [ProdutoERP("10", "", "69041000", "", "BUCHA 6MM")]


def test_ncm_padrao_usa_o_cest_do_cadastro_como_evidencia_oficial(tmp_path):
    import json as _json
    from revisor_fiscal.cest import CatalogoCEST, hash_snapshot
    dados = {"fonte": "teste", "consulta": "2026-11-29", "registros_lidos": 1, "registros_fora_extracao": 0,
             "registros": [{"anexo": "X", "item": "1.0", "cest": "0801800", "prefixos": ["8213"], "descricao": "Tesouras"}]}
    dados["snapshot_sha256"] = hash_snapshot(dados)
    (tmp_path / "c.json").write_text(_json.dumps(dados), encoding="utf-8")
    produtos = _cadastro() + [ProdutoERP("T1", "", "69041000", "0801800", "TESOURA USO GERAL")]
    d = diagnosticar(produtos, catalogo_cest=CatalogoCEST.carregar(tmp_path / "c.json"))
    t1 = next(s for s in d["suspeitos"] if s["codigo"] == "T1")
    assert (t1["confianca"], t1["ncm_sugerido"], t1["ncm_pelo_cest"]) == ("pelo CEST", "8213", ["8213"])
    assert "Convênio ICMS 142/18" in t1["motivo"] and d["suspeitos"][0]["codigo"] == "T1" and d["resumo"]["pelo_cest"] == 1


def test_decisao_do_fiscal_oculta_o_apontamento_enquanto_o_ncm_nao_mudar():
    base = diagnosticar(_cadastro())
    assert any(s["codigo"] == "X2" for s in base["suspeitos"])
    d = diagnosticar(_cadastro(), mantidos={("X2", "39232190")})
    assert not any(s["codigo"] == "X2" for s in d["suspeitos"]) and d["resumo"]["mantidos_pelo_fiscal"] == 1
    # NCM do produto mudou depois da decisão: o apontamento volta.
    mudou = [p if p.codigo != "X2" else ProdutoERP("X2", "", "39232110", "", p.nome) for p in _cadastro()]
    assert any(s["codigo"] == "X2" for s in diagnosticar(mudou, mantidos={("X2", "39232190")})["suspeitos"])
