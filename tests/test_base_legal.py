from contextlib import closing
import json
import sqlite3
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.parser import ler_nfe

RAIZ = Path(__file__).resolve().parents[1]


def test_busca_filtra_vigencia_uf_e_item(tmp_path: Path) -> None:
    banco = tmp_path / "legal.sqlite3"
    arquivo = tmp_path / "fontes.json"
    fontes = json.loads((RAIZ / "exemplo-base-legal.json").read_text(encoding="utf-8"))[:1]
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


def test_fontes_vinculadas_por_cbenef_e_norma_nacional(tmp_path):
    from pathlib import Path as _P
    from revisor_fiscal.base_legal import BaseLegal
    from revisor_fiscal.parser import ler_nfe
    raiz = _P(__file__).resolve().parents[1]
    base = BaseLegal(tmp_path / "base.sqlite3")
    base.importar(raiz / "exemplo-base-legal.json")
    nota = ler_nfe(raiz / "tests" / "fixtures" / "predbc_invertido.xml")
    fontes = {f["codigo"]: f["itens"] for f in base.buscar(nota)}
    assert fontes["sp-ricms-an2-art3-cesta-2026"] == [1, 2, 3]
    assert "sp-ricms-an2-art39-2026" not in fontes  # nenhum item declara SP020390
    assert fontes["conv-icms-142-2018-cest"] == [1, 2, 3]


def test_busca_legal_filtra_uf_destinatario_mg(tmp_path: Path) -> None:
    arquivo = tmp_path / "fontes.json"
    fonte = {
        "dispositivo": "Referência oficial", "url": "https://www.fazenda.mg.gov.br/",
        "resumo": "Fonte candidata para conferência.", "inicio": "2023-07-01", "fim": None,
        "uf_emitente": "*", "geral": True,
    }
    arquivo.write_text(json.dumps([
        {**fonte, "codigo": "mg-destino", "uf_destinatario": "MG"},
        {**fonte, "codigo": "sp-destino", "uf_destinatario": "SP"},
        {**fonte, "codigo": "nacional", "uf_destinatario": "*"},
        {**fonte, "codigo": "legado-sp"},
    ]), encoding="utf-8")
    base = BaseLegal(tmp_path / "legal.sqlite3")
    base.importar(arquivo)
    nota = ler_nfe(RAIZ / "tests" / "fixtures" / "predbc_invertido.xml")
    nota_mg = replace(nota, uf_destinatario="MG")
    codigos = {fonte["codigo"] for fonte in base.buscar(nota_mg)}
    assert codigos == {"mg-destino", "nacional"}


def test_migracao_da_base_legal_mantem_destino_sp_legado(tmp_path: Path) -> None:
    banco = tmp_path / "legado.sqlite3"
    with closing(sqlite3.connect(banco)) as conexao, conexao:
        conexao.execute("""
            CREATE TABLE fontes_legais (
                codigo TEXT PRIMARY KEY, dispositivo TEXT NOT NULL, url TEXT NOT NULL,
                resumo TEXT NOT NULL, inicio TEXT NOT NULL, fim TEXT, uf_emitente TEXT NOT NULL,
                ncm TEXT, cfop TEXT
            )
        """)
        conexao.execute("""
            INSERT INTO fontes_legais
            (codigo, dispositivo, url, resumo, inicio, uf_emitente)
            VALUES ('legado', 'artigo', 'https://example.test', 'resumo', '2020-01-01', '*')
        """)
    BaseLegal(banco)
    with closing(sqlite3.connect(banco)) as conexao, conexao:
        uf_destinatario = conexao.execute(
            "SELECT uf_destinatario FROM fontes_legais WHERE codigo = 'legado'"
        ).fetchone()[0]
    assert uf_destinatario == "SP"
