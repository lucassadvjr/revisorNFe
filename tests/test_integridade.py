from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.icms import conferir_base_icms, conferir_icms_st
from revisor_fiscal.integridade import (
    alertas_cfop_cst, conferir_produto, conferir_totais, dv_chave_valido, dv_cnpj_valido,
    validar_autorizacao, validar_cfop_uf, validar_chave, validar_cnpjs,
)
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

EXEMPLO = Path(__file__).resolve().parents[1] / "exemplo.xml"
CNPJ = "11222333000181"


def _chave(corpo: str) -> str:
    """Completa os 43 dígitos com o DV correto (módulo 11, pesos 2 a 9)."""
    soma = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(corpo)))
    resto = soma % 11
    return corpo + str(0 if resto < 2 else 11 - resto)


CHAVE = _chave("35" + "2611" + CNPJ + "55" + "001" + "000001234" + "1" + "12345678")
ITEM = Item(1, "Teste", "07122000", None, "00", None, None, "5102", "12", None, "100.00", "12.00",
            v_prod="100.00", q_com="10.0000", v_un_com="10.0000000000", ind_tot="1")


def _nota(**campos) -> Nota:
    base = dict(modelo="55", uf_emitente="SP", uf_destinatario="SP", destinatario_empresa=True,
                emissao=date(2026, 11, 24), crt="3", itens=(ITEM,), ind_final="0", finalidade_nfe="1",
                numero_nota="1234", serie="1", chave=CHAVE, cnpj_emitente=CNPJ, cnpj_destinatario=CNPJ,
                c_uf="35", c_stat="100", chave_protocolo=CHAVE,
                totais={"vProd": "100.00", "vBC": "100.00", "vICMS": "12.00"})
    base.update(campos)
    return Nota(**base)


def test_digitos_verificadores():
    assert dv_cnpj_valido(CNPJ)
    assert not dv_cnpj_valido("11222333000180") and not dv_cnpj_valido("00000000000000")
    assert dv_chave_valido(CHAVE)
    assert not dv_chave_valido(CHAVE[:-1] + str((int(CHAVE[-1]) + 1) % 10))


def test_chave_conforme_e_divergente():
    assert validar_chave(_nota()) == ([], [])
    erros, _ = validar_chave(_nota(chave=CHAVE[:-1] + str((int(CHAVE[-1]) + 1) % 10)))
    assert any("verificador" in e for e in erros)
    erros, _ = validar_chave(_nota(numero_nota="999"))
    assert any("nNF" in e for e in erros)
    erros, _ = validar_chave(_nota(emissao=date(2026, 10, 1)))
    assert any("AAMM" in e for e in erros)
    erros, _ = validar_chave(_nota(cnpj_emitente="11222333000199"))
    assert any("CNPJ do emitente" in e for e in erros)
    assert validar_chave(_nota(chave="123"))[0]
    assert validar_chave(_nota(chave=None))[1]  # ausente: só alerta


def test_cnpjs_e_autorizacao():
    assert validar_cnpjs(_nota()) == []
    assert len(validar_cnpjs(_nota(cnpj_emitente="1", cnpj_destinatario="2"))) == 2
    assert validar_autorizacao(_nota()) == []
    assert validar_autorizacao(_nota(c_stat="150")) == []
    assert "cStat 110" in validar_autorizacao(_nota(c_stat="110"))[0]
    assert "sem protocolo" in validar_autorizacao(_nota(c_stat=None))[0]
    assert "inconclusivo" in validar_autorizacao(_nota(chave_protocolo=None))[0]
    assert "diverge" in validar_autorizacao(_nota(chave_protocolo="0" * 44))[0]


def test_totais():
    assert conferir_totais(_nota()) == []
    ausente = conferir_totais(_nota(totais={}))
    assert len(ausente) == 1 and ausente[0].startswith("ICMSTot ausente")
    alertas = conferir_totais(_nota(totais={"vProd": "100.00", "vICMS": "13.00"}))
    assert len(alertas) == 1 and "vICMS" in alertas[0]


def test_total_produtos_considera_ind_tot():
    fora = replace(ITEM, numero=2, ind_tot="0")
    assert conferir_totais(_nota(itens=(ITEM, fora), totais={"vProd": "100.00"})) == []
    assert "difere" in conferir_totais(_nota(itens=(ITEM, fora), totais={"vProd": "200.00"}))[0]
    invalido = replace(fora, ind_tot="")
    assert "inconclusivo" in conferir_totais(_nota(itens=(ITEM, invalido), totais={"vProd": "100.00"}))[0]


