"""Amostras de tabelas e entrada opcional de um catálogo NCM/CEST."""
import csv
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

# Amostra estritamente demonstrativa. A revisão real não a usa por padrão.
NCM_CEST: Mapping[str, frozenset[str]] = {
    "16010000": frozenset({"1707600", "1707700", "1707701", "1707800"}),
}


@dataclass(frozen=True)
class Beneficio:
    csts: frozenset[str]
    simples: bool
    dispositivo: str = ""
    descricao_abreviada: str = ""


# TODO: importar todas as linhas, condições e vigências das versões da Tabela cBenef SP.
# Amostra da versão 20260901. A coluna de Simples é uma indicação geral.
BENEFICIOS_SP: Mapping[str, Beneficio] = {
    "SP010010": Beneficio(frozenset({"30", "40"}), True),
    "SP020030": Beneficio(frozenset({"20", "90"}), False),
    "SP040200": Beneficio(frozenset({"90"}), False),
    "SP099999": Beneficio(frozenset({"41", "90"}), True),
}

# Códigos genéricos ("outros") da tabela paulista: o usuário pediu que não sejam avaliados, porque não
# indicam um benefício específico. Pendente: confirmar com o contador o uso de SP099999 em cada operação.
CBENEF_GENERICOS = frozenset({"SP099999"})


def carregar_ncm_cest(caminho: Path) -> dict[str, frozenset[str]]:
    """Carrega pares normalizados de um CSV UTF-8 com cabeçalho ncm,cest."""
    pares: dict[str, set[str]] = {}
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, strict=True)
        if leitor.fieldnames != ["ncm", "cest"]:
            raise ValueError("CSV deve ter o cabeçalho ncm,cest.")
        for linha in leitor:
            ncm, cest = linha["ncm"], linha["cest"]
            if (None in linha or not re.fullmatch(r"[0-9]{8}", ncm or "")
                    or not re.fullmatch(r"[0-9]{7}", cest or "")):
                raise ValueError(f"Par NCM/CEST inválido na linha {leitor.line_num}.")
            pares.setdefault(ncm, set()).add(cest)
    if not pares:
        raise ValueError("CSV NCM/CEST vazio.")
    return {ncm: frozenset(cests) for ncm, cests in pares.items()}
