"""Nota de cerveja (dados fictícios): CST 10 por pauta, FCP-ST, IPI e IBS/CBS."""
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

from revisor_fiscal.ibscbs import (
    alertas_enquadramento_ibscbs,
    conferir_enquadramento_ibscbs,
    conferir_ibscbs,
    conferir_totais_ibscbs,
)
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

XML = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"


def _revisar(nota=None):
    return revisar(nota or ler_nfe(XML), Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))


def test_nota_coerente_sem_alertas_de_calculo():
    resultado = _revisar()
    codigos = {codigo_de(a) for a in resultado.alertas}
    assert codigos == {"CHAVE_AUSENTE", "PROTOCOLO_AUSENTE"}  # bebida fria tributada: PIS/COFINS verificado
    item = resultado.itens[0]
    for regra in ("ICMS em reais", "Base do ICMS", "ICMS-ST", "FCP-ST", "IBS/CBS (cálculo)"):
        assert item["cobertura"][regra] == "verificado", regra


def test_pauta_fora_da_tabela_local_vira_aviso_unico_da_nota():
    resultado = _revisar()
    assert resultado.itens[0]["cobertura"]["Base ICMS-ST por PMPF"] == "fora do recorte"
    avisos = [a for a in resultado.avisos_cobertura if codigo_de(a) == "PMPF_FORA_RECORTE"]
    assert len(avisos) == 1 and "itens 1, 2" in avisos[0]
    assert not any(codigo_de(a).startswith("PMPF") for a in resultado.alertas)


def test_ibscbs_divergente_e_totais():
    nota = ler_nfe(XML)
    item = replace(nota.itens[0], ibscbs={**nota.itens[0].ibscbs, "vCBS": "0.99"})
    conferencia = conferir_ibscbs(item)
    assert conferencia["estado"] == "divergente" and "CBS" in conferencia["divergencias"][0]
    assert conferir_totais_ibscbs(nota) == []
    alerta, = conferir_totais_ibscbs(replace(nota, totais={**nota.totais, "IBSCBSTot.vCBS": "9.99"}))
    assert codigo_de(alerta) == "IBSCBS_TOTAL_DIVERGE"
    resultado = _revisar(replace(nota, itens=(item, nota.itens[1])))
    assert any(codigo_de(a) == "IBSCBS_DIVERGE" for a in resultado.alertas)


def test_parser_le_totais_da_reforma():
    nota = ler_nfe(XML)
    assert nota.totais["IBSCBSTot.vCBS"] == "1.12" and nota.totais["vNFTot"] == "192.94"
    assert nota.itens[1].pedido == "262861" and nota.itens[1].item_pedido == "2"


def test_reducao_de_aliquota_usa_aliquota_efetiva():
    from dataclasses import replace as _r
    from revisor_fiscal.ibscbs import conferir_ibscbs as _c
    xml = XML.read_text(encoding="utf-8").replace(
        "<pIBSUF>0.10</pIBSUF>", "<pIBSUF>0.10</pIBSUF><gRed><pRedAliq>100.0000</pRedAliq><pAliqEfet>0.0000</pAliqEfet></gRed>", 1
    ).replace("<vIBSUF>0.03</vIBSUF>", "<vIBSUF>0.00</vIBSUF>", 1).replace("<vIBS>0.03</vIBS>", "<vIBS>0.00</vIBS>", 1)
    item = ler_nfe(BytesIO(xml.encode())).itens[0]
    assert item.ibscbs["pAliqEfetIBSUF"] == "0.0000"
    conferencia = _c(item)
    assert conferencia["estado"] == "verificado"
    assert conferencia["parcelas"]["IBS UF"]["aliquota_cheia"] == "0.10"
    enquadramento = conferir_enquadramento_ibscbs(item, date(2026, 11, 30))
    assert enquadramento["estado"] == "divergente"
    assert "000001" in enquadramento["divergencias"][0]
    assert codigo_de(alertas_enquadramento_ibscbs(enquadramento)[0]) == "IBSCBS_CLASSIFICACAO_INCONSISTENTE"


