"""Conexões SQLite compartilhadas pelo painel e pela fila."""
from pathlib import Path
import sqlite3


def conectar(caminho: Path | str, *, somente_leitura: bool = False) -> sqlite3.Connection:
    """Abre conexão com espera por locks e integridade referencial."""
    destino = Path(caminho).resolve().as_uri() + "?mode=ro" if somente_leitura else caminho
    banco = sqlite3.connect(destino, uri=somente_leitura, timeout=10)
    try:
        banco.execute("PRAGMA busy_timeout=10000")
        banco.execute("PRAGMA foreign_keys=ON")
        if not somente_leitura and banco.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
            banco.execute("PRAGMA journal_mode=WAL")
        return banco
    except BaseException:
        banco.close()
        raise
