"""Dados compartilhados pelo parser, pelas regras e pelo parecer."""
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Regime(StrEnum):
    A_CONFIRMAR = "a_confirmar"
    NORMAL = "regime_normal"
    SIMPLES_NACIONAL = "simples_nacional"
    LUCRO_PRESUMIDO = "lucro_presumido"
    LUCRO_REAL = "lucro_real"
    MEI = "mei"


@dataclass(frozen=True)
class Item:
    numero: int
    descricao: str
    ncm: str
    cest: str | None
    cst: str | None
    csosn: str | None
    cbenef: str | None
    cfop: str
    aliquota: str | None = None
    reducao: str | None = None
    base_icms: str | None = None
    valor_icms: str | None = None
    grupo_icms: str | None = None
    credito_simples: str | None = None
    percentual_credito: str | None = None
    icms_st: str | None = None
    icms_st_retido: str | None = None


@dataclass(frozen=True)
class Nota:
    modelo: str
    uf_emitente: str
    uf_destinatario: str
    destinatario_empresa: bool
    emissao: date | None
    crt: str | None
    itens: tuple[Item, ...]

    ind_final: str | None = None
    finalidade_nfe: str | None = None

    numero_nota: str | None = None
    serie: str | None = None
    chave: str | None = None

    def regime_emitente_xml(self) -> Regime:
        """Converte o CRT sem presumir o regime federal de apuração do lucro."""
        regimes = {"1": Regime.SIMPLES_NACIONAL, "2": Regime.SIMPLES_NACIONAL,
                   "3": Regime.NORMAL, "4": Regime.MEI}
        if self.crt not in regimes:
            raise ValueError("CRT ausente ou desconhecido. Informe o regime do emitente.")
        return regimes[self.crt]

    @property
    def em_escopo(self) -> bool:
        """Verifica se a nota pertence ao recorte do projeto."""
        return self.modelo == "55" and self.uf_destinatario == "SP" and self.destinatario_empresa
