"""Livro III do RICMS/SP (diversas atividades e regimes especiais) no corpus; fecha o vínculo do cBenef SP070051."""
from pathlib import Path

from revisor_fiscal.rag.ingestao import ler_corpus

RAIZ = Path(__file__).resolve().parents[1]


def test_corpus_traz_arts_447_e_448():
    codigos = {t.codigo for t in ler_corpus(RAIZ / "corpus" / "ricms-sp")}
    assert {"RICMS-SP-art447", "RICMS-SP-art448"} <= {c.split("-p")[0] for c in codigos}


def test_livro_iii_sem_notas_editoriais_nem_rodape():
    texto = (RAIZ / "corpus" / "ricms-sp" / "livro_III.txt").read_text(encoding="utf-8")
    assert "Nota LegisWeb" not in texto and "ASSINAR O LEGISWEB" not in texto


def test_sp070051_vinculado_na_base_legal():
    assert "SP070051" in (RAIZ / "base-legal-cbenef-sp.json").read_text(encoding="utf-8")
