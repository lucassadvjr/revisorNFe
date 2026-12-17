"""Gera vetores-oficiais-nvidia.json: embeddings das descrições do CEST (cest-confaz.json) e dos incisos do art. 3º.

Uso (chave em NVIDIA_API_KEY): python tools/gerar_vetores_oficiais.py
Regere sempre que cest-confaz.json ou anexo2-art3-art39.json mudarem; textos já vetorizados são reaproveitados.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from revisor_fiscal.cesta import textos_art3  # noqa: E402
from revisor_fiscal.embeddings import EmbeddingsNvidia  # noqa: E402
from revisor_fiscal.semantica import CAMINHO_VETORES, chave_texto, quantizar  # noqa: E402


def textos_oficiais() -> list[str]:
    """Descrições das linhas do CEST e dos incisos do art. 3º, sem repetição."""
    cest = [r["descricao"] for r in json.loads((RAIZ / "cest-confaz.json").read_text(encoding="utf-8"))["registros"]]
    return [t for t in dict.fromkeys(cest + list(textos_art3().values())) if t.strip()]


def main() -> None:
    """Vetoriza só os textos novos e grava o arquivo com os vetores ainda usados."""
    vetorizador = EmbeddingsNvidia(os.environ.get("NVIDIA_API_KEY", ""))
    anteriores = json.loads(CAMINHO_VETORES.read_text(encoding="utf-8"))["vetores"] if CAMINHO_VETORES.exists() else {}
    textos = textos_oficiais()
    novos = [t for t in textos if chave_texto(t) not in anteriores]
    vetores = {}
    for inicio in range(0, len(novos), 20):
        lote = novos[inicio:inicio + 20]
        for texto, vetor in zip(lote, vetorizador.gerar(lote, "RETRIEVAL_DOCUMENT")):
            vetores[chave_texto(texto)] = quantizar(vetor)
        print(f"{inicio + len(lote)}/{len(novos)}", flush=True)
    usados = {chave_texto(t) for t in textos}
    final = {k: v for k, v in {**anteriores, **vetores}.items() if k in usados}
    CAMINHO_VETORES.write_text(json.dumps({"modelo": vetorizador.modelo, "dimensao": vetorizador.dimensao,
                                           "vetores": dict(sorted(final.items()))}, separators=(",", ":")),
                               encoding="utf-8")
    print(f"{len(final)} vetores em {CAMINHO_VETORES.name}")


if __name__ == "__main__":
    main()
