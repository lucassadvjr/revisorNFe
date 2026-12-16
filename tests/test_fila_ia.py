from contextlib import closing
import sqlite3
from revisor_fiscal.backup import copiar
from revisor_fiscal.fila_ia import novo, reservar, processar
from revisor_fiscal.historico import Historico
from revisor_fiscal.llm_analyzer import AnalisadorComReserva, FalhaTemporaria
import pytest


class Modelo:
    modelo = provedor = "teste"

    def gerar_contextual(self, dados):
        return "Conferido.", []


def test_backup_retomada_e_reserva_exclusiva(tmp_path):
    caminho = tmp_path / "piloto.db"
    h = Historico(caminho)
    modelo = Modelo()
    n = h.salvar({"itens": [{"numero": 1}], "alertas": ["A"], "fila_ia": novo(modelo)}, "2026-11-01", "SP")
    h.conferir(n, ["A"], True, "correto")
    antigo = reservar(caminho, modelo)
    assert reservar(caminho, modelo) is None
    copia = tmp_path / "restaurado.db"
    copiar(caminho, copia)
    with pytest.raises(FileExistsError):
        copiar(caminho, copia)
    with closing(sqlite3.connect(copia)) as db, db:
        db.execute("UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia.disponivel',0)")
    atual = reservar(copia, modelo)
    with pytest.raises(RuntimeError, match="expirada"):
        processar(copia, *antigo, modelo)
    from multiprocessing import get_context
    processo = get_context("spawn").Process(target=processar, args=(copia, *atual, modelo))
    processo.start()
    processo.join(15)
    assert processo.exitcode == 0
    processo.close()
    restaurado = Historico(copia).obter(n)
    assert restaurado["fila_ia"]["estado"] == "concluido"
    assert restaurado["decisoes_alertas"]["A"] == "correto"
    assert h.obter(n)["fila_ia"]["estado"] == "executando"


def test_falha_temporaria_persiste_espera(tmp_path):
    class Ocupado(Modelo):
        def gerar_contextual(self, dados):
            raise FalhaTemporaria("HTTP 429", 120)
    caminho = tmp_path / "fila.db"
    h = Historico(caminho)
    modelo = Ocupado()
    n = h.salvar({"itens": [{"numero": 1}], "fila_ia": novo(modelo)}, "2026-11-01", "SP")
    processar(caminho, *reservar(caminho, modelo), modelo)
    assert h.obter(n)["fila_ia"]["estado"] == "aguardando"
    assert reservar(caminho, modelo) is None


def test_fila_preserva_origem_por_grupo_apos_retentar(tmp_path, capsys):
    import json
    class Principal(Modelo):
        provedor, modelo = "gemini", "principal"

        def gerar_contextual(self, dados):
            if dados["itens"][0]["numero"] == 2:
                raise FalhaTemporaria("Principal ocupado", 1)
            return "Resposta do principal.", []

    class Reserva(Modelo):
        provedor, modelo = "freellm", "reserva"
        disponivel = False

        def gerar_contextual(self, dados):
            if not self.disponivel:
                raise FalhaTemporaria("Resposta privada da reserva ocupada", 1)
            return "Resposta da reserva.", []

    caminho = tmp_path / "fila.db"
    historico = Historico(caminho)
    reserva = Reserva()
    analisador = AnalisadorComReserva(Principal(), reserva)
    numero = historico.salvar({"itens": [{"numero": i} for i in (1, 2, 3)], "fila_ia": novo(analisador)},
                             "2026-11-01", "SP")
    processar(caminho, *reservar(caminho, analisador), analisador)
    dados = historico.obter(numero)
    assert dados["fila_ia"]["estado"] == "aguardando"
    parcial, = dados["pareceres_parciais"].values()
    assert parcial[2] == {"provedor": "gemini", "modelo": "principal", "via_reserva": False}
    with closing(sqlite3.connect(caminho)) as db, db:
        db.execute("UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia.disponivel',0)")
    reserva.disponivel = True
    processar(caminho, *reservar(caminho, analisador), analisador, concorrencia=2)
    dados = historico.obter(numero)
    assert dados["fila_ia"]["estado"] == "concluido"
    assert dados["origem_parecer"] == "misto"
    assert dados["respostas_ia_parecer"] == [
        {"itens": [1], "provedor": "gemini", "modelo": "principal", "via_reserva": False},
        {"itens": [2, 3], "provedor": "freellm", "modelo": "reserva", "via_reserva": True},
    ]
    saida = capsys.readouterr().err
    eventos = [json.loads(linha) for linha in saida.splitlines() if linha.startswith("{")]
    assert [(e["canal"], e["revisao_id"], e["estado"]) for e in eventos] == [
        ("fila", numero, "aguardando"), ("fila", numero, "concluido"),
    ]
    assert eventos[0]["categoria_falha"] == "FalhaTemporaria"
    assert eventos[1]["origens"] == [
        {"provedor": "gemini", "modelo": "principal", "via_reserva": False, "reutilizada": False},
        {"provedor": "freellm", "modelo": "reserva", "via_reserva": True, "reutilizada": False},
    ]
    assert "Resposta privada" not in saida

