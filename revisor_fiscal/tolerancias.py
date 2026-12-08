"""Parâmetros de triagem aritmética da NF-e, expressos em Decimal."""

from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
from typing import ClassVar


@dataclass(frozen=True)
class Tolerancias:
    """Limites de triagem. Valores acima do padrão devem ser validados com o contador."""

    valor_reais: Decimal = Decimal("0.01")
    base_relativa_pct: Decimal = Decimal("0.01")
    totais_reais: Decimal = Decimal("0.01")
    produto_reais: Decimal = Decimal("0.01")
    carga_pontos_pct: Decimal = Decimal("0.02")

    LIMITES: ClassVar[tuple[tuple[str, str, Decimal], ...]] = (
        ("valor_reais", "R$", Decimal("1.00")),
        ("base_relativa_pct", "% da base", Decimal("1.00")),
        ("totais_reais", "R$", Decimal("1.00")),
        ("produto_reais", "R$", Decimal("1.00")),
        ("carga_pontos_pct", "p.p.", Decimal("0.50")),
    )

    def __post_init__(self) -> None:
        """Recusa valores não decimais, não finitos e fora dos limites."""
        for campo, unidade, maximo in self.LIMITES:
            valor = getattr(self, campo)
            if not isinstance(valor, Decimal) or not valor.is_finite() or not 0 <= valor <= maximo:
                limite = format(maximo, "f").replace(".", ",")
                raise ValueError(f"{campo}: informe um decimal entre 0 e {limite} ({unidade}).")

    @classmethod
    def de_dados(cls, dados: object) -> "Tolerancias":
        """Lê limites decimais de um objeto JSON, com ponto ou vírgula."""
        if not isinstance(dados, dict):
            raise ValueError("As tolerâncias devem ser um objeto JSON.")
        campos = {campo for campo, _, _ in cls.LIMITES}
        if desconhecido := dados.keys() - campos:
            raise ValueError("Campos de tolerância desconhecidos: " + ", ".join(sorted(desconhecido)))
        valores = {}
        for campo, valor in dados.items():
            if not isinstance(valor, (str, Decimal, int)) or isinstance(valor, bool):
                raise ValueError(f"{campo}: informe um número decimal.")
            texto = str(valor).strip().replace(",", ".")
            if len(texto) > 32 or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", texto):
                raise ValueError(f"{campo}: informe um decimal sem expoente, com até 32 caracteres.")
            canonico = texto.rstrip("0").rstrip(".") if "." in texto else texto
            valores[campo] = Decimal(canonico)
        return cls(**valores)

    def valores(self) -> dict[str, str]:
        """Serializa os limites com precisão decimal e sem zeros supérfluos."""
        valores = {}
        for campo, _, _ in self.LIMITES:
            valor = getattr(self, campo)
            texto = format(valor if valor else Decimal(0), "f")
            valores[campo] = texto.rstrip("0").rstrip(".") if "." in texto else texto
        return valores

    def registrar(self) -> dict[str, str | bool]:
        """Retorna o snapshot gravado na revisão."""
        return {**self.valores(), "personalizada": self != PADRAO}


# Padrões do motor: centavo absoluto para valores, totais e produto, 0,01% adicional sobre a base
# integral e 0,02 p.p. na triagem da carga nominal (absorve o arredondamento de vBC e vICMS).
# São convenções de triagem. O arredondamento monetário do cálculo é independente.
PADRAO = Tolerancias()


def carregar_tolerancias(arquivo: Path) -> Tolerancias:
    """Carrega um arquivo JSON local de limites, sem converter valores para float."""
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8-sig"), parse_float=str)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Arquivo de tolerâncias com JSON inválido.") from exc
    return Tolerancias.de_dados(dados)


def tolerancias_da_revisao(dados: dict) -> Tolerancias:
    """Revisões anteriores à configuração usam a tolerância padrão."""
    snapshot = dados.get("tolerancias")
    if snapshot is None:
        return PADRAO
    return Tolerancias.de_dados({campo: snapshot[campo] for campo, _, _ in Tolerancias.LIMITES})


def premissa_tolerancias(dados: dict) -> str:
    """Formata os limites efetivamente empregados para o parecer."""
    limites = tolerancias_da_revisao(dados)
    valores = limites.valores()
    titulo = "Tolerância padrão" if limites == PADRAO else "Tolerância personalizada"
    lista = ", ".join(f"{campo}: {valores[campo].replace('.', ',')} {unidade}"
                      for campo, unidade, _ in limites.LIMITES)
    return f"{titulo}: {lista}. Conveniência de triagem, sem alcance legal."
