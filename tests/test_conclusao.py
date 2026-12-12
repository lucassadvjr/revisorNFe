"""Conclusão única da revisão: painel, histórico e exportação leem o mesmo resultado."""
from revisor_fiscal.conclusao import concluir

BASE = {"status": "revisada", "modo_analise": "real", "erros": [], "alertas": [], "itens": []}


def test_sem_divergencias_quando_nada_aberto() -> None:
    c = concluir(dict(BASE, itens=[{"numero": 1, "conferencia_icms": {"estado": "verificado"}}]))
    assert c["tipo"] == "sem-divergencias" and c["lacunas"] == [] and c["motivos"] == []


def test_lacuna_de_ipi_sem_alerta_nao_vira_sem_divergencias() -> None:
    # Achado da auditoria de 12/12/2026: só CEST e pescado contavam como lacuna; IPI passava como conferido.
    c = concluir(dict(BASE, itens=[{"numero": 3, "conferencia_ipi": {"estado": "inconclusivo"}}]))
    assert c["tipo"] == "pendente"
    assert c["lacunas"] == [{"item": 3, "campo": "conferencia_ipi", "estado": "inconclusivo"}]


def test_limite_informativo_nao_bloqueia() -> None:
    itens = [{"numero": 1, "conferencia_icms_st": {"estado": "fora do recorte"},
              "conferencia_icms": {"estado": "não aplicável"}}]
    c = concluir(dict(BASE, itens=itens))
    assert c["tipo"] == "sem-divergencias" and len(c["informativos"]) == 2


def test_ordem_divergente_pendente() -> None:
    alerta = "Item 1: CEST ausente"
    assert concluir(dict(BASE, erros=["Item 1: base"]))["tipo"] == "divergente"
    pendente = concluir(dict(BASE, alertas=[alerta]))
    assert pendente["tipo"] == "pendente" and pendente["motivos"] == ["1 alerta aguarda decisão"]
    confirmado = dict(BASE, alertas=[alerta], alertas_confirmados=[alerta], decisoes_alertas={alerta: "divergente"})
    assert concluir(confirmado)["tipo"] == "divergente"
    correto = dict(confirmado, decisoes_alertas={alerta: "correto"})
    assert concluir(correto)["tipo"] == "sem-divergencias"
    antiga = dict(confirmado, decisoes_alertas={})
    assert concluir(antiga)["tipo"] == "pendente"


def test_fora_de_escopo_e_documental_e_referencia_revogada() -> None:
    assert concluir({"status": "fora_escopo", "mensagem": "NFC-e"})["tipo"] == "fora-escopo"
    assert concluir(dict(BASE, modo_analise="conferencia_documental"))["tipo"] == "pendente"
    revogada = dict(BASE, itens=[{"numero": 2, "referencias_declaradas": [{"estado": "revogada"}]}])
    assert concluir(revogada)["lacunas"] == [{"item": 2, "campo": "referencias_declaradas", "estado": "revogada"}]


def test_historico_lista_e_reabre_com_a_mesma_conclusao(tmp_path) -> None:
    import sqlite3
    from contextlib import closing
    from revisor_fiscal.historico import Historico
    historico = Historico(tmp_path / "h.sqlite3")
    lacuna = dict(BASE, itens=[{"numero": 1, "conferencia_ipi": {"estado": "inconclusivo"}}])
    identificador = historico.salvar(lacuna, "2026-12-01", "SP")
    [registro] = historico.recentes()
    assert registro["erros"] == 0 and registro["pendentes"] == 0  # os totais antigos diriam "conferida"
    assert registro["conclusao"]["tipo"] == "pendente" == historico.obter(identificador)["conclusao"]["tipo"]
    with closing(sqlite3.connect(historico.caminho)) as banco:
        assert "conclusao" not in banco.execute("SELECT resultado FROM revisoes").fetchone()[0]  # derivada, não gravada
