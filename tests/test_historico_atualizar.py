from revisor_fiscal.historico import Historico


def _revisao_com_parecer(tmp_path):
    historico = Historico(tmp_path / "h.db")
    dados = {"alertas": ["Item 1: Regime do destinatário pendente."], "erros": [], "itens": [],
             "parecer": "Parecer antigo.", "estado_validacao_parecer": "consistente"}
    return historico, historico.salvar(dados, "2026-11-27", "SP")


def test_atualizar_preserva_decisao_registrada_durante_a_geracao(tmp_path):
    """Parecer gerado fora da fila não pode apagar a decisão feita em outra aba nem voltar a 'consistente'."""
    historico, numero = _revisao_com_parecer(tmp_path)
    lido = historico.obter(numero)  # leitura antes da geração do parecer
    historico.conferir(numero, ["Item 1: Regime do destinatário pendente."], True, "correto", "Confirmado.")
    lido["parecer"] = "Parecer novo, sem a decisão."
    lido["estado_validacao_parecer"] = "consistente"
    historico.atualizar(numero, lido)
    depois = historico.obter(numero)
    assert depois["versao_conferencias"] == 1
    assert depois["estado_validacao_parecer"] == "desatualizado"
    assert depois["alertas_confirmados"] == ["Item 1: Regime do destinatário pendente."]


def test_atualizar_sem_decisao_nova_mantem_o_estado(tmp_path):
    historico, numero = _revisao_com_parecer(tmp_path)
    lido = historico.obter(numero)
    lido["parecer"] = "Parecer novo."
    historico.atualizar(numero, lido)
    assert historico.obter(numero)["estado_validacao_parecer"] == "consistente"
