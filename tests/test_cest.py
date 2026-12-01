from dataclasses import replace
from pathlib import Path

import json
from datetime import date, timedelta
from hashlib import sha256
from io import BytesIO

import pytest

from revisor_fiscal.atualizar_cest import atualizar
from revisor_fiscal.cest import CatalogoCEST, hash_snapshot
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import NAO_CLASSIFICADO, codigo_de
from revisor_fiscal.reviewer import revisar


def test_registro_oficial_e_alertas_cest(monkeypatch):
    def indisponivel(*args, **kwargs):
        raise AssertionError("A revisão não pode acessar a rede.")
    monkeypatch.setattr("revisor_fiscal.atualizar_cest.urlopen", indisponivel)
    raiz = Path(__file__).resolve().parents[1]
    catalogo = CatalogoCEST.carregar(raiz / "cest-confaz.json")
    nota = ler_nfe(raiz / "exemplo.xml")
    nota = replace(nota, itens=(*nota.itens, replace(nota.itens[0], numero=3, ncm="99999999")))
    resultado = revisar(
        nota, Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL,
        demonstracao=False, catalogo_cest=catalogo,
    )
    assert "1707700 (Anexo XVII, item 77.0)" in resultado.itens[0]["referencias_cest"]
    assert resultado.itens[1]["referencias_cest"]
    assert resultado.itens[2]["referencias_cest"] == []
    assert any(alerta.startswith("Item 2: ") and codigo_de(alerta) == "CEST_AUSENTE_ST" for alerta in resultado.alertas)
    assert sum(alerta.startswith("Item 3: ") and codigo_de(alerta) == "CEST_SEM_CORRESPONDENCIA"
               for alerta in resultado.alertas) == 1
    assert any("Item 3: O NCM não coincide" in alerta for alerta in resultado.alertas)
    assert all(codigo_de(alerta) != NAO_CLASSIFICADO for alerta in resultado.alertas)
    assert any("registro(s) sem vigência individual" in aviso for aviso in resultado.avisos_cobertura)
    assert not any(codigo_de(alerta).startswith("CEST_SNAPSHOT") for alerta in resultado.alertas)

    assert "snapshot CEST local" in resultado.itens[2]["pesquisa_cest"]


def test_pesquisa_quando_codigo_desconhecido(monkeypatch):
    from revisor_fiscal.pesquisa_cest import TabelaConfaz
    tabela = TabelaConfaz()
    tabela.feed("<tr><td>77</td><td>17.077.00</td><td>1601.00.00</td><td>Linguiça</td></tr>")
    assert tabela.linhas == [("77", "1707700", ("16010000",), "Linguiça")]
    raiz = Path(__file__).resolve().parents[1]
    nota = ler_nfe(raiz / "exemplo.xml")
    itens = tuple(replace(nota.itens[0], numero=i, cest="9999999") for i in (1, 2))
    resultado = revisar(replace(nota, itens=itens), Regime.LUCRO_REAL, Regime.LUCRO_REAL,
                        demonstracao=False, catalogo_cest=CatalogoCEST.carregar(raiz / "cest-confaz.json"))
    for item in resultado.itens:
        assert "candidatos_cest" not in item
        assert item["referencias_cest"] == []
        assert item["cest"] == "9999999"


def test_snapshot_hash_validade_e_integridade(tmp_path):
    raiz = Path(__file__).resolve().parents[1]
    dados = json.loads((raiz / "cest-confaz.json").read_text(encoding="utf-8"))
    assert dados["snapshot_sha256"] == hash_snapshot(dados)
    caminho = tmp_path / "cest.json"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    assert CatalogoCEST.carregar(caminho, validade_dias=30).idade_dias(date.fromisoformat(dados["consulta"]) + timedelta(days=31)) == 31
    with pytest.raises(ValueError, match="validade"):
        CatalogoCEST.carregar(caminho, validade_dias=0)
    dados["registros"][0]["cest"] = "9999999"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(ValueError, match="Hash"):
        CatalogoCEST.carregar(caminho)


def test_atualizador_captura_hash_e_perdas_de_extracao(tmp_path, monkeypatch):
    class Resposta:
        headers = type("Headers", (), {"get_content_charset": lambda self: "utf-8"})()
        def __init__(self, corpo):
            self.corpo = corpo
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return self.corpo

    corpo = ("<table><tr><td>77</td><td>17.077.00</td><td>1601.00.00</td>"
             "<td>Linguiça</td></tr><tr><td>78</td><td>17.077.x0</td><td>1601-00</td>"
             "<td>Formato não normalizado</td></tr></table>").encode()
    monkeypatch.setattr("revisor_fiscal.atualizar_cest.urlopen", lambda *a, **k: Resposta(corpo))
    destino = tmp_path / "snapshot.json"
    dados = atualizar(destino)
    recarregado = CatalogoCEST.carregar(destino)
    assert dados["fonte_sha256"] == sha256(corpo).hexdigest()
    assert dados["registros_lidos"] == 2
    assert dados["registros_fora_extracao"] == 1
    assert len(recarregado.por_cest["1707700"]) == 1
    assert recarregado.registros_sem_vigencia == 1
    assert recarregado.por_cest["1707700"][0].vigencia_inicio is None
