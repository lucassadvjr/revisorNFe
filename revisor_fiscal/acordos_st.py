"""Acordos de ICMS-ST (convênios e protocolos) entre a UF de origem e SP, e prazo do recolhimento na entrada.

Separa as duas leituras de um item com CEST vindo de outra UF sem ICMS-ST retido:
- ``acordo``: há convênio ou protocolo vigente que atribui a retenção ao remetente. O fornecedor deveria ter
  retido; a correção é a NF complementar dele, e a loja pode responder pelo imposto enquanto ela não vier.
- ``sem_acordo``: a UF de origem foi mapeada e não há acordo para o segmento ou CEST. Se a mercadoria estiver na
  ST em SP, o recolhimento cabe à loja na entrada (RICMS/SP, art. 426-A).
- ``nao_mapeado``: a tabela não cobre a UF de origem. O motor não conclui.

Funções puras sobre a tabela local ``acordos-st-sp.json``, preenchida e datada pelo revisor com o contador:
``ufs_mapeadas`` lista as UFs cujos acordos com SP foram levantados por inteiro; só para elas a ausência de linha
significa ``sem_acordo``. Cada acordo traz ato, UFs, segmentos (dois dígitos do CEST) ou CESTs, vigência e fonte.
O prazo do recolhimento na entrada (``prazos.entrada_426a``) só é calculado quando o dia e a fonte estão
preenchidos.
Fontes de referência: Convênio ICMS 142/2018 (regras gerais e segmentos do CEST),
https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18; RICMS/SP, art. 426-A,
https://legislacao.fazenda.sp.gov.br/Paginas/art426a.aspx.
Preenchido: os 10 protocolos de cosméticos (segmento 20) revogados pelo Despacho CONFAZ 10/2026 a partir de
01/04/2026, com fim em 31/03/2026 (início = data de assinatura, simplificação a conferir).
Preenchido também: ST de alimentos (segmento 17, com CESTs excetuados em ``excecoes``) com MG, PR, AP e SC, na
redação dos Protocolos ICMS 8, 10, 11 e 12/2026, a partir de 01/03/2026.
Pendente: demais segmentos e UFs, a redação anterior a 03/2026 e a conferência no portal do CONFAZ. Não há acesso aos portais oficiais nesta sessão e nenhum acordo ou prazo foi
presumido; o levantamento por segmento e UF, com vigência, fica com o contador.
"""
from __future__ import annotations

import calendar
import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parents[1] / "acordos-st-sp.json"
UFS = frozenset("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE TO".split())


def validar(tabela: dict) -> dict:
    """Confere formato, datas ISO, UFs e fonte https de cada acordo; devolve a própria tabela."""
    for uf in tabela.get("ufs_mapeadas", []):
        if uf not in UFS:
            raise ValueError(f"UF mapeada inválida: {uf!r}.")
    for acordo in tabela.get("acordos", []):
        alvos = acordo.get("segmentos") or acordo.get("cest")
        if (not acordo.get("ato") or not alvos or not acordo.get("ufs") or not set(acordo["ufs"]) <= UFS
                or not str(acordo.get("fonte", "")).startswith("https://")):
            raise ValueError(f"Acordo de ST malformado: {acordo}")
        if any(len(s) != 2 or not s.isdigit() for s in acordo.get("segmentos", [])) or any(
                len(c) != 7 or not c.isdigit() for c in acordo.get("cest", [])):
            raise ValueError(f"Segmento ou CEST inválido no acordo {acordo['ato']}.")
        if any(not re.fullmatch(r"\d{7}(?:-\d{7})?", e) for e in acordo.get("excecoes", [])):
            raise ValueError(f"Exceção de CEST inválida no acordo {acordo['ato']}.")
        date.fromisoformat(acordo["inicio"])
        if acordo.get("fim"):
            date.fromisoformat(acordo["fim"])
    prazo = (tabela.get("prazos") or {}).get("entrada_426a") or {}
    if prazo.get("dia_mes_seguinte") is not None:
        if not 1 <= int(prazo["dia_mes_seguinte"]) <= 31 or not str(prazo.get("fonte") or "").startswith("https://"):
            raise ValueError("Prazo de recolhimento exige dia entre 1 e 31 e fonte https.")
    return tabela


@lru_cache(maxsize=1)
def carregar() -> dict:
    """Lê a tabela local; ausente, devolve tabela vazia (todas as UFs ficam não mapeadas)."""
    if not ARQUIVO.exists():
        return {"ufs_mapeadas": [], "acordos": [], "prazos": {}}
    return validar(json.loads(ARQUIVO.read_text(encoding="utf-8")))


def excecoes_do_texto(texto: str) -> list[str]:
    """Lista de CESTs excluídos ("com exceção aos ... CEST - X, Y a Z e W, destinadas") em códigos e faixas.

    Faixas viram "inicio-fim" com sete dígitos. Uma faixa encadeada por erro de redação ("A a B a C") vale de A a C.
    """
    trecho = re.search(r"CEST\s*[-–]\s*(.*?),\s*destinad", texto, re.S)
    if not trecho:
        return []
    codigos = re.findall(r"\d{2}\.\d{3}\.\d{2}|\ba\b", trecho.group(1))
    saida: list[str] = []
    faixa = False
    for item in codigos:
        if item == "a":
            faixa = True
            continue
        codigo = item.replace(".", "")
        if faixa and saida:
            saida[-1] = f"{saida[-1].split('-')[0]}-{codigo}"
        else:
            saida.append(codigo)
        faixa = False
    return saida


