"""PMPF goiano: unidades e identidade documentadas; todas as notas são sintéticas."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

NOTA = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
ITEM = replace(
    NOTA.itens[0], descricao="Cerveja Amstel Zero Alcool Lata Descartavel 350 ml",
    ncm="22029100", cest="0302203", gtin="7896045507887", gtin_trib="7896045507887",
    u_com="UN", u_trib="UN", q_com="10.0000", q_trib="10.0000",
    cst="10", grupo_icms="ICMS10", csosn=None, cfop="5403", origem="0", cbenef=None,
    reducao=None, reducao_st=None, v_icms_deson=None, mot_des_icms=None,
    v_prod="25.00", v_frete="0.00", v_seg="0.00", v_outro="0.00", v_ipi="0.00",
    v_desc="0.00", mva_st=None, modalidade_base_st="5", base_icms_st="34.00",
    base_icms="25.00", aliquota="21.00", valor_icms="5.25", aliquota_st="21.00",
    icms_st="1.89", fcp={}, diferimento={},
)
GO = replace(NOTA, uf_emitente="GO", uf_destinatario="GO", crt="3", finalidade_nfe="1",
             tipo_operacao="1", destino_operacao="1", ind_final="0", ind_ie_destinatario="1",
             destinatario_empresa=True, emissao=date(2026, 12, 18), itens=(ITEM,),
             informacoes_complementares=None, informacoes_fisco=None)
CAMPO = "conferencia_pmpf_go"
CODIGO = "GO_PMPF_BASE_INDICIO"


def _revisar(item=ITEM, **campos):
    return revisar(replace(GO, itens=(item,), **campos), Regime.NORMAL, Regime.LUCRO_REAL)


def _alertas(resultado):
    return [a for a in resultado.achados if a["codigo"] == CODIGO]


@pytest.mark.parametrize("bc,estado", [("34.00", "verificado"), ("34.01", "verificado"),
                                      ("34.02", "divergente"), ("33.00", "divergente")])
def test_pmpf_unidade_e_alerta(bc, estado):
    resultado = _revisar(replace(ITEM, base_icms_st=bc))
    conf = resultado.itens[0][CAMPO]
    assert conf["estado"] == estado
    assert conf["preco"] == "3.40"
    assert conf["base_calculada"] == "34.00"
    assert conf["pcms"] == "27113"
    assert conf["prova"]["grau"] == "presumido"
    assert conf["fonte"].endswith("IN_128_2026.htm")
    assert conf["inicio"] == "2026-11-01"
    assert any(p["tema"] == "pmpf_go" for p in resultado.itens[0]["provas"])
    assert bool(_alertas(resultado)) == (estado == "divergente")
    assert all(a["severidade"] == "alerta" for a in _alertas(resultado))
    assert "conferencia_st_mva_go" not in resultado.itens[0]


@pytest.mark.parametrize("sabor,gtin,pcms", [
    ("Limao", "7894900526509", "27134"),
    ("Maca", "7894900526004", "27133"),
    ("Maracuja", "7894900523508", "21735"),
])
def test_refrigerante_embalagem_e_sabor_com_identidade_exata(sabor, gtin, pcms):
    item = replace(ITEM, descricao=f"Refrigerante Agua Saborizada Crystal {sabor} Zero Pet Descartavel 510 ml",
                   ncm="22021000", cest="0301001", gtin=gtin, gtin_trib=gtin, base_icms_st="37.50")
    conf = _revisar(item).itens[0][CAMPO]
    assert conf["pcms"] == pcms
    assert conf["preco"] == "3.75"
    assert conf["base_calculada"] == "37.50"


@pytest.mark.parametrize("emissao,sim", [
    (date(2026, 10, 31), False), (date(2026, 11, 1), True),
    (date(2026, 12, 18), True), (date(2026, 12, 19), False),
])
def test_janela_documentada(emissao, sim):
    assert (CAMPO in _revisar(emissao=emissao).itens[0]) == sim


@pytest.mark.parametrize("campos", [
    {"uf_emitente": "SP"}, {"uf_destinatario": "SP"}, {"crt": "1"}, {"destino_operacao": "2"},
    {"tipo_operacao": "0"}, {"ind_final": "1"}, {"ind_ie_destinatario": "9"},
    {"finalidade_nfe": "4"}, {"informacoes_complementares": "Regime especial TARE"},
    {"informacoes_fisco": "Preço sugerido pelo fabricante"},
])
def test_veto_operacao(campos):
    resultado = _revisar(**campos)
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _alertas(resultado)


@pytest.mark.parametrize("campos", [
    {"cest": None}, {"cest": "0302200"}, {"ncm": "22030000"}, {"descricao": "CERVEJA AMSTEL"},
    {"descricao": "Cerveja Amstel Lata Descartavel 350 ml"},
    {"descricao": "Cerveja Amstel Zero Alcool Lata Descartavel 473 ml"},
    {"gtin": "SEM GTIN"}, {"gtin_trib": None}, {"gtin_trib": "7894900526509"},
    {"u_com": "CX"}, {"u_trib": "CX"}, {"q_com": "2"}, {"q_trib": "1"},
    {"q_com": "0", "q_trib": "0"}, {"q_com": "1.50", "q_trib": "1.50"},
    {"q_com": "NaN"}, {"modalidade_base_st": "4"}, {"modalidade_base_st": None},
    {"mva_st": "30.00"}, {"cst": "70"}, {"cfop": "5405"}, {"origem": "1"},
    {"cbenef": "GO811023"}, {"reducao_st": "10.00"}, {"v_icms_deson": "2.00"},
    {"v_desc": "5.00"}, {"v_frete": "1.00"}, {"v_frete": "NaN"},
    {"v_prod": "35.00"}, {"v_ipi": "1.00"}, {"base_icms_st": None},
])
def test_veto_identidade_embalagem_ou_valor(campos):
    resultado = _revisar(replace(ITEM, **campos))
    assert all(CAMPO not in item for item in resultado.itens)
    assert not _alertas(resultado)


def test_normaliza_apenas_caixa_acentos_e_espacos():
    conf = _revisar(replace(ITEM, descricao=" CERVEJA AMSTEL ZERO ÁLCOOL  LATA DESCARTÁVEL 350 ML ")).itens[0][CAMPO]
    assert conf["base_calculada"] == "34.00"


@pytest.mark.parametrize("alteracao", ["ausente", "json_invalido", "preco_nan", "sobreposicao", "fonte_invalida"])
def test_catalogo_falha_fechado(tmp_path, alteracao):
    import json
    from revisor_fiscal.pmpf_go import ARQUIVO, carregar_catalogo_pmpf_go

    caminho = tmp_path / "pmpf.json"
    if alteracao == "json_invalido":
        caminho.write_text("{", encoding="utf-8")
    elif alteracao != "ausente":
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        linha = dados["itens"][0]
        if alteracao == "preco_nan":
            linha["preco"] = "NaN"
        elif alteracao == "sobreposicao":
            dados["itens"].append({**linha, "preco": "99.00"})
        else:
            linha["fonte"] = "https://example.com"
        caminho.write_text(json.dumps(dados), encoding="utf-8")
    assert carregar_catalogo_pmpf_go(caminho) == ()


def test_catalogo_ausente_nao_sugere_cobertura(tmp_path, monkeypatch):
    from revisor_fiscal import pmpf_go

    monkeypatch.setattr(pmpf_go, "ARQUIVO", tmp_path / "ausente.json")
    resultado = _revisar()
    assert CAMPO not in resultado.itens[0]
    assert not _alertas(resultado)
    assert any(a["codigo"] == "GO_PMPF_CATALOGO_PENDENTE" for a in resultado.achados)
