"""Livro I do RICMS/SP no corpus (arts. 1 a 259) e vínculo dos cBenef SP07 (não incidência, art. 7º)."""
import json
from pathlib import Path

from revisor_fiscal.rag.ingestao import ler_corpus
from revisor_fiscal.rag.vincular_cbenef import vincular

RAIZ = Path(__file__).resolve().parents[1]


def _trechos():
    return ler_corpus(RAIZ / "corpus" / "ricms-sp")


def test_corpus_traz_artigos_do_livro_i():
    codigos = {t.codigo.split("-p")[0] if "-p" in t.codigo else t.codigo for t in _trechos()}
    assert {"RICMS-SP-art1", "RICMS-SP-art7", "RICMS-SP-art37", "RICMS-SP-art254-A", "RICMS-SP-art259"} <= codigos


def test_livro_i_sem_notas_editoriais_nem_rodape():
    texto = (RAIZ / "corpus" / "ricms-sp" / "livro_I.txt").read_text(encoding="utf-8")
    assert "Nota LegisWeb" not in texto and "ASSINAR O LEGISWEB" not in texto


def test_cbenef_sp07_do_artigo_7_ganham_vinculo():
    codigos = json.loads((RAIZ / "cbenef-sp-20260901.json").read_text(encoding="utf-8-sig"))[-1]["codigos"]
    fontes, _ = vincular({k: v for k, v in codigos.items() if k.startswith("SP07")}, _trechos())
    assert any(f["codigo"] == "SP070010" or "SP070010" in json.dumps(f) for f in fontes)


def test_base_legal_gerada_inclui_sp07():
    base = (RAIZ / "base-legal-cbenef-sp.json").read_text(encoding="utf-8")
    assert "SP070010" in base
