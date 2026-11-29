import pytest

from revisor_fiscal.cadastro import Contexto


@pytest.mark.parametrize("cnae", ["", "4633801", "4711302"])
def test_atividade_atacadista_apta_na_triagem(cnae):
    assert "apto por premissa" in " ".join(Contexto(cnae, "atacadista").avaliar())
