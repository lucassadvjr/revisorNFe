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


def similaridade(a: dict[str, int], b: dict[str, int]) -> float:
    """Calcula o cosseno entre dois vetores esparsos."""
    norma = math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))
    if not norma:
        return 0.0
    return sum(v * b.get(i, 0) for i, v in a.items()) / norma
