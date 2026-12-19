"""Procedência, versão e vigência dos catálogos legislativos locais (auditoria A28, 19/12/2026).

O manifesto ``fontes-manifesto.json`` (raiz do repositório) tem uma entrada por catálogo: arquivo, URL de origem,
data de consulta, SHA-256 do arquivo, versão, vigência, validade da consulta em dias, se a fonte é oficial e qual
ferramenta atualiza o arquivo. ``verificar_fontes`` é pura (a leitura de bytes é injetada) e devolve avisos:
arquivo ausente, hash divergente (edição sem registro), consulta ausente, antiga ou no futuro, vigência que não cobre
a emissão, fim aberto com consulta anterior à emissão (regra já usada em MVA e PMPF de GO) e fonte não oficial.
``registrar`` devolve um manifesto novo com o hash recalculado e o anterior guardado em ``sha256_anterior``.

Uso: ``python tools/fontes.py verificar [--emissao AAAA-MM-DD]`` e ``python tools/fontes.py registrar ARQ``.
Trabalho pendente: os catálogos que ainda vivem como constantes no código (pmpf.py, aliquotas_go.py, icms_pescado.py,
validators.py) entram no manifesto só depois de migrarem para arquivo; o RAG (coleção Qdrant) não é coberto aqui.
"""
from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

CAMINHO_MANIFESTO = Path(__file__).resolve().parent.parent / "fontes-manifesto.json"
# Arquivos JSON da raiz que não são catálogos legislativos.
NAO_CATALOGOS = frozenset({"fontes-manifesto.json", "package.json", "package-lock.json", "tsconfig.json"})


def carregar_manifesto(caminho: Path = CAMINHO_MANIFESTO) -> dict:
    """Lê o manifesto; levanta ValueError se faltar a lista de fontes."""
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if not isinstance(dados, dict) or not isinstance(dados.get("fontes"), list):
        raise ValueError("Manifesto de fontes inválido: falta a lista 'fontes'.")
    return dados


def _data(valor) -> date | None:
    try:
        return date.fromisoformat(valor) if isinstance(valor, str) else None
    except ValueError:
        return None


def _sha256(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def catalogos_nao_listados(manifesto: dict, raiz: Path) -> list[str]:
    """Arquivos JSON da raiz sem entrada no manifesto."""
    listados = {f.get("arquivo") for f in manifesto["fontes"]}
    return sorted(p.name for p in Path(raiz).glob("*.json") if p.name not in NAO_CATALOGOS | listados)


def verificar_fontes(manifesto: dict, raiz: Path, emissao: date | None, hoje: date,
                     ler: Callable[[Path], bytes] = Path.read_bytes) -> list[str]:
    """Devolve os avisos de procedência e vigência; lista vazia quando todas as fontes estão em dia."""
    avisos = []
    for fonte in manifesto["fontes"]:
        nome = str(fonte.get("arquivo") or "?")
        caminho = Path(raiz) / nome
        try:
            conteudo = ler(caminho)
        except OSError:
            avisos.append(f"{nome}: arquivo ausente.")
            conteudo = None
        if conteudo is not None and fonte.get("sha256") != _sha256(conteudo):
            avisos.append(f"{nome}: hash divergente do manifesto (arquivo alterado sem registro).")
        consulta = _data(fonte.get("consultado_em"))
        validade = fonte.get("validade_dias")
        if consulta is None:
            avisos.append(f"{nome}: sem data de consulta à fonte.")
        elif consulta > hoje:
            avisos.append(f"{nome}: data de consulta no futuro ({consulta:%d/%m/%Y}).")
        elif isinstance(validade, int) and hoje > consulta + timedelta(days=validade):
            avisos.append(f"{nome}: consulta de {consulta:%d/%m/%Y} passou da validade de {validade} dias.")
        vigencia = fonte.get("vigencia") or {}
        inicio, fim = _data(vigencia.get("inicio")), _data(vigencia.get("fim"))
        if emissao is not None:
            if (inicio is not None and emissao < inicio) or (fim is not None and emissao > fim):
                avisos.append(f"{nome}: vigência da fonte não cobre a emissão de {emissao:%d/%m/%Y}.")
            elif fim is None and consulta is not None and consulta < emissao:
                avisos.append(f"{nome}: fim de vigência aberto e consulta anterior à emissão; confira se mudou.")
        if fonte.get("oficial") is not True:
            avisos.append(f"{nome}: fonte não oficial ou não identificada ({fonte.get('url') or 'sem URL'}).")
    return avisos


def registrar(manifesto: dict, raiz: Path, arquivo: str, *, consultado_em: str | None = None,
              url: str | None = None) -> dict:
    """Manifesto novo com o hash atual do arquivo; o hash anterior fica em ``sha256_anterior``."""
    novo = copy.deepcopy(manifesto)
    entrada = next((f for f in novo["fontes"] if f.get("arquivo") == arquivo), None)
    if entrada is None:
        entrada = {"arquivo": arquivo, "url": None, "consultado_em": None, "versao": None,
                   "vigencia": {"inicio": None, "fim": None}, "validade_dias": None, "oficial": False,
                   "atualizador": "manual"}
        novo["fontes"].append(entrada)
    atual = _sha256((Path(raiz) / arquivo).read_bytes())
    if entrada.get("sha256") and entrada["sha256"] != atual:
        entrada["sha256_anterior"] = entrada["sha256"]
    entrada["sha256"] = atual
    if consultado_em is not None:
        entrada["consultado_em"] = consultado_em
    if url is not None:
        entrada["url"] = url
    return novo
