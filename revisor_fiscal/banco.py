"""Conexões SQLite compartilhadas pelo painel e pela fila."""
from pathlib import Path
import sqlite3

# Versão do esquema gravada em PRAGMA user_version. Suba ao mudar tabelas ou o formato gravado:
# o painel copia o banco antes de abrir com uma versão maior. 2 = perfis por CNPJ, cBenef na base legal;
# 3 = tabela de preferências (tolerâncias aritméticas); 4 = referências importadas do Bluesoft ERP;
# 5 = tutoriais da ajuda do Bluesoft gerados pela IA; 6 = origem da resposta na memória de parecer;
# 7 = ID das revisões com AUTOINCREMENT (nunca reaproveitado após retenção).
VERSAO_ESQUEMA = 7


def validar_versao(versao_atual: int, versao_suportada: int) -> None:
    """Recusa esquema que só pode ser gravado por uma versão mais nova."""
    if versao_atual > versao_suportada:
        raise ValueError(
            f"O banco usa o esquema {versao_atual}, mais novo que o suportado ({versao_suportada}). "
            "Abra o banco com uma versão compatível do Revisor."
        )


def _restringir_permissao(caminho: Path | str) -> None:
    """O histórico guarda dados fiscais e decisões: só o dono do arquivo lê e grava (no Windows, a ACL da pasta vale)."""
    try:
        for sufixo in ("", "-wal", "-shm"):
            arquivo = Path(str(caminho) + sufixo)
            if arquivo.exists() and (arquivo.stat().st_mode & 0o077):
                arquivo.chmod(0o600)
    except OSError:
        pass


def conectar(caminho: Path | str, *, somente_leitura: bool = False) -> sqlite3.Connection:
    """Abre conexão com espera por locks e integridade referencial."""
    destino = Path(caminho).resolve().as_uri() + "?mode=ro" if somente_leitura else caminho
    banco = sqlite3.connect(destino, uri=somente_leitura, timeout=10)
    try:
        if not somente_leitura:
            validar_versao(banco.execute("PRAGMA user_version").fetchone()[0], VERSAO_ESQUEMA)
            _restringir_permissao(caminho)
        banco.execute("PRAGMA busy_timeout=10000")
        banco.execute("PRAGMA foreign_keys=ON")
        if not somente_leitura and banco.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
            banco.execute("PRAGMA journal_mode=WAL")
        return banco
    except BaseException:
        banco.close()
        raise
