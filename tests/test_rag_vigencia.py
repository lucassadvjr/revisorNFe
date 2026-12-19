"""A02: o RAG não entrega redação posterior à emissão nem presume vigência de texto consolidado."""
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.rag.recuperador import RecuperadorLegislacao
from tests.test_rag import ClienteBusca, VetorizadorFalso, _nota

try:
    from revisor_fiscal.rag.vigencia import classificar_vigencia, datas_de_redacao
except ImportError:  # RED: módulo ainda não existe
    def classificar_vigencia(*a, **k):
        raise AssertionError("revisor_fiscal.rag.vigencia ausente")

    def datas_de_redacao(*a, **k):
        raise AssertionError("revisor_fiscal.rag.vigencia ausente")

RAIZ = Path(__file__).resolve().parents[1]
ART391 = ("Artigo 391 - Fica diferido o lançamento do imposto...\n"
          "(Redação do caput dada pelo Decreto Nº 70667 DE 03/06/2026)\n"
          "§ 2º - (Revogado pelo Decreto Nº 63886 DE 04/12/2018)\n")


def _payload(codigo="RICMS-SP-art391", texto=ART391, inicio="2000-12-01", fim=None, **extra):
    return {"codigo": codigo, "dispositivo": codigo, "url": "https://www.legisweb.com.br/legislacao/?id=166962",
            "texto": texto, "inicio": inicio, "fim": fim, "uf_destinatario": "SP", **extra}


def test_datas_de_redacao_lidas_das_anotacoes():
    assert datas_de_redacao(ART391) == [date(2018, 12, 4), date(2026, 6, 3)]


def test_redacao_posterior_a_emissao_fica_fora():
    estado, motivo = classificar_vigencia(_payload(), date(2026, 5, 1))
    assert estado == "fora" and "03/06/2026" in motivo


def test_redacao_anterior_a_emissao_sem_fim_confirmado_nao_e_presumida():
    estado, motivo = classificar_vigencia(_payload(), date(2026, 12, 1))
    assert estado == "nao_comprovada" and "não comprovada" in motivo


def test_fim_aberto_confirmado_pela_consulta_posterior_a_emissao_vale():
    estado, _ = classificar_vigencia(_payload(consultado_em="2026-12-15"), date(2026, 12, 1))
    assert estado == "vigente"


@pytest.mark.parametrize("payload", [_payload(inicio=None), _payload(inicio="data")])
def test_sem_inicio_valido_nao_e_vigente(payload):
    assert classificar_vigencia(payload, date(2026, 12, 1))[0] == "nao_comprovada"


@pytest.mark.parametrize("payload", [_payload(inicio="2027-01-01"), _payload(inicio="2020-01-01", fim="2025-12-31")])
def test_fora_do_intervalo_da_norma(payload):
    assert classificar_vigencia(payload, date(2026, 12, 1))[0] == "fora"


def test_art39_do_anexo_ii_fora_da_janela_carregada():
    texto = "Artigo 39 - Fica reduzida a base de cálculo...\n(Redação dada pelo Decreto Nº 69292 DE 03/01/2025)\n"
    estado, motivo = classificar_vigencia(_payload("RICMS-SP-AnexoII-art39-p1", texto), date(2027, 1, 2))
    assert estado == "fora" and "art39" in motivo


def test_recuperador_exclui_redacao_posterior_e_marca_nao_comprovada():
    def ponto(codigo, **kw):
        return {"id": codigo, "score": 0.9, "payload": _payload(codigo, **kw)}
    posterior = ponto("RICMS-SP-art391")
    antigo = ponto("RICMS-SP-art1", texto="Artigo 1 - Texto.\n(Redação dada pelo Decreto Nº 1 DE 01/01/2010)\n")
    cliente = ClienteBusca([[posterior, antigo]])
    fontes = RecuperadorLegislacao(cliente, VetorizadorFalso()).buscar(_nota(emissao=date(2026, 5, 1)))
    assert [f["codigo"] for f in fontes] == ["RICMS-SP-art1"]
    assert "não comprovada" in fontes[0]["aviso_vigencia"] and fontes[0]["resumo"].startswith("Vigência não comprovada")


def test_resumir_fontes_preserva_aviso_de_vigencia():
    from revisor_fiscal.llm_analyzer import _resumir_fontes
    contexto = {"fontes_legais": [{"codigo": "A", "titulo": "t", "url": "u", "dispositivo": "d", "itens": [1],
                                   "resumo": "x" * 500, "aviso_vigencia": "Vigência não comprovada."}]}
    _resumir_fontes(contexto)
    assert contexto["fontes_legais"][0]["aviso_vigencia"] == "Vigência não comprovada."


def test_validar_trecho_sem_inicio_levanta_value_error():
    from revisor_fiscal.rag.ingestao import Trecho, validar
    trecho = Trecho(codigo="X", dispositivo="X", url="https://x.gov.br", texto="t", inicio=None, fim=None,
                    uf_destinatario="SP")
    with pytest.raises(ValueError):
        validar(trecho)


def test_corpus_ricms_art391_tem_redacao_de_2026():
    """Garante que o caso do art. 391 reproduz o corpus real (redação de 03/06/2026)."""
    trechos = "".join(p.read_text(encoding="utf-8") for p in (RAIZ / "corpus" / "ricms-sp").glob("*.txt"))
    assert "Decreto Nº 70667 DE 03/06/2026" in trechos


# --- Autocrítica do Sprint 2: anotações com data fora da posição final e fronteiras ---
@pytest.mark.parametrize("anotacao", [
    "(Redação dada pelo Decreto 1, de 10/12/2030, DOE 11/12/2030)",
    "(Redação dada pelo inciso II (art. 1º) do Decreto 1, de 10/12/2030)",
    "(Redação dada pelo Decreto 1 de 10/12/2030 - efeitos)",
])
def test_anotacao_com_data_no_meio_tambem_conta(anotacao):
    from revisor_fiscal.rag.vigencia import datas_de_redacao
    assert date(2030, 12, 10) in datas_de_redacao("Art. 1º Texto. " + anotacao)


def test_corpus_toda_anotacao_datada_gera_data():
    import json
    import re
    from pathlib import Path
    from revisor_fiscal.rag.vigencia import datas_de_redacao
    chave = re.compile(r"\((?:[^()]{0,40}\b)?(?:reda[cç][aã]o|acrescentad|inclu[ií]d|renumerad|alterad|revogad)"
                       r"(?:[^()]|\([^()]{0,80}\)){0,300}?\d{2}/\d{2}/\d{4}", re.IGNORECASE)
    perdidas = []
    for arquivo in (Path(__file__).resolve().parents[1] / "corpus").rglob("*.json"):
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        for trecho in dados if isinstance(dados, list) else []:
            texto = str(trecho.get("texto") or "") if isinstance(trecho, dict) else ""
            if chave.search(texto) and not datas_de_redacao(texto):
                perdidas.append(trecho.get("codigo"))
    assert perdidas == []


def test_fronteiras_inclusivas_de_inicio_fim_e_redacao():
    from revisor_fiscal.rag.vigencia import classificar_vigencia
    dia = date(2026, 5, 1)
    base = {"codigo": "X", "inicio": "2026-05-01", "fim": "2026-05-01", "consultado_em": "2026-06-01",
            "texto": "Art. 1º Texto (Redação dada pelo Decreto 9, de 01/05/2026)."}
    assert classificar_vigencia(base, dia)[0] == "vigente"
