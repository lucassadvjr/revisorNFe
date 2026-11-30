"""Impress\u00f5es est\u00e1veis para indexar produtos e contexto fiscal."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .regras import REGRAS
from .tolerancias import PADRAO, tolerancias_da_revisao

_RAIZ = Path(__file__).resolve().parent.parent


def _hash(dados: Any) -> str:
    serializado = json.dumps(dados, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def versao_regras() -> str:
    """Hash das vers\u00f5es declaradas para as regras do motor."""
    return _hash({codigo: regra.versao for codigo, regra in sorted(REGRAS.items())})


def versao_dados(resultado: dict[str, Any]) -> str:
    """Hash das edi\u00e7\u00f5es/snapshots e do arquivo de janelas usados na revis\u00e3o."""
    try:
        vigencias_hash = hashlib.sha256((_RAIZ / "vigencias.json").read_bytes()).hexdigest()
    except OSError:
        vigencias_hash = None
    cbenef = resultado.get("tabela_cbenef") or {}
    cest = resultado.get("tabela_cest") or {}
    mapa = resultado.get("mapa_art39") or {}
    dados = {
        "cbenef": {k: cbenef.get(k) for k in ("versao", "fonte", "inicio", "fim")},
        "cest": {k: cest.get(k) for k in ("snapshot_sha256", "fonte_sha256", "consulta")},
        "mapa_art39": {k: mapa.get(k) for k in ("versao", "fonte", "vigencia_legal_fim")},
        "catalogo_ncm_cest": (resultado.get("catalogo_ncm_cest") or {}).get("modo"),
        "vigencias_sha256": vigencias_hash,
    }
    limites = tolerancias_da_revisao(resultado)
    if limites != PADRAO:
        dados["tolerancias"] = limites.valores()
    return _hash(dados)


def _gtins(item: dict[str, Any]) -> list[str]:
    gtins = set()
    for nome in ("gtin_comercial", "gtin_tributavel"):
        valor = item.get(nome)
        if (isinstance(valor, str) and valor.isascii() and valor.isdigit()
                and len(valor) in (8, 12, 13, 14) and any(c != "0" for c in valor)):
            soma = sum(int(d) * (3 if i % 2 == 0 else 1)
                       for i, d in enumerate(reversed(valor[:-1])))
            if (-soma) % 10 == int(valor[-1]):
                gtins.add(valor)
    return sorted(gtins)


def impressao_produto(item: dict[str, Any], cnpj_emitente: str | None) -> str | None:
    """Cria assinatura do cProd dentro do fornecedor ou usa GTIN v\u00e1lido."""
    codigo = item.get("codigo_produto")
    gtins = _gtins(item)
    if cnpj_emitente and isinstance(codigo, str) and codigo:
        identidade = {"cnpj_emitente": cnpj_emitente, "cProd": codigo, "gtin": gtins}
    elif gtins:
        identidade = {"gtin": gtins}
    else:
        return None
    return _hash(identidade)


def impressao_fiscal(
    item: dict[str, Any], *, emissao: str | None, uf_emitente: str | None,
    uf_destinatario: str | None, regime_emitente: str | None,
    regime_destinatario: str | None, modo_analise: str | None,
    versao_regras_hash: str, versao_dados_hash: str,
) -> str:
    """Cria assinatura fiscal; inclui campos e contexto que podem mudar a conclus\u00e3o."""
    campos = ("ncm", "cest", "cfop", "origem", "cst", "csosn", "cbenef", "aliquota", "reducao")
    payload = {nome: item.get(nome) for nome in campos}
    payload.update(
        emissao=emissao, uf_emitente=uf_emitente, uf_destinatario=uf_destinatario,
        regime_emitente=regime_emitente, regime_destinatario=regime_destinatario,
        modo_analise=modo_analise, versao_regras=versao_regras_hash,
        versao_dados=versao_dados_hash,
    )
    return _hash(payload)


def resumo_item(resultado: dict[str, Any], numero: int, item: dict[str, Any]) -> str:
    """Serializa cobertura e c\u00f3digos dos achados sem armazenar c\u00e1lculos como decis\u00e3o."""
    achados = [
        {k: achado.get(k) for k in ("codigo", "regra", "severidade", "mensagem")}
        for achado in resultado.get("achados", []) if achado.get("item") == numero
    ]
    resumo = {"cobertura": item.get("cobertura", {}), "achados": achados}
    return json.dumps(resumo, ensure_ascii=False, sort_keys=True)
