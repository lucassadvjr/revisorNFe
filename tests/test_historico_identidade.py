"""ID público da revisão: nunca reaproveitado, nem depois da retenção apagar o último registro."""
import sqlite3
from contextlib import closing

from revisor_fiscal.historico import Historico


def _salvar(historico: Historico, nome: str) -> int:
    return historico.salvar({"status": "revisada", "alertas": [], "erros": [], "itens": [], "nome": nome},
                            "2026-12-01", "SP")


def test_id_do_ultimo_registro_apagado_nao_volta(tmp_path) -> None:
    historico = Historico(tmp_path / "h.sqlite3")
    a = _salvar(historico, "A")
    with closing(sqlite3.connect(historico.caminho)) as banco, banco:
        banco.execute("DELETE FROM revisoes WHERE id=?", (a,))
    b = _salvar(historico, "B")
    assert b != a
    assert historico.obter(a) is None  # o link antigo não abre a revisão B


def test_banco_legado_migra_sem_perder_dados_nem_vinculos(tmp_path) -> None:
    caminho = tmp_path / "legado.sqlite3"
    with closing(sqlite3.connect(caminho)) as banco, banco:
        banco.execute("CREATE TABLE revisoes (id INTEGER PRIMARY KEY, criada_em TEXT NOT NULL, emissao TEXT NOT NULL, "
                      "uf_emitente TEXT NOT NULL, resultado TEXT NOT NULL)")
        banco.execute("CREATE TABLE memoria_parecer (assinatura TEXT PRIMARY KEY, revisao INTEGER NOT NULL "
                      "REFERENCES revisoes(id) ON DELETE CASCADE, texto TEXT NOT NULL, fontes TEXT NOT NULL, origem TEXT)")
        for i in (1, 2):
            banco.execute("INSERT INTO revisoes VALUES (?, '2026-12-01', '2026-12-01', 'SP', ?)",
                          (i, '{"status": "revisada", "alertas": [], "erros": [], "itens": []}'))
        banco.execute("INSERT INTO memoria_parecer VALUES ('x', 2, 'texto', '[]', NULL)")
        banco.execute("PRAGMA user_version = 6")
    historico = Historico(caminho)
    with closing(sqlite3.connect(caminho)) as banco:
        assert "AUTOINCREMENT" in banco.execute("SELECT sql FROM sqlite_master WHERE name='revisoes'").fetchone()[0]
        assert banco.execute("SELECT revisao FROM memoria_parecer").fetchone() == (2,)  # vínculo preservado
        assert banco.execute("PRAGMA foreign_key_check").fetchall() == []
    with closing(sqlite3.connect(caminho)) as banco, banco:
        banco.execute("PRAGMA foreign_keys=ON")
        banco.execute("DELETE FROM revisoes WHERE id=2")
    assert _salvar(historico, "novo") == 3
