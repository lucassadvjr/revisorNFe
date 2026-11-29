import json
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.parser import ler_nfe

RAIZ = Path(__file__).resolve().parents[1]


def test_busca_filtra_vigencia_uf_e_item(tmp_path: Path) -> None:
    banco = tmp_path / "legal.sqlite3"
    arquivo = tmp_path / "fontes.json"
    fontes = json.loads((RAIZ / "exemplo-base-legal.json").read_text(encoding="utf-8"))
    fontes[0].update(ncm="16010000", cfop="5405", fim="2026-11-27")
    arquivo.write_text(json.dumps(fontes), encoding="utf-8")
    base = BaseLegal(banco)
    base.importar(arquivo)
    base.importar(arquivo)
    nota = ler_nfe(RAIZ / "exemplo.xml")
    referencias = BaseLegal(banco).buscar(nota)
    assert len(referencias) == 1
    assert referencias[0]["itens"] == [2]
    assert not base.buscar(replace(nota, emissao=date(2026, 11, 28)))
    assert not base.buscar(replace(nota, emissao=date(2026, 4, 5)))
    assert not base.buscar(replace(nota, uf_emitente="MG"))
