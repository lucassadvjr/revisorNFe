import os
import stat

import pytest

from revisor_fiscal.historico import Historico


@pytest.mark.skipif(os.name == "nt", reason="No Windows a proteção vem da ACL da pasta.")
def test_arquivo_do_historico_fica_restrito_ao_dono(tmp_path):
    caminho = tmp_path / "h.db"
    caminho.touch(mode=0o644)
    historico = Historico(caminho)
    historico.salvar({"alertas": [], "erros": [], "itens": []}, "2026-11-27", "SP")
    Historico(caminho)  # reabrir também corrige os arquivos -wal e -shm
    for sufixo in ("", "-wal", "-shm"):
        arquivo = tmp_path / ("h.db" + sufixo)
        if arquivo.exists():
            assert stat.S_IMODE(arquivo.stat().st_mode) & 0o077 == 0, arquivo.name
