

from io import BytesIO

import pytest

from revisor_fiscal.parser import XMLInvalido, ler_nfe


def test_encoding_desconhecido_vira_xml_invalido(tmp_path):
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


@pytest.mark.parametrize(("campo", "original", "repetido"), [
    ("CFOP", b"<CFOP>5949</CFOP>", b"<CFOP>1102</CFOP>"),
    ("CST", b"<CST>41</CST>", b"<CST>00</CST>"),
])
def test_rejeita_campo_fiscal_duplicado_no_item(campo: str, original: bytes, repetido: bytes) -> None:
    """O leitor deve indicar o campo e o item com declarações conflitantes."""
    xml = EXPORTACAO_ERP.replace(original, original + repetido, 1)
    with pytest.raises(XMLInvalido, match=rf"{campo} no item 1"):
        ler_nfe(BytesIO(xml))


def test_exportacao_do_erp_com_nitem_e_id_como_elementos_e_lida_com_aviso():
    from revisor_fiscal.regras import codigo_de
    nota = ler_nfe(BytesIO(EXPORTACAO_ERP))
    assert [item.numero for item in nota.itens] == [1]
    assert nota.chave == "35261199999999000191550010000000011000000011"
    assert len(nota.avisos_leitura) == 1
    assert nota.avisos_leitura[0].startswith("XML reconstruído")
    assert codigo_de(nota.avisos_leitura[0]) == "XML_RECONSTRUIDO"


@pytest.mark.parametrize(("tag", "extra"), [
    ("protNFe", "<protNFe/>"), ("infProt", "<infProt/>"),
    ("chNFe", "<chNFe>outra-chave</chNFe>"), ("cStat", "<cStat>110</cStat>"),
])
@pytest.mark.parametrize("antes", [False, True])
def test_protocolo_ambiguo_independe_da_ordem(tag: str, extra: str, antes: bool) -> None:
    """A ordem das evidências não deve decidir o status ou a chave do protocolo."""
    marcador = (f"<{tag}>" if antes else f"</{tag}>").encode()
    novo = extra.encode() + marcador if antes else marcador + extra.encode()
    with pytest.raises(XMLInvalido, match=f"Mais de um elemento {tag} em"):
        ler_nfe(BytesIO(EXPORTACAO_ERP.replace(marcador, novo, 1)))


@pytest.mark.parametrize(("marcador", "extra", "campo"), [
    (b"</total>", b"<total/>", "total"),
    (b"</ICMSTot>", b"<ICMSTot/>", "ICMSTot"),
    (b"</vNF>", b"<vNF>11.00</vNF>", "vNF"),
    (b"<ICMSTot>", b"<vProd/>", "vProd"),
    (b"</ICMSTot>", b"<IBSCBSTot><gCBS/><gCBS/></IBSCBSTot>", "gCBS"),
    (b"</ICMSTot>", b"<ISSQNtot><vServ>1</vServ><vServ>2</vServ></ISSQNtot>", "vServ"),
    (b"</ICMSTot>", b"<vNFTot>10</vNFTot><vNFTot>11</vNFTot>", "vNFTot"),
])
def test_total_duplicado_nao_escolhe_valor(marcador: bytes, extra: bytes, campo: str) -> None:
    """Uma declaração vazia também não resolve uma duplicidade."""
    xml = EXPORTACAO_ERP.replace(marcador, marcador + extra, 1)
    with pytest.raises(XMLInvalido, match=f"Mais de um elemento {campo} em"):
        ler_nfe(BytesIO(xml))


def test_totais_de_esferas_distintas_preservam_zero_e_precisao() -> None:
    grupos = (b"<ISSQNtot><vServ>0.00</vServ></ISSQNtot>"
              b"<IBSCBSTot><gIBS><vIBS>1.20</vIBS></gIBS><gCBS><vCBS>3.40</vCBS></gCBS></IBSCBSTot>")
    nota = ler_nfe(BytesIO(EXPORTACAO_ERP.replace(b"</total>", grupos + b"</total>")))
    assert nota.totais == {"vNF": "10.00", "vProd": "10.00", "vServ": "0.00",
                           "IBSCBSTot.vIBS": "1.20", "IBSCBSTot.vCBS": "3.40"}


def test_nitem_ausente_em_atributo_e_elemento_continua_invalido():
    with pytest.raises(XMLInvalido, match="nItem"):
        ler_nfe(BytesIO(EXPORTACAO_ERP.replace(b"<nItem>1</nItem>", b"")))


