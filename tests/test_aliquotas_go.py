"""Conferência documental de ICMS próprio GO→GO (casos exclusivamente sintéticos)."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar


NOTA = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
ITEM = replace(
    NOTA.itens[0], descricao="REFRIGERANTE FICTICIO 350ML", ncm="22021000",
    cest=None, cst="00", csosn=None, grupo_icms="ICMS00", cfop="5102",
    origem="0", cbenef=None, reducao=None, v_icms_deson=None, mot_des_icms=None,
    base_icms="100.00", valor_icms="21.00", aliquota="21.00", fcp={},
)
GO = replace(
    NOTA, uf_emitente="GO", uf_destinatario="GO", crt="3", finalidade_nfe="1",
    tipo_operacao="1", destino_operacao="1", emissao=date(2026, 12, 1),
    itens=(ITEM,),
)
CAMPO = "conferencia_aliquota_interna_go"
CODIGO = "GO_ALIQUOTA_INTERNA_DIVERGE"


def _revisar(**campos):
    item = replace(ITEM, **campos)
    return revisar(replace(GO, itens=(item,)), Regime.NORMAL, Regime.LUCRO_REAL)


def _achados(resultado):
    return [a for a in resultado.achados if a["codigo"] == CODIGO]


@pytest.mark.parametrize("ncm,descricao,base,adicional", [
    ("22021000", "REFRIGERANTE FICTICIO LATA", "19.00", "2.00"),
    ("22030000", "CERVEJA FICTICIA 350ML", "25.00", "2.00"),
    ("22042100", "VINHO TINTO FICTICIO", "25.00", "2.00"),
    ("21050010", "SORVETE FICTICIO", "19.00", "2.00"),
    ("21050090", "PICOLÉ FICTICIO", "19.00", "2.00"),
    ("33051000", "SHAMPOO FICTICIO", "19.00", "2.00"),
    ("33030010", "PERFUME FICTICIO", "19.00", "2.00"),
    ("22029900", "BEBIDA ENERGÉTICA FICTICIA", "19.00", "2.00"),
    ("22029100", "CERVEJA SEM ÁLCOOL FICTICIA", "19.00", "2.00"),
    ("10063021", "ARROZ FICTICIO 5KG", "12.00", "0.00"),
    ("07133319", "FEIJÃO CARIOCA FICTICIO", "12.00", "0.00"),
    ("09012100", "CAFÉ TORRADO FICTICIO", "12.00", "0.00"),
    ("11022000", "FUBÁ FICTICIO", "12.00", "0.00"),
    ("19021900", "MACARRÃO FICTICIO", "12.00", "0.00"),
    ("48181000", "PAPEL HIGIÊNICO FICTICIO", "12.00", "0.00"),
])
def test_referencia_por_produto_combinando_ncm_e_descricao(ncm, descricao, base, adicional):
    total = str(Decimal(base) + Decimal(adicional))
    resultado = _revisar(ncm=ncm, descricao=descricao, aliquota=total, valor_icms=total)
    evidencia = resultado.itens[0][CAMPO]
    assert evidencia["aliquota_base"] == base
    assert evidencia["adicional_protege"] == adicional
    assert evidencia["esperada"] == total
    assert evidencia["estado"] == "verificado"
    assert evidencia["prova"]["grau"] == "presumido"
    assert any(p["tema"] == "aliquota_interna_go" and p["grau"] == "presumido"
               for p in resultado.itens[0]["provas"])
    assert resultado.itens[0]["cobertura"]["Alíquota interna de GO"] == "verificado"
    assert not _achados(resultado)


@pytest.mark.parametrize("p_icms,fcp,estado,forma", [
    ("19.00", {}, "divergente", "integrada"),
    ("21.00", {}, "verificado", "integrada"),
    ("21.00", {"pFCP": "0.00", "vFCP": "0.00"}, "verificado", "integrada"),
    ("19.00", {"pFCP": "2.00", "vFCP": "2.00"}, "verificado", "separada"),
    ("21.00", {"pFCP": "2.00", "vFCP": "2.00"}, "divergente", "separada"),
    ("20.00", {"pFCP": "1.00", "vFCP": "1.00"}, "divergente", "separada"),
    ("19.00", {"pFCP": "2.00"}, "inconclusivo", "inconclusiva"),
    ("19.00", {"pFCP": "2.00", "vFCP": "0.00"}, "inconclusivo", "inconclusiva"),
    ("19.00", {"pFCP": "NaN", "vFCP": "2.00"}, "inconclusivo", "inconclusiva"),
    ("19.00", {"vFCP": "2.00"}, "inconclusivo", "inconclusiva"),
])
def test_protege_integrado_ou_separado_sem_contar_duas_vezes(p_icms, fcp, estado, forma):
    resultado = _revisar(aliquota=p_icms, valor_icms=p_icms, fcp=fcp)
    evidencia = resultado.itens[0][CAMPO]
    assert (evidencia["estado"], evidencia["forma"]) == (estado, forma)
    assert len(_achados(resultado)) == (1 if estado == "divergente" else 0)
    if estado == "divergente":
        assert any(c["codigo"] == CODIGO and c["classe"] == "indício de irregularidade jurídica"
                   for c in resultado.consolidacao["causas"])
    assert "D_09290.htm" in evidencia["fonte_nfe"]


def test_cst10_compara_icms_proprio_e_nao_percentual_da_st():
    resultado = _revisar(cst="10", grupo_icms="ICMS10", cfop="5403",
                         aliquota="19.00", valor_icms="19.00",
                         fcp={"pFCP": "2.00", "vFCP": "2.00", "vBCFCP": "100.00",
                              "pFCPST": "2.00"}, aliquota_st="99.00")
    assert resultado.itens[0][CAMPO]["estado"] == "verificado"
    assert not _achados(resultado)


@pytest.mark.parametrize("ncm,descricao", [
    ("22029900", "NÉCTAR DE UVA"),
    ("22029900", "BEBIDA ALIMENTAR À BASE DE LEITE E CACAU"),
    ("22029900", "BEBIDA LATA"),
    ("22029900", "BEBIDA ENERGÉTICA À BASE DE LEITE E CACAU"),
    ("22030000", "CERVEJA SEM ÁLCOOL FICTICIA"),
    ("22021000", "SUCO FICTICIO"),
    ("09012100", "MISTURA PARA BOLO SABOR CAFÉ"),
    ("21069090", "PREPARAÇÃO GENÉRICA"),
    ("22029900", "REFRESCO FICTICIO"),
])
def test_produto_ambiguo_nao_herda_aliquota_geral_ou_adicional(ncm, descricao):
    resultado = _revisar(ncm=ncm, descricao=descricao, aliquota="19.00")
    evidencia = resultado.itens[0][CAMPO]
    assert evidencia["estado"] == "inconclusivo"
    assert evidencia["esperada"] is None
    assert evidencia["prova"]["grau"] == "hipotese"
    assert not _achados(resultado)


@pytest.mark.parametrize("campos", [
    {"uf_emitente": "SP"}, {"uf_destinatario": "SP"},
    {"crt": "1"}, {"crt": "2"}, {"finalidade_nfe": "4"},
    {"tipo_operacao": "0"}, {"destino_operacao": "2"},
    {"emissao": date(2025, 12, 31)}, {"emissao": date(2026, 12, 19)},
])
def test_fora_da_rota_vigencia_ou_crt_nao_aplica(campos):
    resultado = revisar(replace(GO, **campos), Regime.NORMAL, Regime.LUCRO_REAL)
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _achados(resultado)


@pytest.mark.parametrize("campos", [
    {"cst": "20", "grupo_icms": "ICMS20"},
    {"cbenef": "GO811023"}, {"reducao": "10.00"},
    {"v_icms_deson": "2.00"}, {"cfop": "5910"},
    {"grupo_icms": "ICMS90"}, {"origem": "1"},
    {"csosn": "102"}, {"diferimento": {"pDif": "33.33", "vICMSOp": "21.00", "vICMSDif": "7.00", "vICMS": "14.00"}},
])
def test_beneficio_ou_operacao_fora_do_recorte_nao_aplica(campos):
    resultado = _revisar(**campos)
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _achados(resultado)


def test_papel_higienico_com_18_gera_apenas_indicio():
    resultado = _revisar(ncm="48181000", descricao="PAPEL HIGIENICO", aliquota="18.00")
    evidencia = resultado.itens[0][CAMPO]
    assert evidencia["esperada"] == "12.00"
    assert evidencia["estado"] == "divergente"
    assert len(_achados(resultado)) == 1
    assert not any(CODIGO in erro for erro in resultado.erros)


def test_aliquota_ausente_nao_gera_conclusao():
    resultado = _revisar(aliquota=None)
    assert resultado.itens[0][CAMPO]["estado"] == "inconclusivo"
    assert not _achados(resultado)


@pytest.mark.parametrize("ncm,descricao,base,adicional,dispositivo", [
    ("02011000", "CARCAÇA BOVINA RESFRIADA", "12.00", "0.00", "II, b"),
    ("02021000", "MEIA-CARCAÇA BOVINA CONGELADA", "12.00", "0.00", "II, b"),
    ("02031100", "CARCAÇA SUÍNA FRESCA", "12.00", "0.00", "II, b"),
    ("02032100", "MEIA CARCAÇA DE PORCO CONGELADA", "12.00", "0.00", "II, b"),
    ("22084000", "CACHAÇA ARTESANAL 700 ML", "25.00", "2.00", "III, b"),
    ("22084000", "AGUARDENTE DE CANA 1 L", "25.00", "2.00", "III, b"),
    ("48181000", "PAPEL HIGIÊNICO FOLHA DUPLA", "12.00", "0.00", "II, h"),
    ("96190000", "ABSORVENTE HIGIÊNICO FEMININO", "12.00", "0.00", "II, h"),
    ("28289011", "ÁGUA SANITÁRIA 1L", "12.00", "0.00", "II, h"),
    ("36050000", "FÓSFOROS CAIXA", "12.00", "0.00", "II, h"),
    ("33061000", "PASTA DENTAL 90G", "12.00", "0.00", "II, h"),
    ("34011900", "SABÃO EM BARRA", "12.00", "0.00", "II, h"),
    ("34011190", "SABONETE EM BARRA 90G", "12.00", "0.00", "II, h"),
])
def test_ampliacao_nominal_go_com_dispositivo_especifico(ncm, descricao, base, adicional, dispositivo):
    total = str(Decimal(base) + Decimal(adicional))
    resultado = _revisar(ncm=ncm, descricao=descricao, aliquota=total, valor_icms=total)
    evidencia = resultado.itens[0][CAMPO]
    assert (evidencia["aliquota_base"], evidencia["adicional_protege"], evidencia["esperada"]) == (base, adicional, total)
    assert evidencia["estado"] == "verificado"
    assert dispositivo in evidencia["dispositivo"]
    if base == "12.00":
        item = "6" if dispositivo == "II, b" else "9"
        assert f"II, a, {item}" in evidencia["dispositivo"]
    if ncm == "22084000":
        assert "ADI 7371" not in evidencia["dispositivo"]
        assert "fonte_adi" not in evidencia
    assert evidencia["prova"]["grau"] == "presumido"
    assert not _achados(resultado)


@pytest.mark.parametrize("ncm,descricao", [
    ("02011000", "CARCAÇA SUÍNA RESFRIADA"),
    ("02031100", "CARCAÇA BOVINA FRESCA"),
    ("02021000", "CARCAÇA BOVINA PARA RAÇÃO"),
    ("02011000", "CARCAÇA BOVINA NÃO COMESTÍVEL"),
    ("02021000", "CARCAÇA BOVINA RESÍDUO"),
    ("02011000", "CARCAÇA BOVINA CONGELADA"),
    ("02021000", "CARCAÇA BOVINA RESFRIADA"),
    ("02011000", "CARCAÇA"),
    ("02071400", "CARCAÇA DE FRANGO"),
    ("02011000", "CARCAÇA DE MOTOR"),
    ("22084000", "CACHAÇA SEM ÁLCOOL"),
    ("22084000", "CACHAÇA ZERO ALCOOL"),
    ("22084000", "DOCE DE CACHAÇA"),
    ("22084000", "BEBIDA GENÉRICA"),
    ("96190000", "ABSORVENTE HIGIÊNICO HOSPITALAR"),
    ("96190000", "FRALDA DESCARTÁVEL"),
    ("28289011", "HIPOCLORITO DE SÓDIO PARA PISCINA"),
    ("34011900", "SABÃO EM PÓ"),
    ("34011190", "SABONETE LÍQUIDO"),
    ("33069000", "ENXAGUANTE BUCAL"),
])
def test_vetos_na_ampliacao_nao_deduzem_enquadramento(ncm, descricao):
    resultado = _revisar(ncm=ncm, descricao=descricao, aliquota="19.00", valor_icms="19.00")
    evidencia = resultado.itens[0][CAMPO]
    assert evidencia["estado"] == "inconclusivo"
    assert evidencia["esperada"] is None
    assert not _achados(resultado)


@pytest.mark.parametrize("ncm,descricao,aliquota,fcp,esperada", [
    ("22084000", "CACHAÇA 700ML", "25.00", {}, "27.00"),
    ("22084000", "CACHAÇA 700ML", "27.00", {"pFCP": "2.00", "vFCP": "2.00"}, "27.00"),
    ("02011000", "CARCAÇA BOVINA", "14.00", {}, "12.00"),
    ("02031100", "CARCAÇA SUÍNA", "12.00", {"pFCP": "2.00", "vFCP": "2.00"}, "12.00"),
    ("48181000", "PAPEL HIGIÊNICO", "19.00", {}, "12.00"),
])
def test_indicio_de_adicional_indevido_ou_ausente(ncm, descricao, aliquota, fcp, esperada):
    resultado = _revisar(ncm=ncm, descricao=descricao, aliquota=aliquota, valor_icms=aliquota, fcp=fcp)
    evidencia = resultado.itens[0][CAMPO]
    assert evidencia["esperada"] == esperada
    assert evidencia["estado"] == "divergente"
    assert len(_achados(resultado)) == 1


def test_cachaca_com_reducao_cbenef_nao_recebe_alerta_da_aliquota_nominal():
    resultado = _revisar(ncm="22084000", descricao="CACHAÇA 1L", cst="20", grupo_icms="ICMS20",
                         aliquota="27.00", reducao="62.96", cbenef="GO821005")
    assert CAMPO not in resultado.itens[0]
    assert not _achados(resultado)
