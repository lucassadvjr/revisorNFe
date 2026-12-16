"""Preço final da ST de bebidas em SP (Portaria SRE 27/2026) com identificação única da linha da tabela.

Fonte: precos-bebidas-sp.json, com as 1829 linhas do Capítulo I dos Anexos I (refrigerantes), II (energéticos e
hidroeletrolíticos) e III (cerveja e chope) da Portaria SRE 27/2026, com as alterações das SRE-41/26, 42/26 e 45/26,
de 01/07/2026 a 31/12/2026. Os itens acrescentados pela SRE-42/26 valem desde 01/10/2026.
Simplificações (pendente): só decide quando CEST, embalagem, faixa de volume e marca apontam uma única linha.
Linhas de marca genérica ("Demais marcas", "Outras") e packs ficam para conferência humana. As notas de rodapé de
sabores e variantes não foram extraídas.
"""
from datetime import date
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata

ARQUIVO = Path(__file__).resolve().parents[1] / "precos-bebidas-sp.json"
_GENERICAS = ("DEMAIS MARCAS", "OUTRAS ")


@lru_cache(maxsize=1)
def carregar() -> dict:
    """Lê a tabela de preços (uma vez por processo)."""
    return json.loads(ARQUIVO.read_text(encoding="utf-8"))


def _normalizar(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[A-Z0-9]+", sem_acentos.upper()))


def _volume_ml(descricao: str) -> int | None:
    """350ML, 600 ML, 1,5L ou 2L → mililitros."""
    achado = re.search(r"(\d+(?:[.,]\d+)?)\s*(ML|L|LT|LTS|LITROS?)\b", descricao.upper())
    if not achado:
        return None
    numero = Decimal(achado[1].replace(",", "."))
    return int(numero if achado[2] == "ML" else numero * 1000)


def _faixa(tamanho: str) -> tuple[int, int] | None:
    """'DE 311 A 360 ML', 'ATÉ 260 ML', 'ACIMA DE 2500 ML', 'IGUAL OU ACIMA DE 600 ML', '350 ML'."""
    texto = _normalizar(tamanho)
    numeros = [int(n) for n in re.findall(r"\d+", texto)]
    if "ML" not in texto.split() or not numeros:
        return None
    if texto.startswith("DE ") and len(numeros) == 2:
        return numeros[0], numeros[1]
    if texto.startswith("ATE"):
        return 0, numeros[0]
    if "ACIMA" in texto or "MAIS" in texto:
        return numeros[0] + (0 if "IGUAL" in texto else 1), 10**9
    return (numeros[0], numeros[0]) if len(numeros) == 1 else None


def _embalagem_compativel(linha: str, palavras: set[str]) -> bool:
    """LATA e PET pela palavra; vidro exige saber se é retornável (a tabela separa as duas)."""
    linha = _normalizar(linha)
    if palavras & {"LATA", "LT"}:
        return linha == "LATA"
    if "PET" in palavras:
        return linha == ("PET RETORNAVEL" if "RETORNAVEL" in palavras else "PET")
    if palavras & {"VIDRO", "GARRAFA", "LONG", "LN"}:
        retornavel = "RETORNAVEL" in palavras and not palavras & {"NAO", "DESCARTAVEL", "NR"}
        return linha == ("GARRAFA DE VIDRO RETORNAVEL" if retornavel else "GARRAFA DE VIDRO NAO RETORNAVEL")
    return False


def _marcas(marca: str) -> list[list[str]]:
    """Alternativas da marca ('COCA COLA / COCA-COLA MENOS AÇÚCAR') sem as notas '(11)'."""
    sem_notas = re.sub(r"\(\d+\)", " ", marca)
    return [_normalizar(alt).split() for alt in sem_notas.split("/") if _normalizar(alt)]


def identificar(cest: str | None, descricao: str | None, emissao: date | None) -> dict | None:
    """Linha única da Portaria SRE 27/2026 para o item; None se fora da vigência, ambíguo ou genérico."""
    if not cest or not descricao or emissao is None:
        return None
    tabela = carregar()
    if not date.fromisoformat(tabela["inicio"]) <= emissao <= date.fromisoformat(tabela["fim"]):
        return None
    palavras = set(_normalizar(descricao).split())
    volume = _volume_ml(descricao)
    if volume is None or palavras & {"PACK", "PCT", "FD", "FARDO", "CX"}:
        return None
    codigo = "".join(c for c in cest if c.isdigit())
    melhores: list[tuple[int, dict]] = []
    for linha in tabela["itens"]:
        if linha["cest"] != codigo or date.fromisoformat(linha["inicio"]) > emissao:
            continue
        marca = _normalizar(linha["marca"])
        if marca.startswith(_GENERICAS) or "PACK" in marca.split():
            continue
        faixa = _faixa(linha["tamanho"])
        if faixa is None or not faixa[0] <= volume <= faixa[1] or not _embalagem_compativel(linha["embalagem"], palavras):
            continue
        pontos = max((len(alt) for alt in _marcas(linha["marca"]) if set(alt) <= palavras), default=0)
        if pontos:
            melhores.append((pontos, linha))
    if not melhores:
        return None
    topo = max(p for p, _ in melhores)
    escolhidas = [linha for p, linha in melhores if p == topo]
    if len(escolhidas) != 1:
        return None
    linha = escolhidas[0]
    return {**linha, "preco": Decimal(linha["preco"]),
            "ato": f"{tabela['ato']}, Anexo {linha['anexo']}, Capítulo I, {linha['tabela']}, item {linha['item']}",
            "fonte": tabela["fonte"]}
