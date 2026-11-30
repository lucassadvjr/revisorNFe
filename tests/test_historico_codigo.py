import sqlite3
from contextlib import closing

from revisor_fiscal.historico import Historico


def test_migracao_preenche_codigo_em_banco_antigo(tmp_path):
    """Banco sem a coluna `codigo`: abrir o histórico adiciona e preenche pelo texto."""
    caminho = tmp_path / "antigo.db"
    with closing(sqlite3.connect(caminho)) as banco, banco:
        banco.execute("CREATE TABLE conferencias (revisao INTEGER, alerta TEXT, decisao TEXT DEFAULT 'anterior', "
                      "resposta TEXT, PRIMARY KEY(revisao, alerta))")
        banco.executemany("INSERT INTO conferencias(revisao, alerta, decisao) VALUES (?,?,?)", [
            (1, "Item 2: Hipótese SP020390, art. 39, inciso IX (carga de 12%).", "correto"),
            (1, "Item 3: texto que nenhuma regra conhece", "divergente"),
        ])
    Historico(caminho)
    Historico(caminho)  # idempotente: reabrir não altera nada
    with closing(sqlite3.connect(caminho)) as banco:
        dados = dict(banco.execute("SELECT alerta, codigo FROM conferencias"))
        decisoes = dict(banco.execute("SELECT alerta, decisao FROM conferencias"))
    assert dados["Item 2: Hipótese SP020390, art. 39, inciso IX (carga de 12%)."] == "ART39_HIPOTESE"
    assert dados["Item 3: texto que nenhuma regra conhece"] == "NAO_CLASSIFICADO"
    assert set(decisoes.values()) == {"correto", "divergente"}  # decisões preservadas
