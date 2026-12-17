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
    assert any("Anexo VII, item 10" in p and "sem conservantes" in p for p in resultado["pendencias"])


def test_exclusao_por_codigo_da_alinea():
    # XV/2: exceto cogumelos da subposição 0709.5; batata (0701) fica dentro.
    assert conferir_enquadramento_ibscbs(_item("07019000", "200014"), EMISSAO)["pendencias"] == []
    cogumelo = replace(_item("07095100", "200014"), descricao="COGUMELO SHIMEJI")
    assert any("excluídas (cogumelos e trufas)" in d for d in conferir_enquadramento_ibscbs(cogumelo, EMISSAO)["divergencias"])
    # I/19 d): frango (0207.1) dentro; foie gras (0207.43.00) fora.
    assert conferir_enquadramento_ibscbs(_item("02071200", "200003"), EMISSAO)["pendencias"] == []
    assert conferir_enquadramento_ibscbs(_item("02074300", "200003"), EMISSAO)["divergencias"]


def test_fruta_sem_acucar_presumida_pela_descricao():
    item = replace(_item("08119000", "200014"), descricao="POLPA FRUTA CONGELADA MORANGO")
    assert conferir_enquadramento_ibscbs(item, EMISSAO)["pendencias"] == []
    adocada = replace(item, descricao="MORANGO CONGELADO C/ ACUCAR")
    assert conferir_enquadramento_ibscbs(adocada, EMISSAO)["pendencias"]


def test_exclusao_por_especie_dentro_do_codigo():
    """XV/2 exclui só os cogumelos e trufas do código 0710.80.00; chuchu congelado fica no anexo."""
    chuchu = replace(_item("07108000", "200014"), descricao="CHUCHU ORG 600 G")
    assert conferir_enquadramento_ibscbs(chuchu, EMISSAO)["divergencias"] == []
    cogumelo = replace(_item("07108000", "200014"), descricao="COGUMELO PARIS CONGELADO")
    assert conferir_enquadramento_ibscbs(cogumelo, EMISSAO)["divergencias"]
    # I/20 c): salmão na 0304.4 sai; tilápia na mesma subposição fica.
    salmao = replace(_item("03044100", "200003"), descricao="FILE DE SALMAO")
    assert conferir_enquadramento_ibscbs(salmao, EMISSAO)["divergencias"]
