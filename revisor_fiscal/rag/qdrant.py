"""Cliente REST mínimo do Qdrant, sem dependências externas.

Fonte: https://api.qdrant.tech (collections, points/query/batch, aliases). Autenticação pelo cabeçalho
``api-key``. A chave vem do chamador (variável de ambiente ou configuração protegida), nunca do código.
"""
from __future__ import annotations

import json
import socket
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib.parse import urlsplit


class QdrantIndisponivel(ValueError):
    """Falha de rede, autenticação ou resposta inesperada do Qdrant."""


class ClienteQdrant:
    def __init__(self, url: str, chave: str, timeout: float = 5.0) -> None:
        partes = urlsplit(url)
        if partes.scheme not in ("https", "http") or not partes.hostname:
            raise ValueError("URL do Qdrant inválida.")
        if partes.scheme == "http" and partes.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("Use HTTPS para um Qdrant fora desta máquina.")
        self._https = partes.scheme == "https"
        self._host = partes.hostname
        self._porta = partes.port or (443 if self._https else 6333)  # Qdrant Cloud atende REST na 443
        self._chave = chave
        self.timeout = timeout

    def _pedir(self, metodo: str, caminho: str, corpo: object | None = None) -> dict:
        classe = HTTPSConnection if self._https else HTTPConnection
        conexao = classe(self._host, self._porta, timeout=self.timeout)
        try:
            cabecalhos = {"Content-Type": "application/json"}
            if self._chave:
                cabecalhos["api-key"] = self._chave
            dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
            conexao.request(metodo, caminho, dados, cabecalhos)
            resposta = conexao.getresponse()
            bruto = resposta.read(33_554_432)
            if resposta.status in (401, 403):
                raise QdrantIndisponivel("O Qdrant recusou a chave de API.")
            if resposta.status == 404:
                raise QdrantIndisponivel("Coleção do Qdrant não encontrada.")
            if resposta.status != 200:
                raise QdrantIndisponivel(f"O Qdrant respondeu com HTTP {resposta.status}.")
            return json.loads(bruto)
        except QdrantIndisponivel:
            raise
        except TimeoutError:
            raise QdrantIndisponivel("O Qdrant não respondeu a tempo.") from None
        except socket.gaierror:
            raise QdrantIndisponivel("endereço do Qdrant não encontrado; confira a URL do cluster.") from None
        except ConnectionRefusedError:
            raise QdrantIndisponivel("o Qdrant recusou a conexão; confira a URL e a porta.") from None
        except (OSError, HTTPException, ValueError) as exc:
            raise QdrantIndisponivel(f"Qdrant indisponível: {exc.__class__.__name__}.") from None
        finally:
            conexao.close()

    def listar_colecoes(self) -> set[str]:
        """Nomes de coleções existentes, para não sobrescrever uma versão."""
        try:
            nomes = self._pedir("GET", "/collections")["result"]["collections"]
            return {c["name"] for c in nomes}
        except (KeyError, TypeError) as exc:
            raise QdrantIndisponivel("Lista de coleções do Qdrant inválida.") from exc

    def aliases(self) -> dict[str, str]:
        """Mapa dos aliases atuais, sem assumir que erro de rede significa ausência."""
        try:
            dados = self._pedir("GET", "/aliases")["result"]["aliases"]
            return {a["alias_name"]: a["collection_name"] for a in dados}
        except (KeyError, TypeError) as exc:
            raise QdrantIndisponivel("Lista de aliases do Qdrant inválida.") from exc

    def contar_pontos(self, nome: str) -> int:
        """Contagem exata de pontos publicada pelo Qdrant."""
        try:
            contagem = self._pedir("POST", f"/collections/{nome}/points/count", {"exact": True})["result"]["count"]
            if type(contagem) is not int or contagem < 0:
                raise ValueError("Contagem inválida")
            return contagem
        except (KeyError, TypeError, ValueError) as exc:
            raise QdrantIndisponivel("Contagem do Qdrant inválida.") from exc

    def percorrer_payloads(self, nome: str, pagina: int = 128):
        """Percorre IDs e payloads sem baixar os vetores; recusa paginação quebrada."""
        deslocamento = None
        offsets = set()
        while True:
            corpo = {"limit": pagina, "with_payload": True, "with_vector": False}
            if deslocamento is not None:
                corpo["offset"] = deslocamento
            try:
                resultado = self._pedir("POST", f"/collections/{nome}/points/scroll", corpo)["result"]
                pontos = resultado["points"]
                if not isinstance(pontos, list):
                    raise ValueError("Pontos inválidos")
                yield from pontos
                deslocamento = resultado.get("next_page_offset")
                if deslocamento is None:
                    return
                if deslocamento in offsets:
                    raise ValueError("Offset repetido")
                offsets.add(deslocamento)
            except (KeyError, TypeError, ValueError) as exc:
                raise QdrantIndisponivel("Inventário do Qdrant inválido.") from exc

    def criar_colecao(self, nome: str, dimensao: int) -> None:
        """Cria a coleção (cosseno) e os índices de payload usados nos filtros."""
        self._pedir("PUT", f"/collections/{nome}", {"vectors": {"size": dimensao, "distance": "Cosine"}})
        for campo, tipo in (("uf_destinatario", "keyword"), ("modelo_embeddings", "keyword"),
                            ("regra", "keyword"), ("inicio_dia", "integer"), ("fim_dia", "integer"),
                            ("uf_emitente", "keyword"), ("consultado_dia", "integer")):
            self._pedir("PUT", f"/collections/{nome}/index?wait=true",
                        {"field_name": campo, "field_schema": tipo})

    def gravar(self, nome: str, pontos: list[dict]) -> None:
        """Grava pontos ``{id, vector, payload}`` em lotes de 64."""
        for inicio in range(0, len(pontos), 64):
            self._pedir("PUT", f"/collections/{nome}/points?wait=true", {"points": pontos[inicio:inicio + 64]})

    def apontar_alias(self, alias: str, colecao: str) -> None:
        """Troca o alias para a coleção indicada numa única operação."""
        existentes = {a.get("alias_name") for a in self._pedir("GET", "/aliases").get("result", {}).get("aliases", [])}
        acoes = [{"delete_alias": {"alias_name": alias}}] if alias in existentes else []
        acoes.append({"create_alias": {"collection_name": colecao, "alias_name": alias}})
        self._pedir("POST", "/collections/aliases", {"actions": acoes})

    def buscar_lote(self, nome: str, consultas: list[dict]) -> list[list[dict]]:
        """Executa várias buscas ``{query, filter, limit, score_threshold}``; devolve os pontos de cada uma."""
        resposta = self._pedir("POST", f"/collections/{nome}/points/query/batch", {
            "searches": [{**consulta, "with_payload": True} for consulta in consultas]})
        try:
            resultados = [r["points"] for r in resposta["result"]]
        except (KeyError, TypeError) as exc:
            raise QdrantIndisponivel("Resposta de busca do Qdrant inválida.") from exc
        if len(resultados) != len(consultas):
            raise QdrantIndisponivel("O Qdrant devolveu um número de resultados diferente das consultas.")
        return resultados

    def colecao_do_alias(self, alias: str) -> str:
        """Nome da coleção para a qual o alias aponta (identifica a versão publicada do corpus)."""
        for item in self._pedir("GET", "/aliases").get("result", {}).get("aliases", []):
            if item.get("alias_name") == alias and isinstance(item.get("collection_name"), str):
                return item["collection_name"]
        raise QdrantIndisponivel(f"O alias '{alias}' não existe no Qdrant.")

    def percorrer(self, nome: str, pagina: int = 256):
        """Percorre todos os pontos da coleção (com vetor e payload) pelo endpoint ``scroll``."""
        deslocamento = None
        while True:
            corpo = {"limit": pagina, "with_payload": True, "with_vector": True}
            if deslocamento is not None:
                corpo["offset"] = deslocamento
            resultado = self._pedir("POST", f"/collections/{nome}/points/scroll", corpo).get("result") or {}
            yield from resultado.get("points") or []
            deslocamento = resultado.get("next_page_offset")
            if deslocamento is None:
                return
