"""Anexos XVII (empresas de comunicações) e XXI (artesão) do RICMS/SP no corpus; vínculo de SP019010, SP059001, SP059010."""
from pathlib import Path

from revisor_fiscal.rag.ingestao import ler_corpus

RAIZ = Path(__file__).resolve().parents[1]


def test_corpus_traz_artigos_citados_pela_tabela_cbenef():
    codigos = {t.codigo.split("-p")[0] for t in ler_corpus(RAIZ / "corpus" / "ricms-sp")}
    assert {"RICMS-SP-AnexoXVII-art8", "RICMS-SP-AnexoXXI-art2", "RICMS-SP-AnexoXXI-art3"} <= codigos


def test_anexos_sem_texto_de_outro_anexo():
    xvii = (RAIZ / "corpus" / "ricms-sp" / "anexo_XVII.txt").read_text(encoding="utf-8")
    xxi = (RAIZ / "corpus" / "ricms-sp" / "anexo_XXI.txt").read_text(encoding="utf-8")
    assert xvii.startswith("ANEXO XVII") and "ANEXO XVIII" not in xvii and "Nota LegisWeb" not in xvii
    assert xxi.startswith("ANEXO XXI") and "ANEXO XXII" not in xxi


def test_base_legal_inclui_os_tres_codigos():
    base = (RAIZ / "base-legal-cbenef-sp.json").read_text(encoding="utf-8")
    assert all(c in base for c in ("SP019010", "SP059001", "SP059010"))
