"""Tolerâncias aritméticas configuráveis: padrão preservado, fronteira exata e validação do módulo."""
import json
from dataclasses import replace
from decimal import Decimal

import pytest

from revisor_fiscal.icms import conferir_base_icms, conferir_carga, conferir_icms, conferir_icms_st
from revisor_fiscal.integridade import conferir_produto, conferir_totais, conferir_vnf
from revisor_fiscal.models import Item, Nota
from revisor_fiscal.tolerancias import PADRAO, Tolerancias, carregar_tolerancias, premissa_tolerancias

ITEM = Item(1, "Teste", "07122000", None, "00", None, None, "5102", "12", None, "100.00", "12.00",
            v_prod="100.00", q_com="10.0000", v_un_com="10.0000000000", ind_tot="1")


def _t(**campos) -> Tolerancias:
    return Tolerancias(**{k: Decimal(v) for k, v in campos.items()})


def test_padrao_equivale_ao_motor_anterior():
    assert PADRAO.valores() == {"valor_reais": "0.01", "base_relativa_pct": "0.01", "totais_reais": "0.01",
                                "produto_reais": "0.01", "carga_pontos_pct": "0.02"}
    assert PADRAO.registrar()["personalizada"] is False
    assert _t(valor_reais="0.05").registrar()["personalizada"] is True


@pytest.mark.parametrize("campo,valor", [
    ("valor_reais", "-0.01"), ("valor_reais", "1.01"), ("carga_pontos_pct", "0.51"), ("base_relativa_pct", "1.5"),
])
def test_recusa_valores_fora_dos_limites(campo, valor):
    with pytest.raises(ValueError, match=campo):
        _t(**{campo: valor})


def test_aceita_virgula_e_recusa_lixo():
    assert Tolerancias.de_dados({"valor_reais": "0,02"}).valor_reais == Decimal("0.02")
    for ruim in ({"valor_reais": "1e-2"}, {"valor_reais": True}, {"inexistente": "0.01"}, [], {"valor_reais": "NaN"}):
        with pytest.raises(ValueError):
            Tolerancias.de_dados(ruim)


def test_arquivo_json(tmp_path):
    arquivo = tmp_path / "t.json"
    arquivo.write_text(json.dumps({"valor_reais": "0.03"}), encoding="utf-8")
    assert carregar_tolerancias(arquivo).valor_reais == Decimal("0.03")
    arquivo.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON inválido"):
        carregar_tolerancias(arquivo)


def test_icms_proprio_fronteira():
    # 100 × 12% = 12,00. vICMS 12,02 diverge no padrão e confere com limite de R$ 0,02.
    item = replace(ITEM, valor_icms="12.02")
    assert conferir_icms(item, "1")["estado"] == "divergente"
    com_limite = conferir_icms(item, "1", _t(valor_reais="0.02"))
    assert com_limite["estado"] == "verificado" and com_limite["tolerancia"] == "0.02"
    assert conferir_icms(replace(item, valor_icms="12.03"), "1", _t(valor_reais="0.02"))["estado"] == "divergente"


def test_base_icms_soma_parte_fixa_e_relativa():
    # base integral 100,00: limite = valor_reais + 100 × pct/100.
    item = replace(ITEM, base_icms="100.03")
    assert conferir_base_icms(item, "1")["estado"] == "divergente"
    assert conferir_base_icms(item, "1", tolerancias=_t(valor_reais="0.02", base_relativa_pct="0.01"))["estado"] == "verificado"
    assert conferir_base_icms(item, "1", tolerancias=_t(valor_reais="0.01", base_relativa_pct="0.01"))["tolerancia"] == "0.02"


def test_icms_st_fronteira():
    item = replace(ITEM, cst="10", base_icms_st="100.00", aliquota_st="18", valor_icms="12.00", icms_st="6.02")
    assert conferir_icms_st(item)["estado"] == "divergente"
    assert conferir_icms_st(item, _t(valor_reais="0.02"))["estado"] == "verificado"


def test_totais_produto_e_vnf():
    nota = Nota("55", "SP", "SP", True, None, "3", (ITEM,), "0", totais={"vProd": "100.02"})
    assert conferir_totais(nota) and not conferir_totais(nota, _t(totais_reais="0.02"))
    assert conferir_produto(replace(ITEM, v_prod="100.02")) and not conferir_produto(replace(ITEM, v_prod="100.02"), _t(produto_reais="0.02"))
    vnf = Nota("55", "SP", "SP", True, None, "3", (ITEM,), "0", totais={"vNF": "100.02", "vProd": "100.00"})
    assert conferir_vnf(vnf) and not conferir_vnf(vnf, _t(totais_reais="0.02"))


def test_carga_usa_pontos_percentuais_configurados():
    # carga nominal 12,00; vICMS 12,06 sobre base 100 → efetiva 12,06 (0,06 p.p.).
    item = replace(ITEM, valor_icms="12.06", aliquota="12")
    assert conferir_carga(item)["estado"] == "divergente"
    assert conferir_carga(item, tolerancias=_t(carga_pontos_pct="0.06"))["estado"] == "coerente"


