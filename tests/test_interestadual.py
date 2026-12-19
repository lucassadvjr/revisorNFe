"""Auditoria de tributos (IPI, FCI) e entrada interestadual (DIFAL base dupla, ICMS-ST do art. 426-A)."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import re

import pytest

from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.interestadual import difal_contribuinte, st_na_entrada
from revisor_fiscal.cbenef import Edicao
from revisor_fiscal.catalogs import Beneficio
from revisor_fiscal.ipi import alertas_ipi, conferir_ipi
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

FIXTURE = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"
ITEM = Item(1, "FONE", "85183000", "2105700", "00", None, None, "6102", "4.00", None, "452.78", "18.11",
            origem="2", v_prod="434.00", v_frete="18.78", q_com="1", u_com="PC")


def _ipi(**campos):
    return replace(ITEM, ipi={"grupo": "IPITrib", "CST": "50", "vBC": "434.00", "pIPI": "6.50", "vIPI": "28.21", **campos})


def test_parser_le_ipi_tributado_quantidade_e_nao_tributado_e_fci():
    xml = FIXTURE.read_text(encoding="utf-8")
    xml = re.sub(r"<IPI>.*?</IPI>", "<IPI><cEnq>999</cEnq><IPITrib><CST>50</CST><qUnid>10.0000</qUnid>"
                 "<vUnid>1.2000</vUnid><vIPI>12.00</vIPI></IPITrib></IPI>", xml, count=1, flags=re.S)
    if "<IPI>" not in xml:
        xml = xml.replace("<PIS>", "<IPI><cEnq>999</cEnq><IPITrib><CST>50</CST><qUnid>10.0000</qUnid>"
                          "<vUnid>1.2000</vUnid><vIPI>12.00</vIPI></IPITrib></IPI><PIS>", 1)
    xml = xml.replace("</xProd>", "</xProd>", 1).replace("<CFOP>", "<nFCI>B01F70AF-10BF-4B1F-848C-65FF57F616FE</nFCI><CFOP>", 1)
    item = ler_nfe(BytesIO(xml.encode())).itens[0]
    assert item.ipi == {"grupo": "IPITrib", "cEnq": "999", "CST": "50", "qUnid": "10.0000", "vUnid": "1.2000", "vIPI": "12.00"}
    assert item.n_fci == "B01F70AF-10BF-4B1F-848C-65FF57F616FE"
    assert conferir_ipi(item)["estado"] == "verificado" and conferir_ipi(item)["formula"] == "qUnid × vUnid"


@pytest.mark.parametrize("campos,estado,codigos", [
    ({}, "verificado", []),
    ({"vIPI": "30.00"}, "divergente", ["IPI_DIVERGE"]),
    ({"grupo": "IPINT", "CST": "53", "vBC": None, "pIPI": None, "vIPI": None}, "verificado", []),
    ({"grupo": "IPITrib", "CST": "53"}, "divergente", ["IPI_CST"]),
    ({"CST": "00"}, "divergente", ["IPI_CST_SENTIDO"]),
    ({"vBC": "x"}, "inconclusivo", ["IPI_OPERANDOS"]),
])
def test_conferencia_do_ipi(campos, estado, codigos):
    item = _ipi(**campos)
    item = replace(item, ipi={k: v for k, v in item.ipi.items() if v is not None})
    conferencia = conferir_ipi(item)
    assert conferencia["estado"] == estado
    assert [codigo_de(a) for a in alertas_ipi(conferencia)] == codigos
    assert conferir_ipi(replace(ITEM, ipi={})) is None


@pytest.mark.parametrize(("cst", "tratamento"), [
    ("51", "saída tributada à alíquota zero"),
    ("52", "saída isenta"),
    ("53", "saída não tributada"),
])
def test_ipint_distingue_tratamentos_sem_validar_fundamento(cst: str, tratamento: str) -> None:
    """Conformidade do grupo IPINT não prova o regime jurídico aplicado."""
    item = replace(ITEM, cfop="5102", ipi={"CST": cst, "grupo": "IPINT"})
    evidencia = conferir_ipi(item)
    assert evidencia["estado"] == "verificado"
    assert evidencia["tipo_verificacao"] == "estrutural"
    assert evidencia["tratamento_declarado"] == tratamento
    assert evidencia["enquadramento_juridico"] == "cobertura insuficiente"
    com_destaque = conferir_ipi(replace(item, ipi={**item.ipi, "vIPI": "0.00"}))
    assert com_destaque["estado"] == "divergente"
    assert [codigo_de(a) for a in alertas_ipi(com_destaque)] == ["IPI_CST"]


def _nota(item, uf="MG"):
    return Nota("55", uf, "SP", True, date(2026, 11, 20), "3", (item,), ind_final="0")


def test_revisao_aponta_ipi_e_fci_e_memoria_mostra_o_ipi():
    resultado = revisar(_nota(replace(_ipi(vIPI="30.00"), origem="3")), Regime.NORMAL, Regime.LUCRO_REAL,
                        demonstracao=False, hoje=date(2026, 11, 30))
    codigos = {codigo_de(a) for a in resultado.alertas}
    assert {"IPI_DIVERGE", "FCI_AUSENTE"} <= codigos
    assert resultado.itens[0]["cobertura"]["IPI (cálculo)"] == "divergente"
    titulos = [p["titulo"] for p in resultado.memoria_calculo["itens"][0]["passos"]]
    assert "IPI (CST 50)" in titulos
    com_fci = revisar(_nota(replace(ITEM, origem="3", n_fci="X")), Regime.NORMAL, Regime.LUCRO_REAL,
                      demonstracao=False, hoje=date(2026, 11, 30))
    assert "FCI_AUSENTE" not in {codigo_de(a) for a in com_fci.alertas}
    interna = revisar(replace(_nota(replace(ITEM, origem="3", cfop="5102"), uf="SP")), Regime.NORMAL,
                      Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert "FCI_AUSENTE" not in {codigo_de(a) for a in interna.alertas}


def _dict(**campos):
    base = {"numero": 1, "descricao": "FONE", "cfop": "6102", "cst": "00", "cest": "2105700", "origem": "2",
            "v_prod": "434.00", "v_frete": "18.78", "base_icms": "452.78", "valor_icms": "18.11", "q_com": "1", "u_com": "PC"}
    return {**base, **campos}


def test_difal_base_dupla_com_destaque_e_sem_destaque():
    difal = difal_contribuinte(_dict())
    assert (difal["base"], difal["difal"]) == ("530.09", "77.31")
    sem_destaque = difal_contribuinte(_dict(base_icms=None, valor_icms=None, cst=None, csosn="102", origem="0"))
    assert sem_destaque["icms_origem"] == "54.33" and "alíquota interestadual de 12%" in sem_destaque["texto"]
    doze = difal_contribuinte(_dict(base_icms="1000.00", valor_icms="120.00"), Decimal(12))
    assert doze["difal"] == "0.00"
    assert difal_contribuinte({"v_prod": None}) is None


def test_st_na_entrada_traz_va_e_ic():
    st = st_na_entrada(_dict(v_ipi="10.00", v_desc="5.00"))
    assert (st["va"], st["ic"]) == ("457.78", "18.11") and "CFOP 2.403" in st["texto"]
    assert "§ 3º" in st_na_entrada(_dict(csosn="102", cst=None))["texto"]


@pytest.mark.parametrize("finalidade,uf,esperado,chave", [
    ("uso_consumo", "MG", "DIFAL estimado R$ 77,31", "difal"),
    ("ativo", "MG", "DIFAL estimado", "difal"),
    ("revenda", "MG", None, None),
    ("revenda", "SP", None, None),
])
def test_entrada_interestadual(finalidade, uf, esperado, chave):
    dados = {"status": "revisada", "uf_emitente": uf, "uf_destinatario": "SP", "finalidade_compra": finalidade,
             "regime_destinatario": "lucro_real", "itens": [_dict(cfop="6102" if uf != "SP" else "5102")]}
    orientacao = orientar_entrada(dados)
    item = orientacao["itens"][0]
    texto = " ".join(item["detalhes"])
    if esperado:
        assert esperado in texto and item[chave] and "art. 426-C" in orientacao["limites"]
    else:
        assert "DIFAL" not in texto and item["difal"] is None
        assert item["st_entrada"] is None and "GARE" not in texto
    com_st = orientar_entrada({**dados, "uf_emitente": "MG",
                               "itens": [_dict(icms_st="50.00", cst="10")]})["itens"][0]
    assert com_st["st_entrada"] is None

def test_ipi_divergente_tambem_aparece_na_conferencia_de_mg():
    nota = replace(_nota(_ipi(vIPI="30.00")), uf_destinatario="MG")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    assert resultado.status == "revisada"
    assert "IPI_DIVERGE" in {codigo_de(alerta) for alerta in resultado.alertas}
    assert resultado.tabela_cbenef is None

@pytest.mark.parametrize("uf_origem,uf_destino", [("MG", "SP"), ("SP", "MG")])
@pytest.mark.parametrize("origem,aliquota,esperada,estado", [
    ("0", "12.00", "12.00", "verificado"),
    ("2", "4.00", "4.00", "verificado"),
    ("6", "12.00", "12.00", "verificado"),
    ("0", "18.00", "12.00", "divergente"),
    ("3", "12.00", "4.00", "divergente"),
])
def test_aliquota_interestadual_entre_sp_e_mg(uf_origem, uf_destino, origem, aliquota, esperada, estado):
    item = replace(ITEM, origem=origem, aliquota=aliquota)
    nota = replace(_nota(item, uf=uf_origem), uf_destinatario=uf_destino)
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    evidencia = resultado.itens[0]["conferencia_aliquota_interestadual"]
    assert evidencia["esperada"] == esperada and evidencia["estado"] == estado
    alertas = [alerta for alerta in resultado.alertas if codigo_de(alerta) == "ALIQUOTA_INTERESTADUAL_DIVERGE"]
    assert bool(alertas) == (estado == "divergente")
    if alertas:
        assert f"destino {uf_destino}" in alertas[0]


def test_cbenef_sp_para_mg_valida_codigo_declarado_sem_presumir_ausencia():
    beneficio = Beneficio(frozenset({"20"}), False, "artigo de teste")
    edicao = Edicao("teste", date(2026, 1, 1), None, "https://example.test/tabela", {"SP020030": beneficio})
    item = replace(ITEM, cst="20", cbenef="SP020030", aliquota="4.00")
    nota = replace(_nota(item, uf="SP"), uf_destinatario="MG")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, edicoes_cbenef=(edicao,))
    assert resultado.tabela_cbenef["versao"] == "teste"
    assert resultado.itens[0]["cobertura"]["Correspondência cBenef na edição"] == \
        "aplicação na entrada em MG não conferida"
    assert not any("cBenef ausente" in erro for erro in resultado.erros)

    sem_codigo = replace(nota, itens=(replace(item, cbenef=None),))
    resultado_sem_codigo = revisar(sem_codigo, Regime.NORMAL, Regime.LUCRO_REAL, edicoes_cbenef=(edicao,))
    assert not any("cBenef ausente" in erro for erro in resultado_sem_codigo.erros)
    assert resultado_sem_codigo.itens[0]["cobertura"]["Correspondência cBenef na edição"] == \
        "omissão não avaliada para entrada em MG"


def test_mg_interna_confere_fcp_e_diferimento_do_xml():
    item = replace(
        ITEM, cfop="5102", cst="51", grupo_icms="ICMS51", aliquota="18.00", base_icms="100.00",
        diferimento={"vICMSOp": "18.00", "pDif": "50.00", "vICMSDif": "9.00", "vICMS": "9.00"},
        fcp={"vBCFCP": "100.00", "pFCP": "2.00", "vFCP": "3.00"},
    )
    nota = replace(_nota(item, uf="MG"), uf_destinatario="MG")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    dados = resultado.itens[0]
    assert "conferencia_aliquota_interestadual" not in dados
    assert dados["conferencia_diferimento"]["estado"] == "verificado"
    assert dados["conferencia_fcp"]["FCP próprio"]["estado"] == "divergente"
    assert resultado.mapa_art39 is None and resultado.tabela_cbenef is None

@pytest.mark.parametrize("emissao,uf_emitente,uf_destinatario,origem,ncm,cfop,cst,aliquota,esperado", [
    (date(2023, 7, 1), "MG", "MG", "0", "10063021", "5102", "00", "12.00", "verificado"),
    (date(2026, 12, 1), "MG", "MG", "0", "10063021", "5101", "00", "18.00", "divergente"),
    (date(2026, 12, 1), "MG", "MG", "0", "10063021", "5102", "00", None, "inconclusivo"),
    (date(2023, 6, 30), "MG", "MG", "0", "10063021", "5102", "00", "18.00", None),
    (date(2026, 12, 1), "MG", "MG", "2", "10063021", "5102", "00", "18.00", None),
    (date(2026, 12, 1), "MG", "MG", "0", "19049000", "5102", "00", "18.00", None),
    (date(2026, 12, 1), "MG", "MG", "0", "10063021", "5202", "00", "18.00", None),
    (date(2026, 12, 1), "MG", "MG", "0", "10063021", "5102", "40", None, None),
    (date(2026, 12, 1), "SP", "MG", "0", "10063021", "6102", "00", "12.00", None),
    (date(2026, 12, 1), "MG", "SP", "0", "10063021", "6102", "00", "12.00", None),
])
def test_aliquota_interna_arroz_de_mg(
    emissao, uf_emitente, uf_destinatario, origem, ncm, cfop, cst, aliquota, esperado
):
    item = replace(ITEM, descricao="Arroz tipo 1", origem=origem, ncm=ncm, cfop=cfop,
                   cest=None, cst=cst, grupo_icms=f"ICMS{cst}", aliquota=aliquota)
    nota = replace(_nota(item, uf=uf_emitente), uf_destinatario=uf_destinatario, emissao=emissao,
                   finalidade_nfe="1")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=date(2026, 12, 1))
    evidencia = resultado.itens[0].get("conferencia_aliquota_interna_mg")
    assert (evidencia or {}).get("estado") == esperado
    if evidencia:
        assert evidencia["esperada"] == "12.00"
        assert "fazenda.mg.gov.br" in evidencia["fonte"]
    codigos = {achado["codigo"] for achado in resultado.achados}
    assert ("MG_ARROZ_ALIQUOTA_DIVERGE" in codigos) == (esperado == "divergente")


@pytest.mark.parametrize("descricao,ncm", [
    ("Feijão carioca 1 kg", "07133399"),
    ("Fuba mimoso", "11022000"),
    ("Farinha de milho", "11022000"),
    ("Farinha de mandioca", "11062000"),
])
def test_aliquota_interna_outros_alimentos_mg(descricao, ncm):
    item = replace(ITEM, descricao=descricao, ncm=ncm, cest=None, cfop="5102", origem="0",
                   grupo_icms="ICMS00", aliquota="18.00")
    nota = replace(_nota(item), uf_destinatario="MG", finalidade_nfe="1", destino_operacao="1")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    assert resultado.itens[0]["conferencia_aliquota_interna_mg"]["esperada"] == "12.00"
    assert "MG_ALIMENTOS_ALIQUOTA_DIVERGE" in {a["codigo"] for a in resultado.achados}

    outro = replace(nota, itens=(replace(item, descricao="Mistura com " + descricao),))
    assert "conferencia_aliquota_interna_mg" not in revisar(
        outro, Regime.NORMAL, Regime.LUCRO_REAL
    ).itens[0]


@pytest.mark.parametrize("origem,destino,cfop,id_dest", [
    ("MG", "SP", "6102", "1"),
    ("SP", "MG", "6102", "1"),
    ("SP", "MG", "5102", "2"),
    ("MG", "MG", "5102", "2"),
])
def test_rota_conflitante_impede_conclusao_sobre_aliquota(origem, destino, cfop, id_dest):
    item = replace(ITEM, cfop=cfop, descricao="Arroz tipo 1", ncm="10063021", origem="0",
                   grupo_icms="ICMS00", aliquota="18.00")
    nota = replace(_nota(item, uf=origem), uf_destinatario=destino, destino_operacao=id_dest, finalidade_nfe="1")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL)
    codigos = {a["codigo"] for a in resultado.achados}
    assert "ROTA_FISCAL_INCONCLUSIVA" in codigos
    assert "ALIQUOTA_INTERESTADUAL_DIVERGE" not in codigos
    assert "MG_ARROZ_ALIQUOTA_DIVERGE" not in codigos


@pytest.mark.parametrize("uf,cfop", [("MG", "5403"), ("SP", "6403")])
def test_mg_recompoe_base_st_sem_concluir_incidencia(uf, cfop):
    item = replace(ITEM, cfop=cfop, cst="10", grupo_icms="ICMS10", modalidade_base_st="4",
                   mva_st="40.00", v_prod="100.00", v_frete="10.00", base_icms_st="154.00")
    nota = replace(_nota(item, uf=uf), uf_destinatario="MG", finalidade_nfe="1")
    dados = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL).itens[0]
    assert dados["conferencia_base_mva"]["estado"] == "verificado"
    assert dados["conferencia_base_mva"]["calculado"] == "154.00"
    assert dados["cobertura"]["Incidência e responsabilidade pela ST em MG"] == "inconclusivo"

    uso_consumo = replace(nota, ind_final="1")
    dados = revisar(uso_consumo, Regime.NORMAL, Regime.LUCRO_REAL).itens[0]
    assert dados["conferencia_base_mva"]["estado"] == "inconclusivo"


def test_sp_mg_sinaliza_fci_e_st_sem_retencao():
    nota = replace(_nota(replace(ITEM, origem="3"), uf="SP"), uf_destinatario="MG")
    codigos = {a["codigo"] for a in revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL).achados}
    assert {"FCI_AUSENTE", "MG_ST_ENTRADA_INCONCLUSIVA"} <= codigos
