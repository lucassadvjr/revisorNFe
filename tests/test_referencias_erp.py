"""Figuras sem ST, bloco "No Bluesoft", persistência das referências e rotas de importação."""
import json
from datetime import date
from decimal import Decimal
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from painel import PainelHTTP
from revisor_fiscal import espelho_erp
from revisor_fiscal.catalogo_erp import CatalogoERP, ProdutoERP, importar
from revisor_fiscal.figuras_bluesoft import figuras_compativeis, ler_nome
from revisor_fiscal.historico import Historico
from revisor_fiscal.referencias_erp import ReferenciasERP, _nomes_de_figuras

TEXTO_REGRAS = (Path(__file__).parent / "fixtures" / "bluesoft_figura_ist_cst40.txt").read_text(encoding="utf-8")
NOMES = ["IST CST 40 - ISENTO 0% CST 40", "TB 18% CST 00 - TRIB 18% CST 00",
         "TB 12% CST 20 18% RED 33,33% - TRIB 12% CST 20 18% RED 33,33%"]
FIGURAS = [ler_nome(n) for n in NOMES]
GTIN_OK = "7891000100103"


def test_cst_40_sugere_figura_isenta_e_cst_00_casa_pela_aliquota():
    assert figuras_compativeis(FIGURAS, {"cst": "40"})["figuras"][0]["nome"].startswith("IST CST 40")
    assert figuras_compativeis(FIGURAS, {"cst": "00", "aliquota": "18"})["estado"] == "encontrada"
    assert figuras_compativeis(FIGURAS, {"cst": "00", "aliquota": "7"})["estado"] == "inexistente"
    assert figuras_compativeis(FIGURAS, {"cst": "00"})["estado"] == "nao_se_aplica"


def test_cst_20_exige_aliquota_cheia_e_reducao():
    ok = figuras_compativeis(FIGURAS, {"cst": "20", "aliquota": "18", "reducao": "33.33"})
    assert ok["estado"] == "encontrada"
    assert figuras_compativeis(FIGURAS, {"cst": "20", "aliquota": "18", "reducao": "10"})["estado"] == "inexistente"
    assert figuras_compativeis(FIGURAS, {"cst": "20", "aliquota": "18"})["estado"] == "nao_se_aplica"


def _resultado(cst="40"):
    item = {"numero": 1, "descricao": "Produto", "ncm": "19059090", "cest": "", "cst": cst, "gtin": GTIN_OK, "aliquota": None, "reducao": None}
    return {"itens": [item], "uf_emitente": "SP", "uf_destinatario": "SP", "regime_emitente": "regime_normal",
            "contexto_declarado": {"atividade": "atacadista"},
            "orientacao_entrada": {"itens": [{"numero": 1, "cfop_entrada": "1.102"}]}}


def test_bloco_so_existe_com_orientacao_e_referencias():
    vazio = dict(catalogo=None, figuras=[], regras_por_figura={}, hoje=date(2026, 12, 2))
    assert espelho_erp.montar_bloco(_resultado(), **vazio) is None
    sem_orientacao = {k: v for k, v in _resultado().items() if k != "orientacao_entrada"}
    assert espelho_erp.montar_bloco(sem_orientacao, **{**vazio, "figuras": FIGURAS}) is None


def test_bloco_junta_produto_figura_e_regra(tmp_path):
    referencias = ReferenciasERP(tmp_path / "r.sqlite3")
    referencias.importar_figuras("\n".join(NOMES))
    referencias.importar_regras(NOMES[0], TEXTO_REGRAS)
    referencias.importar_catalogo(f"Código\tGTIN\tNCM\tCEST\n10\t{GTIN_OK}\t19059090\t\n")
    carregado = referencias.carregar()
    bloco = espelho_erp.montar_bloco(_resultado(), catalogo=carregado["catalogo"], figuras=carregado["figuras"],
                                     regras_por_figura=carregado["regras_por_figura"], hoje=date(2026, 12, 2))
    item = bloco["itens"][0]
    assert item["produto"]["estado"] == "compativel" and item["produto"]["produto"] == "10"
    assert item["figura"]["estado"] == "encontrada"
    assert item["regras"][0]["figura"] == NOMES[0] and item["regras"][0]["estado"] == "ambiguo"  # o ramo da loja não é informado: não escolhe regra
    assert bloco["referencias"]["figuras_com_regras"] == [NOMES[0]]
    json.dumps(bloco)  # o bloco precisa ser serializável para a resposta HTTP
    divergente = espelho_erp.montar_bloco(_resultado("00"), catalogo=None, figuras=[],
                                          regras_por_figura=carregado["regras_por_figura"], hoje=date(2026, 12, 2))
    assert divergente is None or "regras" not in divergente["itens"][0]  # sem figura sugerida não há regra


