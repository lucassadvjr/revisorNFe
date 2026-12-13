"""Parâmetros do parecer, fundamentação geral e pesquisa web em domínios oficiais."""
import json
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal import llm_analyzer, parametros, pesquisa_web
from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.lotes_parecer import gerar_por_grupos
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

RAIZ = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "predbc_invertido.xml"


@pytest.fixture(autouse=True)
def arquivo_parametros(tmp_path, monkeypatch):
    monkeypatch.setattr(parametros, "caminho", tmp_path / "parametros-parecer.json")


def _dados(tmp_path, *, com_base=True):
    from dataclasses import asdict
    nota = ler_nfe(FIXTURE)
    dados = asdict(revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30)))
    dados.update(emissao="2026-11-24", uf_emitente="SP", modo_analise="real")
    if com_base:
        base = BaseLegal(tmp_path / "base.sqlite3")
        base.importar(RAIZ / "exemplo-base-legal.json")
        dados["fontes_legais"] = base.buscar(nota)
    return dados


def test_parametros_validados_salvos_e_assinados():
    assert parametros.carregar()["pesquisa_web"] is False
    salvo = parametros.salvar({"instrucoes": "  Priorize o Anexo II.  ", "pesquisa_web": True,
                               "dominios_oficiais": ["Fazenda.SP.gov.br", "fazenda.sp.gov.br"]})
    assert salvo["instrucoes"] == "Priorize o Anexo II." and salvo["dominios_oficiais"] == ["fazenda.sp.gov.br"]
    assert parametros.carregar()["pesquisa_web"] is True
    assert parametros.assinatura(salvo) != parametros.assinatura(parametros.PADRAO)
    for invalido in ({"instrucoes": "x" * 4001}, {"pesquisa_web": "sim"}, {"dominios_oficiais": ["não é domínio"]}, []):
        with pytest.raises(ValueError):
            parametros.validar(invalido)


def test_dominio_oficial_aceita_subdominio_e_recusa_imitacao():
    dominios = ["fazenda.sp.gov.br", "planalto.gov.br"]
    assert parametros.dominio_oficial("legislacao.fazenda.sp.gov.br", dominios)
    assert not parametros.dominio_oficial("fazenda.sp.gov.br.exemplo.com", dominios)
    assert not parametros.dominio_oficial("blogfazenda.sp.gov.br", dominios)


def test_fundamentacao_geral_vinculada_a_todos_os_itens(tmp_path):
    fontes = {f["codigo"]: f for f in _dados(tmp_path)["fontes_legais"]}
    assert fontes["geral-ricms-sp-aliquotas"]["geral"] is True and fontes["geral-ricms-sp-aliquotas"]["itens"] == [1, 2, 3]
    assert fontes["sp-ricms-an2-art3-cesta-2026"]["geral"] is False


def test_fonte_geral_nao_sustenta_conclusao_de_cest():
    alerta = "CEST não informado. Há registros candidatos para este NCM: 1707900."
    geral = {"codigo": "geral-ricms-sp-aliquotas", "itens": [3], "geral": True}
    dados = {"itens": [{"numero": 3, "cobertura": {"CEST": "referências candidatas"}}], "fontes_legais": [geral],
             "alertas": [f"Item 3: {alerta}"]}
    fundamento = {"item": 3, "regra": "CEST", "conclusao": "CEST 1707900 aplicável.", "fontes": [geral["codigo"]],
                  "evidencia": "", "criterio": "", "apontamentos": ["alertas-1"]}
    resposta = {"parecer": "x", "fontes_citadas": [geral["codigo"]], "fundamentos": [fundamento]}
    texto, _ = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert "inconclusivo" in texto
    geral.update(geral=False, regra="NCM_CEST", ncm="21069090")
    dados["itens"][0]["ncm"] = "21069090"
    texto, _ = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert "aplicável" in texto and "inconclusivo" not in texto


