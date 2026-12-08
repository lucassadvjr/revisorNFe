"""Parâmetros do analista aplicados ao parecer: instruções, leis de fundamentação geral e pesquisa na web.

Fonte e limites:
- As leis padrão são só uma lista de nomes para orientar a IA, conferida em 05/12/2026 no portal de legislação da
  SEFAZ-SP (Portarias SRE 70/2025, 52/2026 e 54/2026) e em notas técnicas da NF-e. O projeto não guarda o texto
  delas; confira o nome e a vigência no portal oficial antes de depender de uma citação. A ST de alimentos em SP
  está em extinção (efeitos em 01/02/2027 e 01/04/2027): revise esta lista a cada nova Portaria SRE.
- As instruções do analista chegam à IA como dado de contexto. Elas orientam o foco e a pesquisa, mas não derrubam as
  regras do parecer: sem evidência a conclusão continua pendente.
- Unificação (R20): a lista de leis e o limite ficam aqui; instruções, leis e pesquisa na web são editados em
  "Parâmetros do parecer" (parametros.py). A pesquisa na web do parecer é a de pesquisa_web.py.
"""
from __future__ import annotations

import re


LIMITE_INSTRUCOES = 1500
LIMITE_LEIS = 12
LIMITE_LEI = 140
LEIS_PADRAO = (
    "RICMS/SP: Decreto 45.490/2000 (Anexo I isenções, Anexo II redução de base, Anexo III crédito outorgado)",
    "Lei 6.374/1989 (ICMS/SP) e Lei Complementar 87/1996 (Lei Kandir)",
    "Portaria CAT 68/2019: mercadorias sujeitas à ST em SP, com as exclusões das Portarias SRE 64/2025, 52/2026 e 54/2026",
    "Portaria CAT 28/2020: estoque na inclusão ou exclusão de mercadoria da ST",
    "Decreto 69.981/2025 e Portaria SRE 70/2025: cBenef obrigatório em SP desde 06/04/2026",
    "Convênio ICMS 142/2018: substituição tributária e CEST",
    "Convênio ICMS 190/2017: remissão e reinstituição de benefícios fiscais",
    "Convênio SINIEF s/nº de 1970: tabelas de CFOP e CST",
    "Ajuste SINIEF 07/2005 e Manual de Orientação do Contribuinte da NF-e (NT 2019.001: cBenef)",
    "Decreto 11.158/2022 (TIPI): classificação NCM",
    "Lei Complementar 123/2006 (Simples Nacional), art. 23: crédito de ICMS",
    "Lei Complementar 214/2025 (IBS e CBS) e NT 2025.002 RTC da NF-e",
)
PADRAO = {"instrucoes": "", "pesquisar_web": False, "leis": list(LEIS_PADRAO)}
_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _limpar(texto: object, limite: int, campo: str) -> str:
    if not isinstance(texto, str):
        raise ValueError(f"{campo}: informe um texto.")
    texto = _CONTROLE.sub("", texto).strip()
    if len(texto) > limite:
        raise ValueError(f"{campo}: use até {limite} caracteres.")
    return texto


def normalizar(dados: object) -> dict:
    """Valida o que veio da tela e devolve o conjunto normalizado; levanta ValueError com mensagem para a pessoa."""
    if not isinstance(dados, dict) or set(dados) - set(PADRAO):
        raise ValueError("Formato inválido para os parâmetros.")
    instrucoes = _limpar(dados.get("instrucoes", ""), LIMITE_INSTRUCOES, "Instruções")
    leis = dados.get("leis", list(LEIS_PADRAO))
    if not isinstance(leis, list) or len(leis) > LIMITE_LEIS:
        raise ValueError(f"Informe no máximo {LIMITE_LEIS} leis.")
    limpas = list(dict.fromkeys(l for l in (_limpar(x, LIMITE_LEI, "Lei") for x in leis) if l))
    web = dados.get("pesquisar_web", False)
    if not isinstance(web, bool):
        raise ValueError("A pesquisa na web deve ser sim ou não.")
    return {"instrucoes": instrucoes, "pesquisar_web": web, "leis": limpas}


def premissa(parametros: dict) -> str:
    """Texto que entra nas premissas do parecer (e na identificação SHA-256)."""
    leis = "; ".join(parametros["leis"]) or "nenhuma informada"
    return (f"Instruções do analista: {parametros['instrucoes'] or 'nenhuma'}\n"
            f"Leis de fundamentação geral indicadas: {leis}\n"
            f"Pesquisa na web quando faltar informação: {'ligada' if parametros['pesquisar_web'] else 'desligada'}")
