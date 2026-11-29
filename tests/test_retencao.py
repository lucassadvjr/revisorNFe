from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from revisor_fiscal.banco import conectar
from revisor_fiscal.fila_ia import novo, reservar
from revisor_fiscal.historico import Historico
from revisor_fiscal.retencao import executar


def test_fila_e_historico_escrevem_no_mesmo_banco(tmp_path):
    class Modelo:
        provedor = modelo = "teste"

    caminho = tmp_path / "db.sqlite3"
    historico = Historico(caminho)
    modelo = Modelo()
    pendente = historico.salvar({"fila_ia": novo(modelo)}, "2026-01-01", "SP")
    with closing(conectar(caminho)) as banco, ThreadPoolExecutor(2) as executor:
        assert banco.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        assert banco.execute("PRAGMA foreign_keys").fetchone() == (1,)
        banco.execute("BEGIN IMMEDIATE")
        reserva = executor.submit(reservar, caminho, modelo)
        grava = executor.submit(historico.salvar, {}, "2026-01-01", "SP")
        banco.commit()
        assert reserva.result(timeout=5)[0] == pendente
        assert historico.obter(grava.result(timeout=5))


def test_retencao_preserva_backup_e_remove_vinculos(tmp_path):
    caminho = tmp_path / "db.sqlite3"
    historico = Historico(caminho)
    numero = historico.salvar({}, "2000-01-01", "SP")
    with closing(conectar(caminho)) as banco, banco:
        banco.execute("UPDATE revisoes SET criada_em='2000-01-01'")
        banco.execute("INSERT INTO conferencias (revisao, alerta) VALUES (?, 'teste')", (numero,))
    assert executar(caminho, 30)["removidas"] == 0
    resultado = executar(caminho, 30, aplicar=True)
    assert resultado["removidas"] == 1
    assert historico.obter(numero) is None
    with closing(conectar(caminho)) as banco:
        assert banco.execute("SELECT count(*) FROM conferencias").fetchone() == (0,)
    with closing(conectar(resultado["backup"], somente_leitura=True)) as banco:
        assert banco.execute("SELECT id FROM revisoes").fetchone() == (numero,)
