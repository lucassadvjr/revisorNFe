from pathlib import Path

import pytest

from revisor_fiscal.rag.ingestao import dividir_por_artigo, ler_corpus


def test_edicoes_paulistas():
    itens = {t.codigo: t for t in ler_corpus(Path(__file__).resolve().parents[1] / "corpus" / "ricms-sp")}
    novo = itens["RICMS-SP-art391"]
    assert novo.inicio == "2026-06-03"
    assert "Parágrafo único" not in novo.texto and "RECICLÁVEL" not in novo.texto
    assert "IV -" in novo.texto and "1020-1/02" in novo.texto
    antigo = itens["RICMS-SP-art391-2018"]
    assert (antigo.inicio, antigo.fim) == ("2018-12-01", "2026-06-02")
    assert "operações internas" in antigo.texto
    for sufixo in ("p1", "p2"):
        trecho = itens["RICMS-SP-AnexoII-art39-" + sufixo]
        assert (trecho.inicio, trecho.fim) == ("2025-01-01", "2026-12-31")
        assert "31 de dezembro de 2012" not in trecho.texto and "Nota Legisweb" not in trecho.texto
    assert "§ 6º" in trecho.texto


def test_marcador_desatualizado_interrompe_ingestao():
    meta = dict(prefixo="X", titulo="Teste", url="https://www.gov.br", inicio="2000-01-01",
                recortes={"1": {"cortar_antes": "ausente"}})
    with pytest.raises(ValueError, match="marcador"):
        dividir_por_artigo("Art. 1. Texto válido", meta)


def test_gabaritos_obrigacao_e_tabela():
    import json

    docs = Path(__file__).resolve().parents[1] / "docs"
    dados = {q["id"]: q for arquivo in docs.glob("rag-perguntas-go*.json")
             for q in json.loads(arquivo.read_text(encoding="utf8"))}
    assert dados["H-01"]["esperado"] == "GO-DECRETO-10226-2023-art1-2"
    assert dados["GO-03"]["esperado"] == "GO-IN-1518-2022-art2"
    assert "produz efeitos" in dados["GO-03"]["pergunta"]


def test_art288_redacao_2026_so_vale_desde_julho():
    """A02: redação do art. 288 dada pelo Decreto 70.498/2026, efeitos a partir de 01/07/2026."""
    itens = {t.codigo: t for t in ler_corpus(Path(__file__).resolve().parents[1] / "corpus" / "ricms-sp")}
    art = itens["RICMS-SP-art288"]
    assert art.inicio == "2026-07-01" and "banca de jornal" in art.texto


@pytest.mark.parametrize("codigo,inicio", [
    ("RICMS-SP-AnexoI-art184", "2026-01-01"),   # Decreto 70.125/2025
    ("RICMS-SP-art361-A", "2025-11-01"),        # Decreto 70.024/2025
    ("RICMS-SP-AnexoIII-art51", "2025-08-01"),  # Decreto 69.668/2025
    ("RICMS-SP-AnexoIII-art52", "2026-01-01"),  # Decreto 70.145/2025
])
def test_artigos_acrescentados_so_valem_desde_os_efeitos(codigo, inicio):
    """A02: artigo acrescentado com 'efeitos a partir de' não existia antes dessa data."""
    itens = {t.codigo: t for t in ler_corpus(Path(__file__).resolve().parents[1] / "corpus" / "ricms-sp")}
    trechos = [t for c, t in itens.items() if c == codigo or c.startswith(codigo + "-p")]
    assert trechos and all(t.inicio == inicio for t in trechos)
