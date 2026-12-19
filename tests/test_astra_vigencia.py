from datetime import date

import pytest

from revisor_fiscal.cbenef_go import carregar, validar_cbenef_go
from revisor_fiscal.models import Item
from revisor_fiscal.rag.cache import _atende
from revisor_fiscal.rag.recuperador import filtro_da_rota


@pytest.mark.parametrize("dia,crt,exige", [
    ("2023-01-01", "3", False), ("2023-02-28", "3", False), ("2023-06-30", "3", False),
    ("2023-07-01", "3", True), ("2023-07-01", "1", False),
])
def test_go_prorrogacao(dia, crt, exige):
    item = Item(numero=1, descricao="Teste", ncm="10063021", cest=None, cst="20", csosn=None,
                cbenef=None, cfop="5102", grupo_icms="ICMS20")
    assert bool(validar_cbenef_go(item, date.fromisoformat(dia), crt, carregar())) == exige


@pytest.mark.parametrize("codigo,dia,aceita", [
    ("RICMS-SP-art391", "2001-01-01", False),
    ("RICMS-SP-art391", "2026-06-02", False),
    ("RICMS-SP-art391", "2026-06-03", True),
    ("RICMS-SP-AnexoII-art39-p2", "2024-12-31", False),
    ("RICMS-SP-AnexoII-art39-p2", "2025-01-01", True),
    ("RICMS-SP-AnexoII-art39-p2", "2026-12-31", True),
    ("RICMS-SP-AnexoII-art39-p2", "2027-01-01", False),
    ("outra", "2001-01-01", True),
])
def test_recorte_temporal(codigo, dia, aceita):
    ponto = dict(codigo=codigo, uf_destinatario="SP", modelo_embeddings="m",
                 inicio_dia=date(2000, 12, 1).toordinal(), fim_dia=date.max.toordinal())
    filtro = filtro_da_rota("SP", "SP", date.fromisoformat(dia), "m")
    assert _atende(ponto, filtro) == aceita


def test_go_decreto_no_acervo():
    from pathlib import Path
    from revisor_fiscal.rag.ingestao import ler_corpus

    acervo = ler_corpus(Path(__file__).resolve().parents[1] / "corpus" / "legislacao-go")
    decreto = next(t for t in acervo if t.codigo == "GO-DECRETO-10226-2023-art1-2")
    assert decreto.uf_emitente == "GO" and "01/07/2023" in decreto.texto
    assert decreto.url.endswith("/D_10226.htm")