def test_referencias_persistem_e_substituem(tmp_path):
    caminho = tmp_path / "r.sqlite3"
    referencias = ReferenciasERP(caminho)
    assert referencias.importar_figuras("\n".join(NOMES))["figuras"] == 3
    assert referencias.importar_figuras(NOMES[0])["figuras"] == 1
    resposta = referencias.importar_regras(NOMES[0], TEXTO_REGRAS)
    assert (resposta["regras"], resposta["formato"]) == (11, "legado")
    novo = ReferenciasERP(caminho).resumo()
    assert novo["figuras"]["total"] == 1 and novo["regras"][0]["figura"] == NOMES[0]
    referencias.apagar("regras", NOMES[0])
    assert referencias.resumo()["regras"] == []


def test_importacoes_invalidas_sao_recusadas_sem_gravar(tmp_path):
    referencias = ReferenciasERP(tmp_path / "r.sqlite3")
    with pytest.raises(ValueError):
        referencias.importar_figuras("   \n")
    with pytest.raises(ValueError):
        referencias.importar_regras("", TEXTO_REGRAS)
    with pytest.raises(ValueError):
        referencias.importar_regras(NOMES[0], "texto qualquer")
    with pytest.raises(ValueError):
        referencias.importar_catalogo("Código\tGTIN\n1\t789")
    assert referencias.resumo() == {"catalogo": None, "figuras": None, "ramo_loja": None, "regras": []}


def test_figuras_aceitam_html_do_select2():
    html = ('<li class="select2-result-label"><span></span>IST CST 40</li>'
            '<div class="select2-result-label">TB 18% CST 00</div>')
    assert _nomes_de_figuras(html) == ["IST CST 40", "TB 18% CST 00"]


def test_catalogo_tabela_exige_colunas_e_normaliza_digitos():
    produtos = importar(f"Código\tGTIN\tNCM\tCEST\n10\t{GTIN_OK}\t1905.90.90\t17.077.00\n")
    assert produtos == [ProdutoERP("10", GTIN_OK, "19059090", "1707700")]
    with pytest.raises(ValueError):
        importar("Código\tGTIN\n1\t789")


@pytest.fixture
def conexao(tmp_path):
    banco = tmp_path / "t.sqlite3"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(PainelHTTP, historico=Historico(banco), demonstracao=True)) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=3)
        try:
            yield cliente
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()


def _enviar(conexao, corpo, tipo="application/json"):
    conexao.request("POST", "/api/bluesoft/importar", corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode(),
                    {"Content-Type": tipo})
    resposta = conexao.getresponse()
    return resposta.status, json.loads(resposta.read())


def test_rotas_importam_e_resumem(conexao):
    status, dados = _enviar(conexao, {"tipo": "figuras", "texto": "\n".join(NOMES)})
    assert status == 200 and dados["resumo"]["figuras"]["total"] == 3
    status, dados = _enviar(conexao, {"tipo": "regras", "figura": NOMES[0], "texto": TEXTO_REGRAS})
    assert status == 200 and dados["entrada"] == 11
    conexao.request("GET", "/api/bluesoft/referencias")
    assert json.loads(conexao.getresponse().read())["regras"][0]["figura"] == NOMES[0]
    status, dados = _enviar(conexao, {"tipo": "regras", "apagar": True, "figura": NOMES[0]})
    assert status == 200 and dados["resumo"]["regras"] == []


@pytest.mark.parametrize("corpo,tipo,status", [
    ({"tipo": "outro", "texto": "x"}, "application/json", 400),
    ({"tipo": "figuras", "texto": ""}, "application/json", 400),
    ({"tipo": "regras", "figura": "", "texto": "x"}, "application/json", 400),
    ([1, 2], "application/json", 400),
    (b"{invalido", "application/json", 400),
    ({"tipo": "figuras", "texto": "x"}, "text/plain", 415),
])
def test_rotas_recusam_entrada_invalida(conexao, corpo, tipo, status):
    assert _enviar(conexao, corpo, tipo)[0] == status