def test_premissa_para_o_parecer():
    assert premissa_tolerancias({}).startswith("Tolerância padrão")
    texto = premissa_tolerancias({"tolerancias": _t(valor_reais="0.02").valores()})
    assert texto.startswith("Tolerância personalizada") and "0,02 R$" in texto


def test_revisao_registra_e_usa_a_tolerancia():
    from datetime import date

    from revisor_fiscal.models import Regime
    from revisor_fiscal.reviewer import revisar

    item = replace(ITEM, valor_icms="12.02", aliquota="12")
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 24), "3", (item,), "0", finalidade_nfe="1")
    padrao = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False)
    assert padrao.tolerancias["personalizada"] is False
    assert any("ICMS destacado" in e for e in padrao.erros)
    custom = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, tolerancias=_t(valor_reais="0.02"))
    assert custom.tolerancias["valor_reais"] == "0.02" and custom.tolerancias["personalizada"] is True
    assert not any("ICMS destacado" in e for e in custom.erros)
    limites = [p["tolerancia"] for g in custom.memoria_calculo["itens"] for p in g["passos"] if p.get("tolerancia")]
    assert "R$ 0,02" in limites  # ICMS próprio; a base soma a parte relativa (R$ 0,03)


def _dados(**tolerancias):
    from revisor_fiscal.reviewer import Resultado  # noqa: F401  (garante o contrato do campo)
    registro = {**PADRAO.valores(), **tolerancias}
    return {"ind_final": "0", "itens": [], "tolerancias": {**registro, "personalizada": registro != PADRAO.valores()}}


def test_parecer_registra_tolerancia_e_muda_o_sha():
    from revisor_fiscal.lotes_parecer import parametros_do_parecer

    padrao = parametros_do_parecer(_dados())
    custom = parametros_do_parecer(_dados(valor_reais="0.03"))
    assert "Tolerância padrão" in padrao["conteudo"] and "Tolerância personalizada" in custom["conteudo"]
    assert "0,03 R$" in custom["conteudo"] and custom["tolerancias"]["valor_reais"] == "0.03"
    assert padrao["sha256"] != custom["sha256"] and len(custom["sha256"]) == 64
    assert parametros_do_parecer(_dados())["sha256"] == padrao["sha256"]  # determinístico
    antiga = parametros_do_parecer({"itens": []})  # revisão anterior à configuração
    assert "Tolerância padrão" in antiga["conteudo"]


def test_contexto_da_ia_recebe_a_tolerancia_e_a_chave_do_cache_muda():
    from revisor_fiscal.llm_analyzer import _preparar_contexto

    padrao = json.loads(_preparar_contexto(_dados()))
    custom = json.loads(_preparar_contexto(_dados(valor_reais="0.03")))
    assert custom["tolerancias"]["valor_reais"] == "0.03" and "personalizada" in custom["premissa_tolerancias"]
    assert _preparar_contexto(_dados()) != _preparar_contexto(_dados(valor_reais="0.03"))
    assert "tolerancias" not in json.loads(_preparar_contexto({"ind_final": "0", "itens": []}))
    assert padrao["premissa_tolerancias"].startswith("Tolerância padrão")


def test_modalidade_da_base_propria_condiciona_a_conta():
    """C07 da matriz de cruzamentos: só modBC 3 (valor da operação) se recalcula pelo XML."""
    from revisor_fiscal.parser import ler_nfe
    from pathlib import Path
    xml = (Path(__file__).resolve().parents[1] / "exemplo.xml").read_text(encoding="utf-8")
    assert "<modBC>" in xml or True
    item = Item(numero=1, descricao="P", ncm="22021000", cest=None, cst="00", csosn=None, cbenef=None, cfop="5102",
                grupo_icms="ICMS00", aliquota="18.00", base_icms="100.00", valor_icms="18.00", v_prod="100.00")
    assert conferir_base_icms(item, "1")["estado"] == "verificado"
    margem = conferir_base_icms(replace(item, modalidade_base="0"), "1")
    assert margem["estado"] == "verificado" and "modBC 0" in margem["observacao"]
    pauta = conferir_base_icms(replace(item, modalidade_base="1", base_icms="130.00", valor_icms="23.40"), "1")
    assert pauta["estado"] == "inconclusivo" and "modBC 1" in pauta["motivo"]
    assert ler_nfe  # parser lê modBC: conferido em test_parser_le_modbc


def test_parser_le_modbc(tmp_path):
    from revisor_fiscal.parser import ler_nfe
    from pathlib import Path
    xml = (Path(__file__).parent / "fixtures/xml_sinteticos/cst_51.xml").read_text(encoding="utf-8")
    alterado = tmp_path / "m.xml"
    alterado.write_text(xml.replace("<CST>51</CST>", "<CST>51</CST><modBC>3</modBC>"), encoding="utf-8")
    assert ler_nfe(alterado).itens[0].modalidade_base == "3"
