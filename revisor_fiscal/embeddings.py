"""Cliente do serviço local de embeddings e operações com vetores densos."""
import json
import math
import time
from collections.abc import Sequence
from http.client import HTTPConnection, HTTPException, HTTPSConnection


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


MODELO_EMBEDDINGS_GEMINI = "gemini-embedding-001"


class _LimiteGemini(Exception):
    """HTTP 429 do Gemini: quantos segundos esperar antes de repetir."""

    def __init__(self, segundos: int) -> None:
        super().__init__(segundos)
        self.segundos = segundos


class EmbeddingsGemini:
    """Embeddings da API Gemini para o RAG de legislação.

    Fonte: https://ai.google.dev/gemini-api/docs/embeddings (``batchEmbedContents``, ``taskType``,
    ``outputDimensionality``). Envia só o texto recebido; o chamador decide o que pode sair da máquina.
    """

    def __init__(self, chave: str, modelo: str = MODELO_EMBEDDINGS_GEMINI, dimensao: int = 768,
                 esperar=time.sleep, tentativas: int = 6, lote: int = 100) -> None:
        if not chave:
            raise ValueError("Informe a chave da API Gemini.")
        self._chave = chave
        self.modelo = modelo
        self.dimensao = dimensao
        self._esperar = esperar  # HTTP 429: espera o Retry-After (ou 30 s) e repete, até ``tentativas`` vezes
        self._tentativas = tentativas
        self._lote_max = max(1, min(100, lote))  # chave gratuita: lotes menores cabem no limite de tokens por minuto

    def gerar(self, textos: Sequence[str], tarefa: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        """Gera vetores em lotes de até ``lote`` textos (máximo 100), na ordem de entrada."""
        vetores: list[list[float]] = []
        for inicio in range(0, len(textos), self._lote_max):
            vetores.extend(self._lote(textos[inicio:inicio + self._lote_max], tarefa))
        return vetores

    def _lote(self, textos: Sequence[str], tarefa: str) -> list[list[float]]:
        for tentativa in range(1, self._tentativas + 1):
            try:
                return self._lote_uma_vez(textos, tarefa)
            except _LimiteGemini as limite:
                if tentativa == self._tentativas:
                    raise EmbeddingsIndisponiveis("Gemini embeddings: limite de requisições excedido (HTTP 429) "
                                                  "mesmo após novas tentativas.") from None
                self._esperar(limite.segundos)
        raise AssertionError("inalcançável")

    def _lote_uma_vez(self, textos: Sequence[str], tarefa: str) -> list[list[float]]:
        corpo = {"requests": [{
            "model": f"models/{self.modelo}", "content": {"parts": [{"text": texto}]},
            "taskType": tarefa, "outputDimensionality": self.dimensao,
        } for texto in textos]}
        conexao = HTTPSConnection("generativelanguage.googleapis.com", timeout=30)
        try:
            conexao.request("POST", f"/v1beta/models/{self.modelo}:batchEmbedContents",
                            json.dumps(corpo).encode("utf-8"),
                            {"Content-Type": "application/json", "x-goog-api-key": self._chave})
            resposta = conexao.getresponse()
            if resposta.status == 429:
                try:
                    segundos = max(1, min(120, int(resposta.getheader("Retry-After", "30"))))
                except (TypeError, ValueError):
                    segundos = 30
                raise _LimiteGemini(segundos)
            if resposta.status != 200:
                raise EmbeddingsIndisponiveis(f"Gemini embeddings respondeu com HTTP {resposta.status}.")
            vetores = [e["values"] for e in json.loads(resposta.read(16_777_216))["embeddings"]]
            if len(vetores) != len(textos) or any(
                    not isinstance(v, list) or len(v) != self.dimensao
                    or not all(type(x) in (int, float) and math.isfinite(x) for x in v)
                    or not math.hypot(*v) for v in vetores):
                raise EmbeddingsIndisponiveis("O Gemini retornou embeddings inválidos.")
            return vetores
        except EmbeddingsIndisponiveis:
            raise
        except (OSError, HTTPException, ValueError, TypeError, KeyError, OverflowError) as exc:
            raise EmbeddingsIndisponiveis("Gemini embeddings indisponível ou resposta inválida.") from exc
        finally:
            conexao.close()
