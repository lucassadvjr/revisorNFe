"""Reaproveitamento do parecer de um item entre revisões (portado de tolerancias-fiscais)."""
from contextlib import closing
import sqlite3

import pytest

from revisor_fiscal.memoria_parecer import MemoriaParecer
from revisor_fiscal.historico import Historico
from revisor_fiscal.llm_analyzer import AnalisadorComReserva, FalhaTemporaria


class Modelo:
    modelo = provedor = "teste"

    def __init__(self):
        self.chamadas = []

    def gerar_contextual(self, dados):
        self.chamadas.append(dados)
        return "Conclusão do item.", ["fonte-1"]

    def completar(self, *argumentos):
        return "{}"


@pytest.fixture
def banco(tmp_path):
    caminho = tmp_path / "historico.sqlite"
    historico = Historico(caminho)
    for _ in range(3):
        historico.salvar({}, "2026-11-01", "SP")
    return caminho


def _dados(**item):
    return {"modo_analise": "real", "cnpj_emitente": "12345678000190", "cnpj_destinatario": "98765432000110",
            "itens": [{"numero": 1, "codigo_produto": "0010", "cst": "40", "ncm": "07032090", **item}],
            "casos_semelhantes": [{"revisao": 9}]}


def test_reaproveita_so_com_contexto_identico(banco):
    modelo = Modelo()
    texto, fontes = MemoriaParecer(modelo, banco, 1).gerar_contextual(_dados())
    assert texto == "Conclusão do item." and fontes == ["fonte-1"] and len(modelo.chamadas) == 1
    assert modelo.chamadas[0]["casos_semelhantes"] == []  # casos semelhantes não entram na identidade
    segunda = MemoriaParecer(modelo, banco, 2)
    texto, fontes = segunda.gerar_contextual(_dados(numero=7))  # número do item não muda a identidade
    assert texto.startswith("Reutilizado da revisão nº 1") and fontes == ["fonte-1"] and len(modelo.chamadas) == 1
    segunda.gerar_contextual(_dados(cst="60"))
    assert len(modelo.chamadas) == 2


def test_sem_identidade_ou_fora_do_modo_real_chama_a_ia(banco):
    modelo = Modelo()
    memoria = MemoriaParecer(modelo, banco, 1)
    memoria.gerar_contextual({**_dados(codigo_produto=None), "cnpj_emitente": None})
    memoria.gerar_contextual({**_dados(), "modo_analise": "demonstracao"})
    memoria.gerar_contextual({**_dados(), "itens": [_dados()["itens"][0], {"numero": 2, "codigo_produto": "9"}]})
    assert len(modelo.chamadas) == 3
    assert memoria.assinatura({**_dados(codigo_produto=None), "cnpj_emitente": None,
                               "itens": [{"numero": 1, "gtin": "7894904571956"}]})


def test_parecer_sem_fundamento_nao_e_guardado_e_origem_apagada_some(banco):
    class Vazio(Modelo):
        def gerar_contextual(self, dados):
            self.chamadas.append(dados)
            return "A IA não apresentou fundamento para o item.", []
    vazio = Vazio()
    MemoriaParecer(vazio, banco, 1).gerar_contextual(_dados())
    MemoriaParecer(vazio, banco, 2).gerar_contextual(_dados())
    assert len(vazio.chamadas) == 2
    modelo = Modelo()
    MemoriaParecer(modelo, banco, 3).gerar_contextual(_dados(cst="20"))
    with closing(sqlite3.connect(banco)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("DELETE FROM revisoes WHERE id = 3")
    MemoriaParecer(modelo, banco, 2).gerar_contextual(_dados(cst="20"))
    assert len(modelo.chamadas) == 2


def test_demais_capacidades_seguem_para_o_analisador(banco):
    memoria = MemoriaParecer(Modelo(), banco, 1)
    assert memoria.completar("a", "b", {}) == "{}" and memoria.provedor == "teste"


def test_origem_da_reserva_sobrevive_ao_reaproveitamento(banco):
    class Principal(Modelo):
        def gerar_contextual(self, dados):
            raise FalhaTemporaria("HTTP 429", 30)

    reserva = Modelo()
    reserva.provedor, reserva.modelo = "freellm", "reserva"
    analisador = AnalisadorComReserva(Principal(), reserva)
    _, _, origem = MemoriaParecer(analisador, banco, 1).gerar_com_origem(_dados())
    assert origem == {"provedor": "freellm", "modelo": "reserva", "via_reserva": True}
    _, _, reutilizada = MemoriaParecer(analisador, banco, 2).gerar_com_origem(_dados())
    assert reutilizada == {**origem, "revisao_reutilizada": 1}
    assert len(reserva.chamadas) == 1


def test_migracao_preserva_cache_legado_com_origem_desconhecida(banco):
    modelo = Modelo()
    chave = MemoriaParecer(modelo, banco, 1).assinatura(_dados())
    with closing(sqlite3.connect(banco)) as db, db:
        db.execute("ALTER TABLE memoria_parecer DROP COLUMN origem")
        db.execute("INSERT INTO memoria_parecer VALUES (?, 1, 'Texto legado', '[]')", (chave,))
    Historico(banco)
    texto, _, origem = MemoriaParecer(modelo, banco, 2).gerar_com_origem(_dados())
    assert texto.endswith("Texto legado") and not modelo.chamadas
    assert origem == {"provedor": None, "modelo": None, "via_reserva": None, "revisao_reutilizada": 1}
