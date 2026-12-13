from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import subprocess
import sys

from revisor_fiscal import retencao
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


def test_restaura_backup_da_retencao_em_outro_banco(tmp_path):
    caminho = tmp_path / "db.sqlite3"
    historico = Historico(caminho)
    cnpj = "11444777000161"
    numero = historico.salvar({"modo_analise": "real", "uf_destinatario": "SP"}, "2000-01-01", "SP")
    historico.salvar_perfil(cnpj, "destinatario", {"regime": "lucro_real"}, numero)

    # Mantém o WAL aberto para cobrir dados confirmados após o último checkpoint.
    with closing(conectar(caminho)) as banco:
        banco.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        with banco:
            banco.execute("UPDATE revisoes SET criada_em='2000-01-01' WHERE id=?", (numero,))
            banco.execute(
                "INSERT INTO conferencias (revisao, alerta, decisao, resposta) VALUES (?, ?, ?, ?)",
                (numero, "Item 1: teste", "confirmado", "Conferência documental"),
            )
        revisao_original = historico.obter(numero)
        assert revisao_original["decisoes_alertas"] == {"Item 1: teste": "confirmado"}
        assert revisao_original["respostas_conferencia"] == {"Item 1: teste": "Conferência documental"}
        perfil_original = historico.perfil(cnpj, "destinatario")
        assert perfil_original["revisao_origem"] == numero
        assert executar(caminho, 30)["removidas"] == 0
        resultado = executar(caminho, 30, aplicar=True)
        assert resultado["removidas"] == 1
        assert banco.execute("SELECT count(*) FROM conferencias").fetchone() == (0,)

    restaurado = tmp_path / "restaurado.sqlite3"
    comando = [sys.executable, "-m", "revisor_fiscal.backup", resultado["backup"], str(restaurado)]
    subprocess.run(comando, check=True, capture_output=True, timeout=30)
    historico_restaurado = Historico(restaurado)
    assert historico_restaurado.obter(numero) == revisao_original
    assert historico_restaurado.perfil(cnpj, "destinatario") == perfil_original

    repeticao = subprocess.run(comando, capture_output=True, timeout=30)
    assert repeticao.returncode == 2
    assert historico_restaurado.obter(numero) == revisao_original
    assert historico.obter(numero) is None
    assert historico.perfil(cnpj, "destinatario") is None


def test_retencao_usa_corte_utc_estrito_pela_data_de_gravacao(tmp_path, monkeypatch):
    class RelogioFixo(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 31, 12, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(retencao, "datetime", RelogioFixo)
    caminho = tmp_path / "corte.sqlite3"
    historico = Historico(caminho)
    anterior = historico.salvar({}, "2026-12-20", "SP")
    no_corte = historico.salvar({}, "2000-01-01", "SP")
    posterior = historico.salvar({}, "2000-01-01", "SP")
    datas = [
        ("2026-12-01T08:59:59-03:00", anterior),
        ("2026-12-01T09:00:00-03:00", no_corte),
        ("2026-12-01T12:00:01+00:00", posterior),
    ]
    with closing(conectar(caminho)) as banco, banco:
        banco.executemany("UPDATE revisoes SET criada_em=? WHERE id=?", datas)

    previa = executar(caminho, 30)
    assert [r["id"] for r in previa["revisoes"]] == [anterior]
    assert historico.obter(anterior) is not None
    resultado = executar(caminho, 30, aplicar=True)
    assert resultado["revisoes"] == previa["revisoes"]
    assert resultado["removidas"] == 1
    assert historico.obter(anterior) is None
    assert historico.obter(no_corte) is not None
    assert historico.obter(posterior) is not None


def test_retencao_revoga_perfis_expirados_e_orfaos_sem_afetar_perfis_validos(tmp_path):
    caminho = tmp_path / "db.sqlite3"
    historico = Historico(caminho)
    antigo = historico.salvar({}, "2000-01-01", "SP")
    atual = historico.salvar({}, "2026-12-01", "SP")
    ativo = historico.salvar({"fila_ia": {"estado": "pendente"}}, "2000-01-01", "SP")
    cnpj = "11444777000161"
    outro = "12345678000195"
    historico.salvar_perfil(cnpj, "destinatario", {"regime": "lucro_real"}, antigo)
    historico.salvar_perfil(cnpj, "fornecedor", {"atividade": "varejista"}, atual)
    historico.salvar_perfil(outro, "fornecedor", {"atividade": "fabricante"}, ativo)
    historico.salvar_perfil(outro, "destinatario", {"regime": "lucro_real"})
    with closing(conectar(caminho)) as banco, banco:
        banco.execute("UPDATE revisoes SET criada_em='2000-01-01' WHERE id IN (?, ?)", (antigo, ativo))
        banco.execute("INSERT INTO perfis_cnpj VALUES ('órfão-legado','fornecedor','{}','2000-01-01',-1)")
    assert executar(caminho, 30)["perfis_afetados"] == 2
    removidos = executar(caminho, 30, aplicar=True)
    assert removidos["removidas"] == 1 and removidos["perfis_removidos"] == 2
    assert historico.perfil(cnpj, "destinatario") is None
    assert historico.perfil(cnpj, "fornecedor")["revisao_origem"] == atual
    assert historico.perfil(outro, "fornecedor")["revisao_origem"] == ativo
    assert historico.perfil(outro, "destinatario")["revisao_origem"] is None
    historico.salvar_perfil(cnpj, "destinatario", {"regime": "lucro_real"}, antigo)
    assert historico.perfil(cnpj, "destinatario") is None
    assert Historico(removidos["backup"]).perfil(cnpj, "destinatario")["revisao_origem"] == antigo


def test_retencao_limpa_orfaos_legados_mesmo_sem_revisoes_elegiveis(tmp_path):
    caminho = tmp_path / "db.sqlite3"
    historico = Historico(caminho)
    cnpj = "11444777000161"
    with closing(conectar(caminho)) as banco, banco:
        banco.execute("INSERT INTO perfis_cnpj VALUES (?, 'fornecedor', '{}', '2000-01-01', 99)", (cnpj,))
    assert historico.perfil(cnpj, "fornecedor") is None
    assert executar(caminho, 30)["perfis_afetados"] == 1
    resultado = executar(caminho, 30, aplicar=True)
    assert resultado["removidas"] == 0 and resultado["perfis_removidos"] == 1
    assert resultado["backup"]
    assert executar(caminho, 30, aplicar=True)["perfis_removidos"] == 0