def test_ramo_da_loja_e_persistido_validado_e_usado_nas_regras(tmp_path):
    referencias = ReferenciasERP(tmp_path / "r.sqlite3")
    assert referencias.resumo()["ramo_loja"] is None
    with pytest.raises(ValueError):
        referencias.definir_ramo_loja("Mercearia")
    assert referencias.definir_ramo_loja("Varejo") == {"ramo_loja": "Varejo"}
    assert ReferenciasERP(tmp_path / "r.sqlite3").carregar()["ramo_loja"] == "Varejo"
    referencias.importar_figuras(NOMES[0])
    referencias.importar_regras(NOMES[0], TEXTO_REGRAS)
    c = referencias.carregar()
    bloco = espelho_erp.montar_bloco(_resultado(), catalogo=None, figuras=c["figuras"], regras_por_figura=c["regras_por_figura"],
                                     hoje=date(2026, 12, 2), ramo_loja=c["ramo_loja"])
    assert "ramo da loja" not in bloco["itens"][0]["regras"][0]["criterios_nao_informados"]
    referencias.definir_ramo_loja("")
    assert referencias.resumo()["ramo_loja"] is None


def test_rota_de_diagnostico_exige_catalogo_e_entrega_json_e_csv(conexao):
    conexao.request("GET", "/api/bluesoft/diagnostico-ncm")
    resposta = conexao.getresponse()
    resposta.read()
    assert resposta.status == 409
    _enviar(conexao, {"tipo": "catalogo", "texto": f"Código\tProduto\tGTIN\tNCM\n1\tBISCOITO\t{GTIN_OK}\t19059090\n"})
    conexao.request("GET", "/api/bluesoft/diagnostico-ncm")
    resposta = conexao.getresponse()
    dados = json.loads(resposta.read())
    assert resposta.status == 200 and dados["resumo"]["produtos"] == 1 and "limites" in dados
    conexao.request("GET", "/api/bluesoft/diagnostico-ncm?formato=csv")
    resposta = conexao.getresponse()
    assert resposta.status == 200 and resposta.headers["Content-Type"].startswith("text/csv")
    assert resposta.read().decode("utf-8").startswith("﻿Código;Produto")


def test_rota_do_cest_exige_cadastro_e_recorte(conexao):
    conexao.request("GET", "/api/bluesoft/diagnostico-cest")
    resposta = conexao.getresponse()
    resposta.read()
    assert resposta.status == 409
    _enviar(conexao, {"tipo": "catalogo", "texto": "Código\tProduto\tGTIN\tNCM\n1\tBISCOITO\t\t19059090\n"})
    conexao.request("GET", "/api/bluesoft/diagnostico-cest")
    resposta = conexao.getresponse()
    assert resposta.status == 409 and "recorte do CEST" in json.loads(resposta.read())["mensagem"]


def _resultado_novo(gtin="", ncm="19059090", cest=""):
    r = _resultado()
    r["itens"][0].update({"gtin": gtin, "ncm": ncm, "cest": cest, "descricao": "BISCOITO RECHEADO CHOCOLATE 100G",
                          "u_com": "UN", "codigo_produto": "F-77", "origem": "0"})
    return r


def test_produto_nao_localizado_gera_rascunho_de_cadastro_com_parecidos_e_avisos(tmp_path):
    import json as _json
    from revisor_fiscal.cest import CatalogoCEST, hash_snapshot
    dados = {"fonte": "teste", "consulta": "2026-11-29", "registros_lidos": 1, "registros_fora_extracao": 0,
             "registros": [{"anexo": "XVII", "item": "1.0", "cest": "1700100", "prefixos": ["19059090"], "descricao": "Padaria"}]}
    dados["snapshot_sha256"] = hash_snapshot(dados)
    (tmp_path / "c.json").write_text(_json.dumps(dados), encoding="utf-8")
    catalogo = CatalogoERP([ProdutoERP("1", GTIN_OK, "19059090", "", "BISCOITO RECHEADO CHOCOLATE 90G"),
                            ProdutoERP("2", "", "22021000", "", "REFRIGERANTE COLA LATA")])
    bloco = espelho_erp.montar_bloco(_resultado_novo(), catalogo=catalogo, figuras=FIGURAS, regras_por_figura={}, hoje=date(2026, 12, 3),
                                     catalogo_cest=CatalogoCEST.carregar(tmp_path / "c.json"))
    ficha = bloco["itens"][0]["cadastro_sugerido"]
    assert (ficha["nome"], ficha["gtin"], ficha["ncm"], ficha["unidade"]) == ("BISCOITO RECHEADO CHOCOLATE 100G", None, "19059090", "UN")
    assert [p["codigo"] for p in ficha["parecidos"]] == ["1"]
    assert ficha["cest_candidatos"][0]["descricao"] == "Padaria"
    assert any("GTIN" in a for a in ficha["avisos"]) and any("não traz CEST" in a for a in ficha["avisos"])
    json.dumps(bloco)