@pytest.mark.parametrize(("original", "alterado", "mensagem"), [
    (b"<infNFe versao=", b'<infNFe Id="outra-chave" versao=', "Valores conflitantes para Id"),
    (b"<det>", b'<det nItem="2">', "Valores conflitantes para nItem"),
    (b"<nItem>1</nItem>", b"<nItem>1</nItem><nItem>2</nItem>", "nItem ambíguo"),
    (b"</infNFe>", b"</infNFe><infNFe/>", "Mais de um grupo infNFe"),
    (b"<infNFe versao=", b"<infNFe/><infNFe versao=", "Mais de um grupo infNFe"),
])
def test_leitura_rejeita_identificacao_ambigua(original: bytes, alterado: bytes, mensagem: str) -> None:
    """Não escolhe a primeira chave ou o primeiro item para produzir o parecer."""
    with pytest.raises(XMLInvalido, match=mensagem):
        ler_nfe(BytesIO(EXPORTACAO_ERP.replace(original, alterado)))


@pytest.mark.parametrize("det", [b'<det nItem="1">', b'<det nItem="1"><nItem>1</nItem>'])
def test_id_reconstruido_emite_um_aviso_mesmo_com_nitem_em_atributo(det: bytes) -> None:
    """A chave reconstruída basta para distinguir a exportação do XML original."""
    nota = ler_nfe(BytesIO(EXPORTACAO_ERP.replace(b"<det><nItem>1</nItem>", det)))
    assert nota.itens[0].numero == 1
    assert nota.chave == "35261199999999000191550010000000011000000011"
    assert len(nota.avisos_leitura) == 1
    assert nota.avisos_leitura[0].startswith("XML reconstruído")


@pytest.mark.parametrize(("tributo", "primeiro", "segundo"), [
    ("PIS", "PISAliq", "PISNT"), ("COFINS", "COFINSAliq", "COFINSNT"), ("IPI", "IPITrib", "IPINT"),
])
def test_grupos_conflitantes_independem_da_ordem(tributo: str, primeiro: str, segundo: str) -> None:
    for a, b in ((primeiro, segundo), (segundo, primeiro)):
        grupos = f"<{tributo}><{a}/><{b}/></{tributo}>".encode()
        with pytest.raises(XMLInvalido, match=f"grupo de {tributo} no item 1"):
            ler_nfe(BytesIO(EXPORTACAO_ERP.replace(b"</imposto>", grupos + b"</imposto>")))


@pytest.mark.parametrize(("tributo", "grupo", "campo", "limite"), [
    ("PIS", "PISAliq", "vPIS", 32), ("COFINS", "COFINSAliq", "vBC", 32),
    ("IPI", "IPITrib", "vIPI", 32), ("IPI", "", "cEnq", 8),
])
def test_campo_longo_nao_e_truncado(tributo: str, grupo: str, campo: str, limite: int) -> None:
    elemento = f"<{campo}>{'1' * (limite + 1)}</{campo}>"
    conteudo = f"<{grupo}>{elemento}</{grupo}>" if grupo else elemento
    imposto = f"<{tributo}>{conteudo}</{tributo}>".encode()
    with pytest.raises(XMLInvalido, match=f"{tributo}/{campo} no item 1"):
        ler_nfe(BytesIO(EXPORTACAO_ERP.replace(b"</imposto>", imposto + b"</imposto>")))


@pytest.mark.parametrize(("conteudo", "diagnostico"), [
    ("<IBSCBS/><IBSCBS/>", "grupo de IBSCBS no item 1"),
    ("<IBSCBS><gIBSCBS><vBC>" + "1" * 65 + "</vBC></gIBSCBS></IBSCBS>", "IBSCBS/vBC no item 1"),
    ("<IBSCBS><gIBSCBS><gCBS><gRed><pAliqEfet>" + "1" * 65 +
     "</pAliqEfet></gRed></gCBS></gIBSCBS></IBSCBS>", "IBSCBS/gCBS/gRed/pAliqEfet no item 1"),
])
def test_ibscbs_rejeita_evidencia_ambigua_ou_truncada(conteudo: str, diagnostico: str) -> None:
    """O leitor não escolhe entre grupos nem altera valores para fazê-los caber."""
    xml = EXPORTACAO_ERP.replace(b"</imposto>", conteudo.encode() + b"</imposto>")
    with pytest.raises(XMLInvalido, match=diagnostico):
        ler_nfe(BytesIO(xml))


def test_texto_fora_das_tags_e_ignorado_ao_colar_do_navegador():
    # Usuário (12/12/2026): ao copiar o XML da visualização do navegador vem a frase do Chrome antes da raiz.
    from io import BytesIO
    from pathlib import Path
    from revisor_fiscal.parser import ler_nfe
    xml = (Path(__file__).resolve().parents[1] / "tests/notas/ambev-bebidas-frias-2026-12.xml").read_bytes()
    lixo = (b"This XML file does not appear to have any style information associated with it. "
            b"The document tree is shown below.\n")
    nota = ler_nfe(BytesIO(lixo + xml + b"\n  texto depois  \n"))
    assert len(nota.itens) == 5 and nota.itens[0].cest == "0302103"
    assert any("fora das tags" in aviso for aviso in nota.avisos_leitura)
    assert not ler_nfe(BytesIO(xml)).avisos_leitura  # XML limpo continua sem aviso
