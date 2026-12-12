"""Orientação de entrada: declarado pelo fornecedor, regra da loja e confronto com o pedido."""
import pytest

from revisor_fiscal.entrada import orientar_entrada


def _dados(item=None, **extras):
    base = {"numero": 1, "descricao": "PRODUTO", "cfop": "5102", "cst": "00", "valor_icms": "18.00",
            "v_prod": "100.00", "q_com": "2.0000", "u_com": "CX", "q_trib": "2.0000", "u_trib": "CX"}
    return {"status": "revisada", "uf_emitente": "SP", "uf_destinatario": "SP",
            "regime_destinatario": "lucro_real", "finalidade_compra": "revenda",
            "itens": [{**base, **(item or {})}], **extras}


@pytest.mark.parametrize("finalidade,item,uf,cfop", [
    ("revenda", {}, "SP", "1.102"),
    ("revenda", {"cfop": "5405", "cst": "60"}, "SP", "1.403"),
    ("revenda", {"cfop": "6102"}, "MG", "2.102"),
    ("revenda", {"cfop": "6403", "cst": "10"}, "MG", "2.403"),
    ("uso_consumo", {}, "SP", "1.556"),
    ("uso_consumo", {"cfop": "5405", "cst": "60"}, "SP", "1.407"),
    ("ativo", {"cfop": "6102"}, "RJ", "2.551"),
    ("industrializacao", {}, "SP", "1.101"),
    ("revenda", {"cfop": "5910"}, "SP", "1.910"),
])
def test_cfop_de_entrada_pela_finalidade_e_st(finalidade, item, uf, cfop):
    orientacao = orientar_entrada(_dados(item, finalidade_compra=finalidade, uf_emitente=uf))
    assert orientacao["itens"][0]["cfop_entrada"] == cfop


def test_sem_finalidade_pede_a_informacao_e_sugere_hipotese():
    item = orientar_entrada(_dados(finalidade_compra=None))["itens"][0]
    assert item["cfop_entrada"] is None
    assert "Informe a finalidade" in item["motivo"] and "1.102" in item["motivo"]


def test_cfop_que_nao_e_venda_fica_a_definir():
    item = orientar_entrada(_dados({"cfop": "5551"}))["itens"][0]
    assert item["cfop_entrada"] is None and "não é de venda" in item["motivo"]
    servico = orientar_entrada(_dados({"cfop": "5933"}))["itens"][0]
    assert servico["cfop_entrada"] is None and "não gera entrada" in servico["motivo"]


@pytest.mark.parametrize("cfop,finalidade,finnfe,esperado,trecho", [
    ("5202", "revenda", "4", "1.202", "vincule a NF-e de venda"),
    ("5411", "revenda", "4", "1.411", "com ST"),
    ("5102", "revenda", "4", None, "devolução (finNFe 4) com CFOP 5102"),
    ("5102", "revenda", "2", "1.102", "Nota complementar"),
    ("5102", "revenda", "3", None, "Nota de ajuste"),
    ("5117", "revenda", "1", "1.117", "recebimento futuro"),
    ("5116", "industrializacao", "1", "1.116", "recebimento futuro"),
    ("5117", "uso_consumo", "1", None, "confirme o CFOP com o contador"),
    ("5922", "revenda", "1", "1.922", "Simples faturamento"),
    ("5119", "revenda", "1", "1.121", "Venda à ordem"),
    ("5923", "revenda", "1", "1.923", "vendedor remetente"),
    ("5908", "revenda", "1", "1.908", "comodato"),
    ("5920", "revenda", "1", "1.920", "vasilhame"),
    ("5949", "revenda", "1", "1.949", "outra saída"),
    ("5910", "revenda", "1", "1.910", "bonificação"),
])
def test_cfops_especiais_e_finalidade_da_nfe(cfop, finalidade, finnfe, esperado, trecho):
    dados = _dados({"cfop": cfop}, finalidade_compra=finalidade)
    item = orientar_entrada({**dados, "finalidade_nfe": finnfe})["itens"][0]
    assert item["cfop_entrada"] == esperado and trecho in item["motivo"]


@pytest.mark.parametrize("contexto,trecho", [
    ({}, "Crédito do ICMS destacado: R$ 18,00"),
    ({"finalidade_compra": "uso_consumo"}, "art. 33, I"),
    ({"regime_destinatario": "simples_nacional"}, "Simples Nacional"),
    ({"finalidade_compra": "ativo"}, "CIAP"),
])
def test_credito_conforme_loja(contexto, trecho):
    assert trecho in orientar_entrada(_dados(**contexto))["itens"][0]["credito"]


@pytest.mark.parametrize(("uf", "cfop_saida", "cfop_entrada", "aliquota"), [
    ("SP", "5101", "1.102", "18.00"),
    ("PR", "6102", "2.102", "4.00"),
])
def test_simples_separa_destaque_de_credito(uf: str, cfop_saida: str, cfop_entrada: str, aliquota: str) -> None:
    """O destaque continua na conferência, com crédito zero para a loja no Simples."""
    dados = _dados({"cfop": cfop_saida, "valor_icms": aliquota, "carga_nominal_xml": aliquota},
                   uf_emitente=uf, regime_destinatario="simples_nacional")
    item = orientar_entrada(dados)["itens"][0]
    assert item["cfop_entrada"] == cfop_entrada
    assert f"ICMS próprio no XML R$ {aliquota.replace('.', ',')}" in item["fornecedor"]
    assert "crédito de ICMS na entrada de R$ 0,00" in item["credito"]


