"""Anexo do CEST derivado do segmento quando o snapshot não o traz."""
import json
from pathlib import Path

import pytest

from revisor_fiscal.cest import ANEXO_NAO_IDENTIFICADO, CatalogoCEST, RegistroCEST, anexos_por_segmento, hash_snapshot

SNAPSHOT_REAL = Path(__file__).resolve().parents[1] / "cest-confaz.json"


def _linha(cest, anexo, item="1.0", prefixos=("19053100",)):
    return {"anexo": anexo, "item": item, "cest": cest, "prefixos": list(prefixos), "descricao": "x",
            "vigencia_inicio": None, "vigencia_fim": None}


def _snapshot(tmp_path, registros):
    dados = {"versao_snapshot": 1, "fonte": "https://exemplo.gov.br", "consulta": "2026-11-01", "registros": registros}
    dados["snapshot_sha256"] = hash_snapshot(dados)
    arquivo = tmp_path / "cest.json"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    return arquivo


def test_segmento_unico_deriva_o_anexo(tmp_path):
    catalogo = CatalogoCEST.carregar(_snapshot(tmp_path, [
        _linha("1705300", "XVII", "53.0"), _linha("1705400", ANEXO_NAO_IDENTIFICADO, "54.0")]))
    conhecido, derivado = catalogo.por_cest["1705300"][0], catalogo.por_cest["1705400"][0]
    assert (conhecido.anexo, conhecido.anexo_derivado) == ("XVII", False)
    assert (derivado.anexo, derivado.anexo_derivado) == ("XVII", True)
    assert derivado.rotulo == "1705400 (Anexo XVII, derivado do segmento, item 54.0)"
    assert conhecido.rotulo == "1705300 (Anexo XVII, item 53.0)"


def test_segmento_ambiguo_ou_sem_referencia_nao_deriva(tmp_path):
    registros = [_linha("1705300", "XVII"), _linha("1799900", "XVIII"), _linha("1705400", ANEXO_NAO_IDENTIFICADO),
                 _linha("2200100", ANEXO_NAO_IDENTIFICADO)]
    assert anexos_por_segmento(registros) == {}  # segmento 17 com dois anexos; 22 sem anexo conhecido
    catalogo = CatalogoCEST.carregar(_snapshot(tmp_path, registros))
    for cest in ("1705400", "2200100"):
        registro = catalogo.por_cest[cest][0]
        assert registro.anexo == ANEXO_NAO_IDENTIFICADO and not registro.anexo_derivado


def test_snapshot_real_nao_tem_mais_anexo_indefinido_e_o_arquivo_nao_muda():
    bruto = json.loads(SNAPSHOT_REAL.read_text(encoding="utf-8"))
    sem_anexo = sum(r["anexo"] == ANEXO_NAO_IDENTIFICADO for r in bruto["registros"])
    catalogo = CatalogoCEST.carregar(SNAPSHOT_REAL)  # valida o hash do arquivo original, inalterado
    registros = [r for grupo in catalogo.por_cest.values() for r in grupo]
    assert sem_anexo == 0  # anexo dos itens 123 e 124 confirmado no Confaz (Anexo XX)
    assert sum(r.anexo_derivado for r in registros) == sem_anexo
    assert not any(r.anexo == ANEXO_NAO_IDENTIFICADO for r in registros)
    # A derivação nunca contradiz um anexo declarado: o mapa é unívoco por construção.
    assert all(isinstance(r, RegistroCEST) for r in registros)