def test_cesta_ibscbs_registra_hipotese_sem_depender_do_grupo_xml() -> None:
    """A posição de filés gera investigação, sem afirmar alíquota zero ou vigência extrapolada."""
    base = ler_nfe(XML).itens[0]
    for ncm in ("03043100", "03043290"):
        item = replace(base, ncm=ncm, ibscbs={})
        enquadramento = conferir_enquadramento_ibscbs(item, date(2026, 11, 30))
        assert enquadramento["estado"] == "inconclusivo"
        assert enquadramento["hipotese_cesta"]["classe_candidata"] == "200003"
        assert codigo_de(alertas_enquadramento_ibscbs(enquadramento)[0]) == "IBSCBS_ENQUADRAMENTO_PENDENTE"
        assert conferir_enquadramento_ibscbs(item, date(2025, 12, 31)) is None


def test_reducao_integral_compativel_com_classe_mantem_merito_pendente() -> None:
    """O código e o percentual compatíveis são insuficientes para confirmar o benefício."""
    base = ler_nfe(XML).itens[0]
    reducoes = {f"pRedAliq{sufixo}": "100" for sufixo in ("IBSUF", "IBSMun", "CBS")}
    item = replace(base, ncm="03044100", ibscbs={"CST": "200", "cClassTrib": "200003", **reducoes})
    enquadramento = conferir_enquadramento_ibscbs(item, date(2026, 11, 30))
    assert enquadramento["estado"] == "inconclusivo"
    assert enquadramento["divergencias"] == []
    assert enquadramento["reducao_tabela"] == "100"
    assert "espécie" in enquadramento["hipotese_cesta"]["motivo"]
    em_2027 = conferir_enquadramento_ibscbs(item, date(2027, 1, 1))
    assert em_2027["reducao_tabela"] == "100"  # tabela oficial completa, não mais o recorte de 2026
    assert em_2027["hipotese_cesta"] is None


def test_cst_e_classe_incompativeis_sem_base_calculavel() -> None:
    """O conflito estrutural é identificado mesmo sem valores para calcular."""
    base = ler_nfe(XML).itens[0]
    item = replace(base, ibscbs={"CST": "000", "cClassTrib": "200003"})
    assert conferir_ibscbs(item) is None
    resultado = conferir_enquadramento_ibscbs(item, date(2026, 11, 30))
    assert resultado["estado"] == "divergente"
    assert resultado["divergencias"][0] == "CST 000 incompatível com cClassTrib 200003."
    assert "não consta do Anexo I" in resultado["divergencias"][1]  # cerveja não é cesta básica


def test_cst_410_sem_valor_fecha_e_com_valor_diverge():
    from dataclasses import replace as _replace
    from datetime import date as _date
    from revisor_fiscal.ibscbs import conferir_enquadramento_ibscbs
    from revisor_fiscal.models import Item as _Item
    item = _Item(1, "RECIPIENTE", "39231090", None, "41", None, None, "5949",
                 ibscbs={"CST": "410", "cClassTrib": "410999"})
    assert conferir_enquadramento_ibscbs(item, _date(2026, 11, 10))["estado"] == "verificado"
    com_valor = _replace(item, ibscbs={"CST": "410", "cClassTrib": "410999", "vBC": "10.00", "vCBS": "0.09"})
    conferencia = conferir_enquadramento_ibscbs(com_valor, _date(2026, 11, 10))
    assert conferencia["estado"] == "divergente" and "vBC, vCBS" in conferencia["divergencias"][0]


def test_classificacao_pendente_vai_ao_gemini():
    from revisor_fiscal.pesquisa_ia import CODIGOS_PESQUISAVEIS
    assert "IBSCBS_ENQUADRAMENTO_PENDENTE" in CODIGOS_PESQUISAVEIS


