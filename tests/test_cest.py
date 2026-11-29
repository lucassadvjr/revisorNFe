from dataclasses import replace
from pathlib import Path

from revisor_fiscal.cest import CatalogoCEST
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar


def test_registro_oficial_e_alertas_cest(monkeypatch):
    def indisponivel():
        raise TimeoutError()
    monkeypatch.setattr("revisor_fiscal.reviewer.consultar_publicacao", indisponivel)
    raiz = Path(__file__).resolve().parents[1]
    catalogo = CatalogoCEST.carregar(raiz / "cest-confaz.json")
    nota = ler_nfe(raiz / "exemplo.xml")
    nota = replace(nota, itens=(*nota.itens, replace(nota.itens[0], numero=3, ncm="99999999")))
    resultado = revisar(
        nota, Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL,
        demonstracao=False, catalogo_cest=catalogo,
    )
    assert resultado.itens[0]["referencias_cest"] == ["1707700 (Anexo XVII, item 77.0)"]
    assert resultado.itens[1]["referencias_cest"]
    assert resultado.itens[2]["referencias_cest"] == []
    assert any("Item 2: CEST não informado" in alerta for alerta in resultado.alertas)
    assert any("Item 3: O NCM não coincide" in alerta for alerta in resultado.alertas)

    assert "indisponível" in resultado.itens[2]["pesquisa_cest"]


def test_pesquisa_quando_codigo_desconhecido(monkeypatch):
    from revisor_fiscal.pesquisa_cest import TabelaConfaz
    tabela = TabelaConfaz()
    tabela.feed("<tr><td>77</td><td>17.077.00</td><td>1601.00.00</td><td>Linguiça</td></tr>")
    chamadas = []
    def consultar():
        chamadas.append(1)
        return tabela
    monkeypatch.setattr("revisor_fiscal.reviewer.consultar_publicacao", consultar)
    raiz = Path(__file__).resolve().parents[1]
    nota = ler_nfe(raiz / "exemplo.xml")
    itens = tuple(replace(nota.itens[0], numero=i, cest="9999999") for i in (1, 2))
    resultado = revisar(replace(nota, itens=itens), Regime.LUCRO_REAL, Regime.LUCRO_REAL,
                        demonstracao=False, catalogo_cest=CatalogoCEST.carregar(raiz / "cest-confaz.json"))
    assert chamadas == [1]
    for item in resultado.itens:
        assert "candidatos_cest" not in item
        assert item["referencias_cest"] == []
        assert item["cest"] == "9999999"