def test_credito_pendente_sem_regime_do_destinatario() -> None:
    """O relatório não autoriza crédito antes de confirmar o regime da loja."""
    item = orientar_entrada(_dados(regime_destinatario="a_confirmar"))["itens"][0]
    assert "Confirme o regime da loja" in item["credito"]
    assert "R$ 18,00" not in item["credito"]


def test_credito_sem_destaque_st_e_simples():
    assert "ICMS-ST" in orientar_entrada(_dados({"cfop": "5405", "cst": "60"}))["itens"][0]["credito"]
    assert "Sem ICMS destacado" in orientar_entrada(_dados({"cst": "40", "valor_icms": None}))["itens"][0]["credito"]
    assert "sem permissão" in orientar_entrada(_dados({"cst": None, "csosn": "102"}))["itens"][0]["credito"]


def test_confronto_com_pedido_unidades_e_carga_efetiva():
    item = orientar_entrada(_dados({
        "pedido": "PC-9", "item_pedido": "3", "u_trib": "KG", "q_trib": "5.4000",
        "conferencia_carga": {"estado": "predbc_invertido", "carga_efetiva": "7.00", "pRedBC": "38.89"},
    }))["itens"][0]
    texto = " ".join(item["conferir"] + item["detalhes"])
    assert "Pedido PC-9, item 3" in texto
    assert "2 CX comercial × 5,4 KG" in texto
    assert "carga efetiva 7,00%" in texto


def test_fora_do_escopo_nao_orienta():
    assert orientar_entrada({"status": "ignorada"}) is None


def test_credito_traz_ressalva_quando_o_motor_registrou_divergencia_no_item():
    from revisor_fiscal.entrada import _ressalva_credito
    item = {"numero": 1}
    assert _ressalva_credito(item, []) == ""
    assert "divergência neste item" in _ressalva_credito(item, ["Item 1: ICMS destacado R$ 5.00, calculado R$ 18.00."])
    assert _ressalva_credito(item, ["Item 2: ICMS destacado diferente."]) == ""
    assert "divergência neste item" in _ressalva_credito({"numero": 1, "conferencia_carga": {"estado": "predbc_invertido"}}, [])


@pytest.mark.parametrize("cfop,finalidade,cst,esperado,trecho", [
    ("5152", "revenda", "00", "1.152", "LC 204/2023"),
    ("5409", "revenda", "60", "1.409", "LC 204/2023"),
    ("6152", "revenda", "00", "2.152", "LC 204/2023"),
    ("5152", "uso_consumo", "00", "1.557", "o fornecedor transferiu como 5.152"),
    ("5409", "uso_consumo", "60", "1.557", "o fornecedor transferiu como 5.409"),
    ("5152", "ativo", "00", "1.552", "o fornecedor transferiu como 5.152"),
    ("5152", "industrializacao", "00", "1.151", "o fornecedor transferiu como 5.152"),
    ("5409", "industrializacao", "60", "1.408", "LC 204/2023"),
    ("5557", "uso_consumo", "41", "1.557", "LC 204/2023"),
    ("5557", "revenda", "41", "1.152", "o fornecedor transferiu como 5.557"),
])
def test_transferencia_segue_a_destinacao_no_estabelecimento_que_recebe(cfop, finalidade, cst, esperado, trecho):
    dados = _dados({"cfop": cfop, "cst": cst}, finalidade_compra=finalidade, uf_emitente="MG" if cfop[0] == "6" else "SP")
    item = orientar_entrada(dados)["itens"][0]
    assert item["cfop_entrada"] == esperado and trecho in item["motivo"]


def test_transferencia_sem_finalidade_pede_a_destinacao():
    item = orientar_entrada(_dados({"cfop": "5152"}, finalidade_compra=None))["itens"][0]
    assert item["cfop_entrada"] is None and "Informe a finalidade" in item["motivo"] and "1.152" in item["motivo"]


@pytest.mark.parametrize("cfop,uf,esperado", [("1102", "SP", "1.102"), ("2102", "MG", "2.102"), ("1403", "SP", "1.403")])
def test_nota_de_entrada_emitida_pela_loja_usa_o_cfop_do_xml(cfop, uf, esperado):
    dados = _dados({"cfop": cfop}, uf_emitente=uf, operacao={"tipo": "0"})
    item = orientar_entrada(dados)["itens"][0]
    assert item["cfop_entrada"] == esperado and "tpNF 0" in item["motivo"]


def test_cfop_de_entrada_em_nota_de_saida_continua_a_definir():
    item = orientar_entrada(_dados({"cfop": "1102"}, operacao={"tipo": "1"}))["itens"][0]
    assert item["cfop_entrada"] is None and "não é de saída" in item["motivo"]


@pytest.mark.parametrize("cfop,finalidade,esperado,trecho", [
    ("5656", "uso_consumo", "1.653", "combustível"),
    ("5656", "revenda", "1.652", "consumidor ou usuário final"),
    ("5655", "revenda", "1.652", "combustível"),
    ("6655", "industrializacao", "2.651", "combustível"),
    ("5655", "ativo", None, "combustível"),
])
def test_combustivel_tem_cfop_de_entrada_proprio(cfop, finalidade, esperado, trecho):
    dados = _dados({"cfop": cfop, "cst": "61"}, finalidade_compra=finalidade, uf_emitente="MG" if cfop[0] == "6" else "SP")
    item = orientar_entrada(dados)["itens"][0]
    assert item["cfop_entrada"] == esperado and trecho in item["motivo"]
