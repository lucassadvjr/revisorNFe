"""Casos sintéticos da primeira linha confirmada da MVA de GO."""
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
    NOTA.itens[0], descricao="LÂMINA DE BARBEAR FICTÍCIA", ncm="82122010", cest="2006400",
    cst="10", grupo_icms="ICMS10", csosn=None, cfop="5403", origem="0", cbenef=None,
    reducao=None, reducao_st=None, v_icms_deson=None, mot_des_icms=None,
    v_prod="100.00", v_frete="0.00", v_seg="0.00", v_outro="0.00", v_ipi="0.00",
    v_desc="0.00", mva_st="30.00", modalidade_base_st="4", base_icms_st="130.00",
    base_icms="100.00", aliquota="19.00", valor_icms="19.00", aliquota_st="19.00", icms_st="5.70",
    fcp={}, diferimento={},
)
GO = replace(NOTA, uf_emitente="GO", uf_destinatario="GO", crt="3", finalidade_nfe="1",
             tipo_operacao="1", destino_operacao="1", ind_final="0", ind_ie_destinatario="1",
             destinatario_empresa=True, emissao=date(2026, 12, 1), itens=(ITEM,),
             informacoes_complementares=None, informacoes_fisco=None)
CAMPO = "conferencia_st_mva_go"
CODIGOS = {"GO_MVA_REFERENCIA_INDICIO", "GO_BASE_MVA_INDICIO"}


def _revisar(item=ITEM, **campos):
    return revisar(replace(GO, itens=(item,), **campos), Regime.NORMAL, Regime.LUCRO_REAL)


def _codigos(resultado):
    return {a["codigo"] for a in resultado.achados} & CODIGOS


@pytest.mark.parametrize("ncm,descricao", [
    ("82122010", "LÂMINA DE BARBEAR FICTÍCIA"),
    ("82121020", "APARELHO DE BARBEAR FICTÍCIO"),
])
def test_mva_e_base_conferidas_sem_afirmar_incidencia(ncm, descricao):
    resultado = _revisar(replace(ITEM, ncm=ncm, descricao=descricao))
    conf = resultado.itens[0][CAMPO]
    assert conf["mva_referencia"] == "30.00"
    assert conf["mva_estado"] == conf["base_estado"] == "verificado"
    assert conf["base_calculada"] == "130.00"
    assert conf["prova"]["grau"] == "presumido"
    assert "D_10799.htm" in conf["fonte_mva"]
    assert "art. 40, II" in conf["dispositivo_base"]
    assert not _codigos(resultado)
    assert any(p["tema"] == "st_mva_go" for p in resultado.itens[0]["provas"])


@pytest.mark.parametrize("mva,bc,codigos", [
    ("40.00", "140.00", {"GO_MVA_REFERENCIA_INDICIO"}),
    ("30.00", "140.00", {"GO_BASE_MVA_INDICIO"}),
    ("40.00", "130.00", CODIGOS),
    ("30.00", "130.01", set()),
])
def test_distingue_margem_legal_de_aritmetica(mva, bc, codigos):
    resultado = _revisar(replace(ITEM, mva_st=mva, base_icms_st=bc))
    assert _codigos(resultado) == codigos
    assert all(a["severidade"] == "alerta" for a in resultado.achados if a["codigo"] in codigos)


def test_composicao_base_inclui_encargos_e_ipi():
    conf = _revisar(replace(ITEM, v_frete="10.00", v_seg="2.00", v_outro="3.00",
                             v_ipi="5.00", base_icms_st="156.00")).itens[0][CAMPO]
    assert conf["base_operacao"] == "120.00"
    assert conf["base_calculada"] == "156.00"


@pytest.mark.parametrize("campos", [
    {"uf_emitente": "SP"}, {"uf_destinatario": "SP"}, {"crt": "1"}, {"destino_operacao": "2"},
    {"tipo_operacao": "0"}, {"ind_final": "1"}, {"ind_ie_destinatario": "9"},
    {"finalidade_nfe": "4"}, {"emissao": date(2025, 10, 20)}, {"emissao": date(2026, 12, 19)},
    {"informacoes_complementares": "Operação conforme regime especial TARE"},
])
def test_fora_do_recorte_da_operacao(campos):
    resultado = _revisar(**campos)
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _codigos(resultado)


@pytest.mark.parametrize("campos", [
    {"cest": None}, {"cest": "2006500"}, {"ncm": "82122099"}, {"descricao": "LÂMINA FICTÍCIA"},
    {"descricao": "LÂMINA DE BARBEAR PARA APARELHO ELÉTRICO"},
    {"descricao": "ESPUMA PARA BARBEAR"}, {"modalidade_base_st": "5"},
    {"cst": "70", "grupo_icms": "ICMS70"}, {"cfop": "5405"}, {"origem": "1"},
    {"cbenef": "GO811023"}, {"reducao_st": "10.00"}, {"v_icms_deson": "2.00"},
    {"v_desc": "5.00"}, {"mva_st": "NaN"}, {"v_frete": "NaN"}, {"base_icms_st": None},
])
def test_veto_dados_ou_produto_fora_do_recorte(campos):
    resultado = _revisar(replace(ITEM, **campos))
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _codigos(resultado)


LED = replace(ITEM, descricao="LÂMPADA LED 9W FICTÍCIA", cest="0900500", ncm="85395200",
              mva_st="63.67", base_icms_st="163.67")


