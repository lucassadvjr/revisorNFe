"""Caso sintético de venda interna de pescado, sem identificação de empresas."""

from dataclasses import replace
from datetime import date
from io import BytesIO

import pytest

from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.icms_pescado import conferir_icms_pescado
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar


XML = b"""<NFe><infNFe>
<ide><mod>55</mod><dhEmi>2026-12-11T16:42:02-03:00</dhEmi><tpNF>1</tpNF>
<finNFe>1</finNFe><idDest>1</idDest><indFinal>0</indFinal></ide>
<emit><CRT>3</CRT><enderEmit><UF>SP</UF></enderEmit></emit>
<dest><CNPJ>99999999000191</CNPJ><indIEDest>1</indIEDest><enderDest><UF>SP</UF></enderDest></dest>
<det nItem="1"><prod><xProd>FILE DE TILAPIA RESFRIADO</xProd><NCM>03043100</NCM>
<CFOP>5101</CFOP><cBenef>SP020030</cBenef><vProd>2275.00</vProd></prod>
<imposto><ICMS><ICMS20><orig>0</orig><CST>20</CST><pRedBC>61.11</pRedBC>
<vBC>884.75</vBC><pICMS>18.00</pICMS><vICMS>159.26</vICMS></ICMS20></ICMS></imposto>
<infAdProd>IPI CONFORME DECRETO 8.950/2016</infAdProd></det>
<infAdic><infCpl>ART. 3O DO ANEXO II DO RICMS/00 SP. LEI NO 10.925/2004.</infCpl></infAdic>
</infNFe></NFe>"""


@pytest.mark.parametrize(("cnae", "estado"), [
    ("4634603", "aplicavel"), ("1020101", "afastado"), ("1020102", "afastado"), ("", "inconclusivo"),
])
def test_cadeia_pescado_depende_do_estabelecimento(cnae: str, estado: str) -> None:
    """CFOP e produto iguais preservam as diferenças de CNAE principal."""
    nota = ler_nfe(BytesIO(XML))
    diagnostico = conferir_icms_pescado(nota, nota.itens[0], Contexto(cnae, "atacadista"), "revenda", Regime.NORMAL)
    assert diagnostico is not None
    assert diagnostico["diferimento"]["estado"] == estado


def test_conta_correta_nao_confirma_reducao_quando_diferimento_aplicavel() -> None:
    """O cálculo do XML e a adequação jurídica são verificações independentes."""
    nota = ler_nfe(BytesIO(XML))
    resultado = revisar(nota, Regime.NORMAL, Regime.NORMAL, demonstracao=False,
                        contexto=Contexto("4634603", "atacadista"), finalidade_compra="revenda")
    item = resultado.itens[0]
    assert item["conferencia_icms"]["estado"] != "divergente"
    assert item["diagnostico_icms_pescado"]["estado"] == "divergente"
    assert item["diagnostico_cest"]["estado"] == "cobertura_insuficiente"
    assert any(r["estado"] == "revogada" for r in item["referencias_declaradas"])


def test_outro_pescado_e_corte_historico() -> None:
    """O recorte usa posição fiscal e operação, sem identificar fornecedor ou espécie específica."""
    nota = ler_nfe(BytesIO(XML.replace(b"03043100", b"03038990").replace(b"TILAPIA", b"PESCADA")))
    contexto = Contexto("4634603", "atacadista")
    atual = conferir_icms_pescado(nota, nota.itens[0], contexto, "revenda", Regime.NORMAL)
    anterior = conferir_icms_pescado(replace(nota, emissao=date(2018, 11, 30)),
                                   nota.itens[0], contexto, "revenda", Regime.NORMAL)
    assert atual and atual["diferimento"]["estado"] == "aplicavel"
    assert anterior and anterior["diferimento"]["estado"] == "cobertura_insuficiente"
