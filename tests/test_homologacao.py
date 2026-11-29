from types import SimpleNamespace
import pytest
from revisor_fiscal.homologacao import comparar


def test_homologacao_isola_item_e_detecta_omissao_e_excesso():
    resultado = SimpleNamespace(status="revisada", itens=[{"numero": 1}, {"numero": 10}],
                                alertas=["Item 10: Conferir composição"], erros=[])
    criterios = [{"item": n, "campo": "alerta", "trecho": "composição", "esperado": esperado}
                 for n, esperado in [(1, True), (10, False)]]
    gabarito = {"sha256_xml": "a", "criterios": criterios}
    relatorio = comparar(resultado, gabarito, "a")
    assert relatorio["divergencias"] == 2
    assert [v["observado"] for v in relatorio["criterios"]] == [False, True]
    with pytest.raises(ValueError, match="XML"):
        comparar(resultado, gabarito, "b")
