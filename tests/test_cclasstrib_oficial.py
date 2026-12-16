"""Redução por cClassTrib vem da tabela oficial completa (calculadora da Receita/Serpro), não de um recorte."""
from datetime import date

from revisor_fiscal.ibscbs import conferir_enquadramento_ibscbs, reducao_oficial
from revisor_fiscal.models import Item

D = date(2026, 12, 10)


def _item(cst, classe, reducao=None):
    campos = {"CST": cst, "cClassTrib": classe, "pIBSUF": "0.1000", "pIBSMun": "0.0000", "pCBS": "0.9000"}
    if reducao is not None:
        efetiva = lambda p: f"{float(p) * (100 - float(reducao)) / 100:.4f}"
        campos |= {f"pRedAliq{s}": reducao for s in ("IBSUF", "IBSMun", "CBS")}
        campos |= {"pAliqEfetIBSUF": efetiva("0.1"), "pAliqEfetIBSMun": "0.0000", "pAliqEfetCBS": efetiva("0.9")}
    return Item(1, "PRODUTO", "04032000", None, "00", None, None, "5102", ibscbs=campos)


def test_reducoes_oficiais():
    assert reducao_oficial("200014", "200", D) == {"CBS": 100, "IBSUF": 100, "IBSMun": 100}
    assert reducao_oficial("200034", "200", D)["CBS"] == 60
    assert reducao_oficial("999999", "200", D) is None


def test_classe_coberta_e_coerente_fica_verificada():
    resultado = conferir_enquadramento_ibscbs(_item("200", "200034", "60.0000"), D)
    assert resultado["estado"] == "verificado" and resultado["reducao_tabela"] == "60"


def test_reducao_diferente_da_tabela_diverge():
    resultado = conferir_enquadramento_ibscbs(_item("200", "200034", "40.0000"), D)
    assert resultado["estado"] == "divergente"
    assert any("referência 60%" in e for e in resultado["divergencias"])


def test_imposto_seletivo_nao_contamina():
    """Em 2027 o código 200003 também existe no Imposto Seletivo, com outro sentido; vale o de IBS/CBS."""
    assert reducao_oficial("200003", "200", date(2027, 6, 1))["CBS"] == 100