def test_produto_qcom_vuncom():
    assert conferir_produto(ITEM) == []
    assert conferir_produto(replace(ITEM, v_prod="101.00"))
    assert conferir_produto(replace(ITEM, q_com=None)) == []


@pytest.mark.parametrize("cfop,uf_e,uf_d,erro", [
    ("5102", "SP", "SP", False), ("6102", "MG", "SP", False),
    ("6102", "SP", "SP", True), ("5102", "MG", "SP", True),
    ("7102", "SP", "SP", True), ("1102", "SP", "SP", True), ("510", "SP", "SP", False),
])
def test_cfop_uf(cfop, uf_e, uf_d, erro):
    assert bool(validar_cfop_uf(replace(ITEM, cfop=cfop), uf_e, uf_d)) is erro


def test_cfop_st_com_cst_incoerente_so_alerta():
    assert alertas_cfop_cst(replace(ITEM, cfop="5405", cst="60")) == []
    assert alertas_cfop_cst(replace(ITEM, cfop="5405", cst=None, csosn="500")) == []
    assert "substituído" in alertas_cfop_cst(replace(ITEM, cfop="5405", cst="40"))[0]
    assert "substituto" in alertas_cfop_cst(replace(ITEM, cfop="5401", cst="00"))[0]
    assert alertas_cfop_cst(ITEM) == []


def test_exemplo_item_com_cfop_5405_e_cst_40_gera_alerta():
    resultado = revisar(ler_nfe(EXEMPLO), Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False)
    assert any(a.startswith("Item 2: CFOP 5405") for a in resultado.alertas)


@pytest.mark.parametrize("cst,red,vbc,estado", [
    ("00", None, "100.00", "verificado"), ("00", None, "90.00", "divergente"),
    ("20", "33.3300", "66.67", "verificado"), ("20", "33.3300", "100.00", "divergente"),
    ("20", None, "66.67", "inconclusivo"), ("60", None, "100.00", "fora do recorte"),
])
def test_base_icms(cst, red, vbc, estado):
    item = replace(ITEM, cst=cst, reducao=red, base_icms=vbc)
    assert conferir_base_icms(item, "1")["estado"] == estado


def test_base_icms_considera_frete_desconto_e_finalidade():
    item = replace(ITEM, v_frete="10.00", v_desc="5.00", base_icms="105.00")
    assert conferir_base_icms(item, "1")["estado"] == "verificado"
    assert conferir_base_icms(item, "4")["estado"] == "fora do recorte"
    assert conferir_base_icms(item, None)["estado"] == "inconclusivo"


@pytest.mark.parametrize("valor", ["", "x", "-1.00", "0.001"])
def test_base_icms_marca_frete_declarado_invalido(valor):
    evidencia = conferir_base_icms(replace(ITEM, v_frete=valor), "1")
    assert evidencia["estado"] == "inconclusivo"
    assert "vFrete" in evidencia["motivo"]


@pytest.mark.parametrize("cst,proprio,st,estado", [
    ("10", "12.00", "6.00", "verificado"),    # 100 × 18% − 12 = 6
    ("10", "12.00", "7.00", "divergente"),
    ("30", None, "18.00", "verificado"),
    ("10", "12.00", None, "inconclusivo"),
    ("00", "12.00", "6.00", "fora do recorte"),
])
def test_icms_st(cst, proprio, st, estado):
    item = replace(ITEM, cst=cst, valor_icms=proprio, base_icms_st="100.00", aliquota_st="18", icms_st=st)
    assert conferir_icms_st(item)["estado"] == estado


def test_parser_le_campos_novos(tmp_path):
    xml = EXEMPLO.read_text(encoding="utf-8")
    xml = xml.replace("<ide><mod>55</mod>", "<ide><cUF>35</cUF><nNF>77</nNF><serie>1</serie><mod>55</mod>")
    xml = xml.replace("<emit><enderEmit>", f"<emit><CNPJ>{CNPJ}</CNPJ><xNome>Fornecedor</xNome><enderEmit>")
    xml = xml.replace("</NFe>", f"</NFe><protNFe><infProt><chNFe>{CHAVE}</chNFe><cStat>100</cStat></infProt></protNFe>", 1)
    xml = xml.replace("<prod>", "<prod><indTot>0</indTot><vFrete/>", 1)
    xml = xml.replace("</infNFe>", "<total><ICMSTot><vProd>10.00</vProd></ICMSTot></total></infNFe>", 1)
    nota = ler_nfe(_gravar(tmp_path, xml))
    assert (nota.cnpj_emitente, nota.nome_emitente, nota.c_uf, nota.c_stat) == (CNPJ, "Fornecedor", "35", "100")
    assert nota.totais == {"vProd": "10.00"}
    assert nota.chave_protocolo == CHAVE
    assert (nota.itens[0].ind_tot, nota.itens[0].v_frete, nota.itens[1].v_frete) == ("0", "", None)


