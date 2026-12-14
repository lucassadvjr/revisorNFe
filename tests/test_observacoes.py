"""Observações do rodapé (infCpl, infAdFisco, obsCont) confrontadas com os campos do XML.

XML fictício: CNPJs, chaves e textos inventados, com redação inspirada em notas usuais de compra.
"""
from io import BytesIO

from revisor_fiscal.models import Regime
from revisor_fiscal.observacoes import conferir_observacoes
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import NAO_CLASSIFICADO, codigo_de
from revisor_fiscal.reviewer import revisar

CHAVE_ORIGEM = "35261188888888000172550010000076411000000011"


def _icms(cst=None, csosn=None, extra=""):
    if csosn:
        grupo = {"101": "ICMSSN101", "102": "ICMSSN102", "500": "ICMSSN500"}[csosn]
        return f"<{grupo}><orig>0</orig><CSOSN>{csosn}</CSOSN>{extra}</{grupo}>"
    grupo = "ICMS40" if cst in ("40", "41", "50") else f"ICMS{cst}"
    return f"<{grupo}><orig>0</orig><CST>{cst}</CST>{extra}</{grupo}>"


def _item(numero=1, icms="", pis="01", ipi="", xped=""):
    return (f'<det nItem="{numero}"><prod><cProd>{numero}</cProd><cEAN>SEM GTIN</cEAN><xProd>PRODUTO {numero}</xProd>'
            f"<NCM>19053100</NCM><CFOP>5102</CFOP><uCom>UN</uCom><qCom>1.0000</qCom><vUnCom>100.00</vUnCom>"
            f"<vProd>100.00</vProd><cEANTrib>SEM GTIN</cEANTrib><uTrib>UN</uTrib><qTrib>1.0000</qTrib>"
            f"<vUnTrib>100.00</vUnTrib><indTot>1</indTot>{xped}</prod><imposto><ICMS>{icms or _icms('40')}</ICMS>{ipi}"
            f"<PIS><PISNT><CST>{pis}</CST></PISNT></PIS><COFINS><COFINSNT><CST>{pis}</CST></COFINSNT></COFINS>"
            f"</imposto></det>")


def _xml(itens=None, infcpl="", fisco="", obs="", crt="3", ref=""):
    adic = (f"<infAdic>{f'<infAdFisco>{fisco}</infAdFisco>' if fisco else ''}"
            f"{f'<infCpl>{infcpl}</infCpl>' if infcpl else ''}{obs}</infAdic>") if (infcpl or fisco or obs) else ""
    return (f'<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe Id="NFe35261299999999000191550010000000011000000011" '
            f'versao="4.00"><ide><cUF>35</cUF><natOp>Venda</natOp><mod>55</mod><serie>1</serie><nNF>1</nNF>'
            f"<dhEmi>2026-12-01T10:00:00-03:00</dhEmi><tpNF>1</tpNF><idDest>1</idDest><finNFe>1</finNFe>"
            f"<indFinal>0</indFinal>{ref}</ide><emit><CNPJ>88888888000172</CNPJ><xNome>FORNECEDOR FICTICIO</xNome>"
            f"<enderEmit><UF>SP</UF></enderEmit><CRT>{crt}</CRT></emit><dest><CNPJ>99999999000191</CNPJ>"
            f"<xNome>LOJA FICTICIA</xNome><enderDest><UF>SP</UF></enderDest><indIEDest>1</indIEDest></dest>"
            f"{''.join(itens or [_item()])}<total><ICMSTot><vProd>100.00</vProd><vNF>100.00</vNF></ICMSTot></total>"
            f"{adic}</infNFe></NFe>").encode()


def _nota(**kw):
    return ler_nfe(BytesIO(_xml(**kw)))


def _estados(conferencia):
    return {(d["tema"], d["tributo"]): d["estado"] for d in conferencia["declaracoes"]}


def test_sem_texto_no_rodape_nao_gera_conferencia():
    assert conferir_observacoes(_nota()) == (None, [])


def test_st_declarada_confirmada_pelo_cst_60():
    nota = _nota(itens=[_item(icms=_icms("60"))], infcpl="ICMS RETIDO ANTERIORMENTE POR SUBSTITUIÇÃO TRIBUTÁRIA.")
    conferencia, alertas = conferir_observacoes(nota)
    assert _estados(conferencia) == {("st", None): "confirmado"}
    assert conferencia["declaracoes"][0]["itens"] == [1]
    assert alertas == []


