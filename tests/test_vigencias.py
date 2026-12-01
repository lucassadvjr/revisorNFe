from dataclasses import replace
from datetime import date

import pytest

from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.cesta import carga_xml, conferir_art39, conferir_cesta
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.vigencias import carregar_vigencias, vigencia_cobre

ITEM = Item(1, "CEBOLA PIC.", "07122000", None, "20", None, "SP020030", "5102", "18", "33.33")


def _nota(emissao: date) -> Nota:
    return Nota("55", "SP", "SP", True, emissao, "3", (ITEM,), "0")


@pytest.mark.parametrize("emissao,coberta", [
    (date(2026, 8, 31), False), (date(2026, 9, 1), True),
    (date(2026, 12, 31), True), (date(2027, 1, 1), False),
])
def test_janelas_do_recorte(emissao, coberta):
    assert vigencia_cobre("cesta_art3", emissao) is coberta
    assert vigencia_cobre("art39", emissao) is coberta


@pytest.mark.parametrize("emissao", [date(2026, 8, 31), date(2027, 1, 1), date(2027, 6, 1)])
def test_fora_da_janela_nunca_silencia(emissao):
    nota = _nota(emissao)
    # Com outro cBenef declarado e atividade atacadista, o art. 39 é deliberadamente dispensado.
    art39 = conferir_art39(nota, replace(ITEM, cbenef=None), Regime.LUCRO_REAL, Contexto(atividade="atacadista"))
    assert len(art39) == 1 and "Sem vigência carregada" in art39[0]
    cesta = conferir_cesta(nota, ITEM, Regime.LUCRO_REAL)
    assert cesta and "Sem vigência carregada" in cesta[0]


def test_dentro_da_janela_avalia_normalmente():
    art39 = conferir_art39(_nota(date(2026, 12, 31)), ITEM, Regime.LUCRO_REAL, Contexto())
    assert any("Hipótese SP020390" in m for m in art39)


@pytest.mark.parametrize(("emissao", "coberta"), [
    (date(2026, 12, 31), True),
    (date(2027, 1, 1), False),
    (date(2027, 6, 1), False),
])
def test_datas_de_virada_mantem_aviso_ou_avaliacao_explicita(emissao, coberta):
    nota = _nota(emissao)
    hipotese = conferir_art39(nota, replace(ITEM, cbenef=None), Regime.LUCRO_REAL,
                              Contexto(atividade="atacadista"))
    cesta = conferir_cesta(nota, ITEM, Regime.LUCRO_REAL)
    if coberta:
        assert any("Hipótese SP020390" in mensagem for mensagem in hipotese)
        assert not any("Sem vigência carregada" in mensagem for mensagem in (*hipotese, *cesta))
    else:
        assert any("Sem vigência carregada" in mensagem for mensagem in hipotese)
        assert any("Sem vigência carregada" in mensagem for mensagem in cesta)


def test_item_sem_inciso_nao_gera_alerta_de_vigencia():
    item = replace(ITEM, ncm="99999999")
    assert conferir_art39(_nota(date(2027, 1, 1)), item, Regime.LUCRO_REAL, Contexto()) == []


def test_arquivo_de_vigencias_invalido(tmp_path):
    arquivo = tmp_path / "v.json"
    arquivo.write_text('{"regras": {"x": {"inicio": "2026-02-01", "fim": "2026-01-01", "fonte": "https://a.b"}}}')
    with pytest.raises(ValueError, match="invertido"):
        carregar_vigencias(arquivo)
    arquivo.write_text('{"regras": {"x": {"inicio": "2026-01-01", "fonte": "http://a.b"}}}')
    with pytest.raises(ValueError, match="HTTPS"):
        carregar_vigencias(arquivo)


@pytest.mark.parametrize("cst,aliquota,reducao,esperado", [
    ("00", "12", None, "12.0000"),   # CST 00 não tem pRedBC
    ("00", "18", "0", "18.0000"),
    ("20", "18", "33.33", "12.0006"),
    ("20", "18", None, None),        # CST 20 sem pRedBC é inconclusivo
    ("70", "18", None, None),
    ("40", "12", None, None), ("41", None, None, None), ("60", "18", None, None),
])
def test_carga_xml(cst, aliquota, reducao, esperado):
    carga = carga_xml(replace(ITEM, cst=cst, aliquota=aliquota, reducao=reducao))
    assert (None if carga is None else f"{carga:.4f}") == esperado


def test_cst00_12_por_cento_coincide_com_art39():
    item = replace(ITEM, cst="00", aliquota="12", reducao=None, cbenef=None)
    mensagens = " ".join(conferir_art39(_nota(date(2026, 11, 24)), item, Regime.LUCRO_REAL, Contexto()))
    assert "coincide com 12%" in mensagens
    assert "dados insuficientes" not in mensagens

@pytest.mark.parametrize("hoje,codigo", [
    (date(2026, 11, 1), None),
    (date(2026, 11, 2), "VIGENCIA_A_VENCER"),
    (date(2026, 12, 31), "VIGENCIA_A_VENCER"),
    (date(2027, 1, 1), "VIGENCIA_VENCIDA"),
    (date(2027, 6, 1), "VIGENCIA_VENCIDA"),
])
def test_aviso_janela_local_no_resultado(hoje, codigo):
    from revisor_fiscal.reviewer import revisar

    resultado = revisar(_nota(date(2026, 12, 31)), Regime.NORMAL, Regime.LUCRO_REAL,
                        demonstracao=False, hoje=hoje)
    codigos = [a["codigo"] for a in resultado.achados if a["mensagem"].startswith("Janela local")]
    assert codigos == ([codigo] if codigo else [])  # as duas janelas coincidem e viram um aviso