def test_perguntas_so_para_itens_sem_fonte_especifica(tmp_path):
    com_base = pesquisa_web.perguntas(_dados(tmp_path))
    assert com_base == []  # o art. 3º (SP020030) já é fonte específica dos três itens
    sem_base = pesquisa_web.perguntas(_dados(tmp_path, com_base=False))
    assert 1 <= len(sem_base) <= pesquisa_web.MAX_PERGUNTAS
    assert "NCM 07" in sem_base[0]["pergunta"] and "fontes oficiais" in sem_base[0]["pergunta"]


def test_pesquisa_aceita_so_dominio_oficial_e_registra_descartes(tmp_path):
    dados = _dados(tmp_path, com_base=False)
    redirecionamentos = {"https://busca/1": "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx",
                         "https://busca/2": "https://blog.exemplo.com/cesta-basica"}

    def buscar(pergunta):
        return "Art. 3º do Anexo II do RICMS/SP.", [{"uri": "https://busca/1", "titulo": "fazenda.sp.gov.br"},
                                                    {"uri": "https://busca/2", "titulo": "exemplo.com"}]

    registro = pesquisa_web.pesquisar(dados, buscar, resolver=redirecionamentos.get, hoje=date(2026, 12, 5))
    web = [f for f in dados["fontes_legais"] if f["origem"] == "pesquisa_web"]
    assert [f["url"] for f in web] == ["https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx"]
    assert web[0]["resumo"].startswith("Resumo da pesquisa (gerado por IA") and web[0]["geral"] is False
    assert registro["fontes_descartadas"] >= 1 and registro["consultado_em"] == "2026-12-05"


def test_complemento_reusa_apenas_contexto_e_versao_compativeis(monkeypatch):
    monkeypatch.setattr(pesquisa_web, "_CACHE", pesquisa_web.OrderedDict())
    chamadas = []
    fonte = "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18"

    def buscar(pergunta):
        chamadas.append(pergunta)
        if "Pesquisa complementar" not in pergunta:
            return pesquisa_web.MARCADOR_LACUNA, []
        return "Fonte candidata. Conferir descrição e vigência.", [{"uri": fonte}]

    def consultar(data="2026-05-01", cnae="1020101"):
        dados = {"emissao": data, "uf_emitente": "SP", "uf_destinatario": "SP", "finalidade_compra": "revenda",
                 "contexto_declarado": {"cnae": cnae, "atividade": "fabricante"},
                 "itens": [{"numero": 1, "ncm": "03043100", "descricao": "Filé de pescado resfriado", "cfop": "5101"}],
                 "achados": [{"item": 1, "regra": "NCM_CEST", "severidade": "alerta"}]}
        return pesquisa_web.pesquisar(dados, buscar, resolver=str, identidade_cache=("gemini", "teste"))

    primeiro = consultar()
    assert primeiro["metricas"]["chamadas"] == 2
    assert primeiro["perguntas"][0]["fontes_oficiais"] == [fonte]
    assert "CNAE principal declarado: 1020101" in chamadas[0]
    assert "Distinga o CEST exigível da incidência de ICMS-ST" in chamadas[0]
    assert consultar()["metricas"]["reusos_cache"] == 1
    assert consultar("2025-03-01")["metricas"]["chamadas"] == 2
    assert consultar(cnae="1020102")["metricas"]["chamadas"] == 2
    monkeypatch.setattr(pesquisa_web, "VERSAO_CACHE", "versao-teste")
    assert consultar()["metricas"]["chamadas"] == 2


def test_pesquisa_sem_fonte_positiva_mantem_lacuna_sem_cache(tmp_path):
    def buscar(_):
        return "Nenhuma página foi retornada.", []

    for _ in range(2):
        dados = _dados(tmp_path, com_base=False)
        registro = pesquisa_web.pesquisar(dados, buscar, resolver=str, identidade_cache=("gemini", "teste-lacuna"))
        assert registro["metricas"]["reusos_cache"] == 0
        assert 0 < registro["metricas"]["complementos"] <= pesquisa_web.MAX_COMPLEMENTOS
        assert all(p["estado_cobertura"] == "cobertura_insuficiente" for p in registro["perguntas"])
        assert not dados.get("fontes_legais")


