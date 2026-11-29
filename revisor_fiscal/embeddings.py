"""Cliente do serviço local de embeddings e operações com vetores densos."""
import json
import math
from collections.abc import Sequence
from http.client import HTTPConnection, HTTPException


class EmbeddingsIndisponiveis(ValueError):
    """Falha de conexão, geração ou validação dos vetores."""


def cosseno_denso(a: list[float], b: list[float]) -> float:
    """Calcula o cosseno entre dois vetores da mesma dimensão."""
    if len(a) != len(b):
        return 0.0
    norma_a, norma_b = math.hypot(*a), math.hypot(*b)
    if not norma_a or not norma_b:
        return 0.0
    escore = math.fsum((x / norma_a) * (y / norma_b) for x, y in zip(a, b))
    return max(-1.0, min(1.0, escore))


class EmbeddingsOllama:
    def __init__(self, modelo: str, porta: int = 11434) -> None:
        if modelo.endswith((":cloud", "-cloud")):
            raise ValueError("Use um modelo de embeddings instalado localmente.")
        self.modelo = modelo
        self.porta = porta

    def gerar(self, textos: Sequence[str]) -> list[list[float]]:
        """Gera vetores em lotes de até 32 descrições e mantém a ordem de entrada."""
        vetores: list[list[float]] = []
        for inicio in range(0, len(textos), 32):
            vetores.extend(self._lote(textos[inicio:inicio + 32]))
        if vetores and any(len(vetor) != len(vetores[0]) for vetor in vetores):
            raise EmbeddingsIndisponiveis("O modelo retornou vetores de dimensões diferentes.")
        return vetores

    def _lote(self, textos: Sequence[str]) -> list[list[float]]:
        conexao = HTTPConnection("127.0.0.1", self.porta, timeout=30)
        try:
            corpo = json.dumps({"model": self.modelo, "input": list(textos), "truncate": False})
            conexao.request("POST", "/api/embed", corpo, {"Content-Type": "application/json"})
            resposta = conexao.getresponse()
            if resposta.status != 200:
                raise EmbeddingsIndisponiveis(f"Ollama embeddings respondeu com HTTP {resposta.status}.")
            vetores = json.loads(resposta.read(8_388_608))["embeddings"]
            if not isinstance(vetores, list) or len(vetores) != len(textos):
                raise EmbeddingsIndisponiveis("Quantidade de embeddings diferente do lote enviado.")
            for vetor in vetores:
                if (not isinstance(vetor, list) or not vetor or not all(
                    type(valor) in (int, float) and math.isfinite(valor) for valor in vetor
                ) or not 0 < math.hypot(*vetor) < math.inf):
                    raise EmbeddingsIndisponiveis("O modelo retornou um embedding inválido.")
            return vetores
        except EmbeddingsIndisponiveis:
            raise
        except (OSError, HTTPException, ValueError, TypeError, KeyError, OverflowError) as exc:
            raise EmbeddingsIndisponiveis("Serviço local de embeddings indisponível ou resposta inválida.") from exc
        finally:
            conexao.close()
