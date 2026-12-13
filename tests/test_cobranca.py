"""Fatura, duplicatas e pagamento (grupos Y e YA da NF-e)."""
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

from revisor_fiscal.cobranca import conferir_cobranca
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

REAIS = Path(__file__).parent / "fixtures" / "nfe_reais_anonimizadas"
AMBEV = Path(__file__).parent / "notas" / "ambev-bebidas-frias-2026-12.xml"


def _nota(cobranca, vnf="100.00", emissao=date(2026, 12, 1)):
    base = ler_nfe(REAIS / "nfe_sp_facas_cst00.xml")
    return replace(base, cobranca=cobranca, totais={**base.totais, "vNF": vnf}, emissao=emissao)


def _codigos(nota):
    return [codigo_de(a) for a in conferir_cobranca(nota)]


def test_parser_le_fatura_duplicatas_e_pagamento():
    nota = ler_nfe(AMBEV)
    assert nota.cobranca["fatura"]["vLiq"] == "2603.85"
    assert nota.cobranca["duplicatas"] == [{"nDup": "001", "dVenc": "2027-01-04", "vDup": "2603.85"}]
    assert nota.cobranca["pagamentos"][0]["tPag"] == "15"


def test_notas_reais_nao_geram_alerta_de_cobranca():
    for arquivo in [*REAIS.glob("*.xml"), AMBEV]:
        assert conferir_cobranca(ler_nfe(arquivo)) == [], arquivo.name


def test_fatura_e_duplicatas_que_nao_fecham():
    nota = _nota({"fatura": {"vOrig": "100.00", "vDesc": "5.00", "vLiq": "100.00"},
                  "duplicatas": [{"nDup": "1", "dVenc": "2026-12-31", "vDup": "60.00"},
                                 {"nDup": "2", "dVenc": "2027-01-30", "vDup": "60.00"}]})
    assert _codigos(nota) == ["FATURA_LIQUIDO_DIVERGE", "DUPLICATAS_SOMA_DIVERGE", "DUPLICATAS_ACIMA_VNF"]


def test_vencimento_anterior_a_emissao():
    nota = _nota({"duplicatas": [{"nDup": "7", "dVenc": "2026-11-20", "vDup": "100.00"}]})
    (alerta,) = conferir_cobranca(nota)
    assert codigo_de(alerta) == "DUPLICATA_VENCIMENTO" and "7 (20/11/2026)" in alerta


def test_pagamento_com_troco_e_sem_pagamento():
    assert _codigos(_nota({"pagamentos": [{"tPag": "01", "vPag": "120.00"}], "troco": "20.00"})) == []
    assert _codigos(_nota({"pagamentos": [{"tPag": "15", "vPag": "90.00"}]})) == ["PAGAMENTO_SOMA_DIVERGE"]
    assert _codigos(_nota({"pagamentos": [{"tPag": "90", "vPag": "0.00"}]})) == []


def test_motor_inclui_o_alerta_da_nota():
    texto = AMBEV.read_text(encoding="utf-8").replace("<vDup>2603.85</vDup>", "<vDup>2700.00</vDup>")
    nota = ler_nfe(BytesIO(texto.encode()))
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=date(2026, 12, 13))
    codigos = [a["codigo"] for a in resultado.achados]
    assert "DUPLICATAS_SOMA_DIVERGE" in codigos and "DUPLICATAS_ACIMA_VNF" in codigos


def test_unidade_tributavel_confere_e_diverge():
    from revisor_fiscal.integridade import conferir_produto
    item = ler_nfe(AMBEV).itens[0]
    assert conferir_produto(item) == []
    (alerta,) = conferir_produto(replace(item, q_trib="12.0000"))
    assert codigo_de(alerta) == "PRODUTO_QTRIB_VUNTRIB" and "qTrib 12.0000" in alerta
