"""Guarda em disco os vetores já gerados, para a ingestão retomar sem gastar cota de embeddings de novo.

A chave gratuita do Gemini aceita 1000 textos de embedding por dia e o corpus passa disso: cada lote concluído é
gravado numa linha JSON (hash de modelo + tarefa + texto → vetor), e a próxima rodada só pede o que falta.
O arquivo contém só vetores e hashes, nenhum texto nem chave.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path


class VetorizadorComCache:
    """Envolve um vetorizador (``gerar`` e ``modelo``) com um cache em arquivo JSONL, gravado a cada lote."""

    def __init__(self, vetorizador, caminho: Path, lote: int = 20) -> None:
        self._base = vetorizador
        self._caminho = Path(caminho)
        self._lote = max(1, lote)
        self.modelo = vetorizador.modelo
        self.dimensao = getattr(vetorizador, "dimensao", None)

    def _chave(self, texto: str, tarefa: str) -> str:
        return hashlib.sha256(f"{self.modelo}\0{tarefa}\0{texto}".encode("utf-8")).hexdigest()

    def _ler(self) -> dict[str, list[float]]:
        if not self._caminho.exists():
            return {}
        guardados = {}
        for linha in self._caminho.read_text(encoding="utf-8").splitlines():
            if linha.strip():
                registro = json.loads(linha)
                guardados[registro["h"]] = registro["v"]
        return guardados

    def gerar(self, textos: Sequence[str], tarefa: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        """Vetores na ordem de entrada; pede ao vetorizador só os textos ausentes do cache."""
        guardados = self._ler()
        chaves = [self._chave(t, tarefa) for t in textos]
        faltando = list(dict.fromkeys((c, t) for c, t in zip(chaves, textos) if c not in guardados))
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        for inicio in range(0, len(faltando), self._lote):
            parte = faltando[inicio:inicio + self._lote]
            vetores = self._base.gerar([t for _, t in parte], tarefa)
            with self._caminho.open("a", encoding="utf-8") as saida:
                for (chave, _), vetor in zip(parte, vetores):
                    saida.write(json.dumps({"h": chave, "v": vetor}) + "\n")
                    guardados[chave] = vetor
        return [guardados[c] for c in chaves]
