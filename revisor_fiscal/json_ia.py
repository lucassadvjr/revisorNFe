"""Leitor estrito do JSON devolvido pelos modelos de IA (auditoria A21, 19/12/2026).

Todo texto de IA que vira decisão ou parecer passa por aqui antes da validação de cada módulo. O leitor recusa:
- texto acima de ``MAX_BYTES`` (resposta de 900 kB não é parecer);
- aninhamento que estoura a recursão do ``json`` (``RecursionError`` escapava das capturas dos transportes);
- chaves repetidas no mesmo objeto (com ``json.loads`` a última vencia em silêncio);
- ``NaN``, ``Infinity`` e números que viram infinito (derrubavam contas com ``Decimal`` e ``int``);
- caracteres de controle (exceto quebra de linha, tabulação e retorno) e de formatação Unicode, como o
  ``U+202E`` (inversão bidi) e o ``U+200B`` (espaço de largura zero), que escondem texto do revisor;
- raiz que não seja objeto.

Só biblioteca padrão. Erros saem como ``JsonIAInvalido`` (``ValueError``), que cada módulo converte no seu tipo.
Trabalho pendente: os esquemas enviados ao modelo ainda não são conferidos campo a campo aqui; cada módulo confere
os campos que usa.
"""
from __future__ import annotations

import json
import math
import unicodedata

MAX_BYTES = 262_144
_PERMITIDOS = frozenset("\n\t\r")


class JsonIAInvalido(ValueError):
    """O texto da IA não é um JSON seguro para validar."""


def _sem_duplicatas(pares: list[tuple[str, object]]) -> dict:
    objeto: dict = {}
    for chave, valor in pares:
        if chave in objeto:
            raise JsonIAInvalido(f"A IA repetiu a chave {chave!r} no mesmo objeto.")
        objeto[chave] = valor
    return objeto


def _constante(nome: str) -> float:
    raise JsonIAInvalido(f"A IA devolveu o valor não numérico {nome}.")


def _numero(texto: str) -> float:
    valor = float(texto)
    if not math.isfinite(valor):
        raise JsonIAInvalido("A IA devolveu um número fora do intervalo finito.")
    return valor


def _texto_seguro(texto: str) -> bool:
    return not any(c not in _PERMITIDOS and unicodedata.category(c) in ("Cc", "Cf") for c in texto)


def _conferir_textos(valor: object) -> None:
    pilha = [valor]
    while pilha:
        atual = pilha.pop()
        if isinstance(atual, str):
            if not _texto_seguro(atual):
                raise JsonIAInvalido("A IA devolveu caracteres de controle ou invisíveis no texto.")
        elif isinstance(atual, dict):
            pilha.extend(atual.keys())
            pilha.extend(atual.values())
        elif isinstance(atual, list):
            pilha.extend(atual)


def ler_json_ia(bruto: object, *, max_bytes: int = MAX_BYTES) -> dict:
    """Lê o JSON da IA e devolve o objeto raiz, ou levanta ``JsonIAInvalido`` com o motivo."""
    if not isinstance(bruto, str):
        raise JsonIAInvalido("A IA não devolveu texto.")
    if len(bruto.encode("utf-8", "surrogatepass")) > max_bytes:
        raise JsonIAInvalido(f"A resposta da IA passa de {max_bytes // 1024} kB.")
    try:
        dados = json.loads(bruto, object_pairs_hook=_sem_duplicatas, parse_constant=_constante, parse_float=_numero)
    except JsonIAInvalido:
        raise
    except RecursionError:
        raise JsonIAInvalido("A resposta da IA tem aninhamento excessivo.") from None
    except ValueError:
        raise JsonIAInvalido("A IA não devolveu JSON válido.") from None
    if not isinstance(dados, dict):
        raise JsonIAInvalido("A IA devolveu um formato inesperado (a raiz precisa ser um objeto).")
    _conferir_textos(dados)
    return dados
