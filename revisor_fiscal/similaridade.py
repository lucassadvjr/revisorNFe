"""Vetores locais de descrição e comparação dentro do mesmo contexto fiscal."""
import hashlib
import math
import re
import unicodedata


def vetor_descricao(descricao: str) -> dict[str, int]:
    """Representa a frequência dos termos por hashing estável, sem rede."""
    texto = unicodedata.normalize("NFKD", descricao.casefold())
    texto = "".join(letra for letra in texto if not unicodedata.combining(letra))
    vetor: dict[str, int] = {}
    for termo in re.findall(r"[^\W_]+", texto):
        indice = hashlib.blake2b(termo.encode(), digest_size=8).hexdigest()
        vetor[indice] = vetor.get(indice, 0) + 1
    return vetor


def quadrados(vetor: dict[str, int]) -> int:
    """Soma dos quadrados das frequências (norma ao quadrado), reaproveitável entre comparações."""
    return sum(v * v for v in vetor.values())


def similaridade(a: dict[str, int], b: dict[str, int],
                 quadrados_a: int | None = None, quadrados_b: int | None = None) -> float:
    """Calcula o cosseno entre dois vetores esparsos.

    As somas de quadrados podem vir pré-calculadas (`quadrados`) quando o mesmo vetor é comparado
    muitas vezes; o resultado é idêntico ao do cálculo completo.
    """
    qa = quadrados(a) if quadrados_a is None else quadrados_a
    qb = quadrados(b) if quadrados_b is None else quadrados_b
    norma = math.sqrt(qa * qb)
    if not norma:
        return 0.0
    if len(b) < len(a):
        a, b = b, a
    return sum(v * b.get(i, 0) for i, v in a.items()) / norma
