"""A28: procedência, versão e vigência de cada catálogo legislativo local, conferidas por um manifesto."""
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]

try:
    from revisor_fiscal.fontes import (CAMINHO_MANIFESTO, carregar_manifesto, catalogos_nao_listados,
                                       registrar, verificar_fontes)
except ImportError:  # RED: módulo ainda não existe
    CAMINHO_MANIFESTO = RAIZ / "fontes-manifesto.json"

    def _ausente(*a, **k):
        raise AssertionError("revisor_fiscal.fontes ausente")
    carregar_manifesto = catalogos_nao_listados = registrar = verificar_fontes = _ausente


def _entrada(**campos):
    base = {"arquivo": "tabela.json", "url": "https://legislacao.fazenda.sp.gov.br/Paginas/x.aspx",
            "consultado_em": "2026-12-01", "sha256": None, "versao": "1",
            "vigencia": {"inicio": "2026-01-01", "fim": "2026-12-31"}, "validade_dias": 90, "oficial": True,
            "atualizador": "manual"}
    base.update(campos)
    return base


@pytest.fixture
def raiz(tmp_path):
    (tmp_path / "tabela.json").write_text('{"a": 1}', encoding="utf-8")
    return tmp_path


def _manifesto(raiz, **campos):
    entrada = _entrada(**campos)
    if entrada["sha256"] is None and (raiz / entrada["arquivo"]).exists():
        entrada["sha256"] = hashlib.sha256((raiz / entrada["arquivo"]).read_bytes()).hexdigest()
    return {"fontes": [entrada]}


def test_fonte_em_dia_nao_gera_aviso(raiz):
    assert verificar_fontes(_manifesto(raiz), raiz, date(2026, 12, 1), date(2026, 12, 10)) == []


def test_hash_divergente_gera_aviso(raiz):
    manifesto = _manifesto(raiz)
    (raiz / "tabela.json").write_text('{"a": 2}', encoding="utf-8")
    assert any("hash divergente" in a for a in verificar_fontes(manifesto, raiz, None, date(2026, 12, 10)))


def test_arquivo_ausente_gera_aviso(raiz):
    avisos = verificar_fontes(_manifesto(raiz, arquivo="sumiu.json", sha256="0" * 64), raiz, None, date(2026, 12, 10))
    assert any("ausente" in a for a in avisos)


def test_consulta_velha_gera_aviso_so_depois_da_validade(raiz):
    hoje = date(2026, 12, 1) + timedelta(days=90)
    assert verificar_fontes(_manifesto(raiz), raiz, None, hoje) == []
    assert any("consulta" in a for a in verificar_fontes(_manifesto(raiz), raiz, None, hoje + timedelta(days=1)))


def test_consulta_no_futuro_e_sem_data_geram_aviso(raiz):
    assert any("futuro" in a for a in verificar_fontes(_manifesto(raiz, consultado_em="2027-01-01"), raiz, None,
                                                        date(2026, 12, 10)))
    assert any("sem data de consulta" in a for a in verificar_fontes(_manifesto(raiz, consultado_em=None), raiz, None,
                                                                      date(2026, 12, 10)))


@pytest.mark.parametrize("emissao,avisa", [(date(2026, 12, 31), False), (date(2027, 1, 1), True),
                                           (date(2025, 12, 31), True)])
def test_vigencia_que_nao_cobre_a_emissao(raiz, emissao, avisa):
    avisos = verificar_fontes(_manifesto(raiz, consultado_em="2026-12-01"), raiz, emissao, date(2026, 12, 10))
    assert any("vigência" in a for a in avisos) is avisa


def test_fim_aberto_exige_consulta_posterior_a_emissao(raiz):
    manifesto = _manifesto(raiz, vigencia={"inicio": "2026-01-01", "fim": None})
    assert verificar_fontes(manifesto, raiz, date(2026, 11, 30), date(2026, 12, 10)) == []
    assert any("consulta anterior à emissão" in a for a in verificar_fontes(manifesto, raiz, date(2026, 12, 5),
                                                                             date(2026, 12, 10)))


def test_fonte_nao_oficial_e_marcada(raiz):
    avisos = verificar_fontes(_manifesto(raiz, oficial=False, url="https://www.legisweb.com.br/x"), raiz, None,
                              date(2026, 12, 10))
    assert any("não oficial" in a for a in avisos)


def test_verificar_fontes_e_puro(raiz):
    lidos = []

    def ler(caminho):
        lidos.append(caminho)
        return Path(caminho).read_bytes()
    manifesto = _manifesto(raiz)
    copia = json.loads(json.dumps(manifesto))
    assert verificar_fontes(manifesto, raiz, None, date(2026, 12, 10), ler=ler) == \
        verificar_fontes(manifesto, raiz, None, date(2026, 12, 10), ler=ler)
    assert manifesto == copia and lidos == [raiz / "tabela.json"] * 2


def test_registrar_atualiza_hash_e_guarda_o_anterior(raiz):
    manifesto = _manifesto(raiz)
    antigo = manifesto["fontes"][0]["sha256"]
    (raiz / "tabela.json").write_text('{"a": 3}', encoding="utf-8")
    novo = registrar(manifesto, raiz, "tabela.json", consultado_em="2026-12-15")
    entrada = novo["fontes"][0]
    assert entrada["sha256"] != antigo and entrada["sha256_anterior"] == antigo
    assert entrada["consultado_em"] == "2026-12-15" and manifesto["fontes"][0]["sha256"] == antigo
    assert verificar_fontes(novo, raiz, None, date(2026, 12, 16)) == []


def test_manifesto_do_repositorio_cobre_todos_os_catalogos_e_os_hashes_conferem():
    manifesto = carregar_manifesto(CAMINHO_MANIFESTO)
    assert catalogos_nao_listados(manifesto, RAIZ) == []
    avisos = verificar_fontes(manifesto, RAIZ, None, date(2026, 12, 19))
    assert not [a for a in avisos if "hash divergente" in a or "ausente" in a]
