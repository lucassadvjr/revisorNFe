"""Regressão com NF-e recebidas de verdade, anonimizadas por tools/anonimizar_xml.py.

Cada nota cobre um caso que o analista encontra: venda interna simples, interestadual com ST ausente e IEST,
CFOP 5949 com "&" sem escape no XML e consumidor final, e modBC 0 em CST 00. As expectativas descrevem o que o
Revisor deve apontar hoje; mudar uma delas exige decisão fiscal, não só ajuste de teste.
"""
import json
from pathlib import Path

import pytest

from main import main
from tools.anonimizar_xml import anonimizar, cnpj_ficticio, dv_chave

PASTA = Path(__file__).parent / "fixtures" / "nfe_reais_anonimizadas"
CONTEXTO = ["--real", "--finalidade", "revenda", "--regime-destinatario", "regime_normal", "--atividade", "atacadista"]


def _revisar(nome: str, capsys) -> dict:
    main(["--xml", str(PASTA / nome), *CONTEXTO])
    return json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("nome", ["nfe_sp_facas_cst00.xml", "nfe_sp_batedeira_modbc0.xml"])
def test_vendas_internas_com_icms_correto_nao_geram_alerta(nome, capsys):
    resultado = _revisar(nome, capsys)
    assert resultado["status"] == "revisada" and resultado["erros"] == [] and resultado["alertas"] == []


def test_interestadual_sem_st_e_com_iest_aponta_a_inscricao_do_substituto(capsys):
    resultado = _revisar("nfe_mg_eletro_4pct_iest.xml", capsys)
    st = [a for a in resultado["alertas"] if "sem ICMS-ST retido" in a]
    # O CEST 21.040.00 saiu da ST paulista em 01/08/2026 (Portaria SRE 19/2026): só o 21.057.00 continua alertando.
    assert len(st) == 1 and all("O emitente informa IEST" in a for a in st)
    assert resultado["erros"] == []  # 4% com origem 2 (importado) é a alíquota esperada


def test_xml_com_e_comercial_solto_e_lido_e_avisa_sobre_a_assinatura(capsys):
    resultado = _revisar("nfe_sp_degustacao_ecomercial.xml", capsys)
    assert resultado["status"] == "revisada"
    assert resultado["alertas"][0].startswith('O XML recebido tem 1 "&" sem escape')
    assert "assinatura" in resultado["alertas"][0]
    assert sum("Art. 39 exclui consumidor final" in a for a in resultado["alertas"]) == 4  # indFinal=1


def test_outro_defeito_de_xml_continua_sendo_rejeitado(tmp_path, capsys):
    ruim = tmp_path / "ruim.xml"
    ruim.write_text("<nfeProc><NFe><infNFe></NFe></nfeProc>", encoding="utf-8")
    assert main(["--xml", str(ruim), *CONTEXTO]) != 0 or json.loads(capsys.readouterr().out)["status"] == "erro"


def test_anonimizacao_nao_deixa_identificacao_e_gera_chave_valida():
    original = PASTA.joinpath("nfe_sp_facas_cst00.xml").read_text(encoding="utf-8")
    assert anonimizar(original) == anonimizar(original)  # determinístico
    cnpj = cnpj_ficticio("12345678000195")
    assert len(cnpj) == 14 and cnpj_ficticio("12345678000195") == cnpj
    chave = original.split('Id="NFe')[1][:44]
    assert dv_chave(chave[:43]) == chave[43] and "<Signature" not in original and "X509" not in original