def test_falha_na_pesquisa_nao_interrompe(tmp_path):
    dados = _dados(tmp_path, com_base=False)

    def falhar(pergunta):
        raise llm_analyzer.ParecerIndisponivel("A pesquisa web do Gemini está indisponível.")

    registro = pesquisa_web.pesquisar(dados, falhar, resolver=str)
    assert all("erro" in p for p in registro["perguntas"]) and not dados.get("fontes_legais")


def test_parecer_registra_parametros_e_envia_instrucoes(tmp_path):
    parametros.salvar({"instrucoes": "Comente o crédito no pedido.", "pesquisa_web": True,
                       "dominios_oficiais": ["fazenda.sp.gov.br"]})
    dados = _dados(tmp_path, com_base=False)
    contextos, perguntas = [], []

    class Modelo:
        provedor, modelo = "gemini", "teste"

        def pesquisar(self, pergunta):
            perguntas.append(pergunta)
            return "Art. 3º.", [{"uri": "https://legislacao.fazenda.sp.gov.br/x", "titulo": "fazenda.sp.gov.br"}]

        def gerar_contextual(self, contexto):
            contextos.append(json.loads(llm_analyzer._preparar_contexto(contexto)))
            return "Parecer do grupo.", []

    import revisor_fiscal.pesquisa_web as modulo
    original = modulo.url_final
    modulo.url_final = lambda uri, abrir=None: uri
    try:
        gerar_por_grupos(dados, Modelo(), lambda: None, concorrencia=1)
    finally:
        modulo.url_final = original
    assert perguntas and contextos[0]["instrucoes_revisor"] == "Comente o crédito no pedido."
    assert any(f["origem"] == "pesquisa_web" for f in contextos[0]["fontes_legais"])
    registro = dados["parametros_parecer"]
    assert registro["parametros_revisor"]["pesquisa_web"] is True and len(registro["sha256"]) == 64
    assert registro["sha256_parametros_revisor"] == parametros.assinatura(parametros.carregar())


def test_pesquisa_st_mg_usa_rota_e_independe_de_fonte_de_beneficio():
    dados = {
        "uf_emitente": "SP", "uf_destinatario": "MG", "emissao": "2026-11-24",
        "finalidade_compra": "revenda",
        "itens": [{"numero": 1, "descricao": "Alimento A", "ncm": "21069090", "cest": "1709500",
                   "cfop": "6102", "cst": "00"}],
        "achados": [{"item": 1, "regra": "MG_ST_ENTRADA", "severidade": "alerta"}],
        "fontes_legais": [{"codigo": "beneficio", "itens": [1], "geral": False}],
    }
    pergunta, = pesquisa_web.perguntas(dados)
    assert "SP → MG" in pergunta["pergunta"] and "2026-11-24" in pergunta["pergunta"]
    assert "Anexo VII" in pergunta["pergunta"] and "acordo aplicável" in pergunta["pergunta"]
    assert "revenda" in pergunta["pergunta"] and "SEF/MG" in pergunta["pergunta"]


def test_contexto_vincula_estado_da_busca_aos_itens_do_grupo():
    dados = {"itens": [{"numero": 2}], "estado_pesquisa_fiscal": "pesquisa registrada",
             "pesquisa_web": {"perguntas": [{"itens": [1], "fontes_oficiais": ["url"]},
                                          {"itens": [1, 2], "erro": "erro de conexão"}]}}
    contexto = json.loads(llm_analyzer._preparar_contexto(dados))
    assert contexto["pesquisa_executada"] == [{"itens": [2], "resultado": "falhou"}]
    assert "## Pesquisa fiscal para o parecer" in llm_analyzer.INSTRUCOES
    assert pesquisa_web.INSTRUCOES_PESQUISA in llm_analyzer.PARAMETROS_PARECER


