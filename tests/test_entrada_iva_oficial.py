"""Entrada interestadual para revenda (art. 426-A) usa o IVA-ST oficial da Portaria SRE 12/2026 sem tabela da loja."""
from dataclasses import asdict

from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.models import Item

REQUEIJAO = Item(1, "REQUEIJAO CREMOSO 200G", "04061010", "1702300", "00", None, None, "6102", "12.00", None,
                 "100.00", "12.00", origem="0", v_prod="100.00", q_com="1", u_com="UN")


def _orientar(emissao: str) -> dict:
    dados = {"status": "revisada", "uf_emitente": "MG", "uf_destinatario": "SP", "finalidade_compra": "revenda",
             "regime_destinatario": "lucro_real", "emissao": emissao, "itens": [asdict(REQUEIJAO)]}
    return orientar_entrada(dados)["itens"][0]


def test_usa_iva_oficial_na_vigencia():
    item = _orientar("2026-12-10T10:00:00-03:00")
    st = item["st_entrada"]
    assert st is not None and st["iva_original"] == "71.11"
    # IA = 100 × (1 + IVA ajustado) × 18% − 12; IVA ajustado = [(1,7111 × 0,88 ÷ 0,82) − 1] = 83,63%
    assert st["iva_utilizado"] == "83.63" and st["ia"] == "21.05"
    assert "SRE 12/2026" in st["texto"]


def test_fora_da_vigencia_nao_presume_st():
    assert _orientar("2026-04-30T10:00:00-03:00")["st_entrada"] is None


def test_motivo_do_cfop_cita_a_portaria_e_nao_a_tabela_da_loja():
    item = _orientar("2026-12-10T10:00:00-03:00")
    assert item["cfop_entrada"] == "2.403"
    assert "tabela da loja" not in item["motivo"] and "SRE 12/2026" in item["motivo"]


def test_simples_recolhe_ate_o_ultimo_dia_do_segundo_mes_seguinte():
    """RICMS/SP, art. 277, § 4º, 2: no Simples Nacional não se aplica a antecipação do art. 426-A; o imposto vai em
    GARE até o último dia do segundo mês subsequente ao das entradas (data de emissão usada como aproximação)."""
    dados = {"status": "revisada", "uf_emitente": "MG", "uf_destinatario": "SP", "finalidade_compra": "revenda",
             "regime_destinatario": "simples_nacional", "emissao": "2026-12-10T10:00:00-03:00",
             "itens": [asdict(REQUEIJAO)]}
    item = orientar_entrada(dados)["itens"][0]
    venc = item["st_entrada"]["vencimento"]
    assert venc["data"] == "2027-02-28"
    assert "277" in venc["fonte"] and "§ 4º" in venc["fonte"]
    assert any("28/02/2027" in d for d in item["detalhes"])
