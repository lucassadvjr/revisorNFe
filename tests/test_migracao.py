"""Banco gravado pela versão anterior (main 19f6b5b) abre na versão atual sem perda de dados."""
from contextlib import closing
import json
import sqlite3
from pathlib import Path

import pytest

from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.historico import Historico
from revisor_fiscal.parser import ler_nfe

FIXTURES = Path(__file__).parent / "fixtures"
RAIZ = Path(__file__).resolve().parents[1]


def test_painel_e_conexao_recusam_esquema_futuro_sem_modificar(banco_v1, monkeypatch, capsys):
    import sys
    import painel
    from revisor_fiscal.backup import marcar_versao
    from revisor_fiscal.banco import VERSAO_ESQUEMA

    banco = sqlite3.connect(banco_v1)
    try:
        banco.execute(f"PRAGMA user_version = {VERSAO_ESQUEMA + 1}")
    finally:
        banco.close()
    anterior = banco_v1.read_bytes()
    arquivos = set(banco_v1.parent.iterdir())
    monkeypatch.setattr(sys, "argv", ["painel.py", "--banco", str(banco_v1)])
    with pytest.raises(SystemExit) as termino:
        painel.main()
    assert termino.value.code == 2
    assert "mais novo que o suportado" in capsys.readouterr().err
    with pytest.raises(ValueError, match="mais novo que o suportado"):
        marcar_versao(banco_v1, VERSAO_ESQUEMA)
    assert banco_v1.read_bytes() == anterior
    assert set(banco_v1.parent.iterdir()) == arquivos


@pytest.fixture
def banco_v1(tmp_path):
    caminho = tmp_path / "piloto.sqlite3"
    with closing(sqlite3.connect(caminho)) as conexao, conexao:
        conexao.executescript((FIXTURES / "banco_v1.sql").read_text(encoding="utf-8"))
    return caminho


def test_revisao_e_conferencia_antigas_preservadas(banco_v1):
    historico = Historico(banco_v1)
    registro, = historico.recentes()
    assert registro["pendentes"] >= 1
    revisao = historico.obter(registro["id"])
    decisao, = revisao["decisoes_alertas"].items()
    assert decisao[1] == "correto" and revisao["respostas_conferencia"][decisao[0]] == "decisão da versão 1"
    pendente = next(a for a in revisao["alertas"] if a not in revisao["alertas_confirmados"] and a.startswith("Item "))
    historico.conferir(registro["id"], [pendente], True, "divergente", "registrada na versão nova")
    assert historico.obter(registro["id"])["decisoes_alertas"][pendente] == "divergente"


def test_tabelas_novas_e_base_legal_migram(banco_v1):
    historico = Historico(banco_v1)
    historico.salvar_perfil("11444777000161", "destinatario", {"regime": "lucro_real"})
    assert historico.perfil("11444777000161", "destinatario")["regime"] == "lucro_real"
    base = BaseLegal(banco_v1)
    base.importar(RAIZ / "exemplo-base-legal.json")
    fontes = {f["codigo"] for f in base.buscar(ler_nfe(FIXTURES / "predbc_invertido.xml"))}
    assert {"sp-sre-70-2025-nfe", "sp-ricms-an2-art3-cesta-2026", "conv-icms-142-2018-cest"} <= fontes


def test_painel_reabre_revisao_antiga(banco_v1):
    from painel import orientar_entrada
    revisao = Historico(banco_v1).obter(1)
    assert "memoria_calculo" not in revisao  # revisões antigas não têm a seção; o painel a oculta
    assert orientar_entrada(revisao)["itens"][0]["cfop_entrada"] is None  # sem finalidade registrada
    json.dumps(revisao)


def test_copia_automatica_antes_de_migrar(banco_v1):
    from revisor_fiscal.backup import antes_de_migrar, marcar_versao
    from revisor_fiscal.banco import VERSAO_ESQUEMA
    copia = antes_de_migrar(banco_v1, VERSAO_ESQUEMA)
    assert copia and copia.is_file() and f"antes-esquema{VERSAO_ESQUEMA}" in copia.name
    with closing(sqlite3.connect(copia)) as conexao, conexao:
        assert conexao.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0] == 1
    Historico(banco_v1)
    marcar_versao(banco_v1, VERSAO_ESQUEMA)
    assert antes_de_migrar(banco_v1, VERSAO_ESQUEMA) is None  # já migrado: não copia de novo
    assert antes_de_migrar(banco_v1.with_name("novo.sqlite3"), VERSAO_ESQUEMA) is None  # banco novo
