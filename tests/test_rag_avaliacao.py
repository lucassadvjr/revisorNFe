"""Harness de avaliação do RAG (.claude/evals/rag-legislacao.md)."""
import json

import pytest

from revisor_fiscal.rag.avaliacao import (
    VetorizadorLexical, avaliar, buscador_local, conjunto_cbenef, main)
from revisor_fiscal.rag.ingestao import dividir_por_artigo

META = {"prefixo": "RICMS-SP-AnexoI", "titulo": "RICMS/SP, Anexo I", "url": "https://x.gov.br",
        "inicio": "2000-12-01", "fim": None, "uf_destinatario": "SP"}


def _trechos():
    return dividir_por_artigo(
        "Artigo 9º (BANCO DE ALIMENTOS) - Saída, por doação, de produtos alimentícios a banco de alimentos.\n"
        "Artigo 10 (AMOSTRA GRÁTIS) - Saída de amostra grátis de diminuto valor comercial.\n"
        "Artigo 11 (CADEIRA DE RODAS) - Saída de cadeira de rodas e próteses " + "x " * 2500, META)


def test_conjunto_cbenef_so_inclui_perguntas_com_resposta_no_corpus():
    codigos = {
        "SP010090": {"descricao_abreviada": "Isenção · BANCO DE ALIMENTOS", "dispositivo": "Artigo 009 do Anexo I do RICMS"},
        "SP010110": {"descricao_abreviada": "Isenção · CADEIRA DE RODAS", "dispositivo": "Artigo 11 do Anexo I do RICMS"},
        "SP010990": {"descricao_abreviada": "Isenção · OUTRO", "dispositivo": "Artigo 99 do Anexo I do RICMS"},
        "SP040100": {"descricao_abreviada": "Receita bruta", "dispositivo": "Decreto 1/2000"},
    }
    conjunto = conjunto_cbenef(codigos, _trechos())
    assert conjunto == [
        {"id": "SP010090", "pergunta": "Isenção · BANCO DE ALIMENTOS", "esperado": "RICMS-SP-AnexoI-art9", "origem": "cbenef"},
        {"id": "SP010110", "pergunta": "Isenção · CADEIRA DE RODAS", "esperado": "RICMS-SP-AnexoI-art11", "origem": "cbenef"},
    ]


def test_grader_aceita_parte_do_artigo_e_calcula_metricas():
    perguntas = [{"id": "a", "pergunta": "q1", "esperado": "X-art1"},
                 {"id": "b", "pergunta": "q2", "esperado": "X-art2"},
                 {"id": "c", "pergunta": "q3", "esperado": "X-art3"}]
    respostas = {"q1": ["X-art1", "X-art9"],              # 1º lugar
                 "q2": ["X-art9", "X-art7", "X-art2-p2"],  # 3º lugar, parte do artigo
                 "q3": ["X-art30", "X-art9"]}              # art30 não é art3
    relatorio = avaliar(perguntas, lambda qs: [respostas[q] for q in qs], k=5)
    assert relatorio["total"] == 3
    assert relatorio["pass@1"] == pytest.approx(1 / 3)
    assert relatorio["pass@5"] == pytest.approx(2 / 3)
    assert relatorio["mrr@5"] == pytest.approx((1 + 1 / 3) / 3)
    assert [f["id"] for f in relatorio["falhas"]] == ["c"]
    assert relatorio["falhas"][0]["obtidos"] == ["X-art30", "X-art9"]


def test_avaliar_conjunto_vazio_recusa():
    with pytest.raises(ValueError, match="vazio"):
        avaliar([], lambda qs: [], k=5)


def test_vetorizador_lexical_e_deterministico_e_normalizado():
    v = VetorizadorLexical(dimensao=64)
    a, b = v.gerar(["Banco de alimentos", "BANCO DE ALIMENTOS"])
    assert a == b and len(a) == 64 and abs(sum(x * x for x in a) - 1) < 1e-9
    assert v.gerar([""])[0] == [0.0] * 64


def test_buscador_local_lexical_acha_o_artigo_pelo_titulo():
    buscar = buscador_local(_trechos(), VetorizadorLexical())
    [primeiro] = buscar(["Isenção · BANCO DE ALIMENTOS"])
    assert primeiro[0] == "RICMS-SP-AnexoI-art9"
    [cadeira] = buscar(["cadeira de rodas"])
    assert cadeira[0].startswith("RICMS-SP-AnexoI-art11")


def test_cli_grava_historico_e_falha_abaixo_do_minimo(tmp_path, capsys):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "anexo.txt").write_text("Artigo 9º (BANCO DE ALIMENTOS) - Doação.\nArtigo 10 (AMOSTRA GRÁTIS) - Amostra.",
                                      encoding="utf-8")
    (corpus / "anexo.meta.json").write_text(json.dumps(META), encoding="utf-8")
    tabela = tmp_path / "cbenef.json"
    tabela.write_text(json.dumps([{"codigos": {
        "SP010090": {"descricao_abreviada": "Isenção · BANCO DE ALIMENTOS", "dispositivo": "Artigo 9 do Anexo I do RICMS"},
        "SP010100": {"descricao_abreviada": "Isenção · AMOSTRA GRÁTIS", "dispositivo": "Artigo 10 do Anexo I do RICMS"},
    }}]), encoding="utf-8")
    log = tmp_path / "eval.log"
    argumentos = ["--corpus", str(corpus), "--cbenef", str(tabela), "--log", str(log)]
    assert main(argumentos + ["--minimo", "0.9"]) == 0
    registro = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert registro["motor"] == "lexical" and registro["pass@5"] == 1.0 and registro["total"] == 2
    assert "falhas" not in registro and registro["data"]
    assert main(argumentos + ["--minimo", "1.01"]) == 1
    assert "abaixo do mínimo" in capsys.readouterr().out
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2
