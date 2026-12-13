"""Reprodução do recorte de PMPF a partir de uma NF-e sintética."""
from dataclasses import replace
from datetime import date
from io import BytesIO
import json

import pytest

from main import main
from revisor_fiscal.fundamentos_deterministicos import gerar_fundamentos
from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.icms import conferir_base_mva
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.pmpf import conferir_iva_refrigerante, conferir_pmpf
from revisor_fiscal.reviewer import revisar


XML = """
<NFe><infNFe>
  <ide><mod>55</mod><finNFe>1</finNFe><dEmi>2026-11-30</dEmi></ide>
  <emit><CRT>3</CRT><enderEmit><UF>SP</UF></enderEmit></emit>
  <dest><CNPJ>12345678000195</CNPJ><enderDest><UF>SP</UF></enderDest></dest>
  <det nItem="1"><prod>
    <cProd>REF-SINT-01</cProd><cEAN>SEM GTIN</cEAN>
    <xProd>Coca-Cola Zero PET 600 ml Pack 6</xProd>
    <NCM>22021000</NCM><CEST>0301001</CEST><CFOP>5403</CFOP>
    <uCom>PCT</uCom><qCom>2.0000</qCom><vUnCom>28.00</vUnCom><vProd>56.00</vProd>
    <cEANTrib>SEM GTIN</cEANTrib><uTrib>UN</uTrib><qTrib>12.0000</qTrib>
  </prod><imposto><ICMS><ICMS10>
    <orig>0</orig><CST>10</CST><vBC>56.00</vBC><pICMS>18.00</pICMS><vICMS>10.08</vICMS>
    <modBCST>5</modBCST><vBCST>70.00</vBCST><pICMSST>18.00</pICMSST><vICMSST>2.52</vICMSST>
  </ICMS10></ICMS></imposto></det>
</infNFe></NFe>
"""


def test_pmpf_no_cli_e_no_parecer(tmp_path, capsys):
    arquivo = tmp_path / "pmpf.xml"
    arquivo.write_text(XML, encoding="utf-8")
    assert main(["--xml", str(arquivo), "--real"]) == 0
    dados = json.loads(capsys.readouterr().out)
    item = dados["itens"][0]
    assert item["codigo_produto"] == "REF-SINT-01"
    assert item["gtin"] == item["gtin_trib"] == "SEM GTIN"
    assert item["cobertura"]["ICMS-ST"] == "verificado"
    assert item["cobertura"]["Base ICMS-ST por PMPF"] == "divergente"
    pmpf = item["conferencia_pmpf"]
    assert (pmpf["preco"], pmpf["linha"], pmpf["base_referencia"], pmpf["diferenca"]) == ("35.75", "1.44", "71.50", "-1.50")
    assert any(a["codigo"] == "PMPF_BASE_DIVERGE" for a in dados["achados"])
    assert "Divergência frente à referência" in gerar_fundamentos(dados)


@pytest.mark.parametrize(("campos", "estado", "motivo"), [
    ({"base_icms_st": "71.51"}, "verificado", ""),
    ({"base_icms_st": "71.52"}, "divergente", ""),
    ({"q_trib": "2", "u_trib": "PCT"}, "divergente", ""),
    ({"q_trib": "11"}, "inconclusivo", "Quantidade tributável"),
    ({"u_com": "UN"}, "inconclusivo", "packs inteiros"),
    ({"q_com": "1.5"}, "inconclusivo", "packs inteiros"),
    ({"v_prod": "64.35"}, "inconclusivo", "90%"),
    ({"v_prod": "64.34"}, "divergente", ""),
    ({"v_frete": "0.01"}, "inconclusivo", "encargos"),
    ({"reducao_st": "0.01"}, "inconclusivo", "redução"),
    ({"descricao": "Refrigerante PET 600 ml"}, "inconclusivo", "única linha"),
    ({"cest": None}, "inconclusivo", "única linha"),
    ({"cfop": "5405"}, "inconclusivo", "CFOP"),
])
def test_limites_do_pmpf(campos, estado, motivo):
    nota = ler_nfe(BytesIO(XML.encode()))
    pmpf = conferir_pmpf(nota, replace(nota.itens[0], **campos))
    assert pmpf["estado"] == estado
    assert motivo in pmpf.get("motivo", "")
    if estado == "inconclusivo":
        assert "base_referencia" not in pmpf


def test_pmpf_janela_e_modalidade():
    nota = ler_nfe(BytesIO(XML.encode()))
    item = nota.itens[0]
    assert conferir_pmpf(replace(nota, emissao=date(2026, 7, 1)), item)["estado"] == "divergente"
    assert conferir_pmpf(replace(nota, emissao=date(2026, 12, 31)), item)["estado"] == "divergente"
    assert "sem cobertura" in conferir_pmpf(replace(nota, emissao=date(2027, 1, 1)), item)["motivo"]
    assert conferir_pmpf(nota, replace(item, modalidade_base_st="4")) is None


