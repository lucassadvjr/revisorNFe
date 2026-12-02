from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.espelho_bluesoft import conferir_com_xml, importar_regras, regras_aplicaveis

TEXTO = (Path(__file__).parent / "fixtures" / "bluesoft_figura_ist_cst40.txt").read_text(encoding="utf-8")
HOJE = date(2026, 12, 2)


@pytest.fixture(scope="module")
def regras():
    return importar_regras(TEXTO)


def test_importa_as_onze_regras_com_cst_e_csosn(regras):
    assert len(regras) == 11
    simples = [r for r in regras if r.tributacao == "090 - SN 900 - Outros"]
    assert {(r.cst, r.csosn) for r in simples} == {("90", "900")}
    zero = next(r for r in regras if r.tributacao.startswith("040 - SN 102"))
    assert (zero.cst, zero.csosn) == ("40", "102")
    assert next(r for r in regras if r.tributacao == "040 - Isento").csosn is None


def test_bloco_incompleto_e_recusado():
    with pytest.raises(ValueError, match="esperava 9 linhas"):
        importar_regras("1.102 - Compra no Estado\nSP\nSP\n")
    with pytest.raises(ValueError, match="Nenhuma regra"):
        importar_regras("texto qualquer")


def test_regime_normal_atacado_para_distribuidor_e_isento(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE,
                          regime_fornecedor="normal", ramo_fornecedor="Atacado", ramo_loja="Distribuidor")
    # Duas regras de ramos sobrepostos casam (Distribuidor/Atacado e Distribuidor/Varejo/Atacado) com o mesmo resultado.
    assert {(x.cst, x.csosn) for x in r["regras"]} == {("40", None)} and len(r["regras"]) == 2
    assert conferir_com_xml(r, {"cst": "40"})["estado"] == "compativel"
    assert conferir_com_xml(r, {"cst": "00"})["estado"] == "divergente"


def test_simples_atacado_usa_a_vigencia_mais_recente_e_deduplica(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE,
                          regime_fornecedor="simples", ramo_fornecedor="atacado", ramo_loja="atacado")
    assert [x.vigencia_inicio for x in r["regras"]] == [date(2026, 7, 15)]
    assert conferir_com_xml(r, {"csosn": "102"})["estado"] == "compativel"
    assert conferir_com_xml(r, {"csosn": "900"})["estado"] == "divergente"


def test_antes_da_vigencia_nao_ha_regra_posterior(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=date(2025, 12, 31),
                          regime_fornecedor="normal")
    assert r["regras"] == [] and conferir_com_xml(r, {"cst": "40"})["estado"] == "sem_regra"


def test_criterio_nao_informado_nao_filtra_e_fica_declarado(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE, regime_fornecedor="normal")
    assert r["criterios_nao_informados"] == ["ramo do fornecedor", "ramo da loja"]
    resultado = conferir_com_xml(r, {"cst": "40"})
    assert resultado["estado"] == "ambiguo" and resultado["pendencias"]
