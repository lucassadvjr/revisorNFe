"""Ramos da fila de pareceres sem teste dedicado: aviso, falha definitiva, recuperação e despacho."""
from contextlib import closing
from threading import Event, Lock
from time import time
import sqlite3

from revisor_fiscal import fila_ia
from revisor_fiscal.fila_ia import aviso_configuracao, novo, processar, reservar
from revisor_fiscal.historico import Historico
from revisor_fiscal.llm_analyzer import ParecerIndisponivel


class Modelo:
    modelo = provedor = "teste"

    def gerar_contextual(self, dados):
        return "Conferido.", []


class Outro(Modelo):
    modelo = "outro"


def _fila(tmp_path, modelo=Modelo()):
    caminho = tmp_path / "fila.db"
    h = Historico(caminho)
    n = h.salvar({"itens": [{"numero": 1}], "fila_ia": novo(modelo)}, "2026-11-01", "SP")
    return caminho, h, n


def test_aviso_configuracao():
    fila = novo(Modelo())
    assert aviso_configuracao(dict(fila, estado="concluido"), None) is None
    assert aviso_configuracao(fila, Modelo()) is None
    assert aviso_configuracao(dict(fila, estado="executando", disponivel=time() + 60), Outro()) is None
    assert "teste / teste" in aviso_configuracao(fila, Outro())
    assert "teste / teste" in aviso_configuracao(fila, None)


def test_falha_sem_espera_interrompe_e_usa_parecer_deterministico(tmp_path, monkeypatch):
    def gerar(dados, *_a, **_k):
        dados["parecer_deterministico"] = "Base mecânica."
        raise ParecerIndisponivel("Formato inválido")

    monkeypatch.setattr(fila_ia, "gerar_por_grupos", gerar)
    caminho, h, n = _fila(tmp_path)
    processar(caminho, *reservar(caminho, Modelo()), Modelo())
    dados = h.obter(n)
    assert dados["fila_ia"]["estado"] == "interrompido"
    assert dados["parecer"] == "Base mecânica." and dados["origem_parecer"] == "pendente"
    assert dados["aviso_parecer"] == "Formato inválido"


def test_recuperar_processo_e_reserva_expirada(tmp_path):
    caminho, h, n = _fila(tmp_path)
    numero, dados = reservar(caminho, Modelo())
    token = dados["fila_ia"]["reserva"]
    assert not fila_ia._reserva_expirada(caminho, numero, token)
    fila_ia._recuperar_processo(caminho, numero, "outro-token", expirou=False)
    assert h.obter(n)["fila_ia"]["estado"] == "executando"
    fila_ia._recuperar_processo(caminho, 999, token, expirou=False)
    with closing(sqlite3.connect(caminho)) as db, db:
        db.execute("UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia.disponivel',0)")
    assert fila_ia._reserva_expirada(caminho, numero, token)
    fila_ia._recuperar_processo(caminho, numero, token, expirou=True)
    obtido = h.obter(n)
    assert obtido["fila_ia"]["estado"] == "aguardando" and "sem progresso" in obtido["aviso_parecer"]


def test_recuperar_processo_no_limite_interrompe(tmp_path):
    caminho, h, n = _fila(tmp_path)
    with closing(sqlite3.connect(caminho)) as db, db:
        db.execute("UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia.tentativas',?)",
                   (fila_ia.MAX_TENTATIVAS - 1,))
    numero, dados = reservar(caminho, Modelo())
    fila_ia._recuperar_processo(caminho, numero, dados["fila_ia"]["reserva"], expirou=False)
    obtido = h.obter(n)
    assert obtido["fila_ia"]["estado"] == "interrompido" and "Limite" in obtido["aviso_parecer"]


def test_reservar_encerra_reserva_esgotada(tmp_path):
    caminho, h, n = _fila(tmp_path)
    with closing(sqlite3.connect(caminho)) as db, db:
        db.execute("UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia.estado','executando',"
                   "'$.fila_ia.disponivel',0,'$.fila_ia.tentativas',?)", (fila_ia.MAX_TENTATIVAS,))
    assert reservar(caminho, Modelo()) is None
    assert h.obter(n)["fila_ia"]["estado"] == "interrompido"


class _Config:
    def __init__(self, analisador):
        self.analisador = analisador
        self.geracao = Lock()


class _Processo:
    """Processo falso: roda no próprio fio ou simula travamento."""
    travar = False

    def __init__(self, target, args, daemon):
        from copy import deepcopy
        self.alvo, self.args, self.vivo = target, deepcopy(args), False  # spawn copia os argumentos

    def start(self):
        if self.travar:
            self.vivo = True
        else:
            self.alvo(*self.args)

    def is_alive(self):
        return self.vivo

    def join(self, timeout=None):
        pass

    def kill(self):
        self.vivo = False

    def close(self):
        pass


class _Contexto:
    def __init__(self, classe):
        self.Process = classe


def _despachar_uma_vez(monkeypatch, caminho, config, classe):
    parar = Event()
    chamadas = iter([False, True])
    monkeypatch.setattr(parar, "wait", lambda _t: next(chamadas))
    monkeypatch.setattr(fila_ia, "get_context", lambda _m: _Contexto(classe))
    fila_ia.despachar(caminho, config, parar)


def test_despachar_conclui(tmp_path, monkeypatch):
    caminho, h, n = _fila(tmp_path)
    _despachar_uma_vez(monkeypatch, caminho, _Config(Modelo()), _Processo)
    assert h.obter(n)["fila_ia"]["estado"] == "concluido"


def test_despachar_mata_processo_expirado(tmp_path, monkeypatch):
    caminho, h, n = _fila(tmp_path)
    monkeypatch.setattr(fila_ia, "LIMITE_SEM_PROGRESSO", -1)
    _despachar_uma_vez(monkeypatch, caminho, _Config(Modelo()), type("Travado", (_Processo,), {"travar": True}))
    obtido = h.obter(n)
    assert obtido["fila_ia"]["estado"] == "aguardando" and "sem progresso" in obtido["aviso_parecer"]


def test_despachar_sem_analisador_ou_ocupado(tmp_path, monkeypatch):
    caminho, h, n = _fila(tmp_path)
    _despachar_uma_vez(monkeypatch, caminho, _Config(None), _Processo)
    ocupado = _Config(Modelo())
    ocupado.geracao.acquire()
    _despachar_uma_vez(monkeypatch, caminho, ocupado, _Processo)
    assert h.obter(n)["fila_ia"]["estado"] == "pendente"


def test_despachar_registra_erro_de_banco(tmp_path, monkeypatch, caplog):
    caminho, h, n = _fila(tmp_path)
    monkeypatch.setattr(fila_ia, "reservar", lambda *_: (_ for _ in ()).throw(sqlite3.OperationalError("travado")))
    config = _Config(Modelo())
    _despachar_uma_vez(monkeypatch, caminho, config, _Processo)
    assert "Falha ao despachar parecer" in caplog.text and not config.geracao.locked()
