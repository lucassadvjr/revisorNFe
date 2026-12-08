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
    geral["geral"] = False  # a mesma fonte, se fosse específica, sustentaria a conclusão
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
