"""Nota de entrada emitida pela loja (tpNF 0): escopo, hipótese, referência, FUNRURAL, isenção e PIS/COFINS.

XML fictício. CNPJs e chaves inventados; o padrão do texto livre segue notas reais de compra de produtor rural.
"""
from dataclasses import asdict
from datetime import date
from io import BytesIO

import pytest

from revisor_fiscal.emissao_propria import conferir_emissao_propria
from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

LOJA = "99999999000191"
PRODUTOR = "88888888000172"
CHAVE_PRODUTOR = f"352611{PRODUTOR}550010000076411000000011"


def _item(numero=1, ncm="07020000", cfop="1102", cst="40", pis="73", v="100.00", desc="TOMATE"):
    return (f'<det nItem="{numero}"><prod><cProd>{numero}</cProd><cEAN>SEM GTIN</cEAN><xProd>{desc}</xProd>'
            f"<NCM>{ncm}</NCM><CFOP>{cfop}</CFOP><uCom>CX</uCom><qCom>1.0000</qCom><vUnCom>{v}</vUnCom>"
            f"<vProd>{v}</vProd><cEANTrib>SEM GTIN</cEANTrib><uTrib>CX</uTrib><qTrib>1.0000</qTrib>"
            f"<vUnTrib>{v}</vUnTrib><indTot>1</indTot></prod><imposto><ICMS><ICMS40><orig>0</orig><CST>{cst}</CST>"
            f"</ICMS40></ICMS><PIS><PISOutr><CST>{pis}</CST><vBC>{v}</vBC><pPIS>0.00</pPIS><vPIS>0.00</vPIS>"
            f"</PISOutr></PIS><COFINS><COFINSOutr><CST>{pis}</CST><vBC>{v}</vBC><pCOFINS>0.00</pCOFINS>"
            f"<vCOFINS>0.00</vCOFINS></COFINSOutr></COFINS></imposto></det>")


def _xml(itens=None, infcpl="", ref="", uf_vendedor="SP", tpnf="0", vnf="100.00", dest_doc=None, emissao="2026-11-03"):
    dest_doc = dest_doc or f"<CNPJ>{PRODUTOR}</CNPJ>"
    corpo = "".join(itens or [_item()])
    return (f'<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe Id="NFe35261199999999000191550010000000011000000011" '
            f'versao="4.00"><ide><cUF>35</cUF><natOp>Compra no Estado</natOp><mod>55</mod><serie>1</serie><nNF>1</nNF>'
            f"<dhEmi>{emissao}T10:00:00-03:00</dhEmi><tpNF>{tpnf}</tpNF><idDest>{'1' if uf_vendedor == 'SP' else '2'}"
            f"</idDest><finNFe>1</finNFe><indFinal>0</indFinal>{ref}</ide><emit><CNPJ>{LOJA}</CNPJ><xNome>LOJA FICTICIA"
            f"</xNome><enderEmit><UF>SP</UF></enderEmit><CRT>3</CRT></emit><dest>{dest_doc}<xNome>PRODUTOR FICTICIO"
            f"</xNome><enderDest><UF>{uf_vendedor}</UF></enderDest><indIEDest>1</indIEDest><IE>111111111111</IE></dest>"
            f"{corpo}<total><ICMSTot><vProd>{vnf}</vProd><vNF>{vnf}</vNF></ICMSTot></total>"
            f"<infAdic><infCpl>{infcpl}</infCpl></infAdic></infNFe></NFe>").encode()


def _nota(**kw):
    return ler_nfe(BytesIO(_xml(**kw)))


def _codigos(mensagens):
    return [codigo_de(m) for m in mensagens]


TEXTO_PRODUTOR = ("Nota fiscal de Produtor Rural - Referente a Nota Fiscal no 7641-1 emitida em 02/11/2026 - "
                  "Valor do FUNRURAL = R$ 1,63 - | Isencao de ICMS conforme Anexo I Art. 36 do RICMS/SP.")
REF_PRODUTOR = f"<NFref><refNFe>{CHAVE_PRODUTOR}</refNFe></NFref>"


def test_compra_de_produtor_coerente_nao_gera_alerta():
    conferencia, mensagens = conferir_emissao_propria(_nota(infcpl=TEXTO_PRODUTOR, ref=REF_PRODUTOR))
    assert mensagens == []
    assert conferencia["hipotese"]["codigo"] == "produtor"
    assert conferencia["funrural"]["estado"] == "verificado"
    assert conferencia["referencias"][0]["citada"] is True


def test_nota_de_saida_nao_tem_conferencia():
    assert conferir_emissao_propria(_nota(tpnf="1", itens=[_item(cfop="5102")])) == (None, [])


def test_vendedor_de_outra_uf_continua_no_escopo():
    nota = _nota(uf_vendedor="MG", itens=[_item(cfop="2102")], infcpl="Nota fiscal de Produtor Rural")
    assert nota.em_escopo and nota.uf_fornecedor == "MG" and len(nota.itens) == 1
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=date(2026, 11, 30))
    assert resultado.status == "revisada" and resultado.emissao_propria["hipotese"]["codigo"] == "produtor"