def test_st_declarada_sem_st_no_xml_diverge_e_tem_codigo():
    nota = _nota(itens=[_item(icms=_icms("00", extra="<modBC>3</modBC><vBC>100.00</vBC><pICMS>18.00</pICMS>"
                                                    "<vICMS>18.00</vICMS>"))],
                 infcpl="Mercadoria sujeita ao regime de Substituicao Tributaria conforme art. 313-W do RICMS/SP")
    conferencia, alertas = conferir_observacoes(nota)
    assert _estados(conferencia) == {("st", None): "divergente"}
    assert len(alertas) == 1 and codigo_de(alertas[0]) == "OBSERVACAO_DIVERGE"
    assert "Substituicao Tributaria conforme art. 313-W do RICMS/SP" in alertas[0]  # "art." não corta o trecho


def test_negacao_de_st_com_item_de_st_diverge():
    nota = _nota(itens=[_item(icms=_icms("60"))], infcpl="Operação não sujeita à substituição tributária.")
    conferencia, _ = conferir_observacoes(nota)
    assert _estados(conferencia) == {("sem_st", None): "divergente"}


def test_simples_nacional_contra_crt_e_credito():
    texto = ("DOCUMENTO EMITIDO POR ME OU EPP OPTANTE PELO SIMPLES NACIONAL. PERMITE O APROVEITAMENTO DO CRÉDITO DE "
             "ICMS NO VALOR DE R$ 2,56; CORRESPONDENTE À ALÍQUOTA DE 2,56%, NOS TERMOS DO ART. 23 DA LC 123/2006.")
    credito = "<pCredSN>2.5600</pCredSN><vCredICMSSN>2.56</vCredICMSSN>"
    conferencia, alertas = conferir_observacoes(_nota(crt="1", itens=[_item(icms=_icms(csosn="101", extra=credito))],
                                                     infcpl=texto))
    estados = _estados(conferencia)
    assert estados[("simples", None)] == "confirmado"
    assert estados[("credito_simples", None)] == "confirmado"
    assert alertas == []


def test_credito_do_simples_com_valor_diferente_diverge():
    texto = "Permite o aproveitamento do credito de ICMS no valor de R$ 5,00 correspondente a aliquota de 2,56%."
    credito = "<pCredSN>2.5600</pCredSN><vCredICMSSN>2.56</vCredICMSSN>"
    conferencia, alertas = conferir_observacoes(_nota(crt="1", itens=[_item(icms=_icms(csosn="101", extra=credito))],
                                                     infcpl=texto))
    assert _estados(conferencia)[("credito_simples", None)] == "divergente"
    assert "R$ 5,00" in alertas[0] and "R$ 2,56" in alertas[0]


def test_simples_declarado_por_emitente_do_regime_normal_diverge():
    conferencia, alertas = conferir_observacoes(_nota(crt="3", infcpl="Empresa optante pelo Simples Nacional."))
    assert _estados(conferencia) == {("simples", None): "divergente"}
    assert "CRT 3" in alertas[0]


def test_isencao_de_icms_confirmada_e_de_ipi_divergente():
    ipi = "<IPI><cEnq>999</cEnq><IPITrib><CST>50</CST><vBC>100.00</vBC><pIPI>5.00</pIPI><vIPI>5.00</vIPI></IPITrib></IPI>"
    nota = _nota(itens=[_item(icms=_icms("40"), ipi=ipi)],
                 infcpl="ICMS isento conforme art. 36 do Anexo I do RICMS/SP. IPI: produto isento, art. 54 do RIPI.")
    conferencia, alertas = conferir_observacoes(nota)
    estados = _estados(conferencia)
    assert estados[("isencao", "ICMS")] == "confirmado"
    assert estados[("isencao", "IPI")] == "divergente"
    assert [codigo_de(a) for a in alertas] == ["OBSERVACAO_DIVERGE"]


def test_diferimento_e_reducao_de_base_contra_cst():
    nota = _nota(itens=[_item(icms=_icms("00", extra="<vBC>100.00</vBC><pICMS>18.00</pICMS><vICMS>18.00</vICMS>"))],
                 infcpl="ICMS diferido nos termos do art. 400 do RICMS. Redução da base de cálculo conforme Anexo II.")
    estados = _estados(conferir_observacoes(nota)[0])
    assert estados[("diferimento", "ICMS")] == "divergente"
    assert estados[("reducao_base", "ICMS")] == "divergente"