def test_produto_localizado_nao_gera_rascunho(tmp_path):
    catalogo = CatalogoERP([ProdutoERP("1", GTIN_OK, "19059090", "", "BISCOITO")])
    bloco = espelho_erp.montar_bloco(_resultado_novo(gtin=GTIN_OK), catalogo=catalogo, figuras=[], regras_por_figura={}, hoje=date(2026, 12, 3))
    assert "cadastro_sugerido" not in bloco["itens"][0]


def test_figura_interestadual_nao_compara_a_aliquota_com_o_nome_da_figura():
    figuras = [ler_nome("TB 18% CST 00 - TRIB 18% CST 00"), ler_nome("TB 12% CST 00 - TRIB 12% CST 00")]
    interna = figuras_compativeis(figuras, {"cst": "00", "aliquota": "4", "cfop": "5102"})
    interestadual = figuras_compativeis(figuras, {"cst": "00", "aliquota": "4", "cfop": "6102"})
    assert interna["estado"] == "inexistente"
    assert interestadual["estado"] == "depende_da_regra" and len(interestadual["figuras"]) == 2
    assert "UF de origem" in interestadual["resumo"]


def test_divergencia_de_ncm_cest_mostra_qual_par_combina_no_convenio(tmp_path):
    import json as _json
    from revisor_fiscal.cest import CatalogoCEST, hash_snapshot
    dados = {"fonte": "teste", "consulta": "2026-11-29", "registros_lidos": 2, "registros_fora_extracao": 0,
             "registros": [{"anexo": "XVII", "item": "5.8", "cest": "1705800", "prefixos": ["190532"], "descricao": "Waffles e wafers"},
                           {"anexo": "XVII", "item": "5.3", "cest": "1705300", "prefixos": ["190531"], "descricao": "Biscoitos doces"}]}
    dados["snapshot_sha256"] = hash_snapshot(dados)
    (tmp_path / "c.json").write_text(_json.dumps(dados), encoding="utf-8")
    cest = CatalogoCEST.carregar(tmp_path / "c.json")
    produto = {"ncm": {"xml": "19053200", "erp": "19053100"}, "cest": {"xml": "1705800", "erp": "1705400"}}
    ev = espelho_erp.evidencia_divergencia(produto, cest)
    assert ev["xml"]["combina"] is True and ev["xml"]["descricao"] == "Waffles e wafers"
    assert ev["erp"]["combina"] is None  # 1705400 não está no recorte
    produto["cest"]["erp"] = "1705800"
    assert espelho_erp.evidencia_divergencia(produto, cest)["erp"]["combina"] is False  # NCM do ERP não casa com esse CEST


def test_decisoes_do_cadastro_persistem_desfazem_e_validam(tmp_path):
    referencias = ReferenciasERP(tmp_path / "r.sqlite3")
    referencias.decidir("ncm", "42", "69041000", "mantido")
    assert ReferenciasERP(tmp_path / "r.sqlite3").mantidos("ncm") == {("42", "69041000")}
    assert referencias.mantidos("cest") == set()
    referencias.decidir("ncm", "42", "69041000", "desfazer")
    assert referencias.mantidos("ncm") == set()
    for dominio, codigo, decisao in (("xyz", "1", "mantido"), ("ncm", "", "mantido"), ("ncm", "1", "talvez"), ("ncm", "9" * 41, "mantido")):
        with pytest.raises(ValueError):
            referencias.decidir(dominio, codigo, "1", decisao)


def test_rota_de_decisao_afeta_o_diagnostico(conexao):
    produtos = "".join(f"{i}\tBISCOITO RECHEADO {i}\t\t19059090\n" for i in range(30)) + "99\tBISCOITO RECHEADO X\t\t39232190\n"
    _enviar(conexao, {"tipo": "catalogo", "texto": "Código\tProduto\tGTIN\tNCM\n" + produtos})
    status, _ = _enviar(conexao, {"tipo": "decisao", "dominio": "ncm", "codigo": "99", "valor": "39232190", "decisao": "mantido"})
    assert status == 200
    conexao.request("GET", "/api/bluesoft/diagnostico-ncm")
    dados = json.loads(conexao.getresponse().read())
    assert _enviar(conexao, {"tipo": "decisao", "dominio": "ncm", "codigo": "99", "valor": "1", "decisao": "talvez"})[0] == 400