def _excluido(cest: str, excecoes) -> bool:
    for excecao in excecoes:
        inicio, _, fim = excecao.partition("-")
        if inicio <= cest <= (fim or inicio):
            return True
    return False


def classificar(cest: str | None, uf_origem: str, emissao: date | None, tabela: dict | None = None) -> dict[str, str]:
    """Estado do acordo de ST entre a UF de origem e SP para o CEST na data da emissão.

    Estados: ``acordo``, ``excluido`` (CEST nas exceções expressas do acordo), ``sem_acordo`` e ``nao_mapeado``.
    """
    tabela = carregar() if tabela is None else tabela
    cest = "".join(c for c in (cest or "") if c.isdigit())
    if len(cest) != 7 or emissao is None:
        return {"estado": "nao_mapeado", "motivo": "CEST ou data de emissão ausente."}
    excluido_por = None
    por_ncm = None
    for acordo in tabela.get("acordos", []):
        vigente = (date.fromisoformat(acordo["inicio"]) <= emissao
                   and (not acordo.get("fim") or emissao <= date.fromisoformat(acordo["fim"])))
        if not vigente or uf_origem not in acordo["ufs"]:
            continue
        if acordo.get("escopo") == "ncm_descricao":
            # O ato define o alcance por NCM/descrição, sem lista de CEST: não prova acordo nem ausência dele.
            if cest[:2] in acordo.get("segmentos", ()) and por_ncm is None:
                por_ncm = acordo
            continue
        no_segmento = cest in acordo.get("cest", ()) or cest[:2] in acordo.get("segmentos", ())
        if no_segmento and not _excluido(cest, acordo.get("excecoes", ())):
            return {"estado": "acordo", "ato": acordo["ato"], "fonte": acordo["fonte"]}
        if no_segmento and excluido_por is None:
            excluido_por = acordo
    if excluido_por is not None:
        # O protocolo exclui o CEST expressamente: a retenção não cabe ao remetente (outro acordo da UF pode alcançá-lo,
        # por isso só vale depois de percorrer todos). Pendente: segmentos de PR/MG fora do 17 ainda não mapeados.
        return {"estado": "excluido", "ato": excluido_por["ato"], "fonte": excluido_por["fonte"]}
    if por_ncm is not None:
        return {"estado": "nao_mapeado", "ato": por_ncm["ato"], "fonte": por_ncm["fonte"],
                "motivo": f"O {por_ncm['ato']} alcança o segmento por NCM/descrição, sem lista de CEST; confira o produto no ato."}
    if uf_origem in tabela.get("ufs_mapeadas", []):
        return {"estado": "sem_acordo", "consultado_em": str(tabela.get("consultado_em") or "data não informada")}
    return {"estado": "nao_mapeado", "motivo": f"A tabela de acordos de ST não mapeia {uf_origem}."}


def vencimento_entrada(referencia: date | None, tabela: dict | None = None) -> dict[str, str] | None:
    """Vencimento do ICMS-ST recolhido na entrada: dia configurado do mês seguinte ao da data de referência.

    Devolve None quando o prazo não está configurado na tabela (dia e fonte).
    """
    tabela = carregar() if tabela is None else tabela
    prazo = (tabela.get("prazos") or {}).get("entrada_426a") or {}
    if referencia is None or prazo.get("dia_mes_seguinte") is None:
        return None
    ano, mes = (referencia.year + 1, 1) if referencia.month == 12 else (referencia.year, referencia.month + 1)
    dia = min(int(prazo["dia_mes_seguinte"]), calendar.monthrange(ano, mes)[1])
    return {"data": date(ano, mes, dia).isoformat(), "regra": f"dia {prazo['dia_mes_seguinte']} do mês seguinte",
            "base": str(prazo.get("base") or "emissão"), "fonte": prazo["fonte"]}


FONTE_SIMPLES_ENTRADA = ("RICMS/SP, art. 426-A, § 4º, 2, e art. 277, § 4º, 2 (Decreto 59.967/2013): "
                         "https://legislacao.fazenda.sp.gov.br/Paginas/art277.aspx")


def vencimento_entrada_simples(referencia: date | None) -> dict[str, str] | None:
    """Simples Nacional: sem a antecipação do art. 426-A, o ICMS-ST das entradas vai em GARE até o último dia do
    segundo mês subsequente ao das entradas (RICMS/SP, art. 277, § 4º, 2). A data de referência aproxima a entrada."""
    if referencia is None:
        return None
    ano, mes = referencia.year + (referencia.month + 1) // 12, (referencia.month + 1) % 12 + 1
    return {"data": date(ano, mes, calendar.monthrange(ano, mes)[1]).isoformat(),
            "regra": "último dia do segundo mês subsequente ao das entradas", "base": "emissão",
            "fonte": FONTE_SIMPLES_ENTRADA}


FONTE_RPA_ENTRADA = ("RICMS/SP, art. 426-A, § 4º, 1 (Decreto 59.967/2013): "
                     "https://legislacao.fazenda.sp.gov.br/Paginas/art426a.aspx")


def vencimento_entrada_rpa(referencia: date | None) -> dict[str, str] | None:
    """Regime Periódico de Apuração: recolhimento na entrada da mercadoria no território paulista (RICMS/SP,
    art. 426-A, § 4º, 1). A data de referência (emissão) aproxima a entrada; regime especial (Portaria CAT 16/08)
    pode ser configurado em acordos-st-sp.json > prazos.entrada_426a e tem prioridade."""
    if referencia is None:
        return None
    return {"data": referencia.isoformat(), "regra": "na entrada da mercadoria no território paulista",
            "base": "emissão", "fonte": FONTE_RPA_ENTRADA}