def test_produtor_pessoa_fisica_com_cpf_tem_itens_lidos():
    nota = _nota(dest_doc="<CPF>12345678909</CPF>", infcpl="Nota fiscal de Produtor Rural")
    assert nota.em_escopo and nota.cpf_destinatario == "12345678909" and nota.itens


def test_hipotese_nao_identificada():
    _, mensagens = conferir_emissao_propria(_nota(infcpl="Compra"))
    assert _codigos(mensagens) == ["EMISSAO_PROPRIA_HIPOTESE"]


def test_cfop_de_saida_em_nota_de_entrada():
    _, mensagens = conferir_emissao_propria(_nota(itens=[_item(cfop="5102")], infcpl="produtor"))
    assert "EMISSAO_PROPRIA_CFOP" in _codigos(mensagens)


@pytest.mark.parametrize("texto,ref,trecho", [
    ("Produtor - Referente a Nota Fiscal no 7641-1 emitida em 02/11/2026", "", "referência ausente"),
    ("Produtor - Referente a Nota Fiscal no 7641-2 emitida em 02/11/2026", REF_PRODUTOR, "série 1 na referência e 2"),
    ("Produtor - Referente a Nota Fiscal no 7641-1 emitida em 02/10/2026", REF_PRODUTOR, "emissão 10/2026"),
    ("Produtor", f"<NFref><refNFe>352611{'7' * 14}550010000076411000000011</refNFe></NFref>", "diferente do remetente"),
])
def test_referencia_ao_documento_do_produtor(texto, ref, trecho):
    _, mensagens = conferir_emissao_propria(_nota(infcpl=texto, ref=ref))
    assert _codigos(mensagens) == ["EMISSAO_PROPRIA_REFERENCIA"] and trecho in mensagens[0]


def test_referencia_de_produtor_em_refnfp():
    ref = (f"<NFref><refNFP><cUF>35</cUF><AAMM>2611</AAMM><CNPJ>{PRODUTOR}</CNPJ><IE>111111111111</IE>"
           "<mod>04</mod><serie>1</serie><nNF>7641</nNF></refNFP></NFref>")
    conferencia, mensagens = conferir_emissao_propria(_nota(infcpl=TEXTO_PRODUTOR, ref=ref))
    assert mensagens == [] and conferencia["referencias"][0]["origem"] == "refNFP"


@pytest.mark.parametrize("texto,trecho", [
    ("Produtor - Valor do FUNRURAL = R$ 1,63 - FUNRURAL: 2,30.", "valores diferentes"),
    ("Produtor - Valor do FUNRURAL = R$ 2,30", "equivale a 2,30%"),
])
def test_funrural_divergente(texto, trecho):
    conferencia, mensagens = conferir_emissao_propria(_nota(infcpl=texto))
    assert _codigos(mensagens) == ["EMISSAO_PROPRIA_FUNRURAL"] and trecho in mensagens[0]
    assert conferencia["funrural"]["estado"] == "divergente"


def test_funrural_anterior_a_abril_de_2026_usa_1_50():
    conferencia, mensagens = conferir_emissao_propria(_nota(infcpl="Produtor - FUNRURAL = R$ 1,50", emissao="2026-03-10"))
    assert mensagens == [] and conferencia["funrural"]["aliquotas"]["pessoa_fisica"] == "1.50"


def test_funrural_fora_da_faixa_fica_inconclusivo():
    conferencia, mensagens = conferir_emissao_propria(_nota(infcpl="Produtor - FUNRURAL = R$ 1,63", emissao="2027-03-10"))
    assert mensagens == [] and conferencia["funrural"]["estado"] == "inconclusivo"


@pytest.mark.parametrize("ncm,trecho", [("08119000", "fruta congelada"), ("07129090", "hortícola seco"),
                                        ("07032090", "alho")])
def test_isencao_do_art_36_fora_do_estado_natural(ncm, trecho):
    _, mensagens = conferir_emissao_propria(_nota(itens=[_item(ncm=ncm)], infcpl="Produtor"))
    assert "EMISSAO_PROPRIA_ESTADO_NATURAL" in _codigos(mensagens) and trecho in " ".join(mensagens)


@pytest.mark.parametrize("ncm,pis,trecho", [
    ("09101100", "73", "não traz alíquota zero para o NCM 09101100"),
    ("07020000", "50", "aquisição com crédito"),
    ("07020000", "06", "que é de saída"),
])
def test_pis_cofins_de_entrada(ncm, pis, trecho):
    _, mensagens = conferir_emissao_propria(_nota(itens=[_item(ncm=ncm, pis=pis)], infcpl="Produtor"))
    assert _codigos(mensagens) == ["EMISSAO_PROPRIA_PIS_COFINS"] and trecho in mensagens[0]


def test_orientacao_usa_a_uf_do_vendedor():
    nota = _nota(uf_vendedor="MG", itens=[_item(cfop="2102")], infcpl="Produtor")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=date(2026, 11, 30))
    dados = {**asdict(resultado), "uf_emitente": nota.uf_emitente, "uf_fornecedor": nota.uf_fornecedor,
             "finalidade_compra": "revenda", "operacao": {"tipo": "0"}}
    entrada = orientar_entrada(dados)
    assert entrada is not None and entrada["itens"][0]["cfop_entrada"] == "2.102"