def _gravar(pasta, texto):
    arquivo = pasta / "n.xml"
    arquivo.write_text(texto, encoding="utf-8")
    return arquivo


def test_cst_60_com_cfop_de_venda_comum_gera_alerta():
    from dataclasses import replace as _replace
    from revisor_fiscal.integridade import alertas_cfop_cst
    from revisor_fiscal.models import Item
    from revisor_fiscal.regras import codigo_de
    item = Item(1, "MARGARINA", "15171000", "1702600", "60", None, None, "5102")
    alerta, = alertas_cfop_cst(item)
    assert codigo_de(alerta) == "CST_ST_CFOP_COMUM"
    assert alertas_cfop_cst(_replace(item, cfop="5405")) == []


def test_validar_crt_com_regime_a_confirmar_nao_levanta_excecao():
    from revisor_fiscal.models import Regime
    from revisor_fiscal.validators import validar_crt
    assert validar_crt(Regime.A_CONFIRMAR, "3") == []


def test_cnpj_alfanumerico_oficial_e_chave_alfanumerica_sao_aceitos():
    from revisor_fiscal.integridade import dv_chave_valido, dv_cnpj_valido
    assert dv_cnpj_valido("12ABC34501DE35")      # exemplo da Nota Técnica da Receita Federal
    assert not dv_cnpj_valido("12ABC34501DE36")
    assert dv_cnpj_valido("11222333000181")      # numérico continua valendo
    base = "35" + "2612" + "12ABC34501DE35" + "55" + "001" + "000000123" + "1" + "12345678"
    soma = sum((ord(c) - 48) * (2 + i % 8) for i, c in enumerate(reversed(base)))
    dv = 0 if soma % 11 < 2 else 11 - soma % 11
    assert dv_chave_valido(base + str(dv)) and not dv_chave_valido(base + str((dv + 1) % 10))


def test_total_com_valor_invalido_em_item_fica_inconclusivo_e_nao_vira_zero():
    from dataclasses import replace
    from revisor_fiscal.integridade import conferir_totais
    from revisor_fiscal.parser import ler_nfe
    from pathlib import Path
    nota = ler_nfe(Path(__file__).parent.parent / "exemplo.xml")
    nota = replace(nota, totais={"vICMS": "0.00"}, itens=(replace(nota.itens[0], valor_icms="1,50"),))
    assert any("ICMSTot/vICMS inconclusivo" in a for a in conferir_totais(nota))


def test_sentido_da_operacao_idDest_ufs_e_cfop():
    """C32 da matriz de cruzamentos: idDest × UFs × primeiro dígito do CFOP (tpNF 1)."""
    from revisor_fiscal.integridade import conferir_sentido_operacao
    assert conferir_sentido_operacao(_nota(tipo_operacao="1", destino_operacao="1")) == []
    assert any("idDest 2" in e for e in conferir_sentido_operacao(_nota(tipo_operacao="1", destino_operacao="2")))
    nota = _nota(tipo_operacao="1", destino_operacao="1", itens=(replace(ITEM, cfop="6102"),))
    assert any("6102" in e for e in conferir_sentido_operacao(nota))
    assert conferir_sentido_operacao(_nota(tipo_operacao=None, destino_operacao=None)) == []


def test_consumidor_final_e_contribuinte_coerentes_com_a_finalidade():
    """C33 da matriz de cruzamentos: indFinal × indIEDest × finalidade declarada da compra."""
    from revisor_fiscal.integridade import conferir_consumidor_final
    assert conferir_consumidor_final(_nota(ind_final="0", ind_ie_destinatario="1"), "revenda") == []
    assert any("indFinal=1" in a for a in conferir_consumidor_final(_nota(ind_final="1"), "revenda"))
    assert conferir_consumidor_final(_nota(ind_final="1"), "uso_consumo") == []
    nao_contribuinte = _nota(ind_ie_destinatario="9", ie_destinatario="123456789012", destino_operacao="1")
    assert any("indIEDest 9" in a for a in conferir_consumidor_final(nao_contribuinte, ""))