def test_pagina_achada_na_web_sozinha_nao_confirma_cest():
    dados = {"itens": [{"numero": 1, "cobertura": {"CEST": "referências candidatas"}}],
             "fontes_legais": [{"codigo": "web", "itens": [1], "origem": "pesquisa_web", "geral": False}]}
    resposta = {"parecer": "Resumo", "fontes_citadas": ["web"], "fundamentos": [
        {"item": 1, "regra": "CEST", "conclusao": "CEST aplicável.", "fontes": ["web"]}
    ]}
    texto, _ = llm_analyzer._ler_parecer(json.dumps(resposta), dados)
    assert "Enquadramento fiscal inconclusivo" in texto
    assert "CEST aplicável" not in texto


def test_fonte_de_beneficio_nao_dispensar_consulta_de_cest():
    item = {"numero": 1, "ncm": "21069090", "cbenef": "SP020030"}
    fonte = {"codigo": "beneficio", "cbenef": "SP020030", "itens": [1]}
    dados = {"itens": [item], "fontes_legais": [fonte], "achados": [
        {"item": 1, "regra": regra, "severidade": "alerta"} for regra in ("CBENEF", "NCM_CEST")
    ]}
    assert [p["regra"] for p in pesquisa_web.perguntas(dados)] == ["NCM_CEST"]
    dados["fontes_legais"].append({"codigo": "cest", "regra": "NCM_CEST", "ncm": "21069090", "itens": [1]})
    assert pesquisa_web.perguntas(dados) == []


def test_fonte_importada_preserva_vinculo_da_regra(tmp_path):
    dados = _dados(tmp_path)
    fonte = next(f for f in dados["fontes_legais"] if f["codigo"] == "sp-ricms-an2-art3-cesta-2026")
    assert fonte["regra"] == "CESTA_ART3"
    assert fonte["cbenef"] == "SP020030"


def test_contexto_nao_envia_vinculo_web_de_outro_item():
    fonte = {"codigo": "web", "itens": [1, 2], "origem": "pesquisa_web",
             "vinculos_pesquisa": [{"regra": "NCM_CEST", "itens": [1]},
                                  {"regra": "MG_ST_ENTRADA", "itens": [1, 2]}]}
    contexto = json.loads(llm_analyzer._preparar_contexto({"itens": [{"numero": 2}], "fontes_legais": [fonte]}))
    assert contexto["fontes_legais"][0]["vinculos_pesquisa"] == [{"regra": "MG_ST_ENTRADA", "itens": [2]}]


def test_fonte_oficial_impertinente_nao_sustenta_a_resposta(monkeypatch):
    # Auditoria de 12/12/2026: a LC 123 (Simples) passou como fonte específica do enquadramento do pescado.
    monkeypatch.setattr(pesquisa_web, "_CACHE", pesquisa_web.OrderedDict())
    lc123 = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm"
    chamadas = []

    def buscar(pergunta):
        chamadas.append(pergunta)
        return "O art. 23 trata do crédito.", [{"uri": lc123}]

    dados = {"emissao": "2026-05-01", "uf_emitente": "SP", "uf_destinatario": "SP", "finalidade_compra": "revenda",
             "itens": [{"numero": 1, "ncm": "03043100", "descricao": "Filé de pescado resfriado", "cfop": "5101"}],
             "achados": [{"item": 1, "regra": "ICMS_PESCADO", "severidade": "alerta"}]}
    registro = pesquisa_web.pesquisar(dados, buscar, resolver=str, identidade_cache=("gemini", "pertinencia"))
    pergunta = registro["perguntas"][0]
    assert pergunta["estado_cobertura"] == "cobertura_insuficiente"
    assert pergunta["fontes_oficiais"] == [] and pergunta["fontes_impertinentes"] == [lc123]
    assert len(chamadas) == 2  # tentou o complemento em vez de aceitar a LC 123
    assert not dados.get("fontes_legais") and registro["metricas"]["reusos_cache"] == 0
    assert pesquisa_web.pertinente("https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18", "NCM_CEST")
    assert pesquisa_web.pertinente("https://www.fazenda.sp.gov.br/qualquer", "ICMS_PESCADO")  # norma desconhecida: candidata
    assert not pesquisa_web.pertinente(lc123, "CBENEF")


def test_cache_da_pesquisa_tem_versao_nova():
    assert pesquisa_web.VERSAO_CACHE != "pesquisa-fiscal-1"
