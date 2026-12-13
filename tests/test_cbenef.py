import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.cbenef import carregar_edicoes
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

RAIZ = Path(__file__).resolve().parents[1]


def test_revisao_real_usa_planilha_oficial_sem_parecer_simulado():
    edicoes = carregar_edicoes(RAIZ / "cbenef-sp-20260901.json")
    assert len(edicoes[0].codigos) == 315
    assert all(beneficio.descricao_abreviada for beneficio in edicoes[0].codigos.values())
    assert edicoes[0].codigos["SP020390"].descricao_abreviada == "Redução da BC · PRODUTOS ALIMENTÍCIOS"
    assert edicoes[0].codigos["SP020030"].csts == {"20", "70"}
    nota = ler_nfe(RAIZ / "exemplo.xml")
    resultado = revisar(
        nota, Regime.LUCRO_PRESUMIDO, Regime.SIMPLES_NACIONAL,
        edicoes_cbenef=edicoes, demonstracao=False,
    )
    assert resultado.tabela_cbenef["versao"] == "20260901"
    assert resultado.parecer is None
    assert resultado.itens[0]["dispositivo_cbenef"]
    assert resultado.itens[0]["descricao_cbenef"] == "Redução da BC · CESTA BÁSICA"
    assert not any("CFOP de ST" in erro for erro in resultado.erros)
    anterior = revisar(
        replace(nota, emissao=date(2026, 8, 31)), Regime.LUCRO_PRESUMIDO, Regime.SIMPLES_NACIONAL,
        edicoes_cbenef=edicoes, demonstracao=False,
    )
    assert anterior.tabela_cbenef is None
    assert any("Nenhuma edição" in aviso for aviso in anterior.avisos_cobertura)


def test_revisao_usa_edicao_da_data_e_expoe_dispositivo() -> None:
    edicoes = carregar_edicoes(RAIZ / "exemplo-cbenef.json")
    nota = ler_nfe(RAIZ / "exemplo.xml")
    nota = replace(nota, itens=(replace(nota.itens[0], cbenef="SP040200"),))
    regimes = (Regime.LUCRO_PRESUMIDO, Regime.SIMPLES_NACIONAL)
    atual = revisar(nota, *regimes, edicoes_cbenef=edicoes, demonstracao=True)
    assert atual.tabela_cbenef["inicio"] == "2026-09-01"
    assert atual.itens[0]["dispositivo_cbenef"] == "Decreto 62.647/2017"
    assert "descricao_cbenef" not in atual.itens[0]
    assert any("incompatível com CST 20" in erro for erro in atual.erros)
    anterior = revisar(replace(nota, emissao=date(2026, 8, 31)), *regimes, edicoes_cbenef=edicoes, demonstracao=True)
    assert anterior.tabela_cbenef is None
    assert not anterior.erros
    assert any("Nenhuma edição" in aviso for aviso in anterior.avisos_cobertura)


def test_rejeita_edicoes_sobrepostas(tmp_path: Path) -> None:
    arquivo = tmp_path / "catalogo.json"
    registros = json.loads((RAIZ / "exemplo-cbenef.json").read_text(encoding="utf-8"))
    arquivo.write_text(json.dumps(registros + registros), encoding="utf-8")
    with pytest.raises(ValueError, match="sobrepostos"):
        carregar_edicoes(arquivo)
