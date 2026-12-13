"""Copia e verifica um banco do revisor em um novo arquivo."""
import argparse
from contextlib import closing
from datetime import datetime
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from .banco import conectar, validar_versao


def copiar(origem: Path, destino: Path) -> None:
    """Publica somente uma cópia íntegra, preservando arquivos existentes."""
    if destino.exists():
        raise FileExistsError(f"O destino já existe: {destino}")
    with TemporaryDirectory(dir=destino.parent) as pasta:
        parcial = Path(pasta) / "copia.db"
        with closing(conectar(origem, somente_leitura=True)) as fonte:
            fonte.execute("SELECT id FROM revisoes LIMIT 1")
            with closing(conectar(parcial)) as copia:
                fonte.backup(copia)
                if copia.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Falha na verificação de integridade.")
        if os.name == "nt":
            parcial.rename(destino)
        else:
            os.link(parcial, destino)


def antes_de_migrar(caminho: Path, versao: int) -> Path | None:
    """Copia o banco existente quando ele foi gravado por um esquema anterior; devolve a cópia.

    Banco novo, sem a tabela de revisões ou já na versão atual: nada a copiar. Se a cópia falhar,
    a exceção interrompe a abertura, para não migrar dados sem uma cópia verificada.
    """
    if not caminho.is_file():
        return None
    with closing(conectar(caminho, somente_leitura=True)) as banco:
        atual = banco.execute("PRAGMA user_version").fetchone()[0]
        validar_versao(atual, versao)
        tem_revisoes = banco.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='revisoes'").fetchone()
    if atual == versao or not tem_revisoes:
        return None
    destino = caminho.with_name(f"{caminho.stem}-antes-esquema{versao}-{datetime.now():%Y%m%d-%H%M%S}{caminho.suffix}")
    copiar(caminho, destino)
    return destino


def marcar_versao(caminho: Path, versao: int) -> None:
    """Registra a versão do esquema depois que as tabelas foram criadas ou migradas."""
    with closing(conectar(caminho)) as banco, banco:
        banco.execute("BEGIN IMMEDIATE")
        validar_versao(banco.execute("PRAGMA user_version").fetchone()[0], versao)
        banco.execute(f"PRAGMA user_version = {int(versao)}")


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
