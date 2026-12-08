"""Parâmetros do parecer definidos pelo revisor no painel.

Ficam em parametros-parecer.json, ao lado do banco, porque descrevem a prática da empresa e não
o código. Entram no contexto da IA como orientação subordinada às regras do sistema: não
autorizam citar fonte fora da lista nem concluir sem evidência. O conteúdo integra o SHA-256
das premissas de cada parecer.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

LIMITE_INSTRUCOES = 4000
# Domínios aceitos como fonte citável quando vêm da pesquisa web (a URL é conferida pelo host).
DOMINIOS_OFICIAIS = (
    "fazenda.sp.gov.br", "sp.gov.br", "confaz.fazenda.gov.br", "fazenda.gov.br", "planalto.gov.br",
    "gov.br", "nfe.fazenda.gov.br", "in.gov.br", "senado.leg.br", "camara.leg.br",
)
PADRAO = {"instrucoes": "", "pesquisa_web": False, "dominios_oficiais": list(DOMINIOS_OFICIAIS),
          "ia_decide_pendencias": False, "atualizado_em": None}
_DOMINIO = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")

caminho: Path | None = None  # definido pelo painel: <pasta do banco>/parametros-parecer.json


def validar(dados: object) -> dict:
    """Normaliza o que veio do painel; ValueError com mensagem para o usuário."""
    if not isinstance(dados, dict):
        raise ValueError("Envie os parâmetros como objeto JSON.")
    instrucoes = dados.get("instrucoes", "")
    if not isinstance(instrucoes, str) or len(instrucoes) > LIMITE_INSTRUCOES:
        raise ValueError(f"As instruções devem ter até {LIMITE_INSTRUCOES} caracteres.")
    pesquisa = dados.get("pesquisa_web", False)
    if not isinstance(pesquisa, bool):
        raise ValueError("Indique se a pesquisa web está ativa.")
    dominios = dados.get("dominios_oficiais", list(DOMINIOS_OFICIAIS))
    if (not isinstance(dominios, list) or not 1 <= len(dominios) <= 30
            or not all(isinstance(d, str) and _DOMINIO.fullmatch(d.strip().lower()) for d in dominios)):
        raise ValueError("Informe de 1 a 30 domínios válidos, como fazenda.sp.gov.br.")
    ia_decide = dados.get("ia_decide_pendencias", False)
    if not isinstance(ia_decide, bool):
        raise ValueError("Indique se a IA pode decidir pendências de enquadramento.")
    return {"instrucoes": instrucoes.strip(), "pesquisa_web": pesquisa,
            "dominios_oficiais": list(dict.fromkeys(d.strip().lower() for d in dominios)),
            "ia_decide_pendencias": ia_decide}


def carregar() -> dict:
    """Parâmetros atuais; padrão quando o arquivo não existe ou está inválido."""
    if caminho is None or not caminho.is_file():
        return dict(PADRAO)
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return {**validar(dados), "atualizado_em": dados.get("atualizado_em")}
    except (OSError, ValueError):
        return dict(PADRAO)


def salvar(dados: object) -> dict:
    """Grava os parâmetros validados de forma atômica e devolve o conteúdo salvo."""
    if caminho is None:
        raise ValueError("Local dos parâmetros não configurado.")
    validos = {**validar(dados), "atualizado_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(json.dumps(validos, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(caminho)
    return validos


def assinatura(dados: dict) -> str:
    """SHA-256 do que influencia o parecer (sem a data de atualização)."""
    conteudo = {chave: dados.get(chave) for chave in ("instrucoes", "pesquisa_web", "dominios_oficiais")}
    if dados.get("ia_decide_pendencias"):  # só entra quando ligada: assinaturas antigas não mudam
        conteudo["ia_decide_pendencias"] = True
    return hashlib.sha256(json.dumps(conteudo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def dominio_oficial(host: str, dominios: list[str]) -> bool:
    """O host pertence a um dos domínios (igual ou subdomínio)."""
    host = (host or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in dominios)
