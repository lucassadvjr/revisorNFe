"""Lista revisões antigas e, quando solicitado, aplica a retenção com backup."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3

from .backup import copiar
from .banco import conectar


def executar(caminho: Path, dias: int, *, aplicar: bool = False) -> dict:
    """Seleciona revisões pela data de gravação e remove os registros vinculados."""
    if dias < 1:
        raise ValueError("Informe uma quantidade positiva de dias.")
    if not caminho.is_file():
        raise ValueError("Banco de histórico não encontrado.")
    agora = datetime.now(timezone.utc)
    corte = (agora - timedelta(days=dias)).isoformat()
    with closing(conectar(caminho, somente_leitura=not aplicar)) as banco, banco:
        if aplicar:
            banco.execute("BEGIN IMMEDIATE")
        filtro = """julianday(criada_em) < julianday(?)
          AND COALESCE(json_extract(resultado, '$.fila_ia.estado'), '') NOT IN
              ('pendente', 'executando', 'aguardando')"""
        linhas = banco.execute(f"SELECT id, criada_em FROM revisoes WHERE {filtro} ORDER BY id", (corte,)).fetchall()
        tabelas = {r[0] for r in banco.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        sem_origem = """revisao_origem IS NOT NULL AND NOT EXISTS
            (SELECT 1 FROM revisoes WHERE id = perfis_cnpj.revisao_origem)"""
        perfis_afetados = 0
        if "perfis_cnpj" in tabelas:
            perfis_afetados = banco.execute(f"""SELECT count(*) FROM perfis_cnpj
                WHERE ({sem_origem}) OR revisao_origem IN (SELECT id FROM revisoes WHERE {filtro})""", (corte,)).fetchone()[0]
        saida = {"revisoes": [{"id": i, "criada_em": data} for i, data in linhas], "removidas": 0,
                 "perfis_afetados": perfis_afetados, "perfis_removidos": 0}
        if not aplicar or not (linhas or perfis_afetados):
            return saida
        destino = caminho.with_name(f"{caminho.stem}-retencao-{agora:%Y%m%dT%H%M%S%fZ}.sqlite3")
        copiar(caminho, destino)
        for tabela, coluna in (("vetores_itens", "revisao_id"), ("embeddings_itens", "revisao_id"),
                              ("conferencias", "revisao"), ("memorias_decisoes", "revisao_origem")):
            if tabela in tabelas:
                banco.executemany(f"DELETE FROM {tabela} WHERE {coluna}=?", ((i,) for i, _ in linhas))
        banco.executemany("DELETE FROM revisoes WHERE id=?", ((i,) for i, _ in linhas))
        if perfis_afetados:
            saida["perfis_removidos"] = banco.execute(f"DELETE FROM perfis_cnpj WHERE {sem_origem}").rowcount
        saida.update(removidas=len(linhas), backup=str(destino))
        return saida


def main() -> int:
    """Executa a política de retenção pelo terminal."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--banco", type=Path, default=Path(__file__).resolve().parents[1] / "historico.sqlite3")
    cli.add_argument("--dias", type=int, required=True)
    cli.add_argument("--aplicar", action="store_true")
    args = cli.parse_args()
    try:
        print(json.dumps(executar(args.banco, args.dias, aplicar=args.aplicar), ensure_ascii=False, indent=2))
    except (sqlite3.Error, OSError, ValueError) as exc:
        cli.exit(2, f"Falha na retenção: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
