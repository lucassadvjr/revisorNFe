"""Importador do Convênio ICMS 142/18 impresso em PDF (pdftotext sem -layout): redação vigente, anexo e vigência."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from importar_cest_pdf import registros  # noqa: E402

TRECHO = """
ANEXO XVII
PRODUTOS ALIMENTÍCIOS
ITEM
CEST
NCM/SH
DESCRIÇÃO
Nova redação do item 2.0 do ANEXO XVII pelo Conv. ICMS 53/23, efeitos a partir de 01.05.23.
2.0

17.002.00

1806.31.10

Chocolates, em tabletes, barras ou paus, recheados, em recipientes ou
embalagens imediatas de conteúdo inferior ou igual a 1 kg

Redação anterior do item 2.0 do ANEXO XVII pelo Conv. ICMS 202/22, sem
efeitos.
2.0

17.002.00

1806.31.10
1806.31.20

tabletes, barras ou paus

Redação original, efeitos até 30.04.23.
2

17.002.00

1806.31.10
1806.31.20

Chocolates contendo cacau, em embalagens de conteúdo inferior ou igual a 1 kg

https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18

30/84

16/12/2026, 20:07

CONVÊNIO ICMS 142/18 — Conselho Nacional de Política Fazendária CONFAZ

3.0

17.003.00

1806.32

Chocolate não recheado

Revogados os itens 4.0 e 5.0 do Anexo XVII pelo Conv. ICMS 74/21, efeitos a partir de 01.06.21.
4.0

17.004.00

1806.90.00

REVOGADO

5.0

17.005.00

1806.90.00

REVOGADO

Redação original, efeitos até 31.05.21.
4.0

17.004.00

1806.90.00

Bombons

5.0

17.005.00

1806.90.00

Balas

6.0

17.006.00

1704

Gomas

ANEXO XVIII
1.0

18.001.00

2101.11.10

Café solúvel

ANEXO XXVII
BEM E MERCADORIA NÃO SUJEITOS
1.0 03.001.00 2201.10.00 Água mineral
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


def test_original_sem_item_na_anotacao_vale_para_os_itens_ja_listados():
    assert [r["vigencia_fim"] for r in _por("1700500")] == ["2021-05-31"]
    [gomas] = _por("1700600")  # item novo depois do bloco de redação original: vigente
    assert gomas["vigencia_fim"] is None and gomas["prefixos"] == ["1704"]


def test_anexo_xxvii_nao_e_catalogo():
    assert not _por("0300100")


def test_anexo_muda_no_cabecalho():
    [cafe] = _por("1800100")
    assert cafe["anexo"] == "XVIII" and cafe["vigencia_inicio"] == "2019-01-01"


FORMATOS = """
ANEXO II
10.0 01.010.00

5903.90.00

Tecidos impregnados, exceto os classificados nos CEST 01.005.00 e
01.008.00

11.0 01.011.00

5909.00.00 5705.00.00

Mangueiras

ANEXO XVII
17.087.00

0207
0209

Carnes de aves, exceto os descritos no CEST 17.087.02

17.087.01

0203

Carnes suínas
"""


def test_item_na_linha_do_cest_e_item_deduzido_do_codigo():
    lidos = {r["cest"]: r for r in registros(FORMATOS)}
    assert set(lidos) == {"0101000", "0101100", "1708700", "1708701"}  # 01.008.00 quebrado na descrição não é registro
    assert lidos["0101000"]["item"] == "10.0" and lidos["0101000"]["descricao"].endswith("01.008.00")
    assert lidos["0101100"]["prefixos"] == ["59090000", "57050000"]
    assert lidos["1708700"]["item"] == "87.0" and lidos["1708700"]["prefixos"] == ["0207", "0209"]
    assert lidos["1708701"]["item"] == "87.1" and lidos["1708701"]["anexo"] == "XVII"


def test_cest_e_ncm_na_mesma_linha():
    texto = "ANEXO XII\nDESCRIÇÃO\n12.001.00 8504\n\nTransformadores de potência\n\n12.002.00 8507.10\n\nAcumuladores\n"
    lidos = {r["cest"]: r for r in registros(texto)}
    assert lidos["1200100"]["prefixos"] == ["8504"] and lidos["1200100"]["descricao"] == "Transformadores de potência"
    assert lidos["1200200"]["item"] == "2.0"


def test_mescla_mantem_do_snapshot_anterior_o_cest_que_o_pdf_nao_deixou_ler():
    from importar_cest_pdf import mesclar
    novos = [{"cest": "1700100", "anexo": "XVII", "item": "1.0", "prefixos": ["1704"], "descricao": "A",
              "vigencia_inicio": "2019-01-01", "vigencia_fim": None}]
    anteriores = [{"cest": "1700100", "anexo": "não identificado", "item": "1.0", "prefixos": ["1704"]},
                  {"cest": "0200100", "anexo": "não identificado", "item": "1.0", "prefixos": ["22089000"]}]
    lista, mantidos = mesclar(novos, anteriores)
    assert [r["cest"] for r in lista] == ["1700100", "0200100"] and mantidos == 1
    assert lista[1]["vigencia_inicio"] is None  # sem evidência de vigência: segue como estava
