"""Casamento semântico entre a descrição do produto e o texto oficial (linhas do CEST e incisos do art. 3º).

As regras por palavras-chave decidem primeiro. A similaridade só desempata quando elas não concluem: nenhuma linha
ou mais de uma linha candidata. Os vetores das linhas oficiais são gerados uma vez (tools/gerar_vetores_oficiais.py)
e versionados em ``vetores-oficiais-nvidia.json`` (int8 com escala por vetor). Os da nota vêm de uma chamada de
embeddings feita fora dos validadores, que recebem só o objeto ``Semantica`` (validadores puros).
Sem o arquivo, sem chave ou sem rede, nada muda: o motor segue só com as palavras-chave.

Simplificação: limiares calibrados no lote da loja 1 (17/12/2026). Pendente: validar com o contador uma amostra
das escolhas feitas só pela similaridade.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import unicodedata
from array import array
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

CAMINHO_VETORES = Path(__file__).resolve().parents[1] / "vetores-oficiais-nvidia.json"
# Similaridade mínima da melhor linha e vantagem relativa sobre a segunda (cosseno de consulta × trecho).
LIMIAR = 0.18
VANTAGEM = 1.35


def chave_texto(texto: str) -> str:
    """Chave estável do texto oficial: hash do texto normalizado (espaços e caixa)."""
    normalizado = re.sub(r"\s+", " ", unicodedata.normalize("NFC", texto)).strip().casefold()
    return hashlib.sha1(normalizado.encode("utf-8")).hexdigest()[:16]


def quantizar(vetor: Sequence[float]) -> dict[str, object]:
    """int8 com escala por vetor (perda desprezível no cosseno)."""
    escala = max((abs(v) for v in vetor), default=0.0) or 1.0
    inteiros = array("b", (max(-127, min(127, round(v / escala * 127))) for v in vetor))
    return {"escala": escala, "int8": base64.b64encode(inteiros.tobytes()).decode("ascii")}


def _desquantizar(registro: dict) -> list[float]:
    inteiros = array("b")
    inteiros.frombytes(base64.b64decode(registro["int8"]))
    escala = float(registro["escala"]) / 127
    return [v * escala for v in inteiros]


def _cosseno(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


@dataclass
class Semantica:
    """Vetores das linhas oficiais (por chave de texto) e das descrições da nota em análise."""

    modelo: str
    oficiais: dict[str, list[float]]
    produtos: dict[str, list[float]] = field(default_factory=dict)

    @classmethod
    def carregar(cls, caminho: Path = CAMINHO_VETORES) -> "Semantica | None":
        """Lê o arquivo versionado; None quando ausente."""
        if not caminho.exists():
            return None
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return cls(dados["modelo"], {k: _desquantizar(v) for k, v in dados["vetores"].items()})

    def com_produtos(self, descricoes: Sequence[str], vetores: Sequence[Sequence[float]]) -> "Semantica":
        """Nova instância com os vetores das descrições da nota (gerados com o mesmo modelo)."""
        return Semantica(self.modelo, self.oficiais, dict(zip(descricoes, map(list, vetores))))

    def ranquear(self, descricao: str, textos: Iterable[str]) -> list[tuple[str, float]]:
        """Textos oficiais em ordem decrescente de similaridade com a descrição; vazio sem vetor."""
        produto = self.produtos.get(descricao)
        if produto is None:
            return []
        notas = [(t, _cosseno(produto, v)) for t in dict.fromkeys(textos)
                 if (v := self.oficiais.get(chave_texto(t))) is not None]
        return sorted(notas, key=lambda par: par[1], reverse=True)

    def escolher(self, descricao: str, textos: Iterable[str]) -> tuple[str, float] | None:
        """Melhor texto se passar do limiar e tiver vantagem clara sobre o segundo; None se não houver."""
        ranking = self.ranquear(descricao, textos)
        if not ranking or ranking[0][1] < LIMIAR:
            return None
        if len(ranking) > 1 and ranking[0][1] < ranking[1][1] * VANTAGEM:
            return None
        return ranking[0]


def preparar(semantica: Semantica | None, descricoes: Sequence[str], vetorizador) -> Semantica | None:
    """Gera os vetores das descrições da nota (fora dos validadores); None se faltar arquivo ou modelo igual."""
    if semantica is None or vetorizador is None or getattr(vetorizador, "modelo", None) != semantica.modelo:
        return None
    unicas = list(dict.fromkeys(descricoes))
    return semantica.com_produtos(unicas, vetorizador.gerar(unicas, "RETRIEVAL_QUERY"))
