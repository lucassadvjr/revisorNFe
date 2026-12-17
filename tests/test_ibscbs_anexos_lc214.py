"""Mérito do cClassTrib de alíquota zero ou redução de 60% contra os anexos I, VII, VIII e XV da LC 214/2025."""
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.ibscbs import conferir_enquadramento_ibscbs, linha_anexo_lc214
from revisor_fiscal.parser import ler_nfe

XML = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"
EMISSAO = date(2026, 11, 30)


def _item(ncm: str, classe: str):
    base = ler_nfe(XML).itens[0]
    reducao = "100" if classe in {"200003", "200014"} else "60"
    return replace(base, ncm=ncm, ibscbs={"CST": "200", "cClassTrib": classe,
                                          **{f"pRedAliq{s}": reducao for s in ("IBSUF", "IBSMun", "CBS")}})


def test_linha_do_anexo_por_prefixo_e_capitulo():
    assert linha_anexo_lc214("10063021", "200003")["item"] == "1"      # arroz, 1006.30
    assert linha_anexo_lc214("07019000", "200014")["item"] == "2"      # batata, 07.01
    assert linha_anexo_lc214("08081000", "200034")["item"] == "14"     # capítulo 8, sem zero à esquerda na lei
    assert linha_anexo_lc214("22021000", "200003") is None              # refrigerante fora do Anexo I


def test_ncm_do_anexo_sem_condicao_fecha_o_merito():
    resultado = conferir_enquadramento_ibscbs(_item("10063021", "200003"), EMISSAO)
    assert resultado["pendencias"] == [] and resultado["divergencias"] == []
    assert resultado["anexo_lc214"]["item"] == "1"


def test_requisito_generico_da_legislacao_especifica_nao_bloqueia():
    resultado = conferir_enquadramento_ibscbs(_item("04012010", "200003"), EMISSAO)  # leite UHT
    assert resultado["pendencias"] == [] and resultado["divergencias"] == []


def test_ncm_fora_do_anexo_e_divergencia():
    resultado = conferir_enquadramento_ibscbs(_item("22021000", "200003"), EMISSAO)
    assert any("não consta do Anexo I da LC 214/2025" in d for d in resultado["divergencias"])


def test_condicao_descritiva_vira_pendencia_com_texto_da_lei():
    resultado = conferir_enquadramento_ibscbs(_item("20091200", "200034"), EMISSAO)  # suco de laranja
    assert resultado["divergencias"] == []
    assert any("Anexo VII, item 10" in p and "sem adição de açúcar" in p for p in resultado["pendencias"])
