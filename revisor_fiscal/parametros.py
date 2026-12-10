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

from .parametros_analista import LEIS_PADRAO, LIMITE_LEI, LIMITE_LEIS

LIMITE_INSTRUCOES = 4000
# Domínios aceitos como fonte citável quando vêm da pesquisa web (a URL é conferida pelo host).
_DOMINIOS_PADRAO_ANTERIOR = (
    "fazenda.sp.gov.br", "sp.gov.br", "fazenda.mg.gov.br", "confaz.fazenda.gov.br", "fazenda.gov.br", "planalto.gov.br",
    "gov.br", "nfe.fazenda.gov.br", "in.gov.br", "senado.leg.br", "camara.leg.br",
)
DOMINIOS_OFICIAIS = (*_DOMINIOS_PADRAO_ANTERIOR, "dfe-portal.svrs.rs.gov.br", "sped.rfb.gov.br")
PADRAO = {"instrucoes": "", "pesquisa_web": False, "dominios_oficiais": list(DOMINIOS_OFICIAIS),
          "ia_decide_pendencias": False, "leis": list(LEIS_PADRAO), "atualizado_em": None}
_DOMINIO = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")

caminho: Path | None = None  # definido pelo painel: <pasta do banco>/parametros-parecer.json


def _limpar_lei(texto: object) -> str:
    if not isinstance(texto, str):
        raise ValueError("Cada lei de fundamentação deve ser um texto.")
    texto = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", texto).strip()
    if len(texto) > LIMITE_LEI:
        raise ValueError(f"Cada lei de fundamentação deve ter até {LIMITE_LEI} caracteres.")
    return texto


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
    leis = dados.get("leis", list(LEIS_PADRAO))
    if not isinstance(leis, list) or len(leis) > LIMITE_LEIS:
        raise ValueError(f"Informe no máximo {LIMITE_LEIS} leis de fundamentação.")
    leis = list(dict.fromkeys(l for l in (_limpar_lei(x) for x in leis) if l))
    ia_decide = dados.get("ia_decide_pendencias", False)
    if not isinstance(ia_decide, bool):
        raise ValueError("Indique se a IA pode decidir pendências de enquadramento.")
    return {"instrucoes": instrucoes.strip(), "pesquisa_web": pesquisa,
            "dominios_oficiais": list(dict.fromkeys(d.strip().lower() for d in dominios)),
            "ia_decide_pendencias": ia_decide, "leis": leis}


def carregar() -> dict:
    """Parâmetros atuais; padrão quando o arquivo não existe ou está inválido."""
    if caminho is None or not caminho.is_file():
        return dict(PADRAO)
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        configuracao = validar(dados)
        if set(configuracao["dominios_oficiais"]) == set(_DOMINIOS_PADRAO_ANTERIOR):
            configuracao["dominios_oficiais"] = list(DOMINIOS_OFICIAIS)
        return {**configuracao, "atualizado_em": dados.get("atualizado_em")}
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
    if dados.get("leis") not in (None, list(LEIS_PADRAO)):  # lista padrão não altera assinaturas antigas
        conteudo["leis"] = dados["leis"]
    return hashlib.sha256(json.dumps(conteudo, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def dominio_oficial(host: str, dominios: list[str]) -> bool:
    """O host pertence a um dos domínios (igual ou subdomínio)."""
    host = (host or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in dominios)
