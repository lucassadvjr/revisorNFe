"""Regressão das 60 lacunas auditadas na CAT 68/2019 e nos atos alteradores (18/12/2026)."""
from dataclasses import replace
from datetime import date, timedelta

import pytest

from revisor_fiscal.regras import codigo_de
from revisor_fiscal.st_exclusoes import conferir_exclusao_st
from tests.test_vigencias import ITEM, _nota

# Fonte: https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-68-de-2019.aspx
# Itens conferidos na tabela consolidada; efeitos conferidos no ato alterador.
# Cada CEST é literal da tabela (não expansão de NCM ou segmento).
GRUPOS = (
    ("CAT 68/2019", date(2020, 2, 1), ("0202400",)),  # art. 2º, item 24, Anexo X
    ("CAT 91/2021", date(2022, 1, 1), ("1700500", "1700501")),  # arts. 1º e 4º
    ("SRE 18/2022", date(2022, 4, 1), ("1001700", "1001900", "1003800", "1005800", "1007300")),
    ("SRE 69/2022", date(2022, 10, 1), ("0111000",)),  # arts. 2º e 4º
    ("SRE 64/2025", date(2026, 1, 1), ("0101500", "1003300")),  # art. 1º, III e VI
    ("SRE 94/2025", date(2026, 4, 1), (  # Anexo XI, itens 4 a 27, 29, 30 e 32
        "2000400", "2000500", "2000600", "2000700", "2000800", "2000900", "2001000",
        "2001100", "2001200", "2001300", "2001400", "2001500", "2001600", "2001700",
        "2001800", "2001900", "2002000", "2002100", "2002200", "2002300", "2002400",
        "2002500", "2002600", "2002700", "2002800", "2002900", "2003000",
    )),
    ("SRE 9/2026", date(2026, 7, 1), (  # Anexo XIX, itens 4 a 20
        "1900400", "1900500", "1900501", "1900600", "1900700", "1900800",
        "1900900", "1901000", "1901100", "1901200", "1901300", "1901400",
        "1901500", "1901600", "1901700", "1901800", "1901900",
    )),
)
CASOS = [(cest, inicio, ato) for ato, inicio, cests in GRUPOS for cest in cests]


@pytest.mark.parametrize(("cest", "inicio", "ato"), CASOS)
@pytest.mark.parametrize("origem", ["SP", "GO"])
def test_exclusao_historica_na_data_correta(cest: str, inicio: date, ato: str, origem: str) -> None:
    """Testa véspera e primeiro dia de efeitos, internamente e na retenção GO→SP."""
    item = replace(ITEM, cest=cest, cst="60" if origem == "SP" else "10",
                   csosn=None, cfop="5405" if origem == "SP" else "6401")
    nota = replace(_nota(inicio), uf_emitente=origem)
    assert not conferir_exclusao_st(replace(nota, emissao=inicio - timedelta(days=1)), item)
    [mensagem] = conferir_exclusao_st(nota, item)
    assert f"desde {inicio:%d/%m/%Y}" in mensagem
    assert f"Portaria {ato}" in mensagem
    tipo, numero = ato.split()
    num, ano = numero.split("/")
    assert f"https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-{tipo}-{num}-de-{ano}.aspx" in mensagem
    assert codigo_de("Item 1: " + mensagem) == "ST_EXCLUIDA_SP"


@pytest.mark.parametrize("cest", ["0300100", "0300200", "0300400", "0301400", "0301600"])
def test_codigo_de_bebida_revogado_nao_prova_exclusao_da_mercadoria(cest: str) -> None:
    """CAT 57/2021, arts. 1º–4º: revogou códigos, alterou e acrescentou outros da mesma família."""
    nota = _nota(date(2021, 8, 7))
    item = replace(ITEM, cest=cest, cst="60", csosn=None, cfop="5405")
    assert not conferir_exclusao_st(nota, item)
    assert not conferir_exclusao_st(replace(nota, emissao=date(2026, 12, 18)), item)


@pytest.mark.parametrize(("origem", "destino", "cst", "cfop"), [
    ("GO", "SP", "60", "6404"),   # ST anterior da origem, não retenção para SP
    ("SP", "GO", "10", "6401"),   # destinatário fora de SP
    ("GO", "GO", "60", "5405"),
    ("SP", "SP", "00", "5102"),   # não há ST declarada
])
def test_nova_exclusao_preserva_limites_da_operacao(origem: str, destino: str, cst: str, cfop: str) -> None:
    """A exclusão paulista não deve gerar falsa divergência fora do escopo."""
    nota = replace(_nota(date(2026, 12, 18)), uf_emitente=origem, uf_destinatario=destino)
    item = replace(ITEM, cest="2001700", cst=cst, csosn=None, cfop=cfop)
    assert not conferir_exclusao_st(nota, item)
