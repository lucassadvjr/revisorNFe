"""Auditoria A05: alíquota declarada × nominal da LC 214/2025 por data (arts. 343, 344, 346 e 347)."""
from datetime import date

from revisor_fiscal.ibscbs import conferir_aliquota_ibscbs, conferir_enquadramento_ibscbs
from revisor_fiscal.models import Regime
from revisor_fiscal.regras import bloqueante, codigo_de
from revisor_fiscal.reviewer import revisar
from tests.ibscbs_xml import item_ibscbs, nota_ibscbs

D2026, D2027 = date(2026, 11, 30), date(2027, 2, 1)


def _codigos(mensagens):
    return {codigo_de(m) for m in mensagens}


def test_aliquotas_de_2026_corretas_sem_alerta():
    assert conferir_aliquota_ibscbs(item_ibscbs(), D2026) == []


def test_cbs_diferente_de_0_9_em_2026_alerta_com_o_art_346():
    alertas = conferir_aliquota_ibscbs(item_ibscbs(cbs="<pCBS>9.00</pCBS><vCBS>2.47</vCBS>"), D2026)
    assert _codigos(alertas) == {"IBSCBS_ALIQUOTA_DIVERGE"}
    assert "9.00" in alertas[0] and "0.90" in alertas[0] and "art. 346" in alertas[0]


def test_ibs_municipal_positivo_em_2026_alerta_com_o_art_343():
    item = item_ibscbs(mun="<pIBSMun>0.05</pIBSMun><vIBSMun>0.01</vIBSMun>", vibs="0.04")
    alertas = conferir_aliquota_ibscbs(item, D2026)
    assert _codigos(alertas) == {"IBSCBS_ALIQUOTA_DIVERGE"} and "art. 343" in alertas[0]


def test_ibs_de_2027_e_0_05_por_esfera_e_cbs_sem_aliquota_legal_carregada():
    item = item_ibscbs(uf="<pIBSUF>0.05</pIBSUF><vIBSUF>0.01</vIBSUF>",
                       mun="<pIBSMun>0.05</pIBSMun><vIBSMun>0.01</vIBSMun>", vibs="0.02")
    alertas = conferir_aliquota_ibscbs(item, D2027)
    assert _codigos(alertas) == {"IBSCBS_ALIQUOTA_SEM_VIGENCIA"}
    assert "CBS" in alertas[0] and "art. 347" in alertas[0]
    assert not bloqueante(alertas[0])
    errada = conferir_aliquota_ibscbs(item_ibscbs(), D2027)                     # IBS UF 0,10 em 2027
    assert "IBSCBS_ALIQUOTA_DIVERGE" in _codigos(errada) and any("art. 344" in a for a in errada)


def test_monofasico_e_grupo_sem_aliquota_ficam_fora():
    assert conferir_aliquota_ibscbs(item_ibscbs(cst="620", classe="620001"), D2026) == []
    sem_aliquota = item_ibscbs(cbs="<vCBS>0.25</vCBS>")
    assert not any("CBS" in a for a in conferir_aliquota_ibscbs(sem_aliquota, D2026))


def test_aliquota_efetiva_sem_reducao_declarada_diverge():
    item = item_ibscbs(cbs="<pCBS>0.90</pCBS><gRed><pAliqEfet>0.3600</pAliqEfet></gRed><vCBS>0.10</vCBS>")
    enquadramento = conferir_enquadramento_ibscbs(item, D2026)
    assert enquadramento["estado"] == "divergente"
    assert any("efetiva" in d for d in enquadramento["divergencias"])


def test_revisao_mostra_o_alerta_de_aliquota():
    nota = nota_ibscbs(cbs="<pCBS>9.00</pCBS><vCBS>2.47</vCBS>")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert "IBSCBS_ALIQUOTA_DIVERGE" in _codigos(resultado.alertas)


# --- Autocrítica do Sprint 3 ---
def test_simples_nacional_em_2026_fica_fora_da_conferencia_de_aliquota():
    item = item_ibscbs(cbs="<pCBS>0.00</pCBS><vCBS>0.00</vCBS>")
    assert conferir_aliquota_ibscbs(item, D2026, crt="1") == []
    assert conferir_aliquota_ibscbs(item, D2026, crt="3")


def test_texto_do_alerta_acompanha_o_ano():
    alertas = conferir_aliquota_ibscbs(item_ibscbs(), D2027)
    assert all("2026" not in a for a in alertas if codigo_de(a) == "IBSCBS_ALIQUOTA_DIVERGE")