@pytest.mark.parametrize("descricao", ["LÂMPADA LED 9W", "Lampadas de LED 12 W"])
def test_led_recorte_oficial(descricao):
    resultado = _revisar(replace(LED, descricao=descricao))
    conf = resultado.itens[0][CAMPO]
    assert conf["mva_referencia"] == "63.67"
    assert conf["base_calculada"] == "163.67"
    assert conf["mva_estado"] == conf["base_estado"] == "verificado"
    assert "IX, item 5.0" in conf["dispositivo_mva"]
    assert conf["prova"]["grau"] == "presumido"
    assert not _codigos(resultado)


@pytest.mark.parametrize("mva,bc,esperados", [
    ("30.00", "130.00", {"GO_MVA_REFERENCIA_INDICIO"}),
    ("63.67", "170.00", {"GO_BASE_MVA_INDICIO"}),
    ("30.00", "163.67", CODIGOS),
])
def test_led_alertas_independentes(mva, bc, esperados):
    resultado = _revisar(replace(LED, mva_st=mva, base_icms_st=bc))
    assert _codigos(resultado) == esperados


@pytest.mark.parametrize("campos", [
    {"ncm": "85395100"}, {"cest": "0900100"}, {"cest": None},
    {"descricao": "LED 9W"}, {"descricao": "LUMINÁRIA LED"},
    {"descricao": "LÂMPADA LED TIPO FITA"},
    {"descricao": "LÂMPADA LED NÃO LED"}, {"descricao": "LÂMPADA 9W"},
    {"modalidade_base_st": "5"}, {"reducao_st": "10.00"}, {"v_desc": "1.00"},
])
def test_led_veta_produto_ou_modalidade_ambigua(campos):
    resultado = _revisar(replace(LED, **campos))
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _codigos(resultado)


@pytest.mark.parametrize("emissao,coberto", [
    (date(2025, 10, 20), False), (date(2025, 10, 21), True),
    (date(2026, 12, 18), True), (date(2026, 12, 19), False),
])
def test_led_janela_documentada(emissao, coberto):
    resultado = _revisar(LED, emissao=emissao)
    assert (CAMPO in resultado.itens[0]) == coberto


@pytest.mark.parametrize("cest,ncm,descricao,mva", [
    ("2300100", "21050010", "SORVETE FICTÍCIO", "70"),
    ("2300200", "21069090", "PREPARADO PARA SORVETE EM MÁQUINA", "328"),
])
def test_sorvetes_condicao_de_preco_nao_demonstrada(cest, ncm, descricao, mva):
    # A linha legal deve ficar disponível para pesquisa, mas não gerar
    # alerta só porque o XML declarou a modalidade 4.
    from revisor_fiscal.mva_go import referencia_mva_go

    referencia = referencia_mva_go(cest, ncm, GO.emissao)
    assert referencia is not None
    assert referencia.mva_interna == Decimal(mva)
    assert referencia.condicao == "art40_par12_preco_sugerido"
    resultado = _revisar(replace(ITEM, cest=cest, ncm=ncm, descricao=descricao))
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _codigos(resultado)


def test_catalogo_referencia_fonte_e_margens_por_data():
    from revisor_fiscal.mva_go import referencia_mva_go

    linha = referencia_mva_go("0900500", "85395200", date(2026, 12, 18))
    assert linha is not None
    assert linha.mva_interna == Decimal("63.67")
    assert (linha.mva_4, linha.mva_7, linha.mva_12) == (
        Decimal("93.98"), Decimal("87.92"), Decimal("77.81"))
    assert linha.inicio == date(2025, 10, 21)
    assert linha.fim is None
    assert linha.consultado_em == date(2026, 12, 18)
    assert linha.fonte.endswith("/D_10799.htm")
    assert referencia_mva_go("0900500", "85395200", date(2026, 12, 19)) is None
    assert referencia_mva_go("2300100", "210500", GO.emissao) is None  # NCM de XML tem 8 dígitos.


@pytest.mark.parametrize("alteracao", ["ausente", "json_invalido", "margem_nan", "sobreposicao", "condicao_desconhecida"])
def test_catalogo_danificado_falha_fechado(tmp_path, alteracao):
    import json

    from revisor_fiscal.mva_go import ARQUIVO, carregar_catalogo_mva_go, referencia_mva_go

    caminho = tmp_path / "catalogo.json"
    if alteracao == "json_invalido":
        caminho.write_text("{", encoding="utf-8")
    elif alteracao != "ausente":
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        linha = dados["itens"][0]
        if alteracao == "margem_nan":
            linha["mva_interna"] = "NaN"
        elif alteracao == "sobreposicao":
            dados["itens"].append({**linha, "mva_interna": "99"})
        else:
            linha["condicao"] = "ignorar"
        caminho.write_text(json.dumps(dados), encoding="utf-8")
    assert referencia_mva_go("2006400", "82122010", GO.emissao,
                            catalogo=carregar_catalogo_mva_go(caminho)) is None


def test_aviso_go_informa_cobertura_parcial_e_codigo_estavel():
    resultado = _revisar(LED)
    assert any("ST/MVA" in aviso and "recorte" in aviso for aviso in resultado.avisos_cobertura if aviso.startswith("GO:"))
    assert any(a["codigo"] == "GO_COBERTURA_DOCUMENTAL" for a in resultado.achados)


def test_catalogo_ausente_avisa_sem_inventar_margem(tmp_path, monkeypatch):
    from revisor_fiscal import mva_go

    monkeypatch.setattr(mva_go, "ARQUIVO", tmp_path / "ausente.json")
    resultado = _revisar(LED)
    assert CAMPO not in resultado.itens[0]
    assert not _codigos(resultado)
    assert any(a["codigo"] == "GO_MVA_CATALOGO_PENDENTE" for a in resultado.achados)
