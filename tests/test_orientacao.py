from revisor_fiscal.orientacao import PENDENTE, orientacao_de
from revisor_fiscal.regras import categoria_de, montar_achados, PADROES


def test_toda_categoria_tem_pergunta_e_opcao_de_pendencia():
    for categoria in {categoria_de(p.codigo) for p in PADROES} | {"geral"}:
        o = orientacao_de(categoria, "Item 1: exemplo.")
        assert o["pergunta"].endswith("?") and o["motivo"], categoria
        assert o["opcoes"][-1] == PENDENTE, categoria


def test_art39_cita_o_inciso_do_alerta_e_a_fonte():
    o = orientacao_de("art39", "Hipótese SP020390, art. 39, inciso IX (carga de 12%). Confirme.")
    assert "inciso IX" in o["pergunta"] and o["fonte"].startswith("https://legislacao.fazenda.sp.gov.br")


def test_cest_pede_candidatos_do_item_e_o_achado_leva_a_orientacao():
    assert orientacao_de("cest", "x")["incluir_candidatos_cest"] is True
    achado = montar_achados([], ["Item 1: Hipótese SP020390, art. 39, inciso IX (carga de 12%). Confirme."])[0]
    assert achado.orientacao["pergunta"].startswith("A descrição da ficha técnica")