def test_pmpf_lata_usa_preco_da_apresentacao():
    nota = ler_nfe(BytesIO(XML.encode()))
    item = replace(nota.itens[0], descricao="Coca-Cola Zero Lata 350 ml Pack 6",
                   cest="0301002", v_prod="40.00", base_icms_st="53.46", modalidade_base_st="0")
    pmpf = conferir_pmpf(nota, item)
    assert (pmpf["estado"], pmpf["linha"], pmpf["base_referencia"]) == ("verificado", "1.43", "53.46")


def test_revisor_distingue_base_correta_e_margem_divergente():
    xml = XML.replace("<modBCST>5</modBCST>", "<modBCST>4</modBCST><pMVAST>50.00</pMVAST>")
    xml = (xml.replace("<vProd>56.00</vProd>", "<vProd>70.00</vProd>")
           .replace("<vUnCom>28.00</vUnCom>", "<vUnCom>35.00</vUnCom>")
           .replace("<vBC>56.00</vBC>", "<vBC>70.00</vBC>")
           .replace("<vICMS>10.08</vICMS>", "<vICMS>12.60</vICMS>")
           .replace("<vBCST>70.00</vBCST>", "<vBCST>105.00</vBCST>")
           .replace("<vICMSST>2.52</vICMSST>", "<vICMSST>6.30</vICMSST>"))
    nota = replace(ler_nfe(BytesIO(xml.encode())), ind_final="0")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL,
                        contexto=Contexto(atividade="atacadista"), demonstracao=False)
    item = resultado.itens[0]
    assert item["conferencia_base_mva"]["calculado"] == "105.00"
    assert item["cobertura"]["Base ICMS-ST por MVA declarada"] == "verificado"
    assert item["cobertura"]["ICMS-ST"] == "verificado"
    assert item["conferencia_iva"]["margem_referencia"] == "66.00"
    assert item["cobertura"]["IVA-ST de referência"] == "divergente"
    assert any(a["codigo"] == "IVA_REFERENCIA_DIVERGE" for a in resultado.achados)
    texto = gerar_fundamentos(vars(resultado))
    assert "IVA-ST de referência (divergente)" in texto
    assert "Base ICMS-ST por MVA declarada (verificado)" in texto


def test_base_st_por_mva_inclui_encargos_e_aplica_reducao():
    nota = ler_nfe(BytesIO(XML.encode()))
    item = replace(nota.itens[0], modalidade_base_st="4", v_prod="100.00", v_frete="10.00",
                   v_seg="2.00", v_outro="3.00", v_ipi="5.00", mva_st="50.00", reducao_st="10",
                   base_icms_st="162.01")
    mva = conferir_base_mva(nota, item)
    assert (mva["base_operacao"], mva["calculado"], mva["estado"]) == ("120.00", "162.00", "verificado")
    assert conferir_base_mva(nota, replace(item, base_icms_st="162.02"))["estado"] == "divergente"
    assert conferir_base_mva(nota, replace(item, v_desc="1.00"))["estado"] == "inconclusivo"
    assert "pRedBCST" in conferir_base_mva(nota, replace(item, reducao_st=""))["motivo"]
    assert "pMVAST" in conferir_base_mva(nota, replace(item, mva_st=None))["motivo"]
    assert "saída interna" in conferir_base_mva(replace(nota, uf_emitente="MG"), item)["motivo"]


def test_iva_referencia_exige_atividade_e_valor_minimo():
    nota = replace(ler_nfe(BytesIO(XML.encode())), ind_final="0")
    item = replace(nota.itens[0], modalidade_base_st="4", mva_st="66.00", v_prod="64.35")
    assert conferir_iva_refrigerante(nota, item, "fabricante")["estado"] == "verificado"
    assert conferir_iva_refrigerante(nota, item, "")["estado"] == "inconclusivo"
    abaixo = replace(item, v_prod="64.34")
    assert "abaixo de 90%" in conferir_iva_refrigerante(nota, abaixo, "fabricante")["motivo"]


def test_base_st_por_mva_em_entrada_interestadual_para_sp():
    # Caso de NF-e real de laticínio MG → SP: 61,88 × 1,8255 = 112,96 (CFOP 6401, CST 10).
    nota = replace(ler_nfe(BytesIO(XML.encode())), uf_emitente="MG", uf_destinatario="SP")
    item = replace(nota.itens[0], modalidade_base_st="4", cfop="6401", cst="10", v_prod="61.88", v_frete=None,
                   v_seg=None, v_outro=None, v_ipi=None, v_desc=None, mva_st="82.55", reducao_st=None,
                   base_icms_st="112.96")
    mva = conferir_base_mva(nota, item)
    assert (mva["calculado"], mva["estado"]) == ("112.96", "verificado"), mva
    assert conferir_base_mva(nota, replace(item, base_icms_st="120.00"))["estado"] == "divergente"
    assert conferir_base_mva(replace(nota, uf_destinatario="RJ"), item)["estado"] == "inconclusivo"


def test_cbenef_generico_sp099999_nao_e_avaliado():
    from datetime import date
    from revisor_fiscal.validators import alertas_item, validar_cbenef
    item = replace(ler_nfe(BytesIO(XML.encode())).itens[0], cbenef="SP099999", cst="00")
    assert validar_cbenef(item, "SP", date(2026, 11, 10)) == []
    assert not [a for a in alertas_item(item, "SP", date(2026, 11, 10), {}, {}) if "cBenef" in a]
