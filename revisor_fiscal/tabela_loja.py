"""Tabela fiscal da loja: alíquota interna, ST e IVA-ST por NCM ou CEST, importada de CSV.

A tabela vem da própria empresa (cadastro do ERP ou planilha do contador) e substitui premissas que o
motor não consegue concluir sozinho: a alíquota interna paulista do produto (RICMS/SP, arts. 52 a 56,
com reduções do Anexo II), se a mercadoria está na substituição tributária em SP e o IVA-ST original.
O motor não valida o conteúdo contra a legislação: cada uso cita a fonte declarada na importação e
o SHA-256 do arquivo, para que o parecer registre qual tabela sustentou o cálculo.

Formato (CSV com ";" e cabeçalho; vírgula ou ponto decimal):
    tipo;chave;aliquota_interna;carga_efetiva;st;iva_st;vigencia_inicio;vigencia_fim;observacao
    tipo = NCM (2 a 8 dígitos, vale o prefixo mais longo) ou CEST (7 dígitos, tem precedência).
    st = sim ou nao (vazio = não informado). Datas em AAAA-MM-DD (opcionais).

Fica em tabela-fiscal-loja.json, ao lado do banco, fora do Git (pode refletir contratos e regimes
especiais da empresa).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

caminho: Path | None = None  # definido pelo painel: <pasta do banco>/tabela-fiscal-loja.json
MAX_LINHAS = 20_000
MAX_BYTES = 2_000_000
COLUNAS = ("tipo", "chave", "aliquota_interna", "carga_efetiva", "st", "iva_st", "vigencia_inicio",
           "vigencia_fim", "observacao")
MODELO = ("tipo;chave;aliquota_interna;carga_efetiva;st;iva_st;vigencia_inicio;vigencia_fim;observacao\n"
          "NCM;0402;18;7;nao;;;;leite em pó: redução de base (exemplo)\n"
          "CEST;0300700;18;;sim;40,00;2026-01-01;;refrigerante (exemplo)\n")
_cache: tuple[float, dict] | None = None


def _numero(valor: str, campo: str, linha: int, limite: Decimal) -> str | None:
    texto = (valor or "").strip().replace("%", "").replace(",", ".")
    if not texto:
        return None
    try:
        numero = Decimal(texto)
    except InvalidOperation:
        raise ValueError(f"Linha {linha}: {campo} inválido ({valor!r}).") from None
    if not numero.is_finite() or not 0 <= numero <= limite:
        raise ValueError(f"Linha {linha}: {campo} fora do intervalo 0 a {limite}.")
    return f"{numero:.2f}"


def _data(valor: str, campo: str, linha: int) -> str | None:
    texto = (valor or "").strip()
    if not texto:
        return None
    try:
        return date.fromisoformat(texto).isoformat()
    except ValueError:
        raise ValueError(f"Linha {linha}: {campo} deve estar em AAAA-MM-DD.") from None


def ler_csv(conteudo: bytes, fonte: str) -> dict:
    """Valida o CSV e devolve a tabela pronta para gravar. Erros citam a linha."""
    fonte = " ".join((fonte or "").split())[:200]
    if not fonte:
        raise ValueError("Informe a fonte da tabela (ex.: cadastro do Bluesoft, planilha do contador de 12/2026).")
    if not conteudo or len(conteudo) > MAX_BYTES:
        raise ValueError(f"Envie um CSV de até {MAX_BYTES // 1_000_000} MB.")
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = conteudo.decode("latin-1")
    leitor = csv.DictReader(io.StringIO(texto), delimiter=";")
    cabecalho = [c.strip().lower() for c in (leitor.fieldnames or [])]
    if not {"tipo", "chave", "aliquota_interna"} <= set(cabecalho):
        raise ValueError("Cabeçalho deve ter ao menos tipo;chave;aliquota_interna (veja o modelo).")
    leitor.fieldnames = cabecalho
    linhas: dict[str, dict] = {}
    for numero_linha, bruta in enumerate(leitor, start=2):
        if numero_linha - 1 > MAX_LINHAS:
            raise ValueError(f"A tabela excede {MAX_LINHAS} linhas.")
        if not any((v or "").strip() for v in bruta.values() if isinstance(v, str)):
            continue
        tipo = (bruta.get("tipo") or "").strip().upper()
        chave = re.sub(r"\D", "", bruta.get("chave") or "")
        if tipo not in ("NCM", "CEST"):
            raise ValueError(f"Linha {numero_linha}: tipo deve ser NCM ou CEST.")
        if (tipo == "NCM" and not 2 <= len(chave) <= 8) or (tipo == "CEST" and len(chave) != 7):
            raise ValueError(f"Linha {numero_linha}: chave {tipo} inválida ({bruta.get('chave')!r}).")
        st = (bruta.get("st") or "").strip().lower().replace("ã", "a")
        if st not in ("", "sim", "nao"):
            raise ValueError(f"Linha {numero_linha}: st deve ser sim, nao ou vazio.")
        registro = {
            "tipo": tipo, "chave": chave,
            "aliquota_interna": _numero(bruta.get("aliquota_interna", ""), "aliquota_interna", numero_linha, Decimal(40)),
            "carga_efetiva": _numero(bruta.get("carga_efetiva", ""), "carga_efetiva", numero_linha, Decimal(40)),
            "st": {"sim": True, "nao": False}.get(st),
            "iva_st": _numero(bruta.get("iva_st", ""), "iva_st", numero_linha, Decimal(500)),
            "vigencia_inicio": _data(bruta.get("vigencia_inicio", ""), "vigencia_inicio", numero_linha),
            "vigencia_fim": _data(bruta.get("vigencia_fim", ""), "vigencia_fim", numero_linha),
            "observacao": " ".join((bruta.get("observacao") or "").split())[:200],
        }
        if registro["aliquota_interna"] is None:
            raise ValueError(f"Linha {numero_linha}: aliquota_interna é obrigatória.")
        if registro["iva_st"] is not None and registro["st"] is False:
            raise ValueError(f"Linha {numero_linha}: IVA-ST informado para item fora da ST.")
        identificador = f"{tipo}:{chave}:{registro['vigencia_inicio'] or ''}"
        if identificador in linhas:
            raise ValueError(f"Linha {numero_linha}: {tipo} {chave} repetido na mesma vigência.")
        linhas[identificador] = registro
    if not linhas:
        raise ValueError("A tabela não tem linhas.")
    return {"versao": 1, "fonte": fonte, "importado_em": datetime.now().isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(conteudo).hexdigest(), "linhas": list(linhas.values())}


def salvar(tabela: dict) -> None:
    """Grava a tabela importada (substitui a anterior)."""
    global _cache
    if caminho is None:
        raise ValueError("Local da tabela não configurado.")
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(json.dumps(tabela, ensure_ascii=False), encoding="utf-8")
    temporario.replace(caminho)
    _cache = None


def carregar() -> dict | None:
    """Tabela gravada, ou None. Usa cache pelo horário de modificação do arquivo."""
    global _cache
    if _em_memoria is not None:
        return _em_memoria
    if caminho is None or not caminho.exists():
        return None
    marca = caminho.stat().st_mtime
    if _cache is None or _cache[0] != marca:
        _cache = (marca, json.loads(caminho.read_text(encoding="utf-8")))
    return _cache[1]


_em_memoria: dict | None = None


def usar(tabela: dict | None) -> None:
    """Usa uma tabela só em memória (linha de comando), sem gravar arquivo."""
    global _em_memoria
    _em_memoria = tabela


def remover() -> None:
    """Apaga a tabela gravada."""
    global _cache
    if caminho is not None and caminho.exists():
        caminho.unlink()
    _cache = None


def resumo(tabela: dict | None) -> dict | None:
    """Metadados para a tela (sem as linhas)."""
    if not tabela:
        return None
    linhas = tabela["linhas"]
    return {"fonte": tabela["fonte"], "importado_em": tabela["importado_em"], "sha256": tabela["sha256"],
            "linhas": len(linhas), "ncm": sum(1 for l in linhas if l["tipo"] == "NCM"),
            "cest": sum(1 for l in linhas if l["tipo"] == "CEST"),
            "com_st": sum(1 for l in linhas if l["st"]), "com_iva": sum(1 for l in linhas if l["iva_st"])}


def _vigente(linha: dict, emissao: date | None) -> bool:
    if emissao is None:
        return True
    inicio, fim = linha.get("vigencia_inicio"), linha.get("vigencia_fim")
    return (not inicio or emissao >= date.fromisoformat(inicio)) and (not fim or emissao <= date.fromisoformat(fim))


_indices: dict[str, dict[tuple[str, str], list[dict]]] = {}


def _indice(tabela: dict) -> dict[tuple[str, str], list[dict]]:
    """(tipo, chave) → linhas, memorizado pelo SHA-256 da tabela."""
    if tabela["sha256"] not in _indices:
        indice: dict[tuple[str, str], list[dict]] = {}
        for linha in tabela["linhas"]:
            indice.setdefault((linha["tipo"], linha["chave"]), []).append(linha)
        _indices.clear()
        _indices[tabela["sha256"]] = indice
    return _indices[tabela["sha256"]]


def consultar(ncm: str | None, cest: str | None, emissao: date | None = None, tabela: dict | None = None) -> dict | None:
    """Linha aplicável: CEST exato tem precedência; senão, o prefixo de NCM mais longo vigente."""
    tabela = tabela if tabela is not None else carregar()
    if not tabela:
        return None
    indice = _indice(tabela)

    def primeira(tipo: str, chave: str) -> dict | None:
        return next((l for l in indice.get((tipo, chave), ()) if _vigente(l, emissao)), None)

    achada = primeira("CEST", cest) if cest else None
    if achada is None and ncm:
        achada = next((l for tamanho in range(min(len(ncm), 8), 1, -1)
                       if (l := primeira("NCM", ncm[:tamanho]))), None)
    if achada is None:
        return None
    return {**achada, "fonte": tabela["fonte"], "sha256": tabela["sha256"],
            "referencia": f"tabela da loja ({tabela['fonte']}; {achada['tipo']} {achada['chave']})"}
