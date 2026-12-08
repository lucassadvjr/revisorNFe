from revisor_fiscal.regras import PADROES, categoria_de, montar_achados


def test_categorias_esperadas_pela_interface():
    esperado = {"ART39_HIPOTESE": "art39", "PREDBC_INVERTIDO": "predbc", "ALIQUOTA_INTERESTADUAL_DIVERGE": "origem",
                "ST_ENTRADA_SEM_RETENCAO": "st_entrada", "ART39_DADOS_INSUFICIENTES": "carga",
                "ART39_DESTINATARIO_PENDENTE": "regime", "TOTAL_AUSENTE": "geral"}
    for codigo, categoria in esperado.items():
        assert categoria_de(codigo) == categoria, codigo


def test_todo_codigo_conhecido_tem_categoria_valida():
    validas = {"art39", "predbc", "origem", "st_entrada", "cest", "cbenef", "regime", "carga", "geral"}
    assert {categoria_de(p.codigo) for p in PADROES} <= validas


def test_achado_leva_a_categoria_para_a_interface():
    achado = montar_achados([], ["Item 1: Hipótese SP020390, art. 39, inciso IX (carga de 12%). Confirme."])[0]
    assert achado.categoria == "art39"
