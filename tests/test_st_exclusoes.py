"""Exclusões da ST em SP (Portarias SRE 52/2026 e 54/2026): item com ST declarada após a saída do regime."""
from dataclasses import replace
from datetime import date

import pytest

from revisor_fiscal.regras import codigo_de
from revisor_fiscal.st_exclusoes import conferir_exclusao_st
from tests.test_vigencias import ITEM, _nota

MARGARINA = replace(ITEM, ncm="15171000", cest="1702600", cst="60", csosn=None, cfop="5405", cbenef=None)


@pytest.mark.parametrize(("emissao", "esperado"), [
    (date(2027, 1, 31), None),                       # antes da SRE 52: ainda na ST
    (date(2027, 2, 1), "Portaria SRE 52/2026"),      # item 25 do Anexo XVI, desde 01/02/2027
    (date(2027, 4, 1), "Portaria SRE 52/2026"),
])
def test_margarina_sai_da_st_em_fevereiro_de_2027(emissao, esperado):
    mensagens = conferir_exclusao_st(_nota(emissao), MARGARINA)
    if esperado is None:
        assert mensagens == []
    else:
        [mensagem] = mensagens
        assert esperado in mensagem and "Item" not in mensagem[:1] and "17.026.00" in mensagem
        assert codigo_de(f"Item 1: {mensagem}") == "ST_EXCLUIDA_SP"


def test_segmento_alimenticio_inteiro_sai_em_abril_de_2027():
    biscoito = replace(MARGARINA, ncm="19053100", cest="1705300")
    assert conferir_exclusao_st(_nota(date(2027, 3, 31)), biscoito) == []
    [mensagem] = conferir_exclusao_st(_nota(date(2027, 4, 1)), biscoito)
    assert "Portaria SRE 54/2026" in mensagem and "Anexo XVI" in mensagem


@pytest.mark.parametrize("mudanca", [
    {"cst": "00", "cfop": "5102"},          # já sem ST: nada a apontar
    {"cest": None},                         # sem CEST não há como afirmar
    {"cest": "0302100"},                    # CEST não excluído (cerveja em garrafa retornável)
])
def test_casos_que_nao_alertam(mudanca):
    assert conferir_exclusao_st(_nota(date(2027, 5, 1)), replace(MARGARINA, **mudanca)) == []


def test_so_operacao_interna_em_sp():
    nota = replace(_nota(date(2027, 5, 1)), uf_emitente="MG")
    assert conferir_exclusao_st(nota, MARGARINA) == []


def test_csosn_com_st_tambem_alerta():
    simples = replace(MARGARINA, cst=None, csosn="500")
    assert conferir_exclusao_st(_nota(date(2027, 5, 1)), simples)


def test_motor_completo_aponta_a_exclusao_no_xml_de_exemplo(tmp_path):
    # Integração pelo CLI: o item 2 do exemplo (CFOP 5405) recebe um CEST de alimento e a nota passa para 2027.
    import json, subprocess, sys
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    xml = (raiz / "exemplo.xml").read_text(encoding="utf-8").replace("2026-11-27T10:00:00", "2027-05-03T10:00:00")
    trecho = "<NCM>16010000</NCM><CFOP>5405</CFOP>"
    assert xml.count(trecho) == 1
    arquivo = tmp_path / "nota-2027.xml"
    arquivo.write_text(xml.replace(trecho, "<NCM>16010000</NCM><CEST>1705500</CEST><CFOP>5405</CFOP>"), encoding="utf-8")
    saida = json.loads(subprocess.run([sys.executable, str(raiz / "main.py"), "--real", "--xml", str(arquivo)],
                                      capture_output=True, text=True, check=True).stdout)
    assert any("17.055.00 excluído da substituição tributária em SP desde 01/04/2027" in a for a in saida["alertas"])


@pytest.mark.parametrize("cest", ["0301300", "0301301", "0301302", "0301500"])
def test_energeticos_e_isotonicos_saem_da_st_em_abril_de_2027(cest):
    """SRE 54/2026, art. 1º, I, a: itens 13, 13.1, 13.2 e 15 do Anexo III (CEST conferido na CAT 68 consolidada)."""
    bebida = replace(MARGARINA, ncm="22029900", cest=cest)
    assert conferir_exclusao_st(_nota(date(2027, 3, 31)), bebida) == []
    [mensagem] = conferir_exclusao_st(_nota(date(2027, 4, 1)), bebida)
    assert "Portaria SRE 54/2026" in mensagem and "Anexo III" in mensagem


@pytest.mark.parametrize("cest", ["2300100", "2300200"])
def test_sorvetes_saem_da_st_em_julho_de_2026(cest):
    """SRE 9/2026: Anexo IV da CAT 68 (sorvete e preparado para sorvete em máquina) revogado a partir de 01/07/2026."""
    sorvete = replace(MARGARINA, ncm="21050010", cest=cest)
    assert conferir_exclusao_st(_nota(date(2026, 6, 30)), sorvete) == []
    [mensagem] = conferir_exclusao_st(_nota(date(2026, 7, 1)), sorvete)
    assert "Portaria SRE 9/2026" in mensagem and "Anexo IV" in mensagem


def test_entrada_interestadual_com_st_retida_para_sp_em_cest_excluido():
    # GO→SP: remetente goiano reteve ST para SP (CST 10, CFOP 6401) em produto que saiu da ST paulista.
    nota = replace(_nota(date(2027, 5, 1)), uf_emitente="GO")
    retido = replace(MARGARINA, cst="10", cfop="6401")
    [mensagem] = conferir_exclusao_st(nota, retido)
    assert "entrada interestadual" in mensagem and codigo_de(f"Item 1: {mensagem}") == "ST_EXCLUIDA_SP"
    # CST 60 em interestadual é ST da origem, não retenção para SP: fora da regra.
    assert conferir_exclusao_st(nota, replace(MARGARINA, cfop="6404")) == []


def test_exclusoes_anteriores_a_2026_conferidas_no_texto_oficial():
    # Item 1 do Anexo III (água mineral em garrafão retornável) revogado pela Portaria CAT 57/2021 desde 01/09/2021.
    agua = replace(MARGARINA, ncm="22011000", cest="0300100")
    [mensagem] = conferir_exclusao_st(_nota(date(2026, 5, 1)), agua)
    assert "Portaria CAT 57/2021" in mensagem and "01/09/2021" in mensagem
