"""Grau de prova de cada enquadramento: comprovado (nota ou norma), presumido, hipótese ou refutado."""
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.cesta import prova_art3
from revisor_fiscal.ibscbs import conferir_enquadramento_ibscbs
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.pis_cofins import conferir_cst_ncm
from revisor_fiscal.prova import GRAUS, resumo_provas

RAIZ = Path(__file__).resolve().parents[1]
BASE = ler_nfe(RAIZ / "tests" / "fixtures" / "st_pauta_ibscbs.xml").itens[0]
EMISSAO = date(2026, 11, 30)


def _ibs(ncm: str, classe: str, descricao: str):
    reducao = {f"pRedAliq{s}": "100" for s in ("IBSUF", "IBSMun", "CBS")}
    item = replace(BASE, ncm=ncm, descricao=descricao, ibscbs={"CST": "200", "cClassTrib": classe, **reducao})
    return conferir_enquadramento_ibscbs(item, EMISSAO)["prova"]


def test_graus_definidos():
    assert set(GRAUS) == {"comprovado_nota", "comprovado_norma", "presumido", "hipotese", "refutado"}


def test_art3_por_ncm_e_comprovado_pela_descricao_e_presumido():
    cafe = replace(BASE, ncm="09012100", descricao="CAFE PILAO 500G", cbenef="SP020030")
    arroz = replace(BASE, ncm="10063021", descricao="ARROZ TIO JOAO 5KG", cbenef="SP020030")
    assert prova_art3(cafe)["grau"] == "comprovado_norma"
    assert prova_art3(arroz)["grau"] == "presumido" and "descrição" in prova_art3(arroz)["base"]
    assert prova_art3(replace(arroz, cbenef="")) is None


def test_ibscbs_linha_sem_condicao_e_comprovada_e_presuncao_de_acucar_e_presumida():
    assert _ibs("10063021", "200003", "ARROZ 5KG")["grau"] == "comprovado_norma"
    assert _ibs("08119000", "200014", "POLPA MORANGO CONGELADA")["grau"] == "presumido"
    assert _ibs("22021000", "200003", "REFRIGERANTE")["grau"] == "refutado"


def test_pis_transferencia_comprovada_pela_nota_e_condicao_pela_descricao_presumida():
    pis = {"CST": "08", "vBC": "0", "pPIS": "0", "vPIS": "0"}
    transferencia = replace(BASE, cfop="5152", pis=pis, cofins={**pis})
    assert conferir_cst_ncm(transferencia, EMISSAO, "3")["prova"]["grau"] == "comprovado_nota"
    zero = {"CST": "06", "vBC": "0", "pPIS": "0", "vPIS": "0"}
    leite = replace(BASE, ncm="04012010", descricao="LEITE UHT INTEGRAL 1L", cfop="5102", pis=zero, cofins={**zero})
    assert conferir_cst_ncm(leite, EMISSAO, "3")["prova"]["grau"] == "presumido"


def test_resumo_separa_comprovados_de_presumidos():
    itens = [
        {"numero": 1, "provas": [{"tema": "art3", "grau": "comprovado_norma", "base": "NCM"}]},
        {"numero": 2, "provas": [{"tema": "art3", "grau": "presumido", "base": "descrição"}]},
        {"numero": 3, "provas": []},
        {"numero": 4, "provas": [{"tema": "art3", "grau": "comprovado_norma", "base": "NCM"}]},
    ]
    resumo = resumo_provas(itens, itens_com_alerta={4})
    assert resumo == {"total": 4, "comprovados": 1, "presumidos": 1, "nao_avaliados": 1, "sem_conclusao": 1}
