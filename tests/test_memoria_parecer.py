import sqlite3

from revisor_fiscal.memoria_parecer import MemoriaParecer, gtin_valido


def test_memoria_persistente_e_mudanca_de_cst(tmp_path):
    class Modelo:
        modelo = provedor = "teste"
        chamadas = 0

        def gerar_contextual(self, dados):
            self.chamadas += 1
            return "Conclusão do item.", []

    caminho = tmp_path / "historico.sqlite"
    with sqlite3.connect(caminho) as db:
        db.execute("CREATE TABLE revisoes(id INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO revisoes VALUES (?)", [(1,), (2,)])
    modelo = Modelo()
    dados = {"modo_analise": "real", "cnpj_emitente": "12345678000190",
             "itens": [{"numero": 1, "codigo_produto": "0010", "cst": "40"}]}
    MemoriaParecer(modelo, caminho, 1).gerar_contextual(dados)
    segunda = MemoriaParecer(modelo, caminho, 2)
    assert "revisão nº 1" in segunda.gerar_contextual(dados)[0]
    assert modelo.chamadas == 1
    dados["itens"][0]["cst"] = "60"
    segunda.gerar_contextual(dados)
    assert modelo.chamadas == 2
    assert gtin_valido("7891164004712")
    assert not gtin_valido("SEM GTIN")
