"""Auditoria A06 e A08: redução, grupos obrigatórios por CST e cClassTrib (existência, vigência, uso) — dados fictícios."""
from dataclasses import replace
from datetime import date

from revisor_fiscal.ibscbs import (_classes, alertas_condicao_uso_ibscbs, alertas_enquadramento_ibscbs,
                                   conferir_enquadramento_ibscbs)
from revisor_fiscal.regras import bloqueante, codigo_de
from tests.ibscbs_xml import item_ibscbs, nota_ibscbs

D = date(2026, 12, 10)


def _classe(codigo):
    return next(c for registros in _classes().values() for c in registros if c["cclasstrib"] == codigo)


def _enq(**kwargs):
    return conferir_enquadramento_ibscbs(item_ibscbs(**kwargs), D)


def test_catalogo_traz_grupos_por_cst_e_documentos_admitidos():
    assert _classe("200034")["grupos"]["gRed"] is True
    assert _classe("510001")["grupos"]["gDif"] is True
    assert _classe("620006")["grupos"]["gIBSCBSMono"] is True
    assert _classe("410001")["grupos"]["gIBSCBS"] is False
    assert 55 in _classe("000001")["modelos"] and 55 not in _classe("200028")["modelos"]


def test_reducao_da_classe_sem_gred_e_inconsistencia_mesmo_com_calculo_coerente():
    for classe in ("200034", "200014"):
        enquadramento = _enq(cst="200", classe=classe)
        assert enquadramento["estado"] == "divergente", classe
        assert any("gRed" in d for d in enquadramento["divergencias"])


def test_pred_sem_aliquota_efetiva_aplica_a_reducao_no_calculo():
    from revisor_fiscal.ibscbs import conferir_ibscbs
    cheio = "<pCBS>0.90</pCBS><gRed><pRedAliq>60.0000</pRedAliq></gRed><vCBS>0.25</vCBS>"
    conferencia = conferir_ibscbs(item_ibscbs(cst="200", classe="200034", cbs=cheio))
    assert conferencia["estado"] == "divergente" and any("CBS" in d for d in conferencia["divergencias"])
    reduzido = "<pCBS>0.90</pCBS><gRed><pRedAliq>60.0000</pRedAliq></gRed><vCBS>0.10</vCBS>"
    assert conferir_ibscbs(item_ibscbs(cst="200", classe="200034", cbs=reduzido))["parcelas"]["CBS"]["calculado"] == "0.10"


def test_cst_sem_grupo_de_tributo_com_valor_e_inconsistencia():
    enquadramento = _enq(cst="400", classe="400001")
    assert enquadramento["estado"] == "divergente"
    assert any("gIBSCBS" in d for d in enquadramento["divergencias"])


def test_cst_de_diferimento_sem_gdif_fica_pendente():
    enquadramento = _enq(cst="510", classe="510001")
    assert enquadramento["estado"] != "verificado"
    assert any("gDif" in p for p in enquadramento["pendencias"])


def test_monofasico_sem_grupo_proprio_fica_pendente():
    sem = conferir_enquadramento_ibscbs(item_ibscbs(cst="620", classe="620006", interno=""), D)
    assert any("gIBSCBSMono" in p for p in sem["pendencias"])
    com = conferir_enquadramento_ibscbs(
        item_ibscbs(cst="620", classe="620006", interno="<gIBSCBSMono><vTotIBSMonoItem>0.00</vTotIBSMonoItem>"
                                                       "<vTotCBSMonoItem>0.00</vTotCBSMonoItem></gIBSCBSMono>"), D)
    assert not any("gIBSCBSMono" in p for p in com["pendencias"])


def test_classe_nao_admitida_em_nfe_e_inconsistencia():
    enquadramento = _enq(cst="200", classe="200028")
    assert enquadramento["estado"] == "divergente"
    assert any("NF-e" in d for d in enquadramento["divergencias"])


def test_classe_inexistente_e_fora_de_vigencia_tem_mensagem_propria():
    encerrada = _enq(cst="220", classe="220001")
    assert any("fora de vigência" in d for d in encerrada["divergencias"])


def test_verificado_sem_merito_declara_o_alcance():
    enquadramento = _enq()
    assert enquadramento["estado"] == "verificado"
    assert "condições de uso" in enquadramento["alcance"]


def test_operacao_nao_onerosa_em_cfop_de_venda_e_indicio_nao_bloqueante():
    nota = nota_ibscbs(cst="410", classe="410999", interno="")
    alertas = alertas_condicao_uso_ibscbs(nota.itens[0], nota)
    assert [codigo_de(a) for a in alertas] == ["IBSCBS_CONDICAO_USO_INDICIO"]
    assert "410999" in alertas[0] and "5403" in alertas[0] and not bloqueante(alertas[0])


def test_bonificacao_entre_estabelecimentos_da_mesma_raiz_sugere_410002():
    nota = nota_ibscbs(cst="410", classe="410001", interno="")
    mesma_raiz = replace(nota, cnpj_destinatario="11222333000262", itens=(replace(nota.itens[0], cfop="5152"),))
    alertas = alertas_condicao_uso_ibscbs(mesma_raiz.itens[0], mesma_raiz)
    assert len(alertas) == 1 and "410002" in alertas[0]
    outra = replace(nota, itens=(replace(nota.itens[0], cfop="5910"),))
    assert alertas_condicao_uso_ibscbs(outra.itens[0], outra) == []


def test_mensagens_de_inconsistencia_usam_o_codigo_existente():
    alertas = alertas_enquadramento_ibscbs(_enq(cst="220", classe="220001"))
    assert [codigo_de(a) for a in alertas] == ["IBSCBS_CLASSIFICACAO_INCONSISTENTE"]


# --- Autocrítica do Sprint 3 ---
def test_codigo_ausente_da_copia_local_e_pendencia_e_nao_inconsistencia():
    enquadramento = _enq(cst="200", classe="200099")
    assert not enquadramento["divergencias"]
    assert any("não localizado na cópia local" in p for p in enquadramento["pendencias"])
    assert [codigo_de(a) for a in alertas_enquadramento_ibscbs(enquadramento)] == ["IBSCBS_ENQUADRAMENTO_PENDENTE"]
