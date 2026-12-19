"""Cliente mínimo do Turso (libSQL) pela API HTTP, sem dependência nova.

Usado para compartilhar a memória de produto (decisões do contador por produto e tema) entre as lojas.
O histórico local continua sendo a cópia de trabalho: sem rede, o painel lê e grava localmente.

Configuração por variáveis de ambiente (nunca no código):
    TURSO_DATABASE_URL  ex.: libsql://revisor-<org>.turso.io
    TURSO_AUTH_TOKEN    token gerado com `turso db tokens create <banco>`

Fonte: documentação do protocolo Hrana sobre HTTP (endpoint /v2/pipeline), https://docs.turso.tech/sdk/http/reference.
Pendente: reenviar decisões gravadas sem rede e resolver conflito por data e hora (hoje vale a última gravação).
"""
from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable, Sequence

Transporte = Callable[[str, bytes, dict], bytes]
TEMPO_LIMITE = 8


def _http(url: str, corpo: bytes, cabecalhos: dict) -> bytes:
    pedido = urllib.request.Request(url, data=corpo, headers=cabecalhos, method="POST")
    with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE) as resposta:  # noqa: S310 (URL do ambiente)
        return resposta.read()


def _argumento(valor: object) -> dict:
    if valor is None:
        return {"type": "null"}
    if isinstance(valor, (bool, int)):
        return {"type": "integer", "value": str(int(valor))}
    if isinstance(valor, float):
        return {"type": "float", "value": valor}
    return {"type": "text", "value": str(valor)}


def _valor(celula: dict) -> object:
    tipo = celula.get("type")
    if tipo == "null":
        return None
    if tipo == "integer":
        return int(celula["value"])
    return celula.get("value")


class ClienteTurso:
    """Executa SQL no banco Turso e devolve as linhas como tuplas."""

    def __init__(self, url: str, token: str, transporte: Transporte | None = None) -> None:
        base = url.strip().rstrip("/")
        if base.startswith("libsql://"):
            base = "https://" + base[len("libsql://"):]
        if not base.startswith("https://"):
            raise ValueError("TURSO_DATABASE_URL deve começar com libsql:// ou https://.")
        self.endpoint = base + "/v2/pipeline"
        self._token = token
        self._transporte = transporte or _http

    def executar(self, sql: str, argumentos: Sequence[object] = ()) -> list[tuple]:
        """Executa uma instrução; levanta OSError sem rede e RuntimeError quando o banco recusa."""
        corpo = json.dumps({"requests": [
            {"type": "execute", "stmt": {"sql": sql, "args": [_argumento(a) for a in argumentos]}},
            {"type": "close"}]}).encode()
        cabecalhos = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        resposta = json.loads(self._transporte(self.endpoint, corpo, cabecalhos))
        primeiro = (resposta.get("results") or [{}])[0]
        if primeiro.get("type") != "ok":
            raise RuntimeError(f"Turso recusou a instrução: {(primeiro.get('error') or {}).get('message', primeiro)}")
        linhas = primeiro["response"].get("result", {}).get("rows", [])
        return [tuple(_valor(c) for c in linha) for linha in linhas]


def do_ambiente() -> ClienteTurso | None:
    """Cliente configurado pelas variáveis TURSO_DATABASE_URL e TURSO_AUTH_TOKEN; None se faltar alguma."""
    url, token = os.environ.get("TURSO_DATABASE_URL", ""), os.environ.get("TURSO_AUTH_TOKEN", "")
    return ClienteTurso(url, token) if url and token else None
