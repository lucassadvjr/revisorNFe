

def test_encoding_desconhecido_vira_xml_invalido(tmp_path):
    import pytest
    from revisor_fiscal.parser import XMLInvalido, ler_nfe
    arquivo = tmp_path / "x.xml"
    arquivo.write_bytes(b'<?xml version="1.0" encoding="foo"?><NFe/>')
    with pytest.raises(XMLInvalido):
        ler_nfe(arquivo)


EXPORTACAO_ERP = b"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00">
<protNFe><infProt><chNFe>35261199999999000191550010000000011000000011</chNFe><cStat>100</cStat></infProt></protNFe>
<NFe><infNFe versao="4.00">
<det><nItem>1</nItem><prod><cEAN>SEM GTIN</cEAN><cProd>1</cProd><qCom>1.0000</qCom><vProd>10.00</vProd>
<xProd>PRODUTO FICTICIO</xProd><vUnCom>10.00</vUnCom><indTot>1</indTot><uCom>UN</uCom><NCM>39232190</NCM>
<CFOP>5949</CFOP><cEANTrib>SEM GTIN</cEANTrib><uTrib>UN</uTrib><qTrib>1.0000</qTrib><vUnTrib>10.00</vUnTrib></prod>
<imposto><ICMS><ICMS40><orig>0</orig><CST>41</CST></ICMS40></ICMS></imposto></det>
<total><ICMSTot><vProd>10.00</vProd><vNF>10.00</vNF></ICMSTot></total>
<Id>NFe35261199999999000191550010000000011000000011</Id>
<ide><tpNF>1</tpNF><mod>55</mod><nNF>1</nNF><finNFe>1</finNFe><dhEmi>2026-11-04T10:00:00-03:00</dhEmi>
<cUF>35</cUF><serie>1</serie><natOp>OUTRAS SAIDAS</natOp></ide>
<emit><CNPJ>99999999000191</CNPJ><CRT>3</CRT><enderEmit><UF>SP</UF></enderEmit></emit>
<dest><CNPJ>88888888000191</CNPJ><enderDest><UF>SP</UF></enderDest></dest>
</infNFe></NFe></nfeProc>"""


def test_exportacao_do_erp_com_nitem_e_id_como_elementos_e_lida_com_aviso():
    from io import BytesIO
    from revisor_fiscal.parser import ler_nfe
    from revisor_fiscal.regras import codigo_de
    nota = ler_nfe(BytesIO(EXPORTACAO_ERP))
    assert [item.numero for item in nota.itens] == [1]
    assert nota.chave == "35261199999999000191550010000000011000000011"
    assert len(nota.avisos_leitura) == 1
    assert nota.avisos_leitura[0].startswith("XML reconstruído")
    assert codigo_de(nota.avisos_leitura[0]) == "XML_RECONSTRUIDO"


def test_nitem_ausente_em_atributo_e_elemento_continua_invalido():
    from io import BytesIO
    import pytest
    from revisor_fiscal.parser import XMLInvalido, ler_nfe
    with pytest.raises(XMLInvalido, match="nItem"):
        ler_nfe(BytesIO(EXPORTACAO_ERP.replace(b"<nItem>1</nItem>", b"")))
