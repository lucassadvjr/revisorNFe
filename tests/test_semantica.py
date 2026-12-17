"""Casamento semântico (revisor_fiscal/semantica.py): só impede que o CEST provável passe em silêncio."""
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.cest import CatalogoCEST, RegistroCEST
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.semantica import Semantica, chave_texto, quantizar, _desquantizar
from revisor_fiscal.validators import conferir_enquadramento_cest

RAIZ = Path(__file__).resolve().parents[1]
SUCO = "Sucos de frutas ou de produtos hortícolas; mistura de sucos"


def _semantica(produto: str, vetor_produto: list[float], linhas: dict[str, list[float]]) -> Semantica:
    return Semantica("m", {chave_texto(t): v for t, v in linhas.items()}, {produto: vetor_produto})


def test_quantizacao_preserva_o_vetor():
    vetor = [0.5, -0.25, 0.125, 0.0]
    assert all(abs(a - b) < 0.005 for a, b in zip(_desquantizar(quantizar(vetor)), vetor))


def test_escolhe_so_com_limiar_e_vantagem():
    s = _semantica("P", [1.0, 0.0], {"A": [1.0, 0.1], "B": [0.0, 1.0], "C": [1.0, 0.9]})
    assert s.escolher("P", ["A", "B"])[0] == "A"
    assert s.escolher("P", ["A", "C"]) is None          # vantagem insuficiente sobre C
    assert s.escolher("P", ["B"]) is None               # abaixo do limiar
    assert s.escolher("outro produto", ["A"]) is None   # sem vetor da descrição


def test_cest_sem_linha_por_palavra_volta_a_alertar_quando_a_semantica_aponta_a_linha():
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json")
    item = replace(ler_nfe(RAIZ / "exemplo.xml").itens[0], ncm="20096100", cest="", cfop="5102", cst="00",
                   descricao="SUCO AURORA TP 1,5L UVA TINTO", icms_st=None, icms_st_retido=None)
    emissao = date(2026, 11, 20)
    assert conferir_enquadramento_cest(item, catalogo, emissao)["estado"] == "sem_candidato_compativel"
    [linha] = [r.descricao for r in catalogo.buscar("20096100", None) if r.vigencia_em(emissao) is True]
    proxima = _semantica(item.descricao, [1.0, 0.0], {linha: [1.0, 0.2]})
    diagnostico = conferir_enquadramento_cest(item, catalogo, emissao, semantica=proxima)
    assert diagnostico["estado"] == "cobertura_insuficiente"
    assert "similaridade" in diagnostico["resumo"]
    distante = _semantica(item.descricao, [1.0, 0.0], {linha: [0.0, 1.0]})
    assert conferir_enquadramento_cest(item, catalogo, emissao, semantica=distante)["estado"] == "sem_candidato_compativel"