def test_st_sem_retencao_vai_ao_gemini_com_pergunta_sobre_isencao():
    from revisor_fiscal.pesquisa_ia import PERGUNTAS_CRITERIO
    pergunta, campos = PERGUNTAS_CRITERIO["ST_ENTRADA_SEM_RETENCAO"]
    assert "CST 40 ou 41" in pergunta and {"cst", "cest", "descricao"} <= set(campos)


def test_classe_fora_da_tabela_confere_coerencia_da_reducao():
    from datetime import date as _date
    from revisor_fiscal.ibscbs import conferir_enquadramento_ibscbs
    from revisor_fiscal.models import Item as _Item
    campos = {"CST": "200", "cClassTrib": "200099", "pIBSUF": "0.1000", "pIBSMun": "0.0000", "pCBS": "0.9000",
              "pRedAliqIBSUF": "60.0000", "pAliqEfetIBSUF": "0.0400", "pRedAliqIBSMun": "60.0000",
              "pAliqEfetIBSMun": "0.0000", "pRedAliqCBS": "60.0000", "pAliqEfetCBS": "0.3600"}
    item = _Item(1, "IOGURTE", "04032000", None, "10", None, None, "6401", ibscbs=campos)
    ok = conferir_enquadramento_ibscbs(item, _date(2026, 11, 10))
    assert ok["estado"] == "inconclusivo" and "coerente entre as parcelas" in ok["pendencias"][0]
    ruim = conferir_enquadramento_ibscbs(item.__class__(**{**item.__dict__, "ibscbs": {**campos, "pRedAliqCBS": "40.0000",
                                                                                         "pAliqEfetCBS": "0.3600"}}),
                                         _date(2026, 11, 10))
    assert ruim["estado"] == "divergente"
    assert any("Redução diferente" in e for e in ruim["divergencias"])
    assert any("CBS: alíquota efetiva 0.3600%" in e for e in ruim["divergencias"])


def test_alerta_de_st_avisa_cest_que_nao_corresponde_ao_ncm():
    from types import SimpleNamespace
    from revisor_fiscal.reviewer import AVISO_CEST_ST, _cest_errado_no_alerta_de_st
    st = "Item com CEST 1708900 recebido de MG sem ICMS-ST retido. Confirme."
    t = SimpleNamespace(alertas=[st, "O NCM não coincide com as linhas do snapshot local para o CEST 1708900."])
    _cest_errado_no_alerta_de_st(t)
    assert t.alertas[0] == st + AVISO_CEST_ST and codigo_de(t.alertas[0]) == "ST_ENTRADA_SEM_RETENCAO"
    t = SimpleNamespace(alertas=[st])
    _cest_errado_no_alerta_de_st(t)
    assert t.alertas == [st]


def test_parcela_incompleta_nao_deixa_o_grupo_verificado():
    """C31 da matriz de cruzamentos: o sucesso de uma esfera não comprova o grupo inteiro."""
    from revisor_fiscal.ibscbs import conferir_ibscbs
    from revisor_fiscal.models import Item
    completo = {"CST": "000", "cClassTrib": "000001", "vBC": "100.00", "pIBSUF": "0.10", "vIBSUF": "0.10",
                "pIBSMun": "0.00", "vIBSMun": "0.00", "vIBS": "0.10", "pCBS": "0.90", "vCBS": "0.90"}
    item = Item(numero=1, descricao="P", ncm="22021000", cest=None, cst="00", csosn=None, cbenef=None,
                cfop="5102", ibscbs=completo)
    assert conferir_ibscbs(item)["estado"] == "verificado"
    sem_uf = {k: v for k, v in completo.items() if k != "vIBSUF"}
    conferencia = conferir_ibscbs(replace(item, ibscbs=sem_uf))
    assert conferencia["estado"] == "inconclusivo" and "vIBSUF" in conferencia["motivo"]
