from dataclasses import replace

from revisor_fiscal import reuso
from revisor_fiscal.regras import REGRAS


def test_impressao_produto_usa_fornecedor_codigo_e_gtin_valido():
    item = {"codigo_produto": "SKU-1", "gtin_comercial": "7891164004712"}

    primeira = reuso.impressao_produto(item, "12345678000190")

    assert primeira
    assert reuso.impressao_produto(item, "12345678000191") != primeira
    assert reuso.impressao_produto({**item, "codigo_produto": "SKU-2"}, "12345678000190") != primeira
    assert reuso.impressao_produto({"gtin_comercial": "SEM GTIN"}, "12345678000190") is None


def test_impressao_fiscal_inclui_campos_de_conclusao_e_contexto():
    base = {"ncm": "07122000", "cest": None, "cfop": "5102", "origem": "0",
            "cst": "20", "csosn": None, "cbenef": "SP020030", "aliquota": "18",
            "reducao": "38.89"}
    contexto = dict(emissao="2026-11-29", uf_emitente="SP", uf_destinatario="SP",
                    regime_emitente="regime_normal", regime_destinatario="lucro_real",
                    modo_analise="real", versao_regras_hash="r1", versao_dados_hash="d1")

    original = reuso.impressao_fiscal(base, **contexto)

    assert reuso.impressao_fiscal({**base, "reducao": "61.11"}, **contexto) != original
    assert reuso.impressao_fiscal(base, **{**contexto, "emissao": "2026-11-30"}) != original
    assert reuso.impressao_fiscal(base, **{**contexto, "regime_destinatario": "simples_nacional"}) != original


def test_versoes_de_regra_sao_explicitas_e_participam_da_assinatura(monkeypatch):
    assert all(type(regra.versao) is int and regra.versao >= 1 for regra in REGRAS.values())
    antes = reuso.versao_regras()
    alteradas = dict(REGRAS)
    primeira = next(iter(alteradas))
    alteradas[primeira] = replace(alteradas[primeira], versao=alteradas[primeira].versao + 1)
    monkeypatch.setattr(reuso, "REGRAS", alteradas)

    assert reuso.versao_regras() != antes


def test_versao_dos_dados_muda_com_uma_edicao():
    dados = {"tabela_cbenef": {"versao": "20260901"},
             "tabela_cest": {"snapshot_sha256": "abc"}}

    antes = reuso.versao_dados(dados)

    assert reuso.versao_dados({**dados, "tabela_cbenef": {"versao": "20261001"}}) != antes
    assert reuso.versao_dados({**dados, "tabela_cest": {"snapshot_sha256": "def"}}) != antes
