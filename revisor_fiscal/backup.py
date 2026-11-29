"""Copia e verifica um banco do revisor em um novo arquivo."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def copiar(origem: Path, destino: Path) -> None:
    """Publica somente uma cópia íntegra, preservando arquivos existentes."""
    if destino.exists():
        raise FileExistsError(f"O destino já existe: {destino}")
    with TemporaryDirectory(dir=destino.parent) as pasta:
        parcial = Path(pasta) / "copia.db"
        with closing(sqlite3.connect(origem.resolve().as_uri() + "?mode=ro", uri=True)) as fonte:
            fonte.execute("SELECT id FROM revisoes LIMIT 1")
            with closing(sqlite3.connect(parcial)) as copia:
                fonte.backup(copia)
                if copia.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Falha na verificação de integridade.")
        if os.name == "nt":
            parcial.rename(destino)
        else:
            os.link(parcial, destino)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("origem", type=Path)
    cli.add_argument("destino", type=Path)
    args = cli.parse_args()
    try:
        copiar(args.origem, args.destino)
    except (sqlite3.Error, ValueError, OSError) as exc:
        cli.exit(2, f"Falha na cópia: {exc}\n")
    print(f"Cópia verificada: {args.destino}")
