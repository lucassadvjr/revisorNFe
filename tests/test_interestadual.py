"""Auditoria de tributos (IPI, FCI) e entrada interestadual (DIFAL base dupla, ICMS-ST do art. 426-A)."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import re

import pytest

from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.interestadual import difal_contribuinte, st_na_entrada
from revisor_fiscal.ipi import alertas_ipi, conferir_ipi
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

FIXTURE = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"
ITEM = Item(1, "FONE", "85183000", "2105700", "00", None, None, "6102", "4.00", None, "452.78", "18.11",
            origem="2", v_prod="434.00", v_frete="18.78", q_com="1", u_com="PC")


def _ipi(**campos):
    return replace(ITEM, ipi={"grupo": "IPITrib", "CST": "50", "vBC": "434.00", "pIPI": "6.50", "vIPI": "28.21", **campos})


def test_parser_le_ipi_tributado_quantidade_e_nao_tributado_e_fci():
    xml = FIXTURE.read_text(encoding="utf-8")
    xml = re.sub(r"<IPI>.*?</IPI>", "<IPI><cEnq>999</cEnq><IPITrib><CST>50</CST><qUnid>10.0000</qUnid>"
                 "<vUnid>1.2000</vUnid><vIPI>12.00</vIPI></IPITrib></IPI>", xml, count=1, flags=re.S)
    if "<IPI>" not in xml:
        xml = xml.replace("<PIS>", "<IPI><cEnq>999</cEnq><IPITrib><CST>50</CST><qUnid>10.0000</qUnid>"
                          "<vUnid>1.2000</vUnid><vIPI>12.00</vIPI></IPITrib></IPI><PIS>", 1)
    xml = xml.replace("</xProd>", "</xProd>", 1).replace("<CFOP>", "<nFCI>B01F70AF-10BF-4B1F-848C-65FF57F616FE</nFCI><CFOP>", 1)
    item = ler_nfe(BytesIO(xml.encode())).itens[0]
    assert item.ipi == {"grupo": "IPITrib", "cEnq": "999", "CST": "50", "qUnid": "10.0000", "vUnid": "1.2000", "vIPI": "12.00"}
    assert item.n_fci == "B01F70AF-10BF-4B1F-848C-65FF57F616FE"
    assert conferir_ipi(item)["estado"] == "verificado" and conferir_ipi(item)["formula"] == "qUnid × vUnid"


@pytest.mark.parametrize("campos,estado,codigos", [
    ({}, "verificado", []),
    ({"vIPI": "30.00"}, "divergente", ["IPI_DIVERGE"]),
    ({"grupo": "IPINT", "CST": "53", "vBC": None, "pIPI": None, "vIPI": None}, "verificado", []),
    ({"grupo": "IPITrib", "CST": "53"}, "divergente", ["IPI_CST"]),
    ({"CST": "00"}, "divergente", ["IPI_CST"]),
    ({"vBC": "x"}, "inconclusivo", ["IPI_OPERANDOS"]),
])
def test_conferencia_do_ipi(campos, estado, codigos):
    item = _ipi(**campos)
    item = replace(item, ipi={k: v for k, v in item.ipi.items() if v is not None})
    conferencia = conferir_ipi(item)
    assert conferencia["estado"] == estado
    assert [codigo_de(a) for a in alertas_ipi(conferencia)] == codigos
    assert conferir_ipi(replace(ITEM, ipi={})) is None


def _nota(item, uf="MG"):
    return Nota("55", uf, "SP", True, date(2026, 11, 20), "3", (item,), ind_final="0")


def test_revisao_aponta_ipi_e_fci_e_memoria_mostra_o_ipi():
    resultado = revisar(_nota(replace(_ipi(vIPI="30.00"), origem="3")), Regime.NORMAL, Regime.LUCRO_REAL,
                        demonstracao=False, hoje=date(2026, 11, 30))
    codigos = {codigo_de(a) for a in resultado.alertas}
    assert {"IPI_DIVERGE", "FCI_AUSENTE"} <= codigos
    assert resultado.itens[0]["cobertura"]["IPI (cálculo)"] == "divergente"
    titulos = [p["titulo"] for p in resultado.memoria_calculo["itens"][0]["passos"]]
    assert "IPI (CST 50)" in titulos
    com_fci = revisar(_nota(replace(ITEM, origem="3", n_fci="X")), Regime.NORMAL, Regime.LUCRO_REAL,
                      demonstracao=False, hoje=date(2026, 11, 30))
    assert "FCI_AUSENTE" not in {codigo_de(a) for a in com_fci.alertas}
    interna = revisar(replace(_nota(replace(ITEM, origem="3", cfop="5102"), uf="SP")), Regime.NORMAL,
                      Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert "FCI_AUSENTE" not in {codigo_de(a) for a in interna.alertas}


def _dict(**campos):
    base = {"numero": 1, "descricao": "FONE", "cfop": "6102", "cst": "00", "cest": "2105700", "origem": "2",
            "v_prod": "434.00", "v_frete": "18.78", "base_icms": "452.78", "valor_icms": "18.11", "q_com": "1", "u_com": "PC"}
    return {**base, **campos}


def test_difal_base_dupla_com_destaque_e_sem_destaque():
    difal = difal_contribuinte(_dict())
    assert (difal["base"], difal["difal"]) == ("530.09", "77.31")
    sem_destaque = difal_contribuinte(_dict(base_icms=None, valor_icms=None, cst=None, csosn="102", origem="0"))
    assert sem_destaque["icms_origem"] == "54.33" and "alíquota interestadual de 12%" in sem_destaque["texto"]
    doze = difal_contribuinte(_dict(base_icms="1000.00", valor_icms="120.00"), Decimal(12))
    assert doze["difal"] == "0.00"
    assert difal_contribuinte({"v_prod": None}) is None


def test_st_na_entrada_traz_va_e_ic():
    st = st_na_entrada(_dict(v_ipi="10.00", v_desc="5.00"))
    assert (st["va"], st["ic"]) == ("457.78", "18.11") and "CFOP 2.403" in st["texto"]
    assert "§ 3º" in st_na_entrada(_dict(csosn="102", cst=None))["texto"]


@pytest.mark.parametrize("finalidade,uf,esperado,chave", [
    ("uso_consumo", "MG", "DIFAL estimado R$ 77,31", "difal"),
    ("ativo", "MG", "DIFAL estimado", "difal"),
    ("revenda", "MG", None, None),
    ("revenda", "SP", None, None),
])
def test_entrada_interestadual(finalidade, uf, esperado, chave):
    dados = {"status": "revisada", "uf_emitente": uf, "uf_destinatario": "SP", "finalidade_compra": finalidade,
             "regime_destinatario": "lucro_real", "itens": [_dict(cfop="6102" if uf != "SP" else "5102")]}
    orientacao = orientar_entrada(dados)
    item = orientacao["itens"][0]
    texto = " ".join(item["detalhes"])
    if esperado:
        assert esperado in texto and item[chave] and "art. 426-C" in orientacao["limites"]
    else:
        assert "DIFAL" not in texto and item["difal"] is None
        assert item["st_entrada"] is None and "GARE" not in texto
    com_st = orientar_entrada({**dados, "uf_emitente": "MG",
                               "itens": [_dict(icms_st="50.00", cst="10")]})["itens"][0]
    assert com_st["st_entrada"] is None

def test_ipi_divergente_tambem_aparece_na_conferencia_de_mg():
    nota = replace(_nota(_ipi(vIPI="30.00")), uf_destinatario="MG")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    assert resultado.status == "revisada"
    assert "IPI_DIVERGE" in {codigo_de(alerta) for alerta in resultado.alertas}
    assert resultado.tabela_cbenef is None
