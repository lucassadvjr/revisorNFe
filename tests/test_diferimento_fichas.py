"""Testes diretos de diferimento.py (CST 51) e fichas.py (declarações de composição)."""
from datetime import date

import pytest

from revisor_fiscal.diferimento import conferir_diferimento
from revisor_fiscal.fichas import aplicar_ficha, validar_fichas
from revisor_fiscal.models import Item, Nota

CAMPOS = {"vICMSOp": "180.00", "pDif": "100.0000", "vICMSDif": "180.00", "vICMS": "0.00"}


@pytest.mark.parametrize("campos,estado", [
    (CAMPOS, "verificado"),
    ({**CAMPOS, "pDif": "33.3333", "vICMSDif": "60.00", "vICMS": "120.00"}, "verificado"),
    ({**CAMPOS, "pDif": "33.3333", "vICMSDif": "60.01", "vICMS": "119.99"}, "verificado"),  # tolerância de centavo
    ({**CAMPOS, "vICMSDif": "170.00", "vICMS": "10.00"}, "divergente"),
    ({**CAMPOS, "vICMS": "1.00"}, "divergente"),
])
def test_diferimento_aritmetica(campos, estado):
    resultado = conferir_diferimento(campos)
    assert resultado["estado"] == estado
    assert resultado["vICMSDif_calculado"] == f"{float(campos['vICMSOp']) * float(campos['pDif']) / 100:.2f}"


def test_diferimento_inconclusivo_por_ausencia_ou_formato():
    ausente = conferir_diferimento({**CAMPOS, "vICMS": None})
    assert ausente["estado"] == "inconclusivo" and ausente["ausentes"] == ["vICMS"]
    invalido = conferir_diferimento({**CAMPOS, "pDif": "100", "vICMSOp": "180,00"})
    assert invalido["estado"] == "inconclusivo" and len(invalido["invalidos"]) == 2
    assert "vICMSDif_calculado" not in invalido


def _nota():
    itens = (Item(1, "ALHO", "07032090", None, "20", None, None, "5102", None, None, None, None),
             Item(2, "CEBOLA SECA", "07122000", None, "40", None, None, "5102", None, None, None, None),
             Item(3, "OUTRO", "21069090", None, "00", None, None, "5102", None, None, None, None))
    return Nota("55", "SP", "SP", True, date(2026, 11, 20), "3", itens)


def test_fichas_aceitam_opcoes_do_ncm():
    validar_fichas(_nota(), {"1": "Somente alho", "2": "Secagem mecânica"})
    validar_fichas(_nota(), {})


@pytest.mark.parametrize("fichas", [
    {"1": "Secagem natural"}, {"3": "Somente alho"}, {"9": "Somente alho"}, ["Somente alho"],
])
def test_fichas_recusam_opcao_incompativel(fichas):
    with pytest.raises(ValueError):
        validar_fichas(_nota(), fichas)


@pytest.mark.parametrize("ficha,trecho", [
    ("Com ingredientes adicionados", "afasta a redução"),
    ("Fresca", "NCM declarado de cebola seca"),
    ("Secagem mecânica", "restrição à isenção"),
    ("Somente alho", "Conferir documentação"),
])
def test_aplicar_ficha_registra_e_orienta(ficha, trecho):
    item = {"numero": 2}
    mensagem = aplicar_ficha(item, ficha)
    assert item["ficha_declarada"] == ficha and mensagem.startswith(f"Item 2: ficha declarada: {ficha}.")
    assert trecho in mensagem
