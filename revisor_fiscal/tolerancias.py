"""Parâmetros de triagem aritmética da NF-e, expressos em Decimal."""

from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar


@dataclass(frozen=True)
class Tolerancias:
    """Limites de triagem. Valores acima do padrão devem ser validados com o contador."""

    valor_reais: Decimal = Decimal("0.01")
    base_relativa_pct: Decimal = Decimal("0.01")
    totais_reais: Decimal = Decimal("0.01")
    produto_reais: Decimal = Decimal("0.01")
    carga_pontos_pct: Decimal = Decimal("0.01")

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


# Padrões do motor legado: centavo absoluto para valores, totais e produto,
# 0,01% adicional sobre a base integral e margem na triagem da carga nominal.
# São convenções de triagem. O arredondamento monetário do cálculo é independente.
PADRAO = Tolerancias()