def test_pedido_aguarda_modelo_original_apos_reinicio(tmp_path):
    from revisor_fiscal.fila_ia import aviso_configuracao
    caminho = tmp_path / "fila.db"
    h = Historico(caminho)
    modelo = Modelo()
    pedido = novo(modelo)
    numero = h.salvar({"itens": [{"numero": 1}], "fila_ia": pedido}, "2026-11-01", "SP")
    outro = Modelo()
    outro.modelo = "outro"
    assert reservar(caminho, outro) is None
    for ativo in (outro, None):
        assert "teste / teste" in aviso_configuracao(pedido, ativo)
    assert aviso_configuracao(pedido, modelo) is None
    assert reservar(caminho, modelo)[0] == numero

@pytest.mark.parametrize("expirou,categoria", [
    (True, "TempoSemProgresso"), (False, "ProcessoEncerrado"),
])
def test_recuperacao_preserva_parciais_e_respeita_limite(tmp_path, monkeypatch, capsys, expirou, categoria):
    import json
    from revisor_fiscal import fila_ia

    banco = tmp_path / "fila.db"
    historico = Historico(banco)
    modelo = Modelo()
    parcial = {"grupo": ["Conferido", []]}
    hash_xml = "a" * 64
    numero = historico.salvar({"fila_ia": novo(modelo), "pareceres_parciais": parcial,
                              "hash_xml": hash_xml, "modo_analise": "real"},
                             "2026-11-01", "SP")
    agora = 1000
    monkeypatch.setattr(fila_ia, "time", lambda: agora)
    for tentativa in range(1, fila_ia.MAX_TENTATIVAS + 1):
        _, dados = reservar(banco, modelo)
        token = dados["fila_ia"]["reserva"]
        assert not fila_ia._reserva_expirada(banco, numero, token)
        agora += fila_ia.LIMITE_SEM_PROGRESSO
        assert fila_ia._reserva_expirada(banco, numero, token)
        fila_ia._recuperar_processo(banco, numero, "reserva-antiga", expirou=True)
        assert historico.obter(numero)["fila_ia"]["estado"] == "executando"
        fila_ia._recuperar_processo(banco, numero, token, expirou=expirou)
        resultado = historico.obter(numero)
        saida = capsys.readouterr().err
        evento = json.loads(saida)
        assert evento["evento"] == "parecer_processado" and evento["canal"] == "fila"
        assert evento["estado"] == resultado["fila_ia"]["estado"]
        assert evento["revisao_id"] == numero and evento["xml_hash"] == hash_xml
        assert evento["tentativa"] == tentativa and evento["categoria_falha"] == categoria
        assert evento["duracao_segundos"] is None and "Conferido" not in saida
        assert resultado["pareceres_parciais"] == parcial
        assert reservar(banco, modelo) is None
        agora += 120
    assert resultado["fila_ia"]["estado"] == "interrompido"
    assert reservar(banco, modelo) is None


def test_reserva_expirada_com_tentativas_esgotadas_e_finalizada(tmp_path):
    # Auditoria de 12/12/2026: reserva expirada com 4 tentativas era selecionada de novo e ia para 5.
    from revisor_fiscal.fila_ia import MAX_TENTATIVAS
    caminho = tmp_path / "fila.db"
    h = Historico(caminho)
    modelo = Modelo()
    esgotada = dict(novo(modelo), estado="executando", reserva="morta", tentativas=MAX_TENTATIVAS, disponivel=0)
    n = h.salvar({"itens": [{"numero": 1}], "alertas": [], "fila_ia": esgotada}, "2026-11-01", "SP")
    viva = dict(novo(modelo), estado="executando", reserva="outra", tentativas=1, disponivel=0)
    m = h.salvar({"itens": [{"numero": 1}], "alertas": [], "fila_ia": viva}, "2026-11-01", "SP")
    numero, dados = reservar(caminho, modelo)
    assert numero == m and dados["fila_ia"]["tentativas"] == 2  # a esgotada não toma a vez da outra
    finalizada = h.obter(n)
    assert finalizada["fila_ia"]["estado"] == "interrompido" and finalizada["fila_ia"]["tentativas"] == MAX_TENTATIVAS
    assert "reserva" not in finalizada["fila_ia"] and "Limite de tentativas" in finalizada["aviso_parecer"]
    assert reservar(caminho, modelo) is None
