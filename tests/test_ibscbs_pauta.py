"""Nota de cerveja (dados fictícios): CST 10 por pauta, FCP-ST, IPI e IBS/CBS."""
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

from revisor_fiscal.ibscbs import conferir_ibscbs, conferir_totais_ibscbs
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
    assert not codigos - {"CHAVE_AUSENTE", "PROTOCOLO_AUSENTE"}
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
