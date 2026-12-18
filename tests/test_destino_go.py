"""Loja (destinatária) em GO: conferência documental das rotas GO→GO e SP→GO, com os dados de GO já carregados."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.icms import conferir_aliquota_interestadual
from revisor_fiscal.models import Regime, modo_rota_fiscal
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

RAIZ = Path(__file__).resolve().parents[1]
NOTA = ler_nfe(RAIZ / "exemplo.xml")


@pytest.mark.parametrize(("origem", "esperado"), [
    ("GO", "conferencia_documental"), ("SP", "conferencia_documental"), ("RJ", "fora_escopo"),
])
def test_rotas_com_destino_go(origem, esperado):
    assert modo_rota_fiscal(origem, "GO") == esperado


def test_revisao_de_nota_go_para_go_confere_o_cbenef_goiano():
    item = replace(NOTA.itens[0], cst="20", grupo_icms="ICMS20", cbenef="GO811023", cfop="5102")
    nota = replace(NOTA, uf_emitente="GO", uf_destinatario="GO", crt="3", itens=(item,))
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    assert "ignorada" not in (resultado.mensagem or "")
    assert any("GO811023" in e for e in resultado.erros)
    assert any(a.startswith("GO:") for a in resultado.avisos_cobertura)


def test_sp_para_go_espera_7_por_cento_e_4_para_importado():
    item = replace(NOTA.itens[0], cfop="6102", cst="00", origem="0", aliquota="12.00")
    nota = replace(NOTA, uf_emitente="SP", uf_destinatario="GO")
    conferencia = conferir_aliquota_interestadual(nota, item)
    assert conferencia["esperada"] == "7.00" and conferencia["estado"] == "divergente"
    assert conferir_aliquota_interestadual(nota, replace(item, origem="1", aliquota="4.00"))["estado"] == "verificado"


def test_outra_uf_para_go_continua_fora_do_escopo():
    nota = replace(NOTA, uf_emitente="RJ", uf_destinatario="GO")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    assert "RJ→GO fora do escopo" in resultado.mensagem