def test_csosn_sem_codigo_proprio_fica_a_verificar():
    nota = _nota(crt="1", itens=[_item(icms=_icms(csosn="102"))], infcpl="Redução da base de cálculo do ICMS.")
    conferencia, alertas = conferir_observacoes(nota)
    assert _estados(conferencia) == {("reducao_base", "ICMS"): "a_verificar"}
    assert alertas == []


def test_aliquota_zero_de_pis_cofins_pelo_cst():
    nota = _nota(itens=[_item(pis="06")], infcpl="PIS e COFINS com alíquota zero, Lei 10.925/2004, art. 1º.")
    conferencia, _ = conferir_observacoes(nota)
    assert _estados(conferencia) == {("aliquota_zero", "PIS/COFINS"): "confirmado"}
    assert "Lei 10925/2004" in conferencia["referencias_legais"]


def test_chave_citada_fora_de_refnfe_e_pedido_divergente():
    xped = "<xPed>4500123</xPed><nItemPed>1</nItemPed>"
    nota = _nota(itens=[_item(xped=xped)],
                 infcpl=f"Devolução ref. NF-e {CHAVE_ORIGEM}. Pedido de compra nº 4500999.")
    conferencia, alertas = conferir_observacoes(nota)
    estados = _estados(conferencia)
    assert estados[("chave_referenciada", None)] == "a_verificar"
    assert estados[("pedido", None)] == "a_verificar"
    assert sorted(codigo_de(a) for a in alertas) == ["OBSERVACAO_CHAVE", "OBSERVACAO_PEDIDO"]


def test_chave_presente_em_refnfe_e_pedido_igual_confirmam():
    nota = _nota(itens=[_item(xped="<xPed>4500123</xPed>")], ref=f"<NFref><refNFe>{CHAVE_ORIGEM}</refNFe></NFref>",
                 infcpl=f"Ref. NF-e {CHAVE_ORIGEM} | Pedido: 4500123")
    conferencia, alertas = conferir_observacoes(nota)
    assert set(_estados(conferencia).values()) == {"confirmado"}
    assert alertas == []


def test_infadfisco_e_obscont_entram_na_conferencia():
    obs = '<obsCont xCampo="Regime"><xTexto>Optante pelo Simples Nacional</xTexto></obsCont>'
    nota = _nota(crt="3", fisco="Decreto 8.950/2016 - ICMS retido por ST", obs=obs)
    assert nota.informacoes_fisco and nota.observacoes_campos[0]["campo"] == "Regime"
    conferencia, _ = conferir_observacoes(nota)
    origens = {d["tema"]: d["origem"] for d in conferencia["declaracoes"]}
    assert origens == {"st": "infAdFisco", "simples": "obsCont (Regime)"}
    assert "Decreto 8950/2016" in conferencia["referencias_legais"]


def test_revisao_real_inclui_observacoes_e_alertas_classificados():
    nota = _nota(infcpl="ICMS recolhido anteriormente por substituicao tributaria.")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    assert resultado.observacoes_nota["resumo"] == {"divergente": 1}
    mensagens = [a for a in resultado.alertas if a.startswith("Observações da nota")]
    assert mensagens and all(codigo_de(m) != NAO_CLASSIFICADO for m in mensagens)
    assert any(c["codigo"] == "OBSERVACAO_DIVERGE" and c["classe"] == "indício de irregularidade jurídica"
               for c in resultado.consolidacao["causas"])


def test_contexto_da_ia_leva_so_os_trechos_reconhecidos():
    from dataclasses import asdict

    from revisor_fiscal.llm_analyzer import _preparar_contexto
    texto = "ICMS recolhido anteriormente por substituicao tributaria. Contato do vendedor: Fulano de Tal."
    resultado = revisar(_nota(infcpl=texto), Regime.NORMAL, Regime.LUCRO_REAL)
    contexto = _preparar_contexto({**asdict(resultado), "modo_analise": "real"})
    assert "observacoes_nota" in contexto and "divergente" in contexto
    assert "Fulano" not in contexto
