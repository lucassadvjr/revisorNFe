"""Cópia local de reserva do índice de legislação (docs/rag-qdrant.md, etapa 6).

Guarda em SQLite todos os pontos da coleção para a qual o alias aponta. A cópia só é baixada de novo quando o
alias passa a apontar para outra coleção (nova versão do corpus); a troca é atômica, então uma falha no meio
mantém a cópia anterior. A busca local aplica o mesmo filtro do Qdrant (``match`` e ``range`` sobre o payload)
e ordena por cosseno, em Python puro: adequado para alguns milhares de trechos. Acima disso, o caminho é um
índice vetorial local (dependência nova, a documentar).
"""
from __future__ import annotations

import json
import sqlite3
from array import array
from contextlib import closing
from pathlib import Path

from ..embeddings import cosseno_denso
from .qdrant import QdrantIndisponivel


def _atende(payload: dict, condicao: dict) -> bool:
    if "must" in condicao or "should" in condicao or "must_not" in condicao:
        return (all(_atende(payload, c) for c in condicao.get("must", []))
                and ("should" not in condicao or any(_atende(payload, c) for c in condicao["should"]))
                and not any(_atende(payload, c) for c in condicao.get("must_not", [])))
    if "is_empty" in condicao:
        valor = payload.get(condicao["is_empty"]["key"])
        return valor is None or valor == []
    valor = payload.get(condicao.get("key"))
    if "match" in condicao:
        alvo = condicao["match"]
        # Qdrant MatchValue/MatchAny sobre array: basta um elemento igual.
        valores = valor if isinstance(valor, list) else [valor]
        return (any(v in alvo["any"] for v in valores) if "any" in alvo
                else any(v == alvo.get("value") for v in valores))
    if "range" in condicao:
        if not isinstance(valor, (int, float)):
            return False
        faixa = condicao["range"]
        return all((
            "lte" not in faixa or valor <= faixa["lte"], "gte" not in faixa or valor >= faixa["gte"],
            "lt" not in faixa or valor < faixa["lt"], "gt" not in faixa or valor > faixa["gt"]))
    return False


class CacheLocal:
    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(caminho)) as banco, banco:
            banco.execute("CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT)")
            banco.execute("CREATE TABLE IF NOT EXISTS pontos (id TEXT PRIMARY KEY, payload TEXT, vetor BLOB)")

    def versao(self) -> str | None:
        """Coleção (versão do corpus) guardada localmente, ou None se não houver cópia."""
        with closing(sqlite3.connect(self.caminho)) as banco:
            linha = banco.execute("SELECT valor FROM meta WHERE chave = 'versao'").fetchone()
        return linha[0] if linha else None

    def total(self) -> int:
        """Quantidade de trechos na cópia local."""
        with closing(sqlite3.connect(self.caminho)) as banco:
            return banco.execute("SELECT COUNT(*) FROM pontos").fetchone()[0]

    def sincronizar(self, remoto, alias: str) -> bool:
        """Baixa a coleção do alias se ela mudou. Devolve True quando a cópia foi trocada."""
        colecao = remoto.colecao_do_alias(alias)
        if colecao == self.versao():
            return False
        linhas = [(str(p["id"]), json.dumps(p.get("payload") or {}, ensure_ascii=False),
                   array("d", p["vector"]).tobytes()) for p in remoto.percorrer(colecao)]
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            banco.execute("DELETE FROM pontos")
            banco.executemany("INSERT INTO pontos VALUES (?, ?, ?)", linhas)
            banco.execute("INSERT OR REPLACE INTO meta VALUES ('versao', ?)", (colecao,))
        return True

    def buscar_lote(self, colecao: str, consultas: list[dict]) -> list[list[dict]]:
        """Mesmo contrato de ``ClienteQdrant.buscar_lote``, sobre a cópia local."""
        if self.versao() is None:
            raise QdrantIndisponivel("Não há cópia local da base de legislação.")
        with closing(sqlite3.connect(self.caminho)) as banco:
            pontos = [(i, json.loads(p), array("d", v).tolist())
                      for i, p, v in banco.execute("SELECT id, payload, vetor FROM pontos")]
        resultados = []
        for consulta in consultas:
            filtro = consulta.get("filter") or {"must": []}
            minimo = consulta.get("score_threshold", -1.0)
            achados = []
            for pid, payload, vetor in pontos:
                if _atende(payload, filtro):
                    escore = cosseno_denso(consulta["query"], vetor)
                    if escore >= minimo:
                        achados.append({"id": pid, "score": escore, "payload": payload})
            achados.sort(key=lambda p: -p["score"])
            resultados.append(achados[:consulta.get("limit", 10)])
        return resultados


class ClienteComReserva:
    """Usa o Qdrant remoto e, se ele falhar, a cópia local; ``usou_reserva`` indica a última origem."""

    def __init__(self, remoto, cache: CacheLocal) -> None:
        self.remoto = remoto
        self.cache = cache
        self.usou_reserva = False

    def sincronizar(self, alias: str) -> bool:
        """Atualiza a cópia local; com o remoto fora, mantém a cópia existente e devolve False."""
        try:
            return self.cache.sincronizar(self.remoto, alias)
        except QdrantIndisponivel:
            return False

    def buscar_lote(self, colecao: str, consultas: list[dict]) -> list[list[dict]]:
        """Busca no remoto; em falha, na cópia local. Sem cópia, repassa o erro do remoto."""
        try:
            resultado = self.remoto.buscar_lote(colecao, consultas)
            self.usou_reserva = False
            return resultado
        except QdrantIndisponivel as erro_remoto:
            if self.cache.versao() is None:
                raise erro_remoto
            self.usou_reserva = True
            return self.cache.buscar_lote(colecao, consultas)
