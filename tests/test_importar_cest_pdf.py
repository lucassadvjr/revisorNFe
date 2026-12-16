"""Importador do Convênio ICMS 142/18 impresso em PDF (pdftotext -layout): redação vigente, anexo e vigência."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from importar_cest_pdf import registros  # noqa: E402

TRECHO = """
                                                                  ANEXO XVII
                                                     PRODUTOS ALIMENTÍCIOS
           ITEM           CEST          NCM/SH                                           DESCRIÇÃO
                     Nova redação do item 2.0 do ANEXO XVII pelo Conv. ICMS 53/23, efeitos a partir de 01.05.23.
                                              Chocolates, em tabletes, barras ou paus, recheados, em recipientes ou
   2.0       17.002.00    1806.31.10          embalagens imediatas de conteúdo inferior ou igual a 1 kg
                                 Redação anterior do item 2.0 do ANEXO XVII pelo Conv. ICMS 202/22, sem
                                 efeitos.
                          1806.31.10          tabletes, barras ou paus
   2.0       17.002.00    1806.31.20          conteúdo inferior ou igual a 1 kg
                                 Redação original, efeitos até 30.04.23.
                          1806.31.10
   2         17.002.00                        Chocolates contendo cacau, em embalagens de conteúdo inferior ou igual a 1 kg
                          1806.31.20
   3.0       17.003.00    1806.32             Chocolate não recheado
                     Revogado o item 4.0 do Anexo XVII pelo Conv. ICMS 74/21, efeitos a partir de 01.06.21.
   4.0       17.004.00    1806.90.00 REVOGADO
                                 Redação original, efeitos até 31.05.21.
   4.0       17.004.00    1806.90.00          Bombons
                                                                  ANEXO XVIII
   1.0       18.001.00    2101.11.10          Café solúvel
"""


def _por(cest: str):
    return [r for r in registros(TRECHO) if r["cest"] == cest]


def test_redacao_vigente_e_original_com_vigencia():
    vigente, original = _por("1700200")
    assert vigente["anexo"] == "XVII" and vigente["item"] == "2.0"
    assert vigente["prefixos"] == ["18063110"] and vigente["vigencia_inicio"] == "2023-05-01"
    assert vigente["vigencia_fim"] is None and vigente["descricao"].startswith("Chocolates, em tabletes")
    assert original["vigencia_inicio"] == "2019-01-01" and original["vigencia_fim"] == "2023-04-30"
    assert original["prefixos"] == ["18063110", "18063120"]


def test_item_sem_alteracao_vale_desde_2019():
    [item] = _por("1700300")
    assert item["vigencia_inicio"] == "2019-01-01" and item["vigencia_fim"] is None and item["prefixos"] == ["180632"]


def test_revogado_fica_so_com_a_redacao_encerrada():
    [bombom] = _por("1700400")
    assert bombom["vigencia_fim"] == "2021-05-31" and bombom["descricao"] == "Bombons"


def test_anexo_muda_no_cabecalho():
    [cafe] = _por("1800100")
    assert cafe["anexo"] == "XVIII" and cafe["vigencia_inicio"] == "2019-01-01"
