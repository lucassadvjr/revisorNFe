"""Espelho somente leitura das regras fiscais de uma figura fiscal do Bluesoft ERP.

Modelo observado nas telas do ERP (Cadastro de produto > Figura Fiscal; Fiscal > Regras Fiscais):
produto -> figura fiscal -> várias regras. A grade de regras tem as colunas Código, Tipo de Regra, CFOP,
UF Origem, UF Destino, Ramo de Atividade do Fornecedor, Ramo de Atividade da Loja, Regime Tributário,
Operação Fiscal, Tipo de Operação, Destinação, Fornecedor/Cliente, ICMS (o CST/CSOSN resultante), Básica,
Vigência Inicial, Vigência Final, Status e Ativa. O ERP informa que as regras valem, por ora, só para a entrada.

Fonte: telas e textos copiados do Bluesoft pelo usuário (02/12/2026). Não há documentação oficial lida.

Leitura adotada (o que cada coluna restringe):
- Colunas de lista (UFs, ramos, regimes) casam se contiverem o valor; célula vazia vale para qualquer valor.
- Operação Fiscal, Tipo de Operação, Destinação e Fornecedor/Cliente, quando preenchidas, só casam se o
  critério correspondente for informado e coincidir. Sem o critério, a regra vai para ``dependentes``.
- Só valem regras com Status "Aprovado" e Ativa = Sim, dentro da vigência. Sem essas colunas
  (texto legado de 9 linhas) a situação é desconhecida e entra na lista de pendências.

Premissas NÃO confirmadas (aparecem em ``pendencias``):
- O "Regime Tributário" da regra é o do fornecedor (CSOSN 900 só aparece em regras "Simples").
- O vocabulário de Destinação e Operação Fiscal não foi visto; o critério é comparado como texto.
- Quando duas regras diferentes casam ao mesmo tempo, não se sabe qual o ERP aplica: o módulo não escolhe.
O módulo orienta a conferência; não escreve no ERP.
"""
from dataclasses import dataclass
from datetime import date, datetime
import json
import re
import unicodedata

_CFOP = re.compile(r"^(\d\.\d{3}) - ")
# Formas vistas na coluna ICMS: "040 - Isento", "090 - SN 900 - Outros", "041 - SN 400 - Não Trib." e
# "000 - CSOSN 102 - ICMS 4,00%" (a alíquota, quando existe, vem no fim do texto).
_TRIBUTACAO = re.compile(r"^(\d{2,3}) - (?:(?:CSOSN|SN) (\d{3}) - )?")
_ALIQUOTA = re.compile(r"ICMS (\d+(?:,\d+)?)%")
CAMPOS_BLOCO_LEGADO = 9
PENDENCIAS_BASE = (
    "Regime tributário da regra tratado como o do fornecedor (a confirmar).",
    "Quando regras diferentes casam ao mesmo tempo, o ERP pode aplicar uma delas: o módulo não escolhe.",
)
# Cabeçalho da grade (sem acento, minúsculo) -> campo.
CABECALHOS = {
    "codigo": "codigo", "tipo de regra": "tipo_regra", "cfop": "cfop", "uf origem": "ufs_origem",
    "uf destino": "ufs_destino", "ramo de atividade do fornecedor": "ramos_fornecedor",
    "ramo de atividade da loja": "ramos_loja", "regime tributario": "regimes",
    "operacao fiscal": "operacao_fiscal", "tipo de operacao": "tipo_operacao", "destinacao": "destinacao",
    "fornecedor/cliente": "fornecedor_cliente", "icms": "tributacao", "basica": "basica",
    "vigencia inicial": "vigencia_inicio", "vigencia final": "vigencia_fim", "status": "status", "ativa": "ativa",
}
OBRIGATORIOS = ("cfop", "ufs_origem", "ufs_destino", "regimes", "tributacao", "vigencia_inicio")


@dataclass(frozen=True)
class RegraFigura:
    """Uma linha de "Regras fiscais da figura fiscal" do Bluesoft."""
    cfop: str
    ufs_origem: frozenset[str]
    ufs_destino: frozenset[str]
    ramos_fornecedor: frozenset[str]
    ramos_loja: frozenset[str]
    regimes: frozenset[str]  # "simples" e/ou "normal"
    tributacao: str  # texto original, ex.: "040 - SN 102 - Aliq. Zero"
    cst: str  # sem zero à esquerda: "40", "90"
    csosn: str | None
    vigencia_inicio: date
    vigencia_fim: date | None = None
    codigo: str | None = None
    tipo_regra: str = "Entrada"
    operacao_fiscal: str = ""
    tipo_operacao: str = ""
    destinacao: str = ""
    fornecedor_cliente: str = ""
    basica: bool | None = None
    aliquota: str | None = None  # percentual escrito na coluna ICMS, ex.: "4,00"
    pessoas: frozenset[str] = frozenset()  # chaves de fornecedor/cliente (exceção por pessoa)
    calculo: tuple[tuple[str, object], ...] = ()  # alíquota interna, IVA-ST, base, pauta etc. quando preenchidos
    status: str | None = None  # "aprovado" etc.; None quando a coluna não veio
    ativa: bool | None = None  # None quando a coluna não veio

    @property
    def restricoes(self) -> dict[str, str]:
        """Colunas que só casam quando o critério correspondente é informado."""
        fornecedor = ",".join(sorted(self.pessoas)) or self.fornecedor_cliente
        return {nome: valor for nome, valor in (
            ("operação fiscal", self.operacao_fiscal), ("tipo de operação", self.tipo_operacao),
            ("destinação", self.destinacao), ("fornecedor/cliente", fornecedor)) if valor}


def _chave(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento).strip().casefold()


def _lista(texto: str) -> frozenset[str]:
    return frozenset(parte.strip().casefold() for parte in texto.split(",") if parte.strip())


def _regimes(texto: str) -> frozenset[str]:
    saida = set()
    for parte in _lista(texto):
        if parte.startswith("simples"):
            saida.add("simples")
        elif parte.startswith("regime normal") or parte == "normal":
            saida.add("normal")
        else:
            raise ValueError(f"Regime tributário desconhecido: {parte!r}")
    return frozenset(saida)


def _data(texto: str) -> date | None:
    return datetime.strptime(texto.strip(), "%d/%m/%Y").date() if texto.strip() else None


def _sim_nao(texto: str) -> bool | None:
    return {"sim": True, "nao": False}.get(_chave(texto)) if texto.strip() else None


def _tributacao(texto: str) -> tuple[str, str | None]:
    trib = _TRIBUTACAO.match(texto.strip())
    if not trib:
        raise ValueError(f"Tributação não reconhecida: {texto!r}")
    return str(int(trib[1])), trib[2]


def _regra(campos: dict[str, str]) -> RegraFigura:
    cfop = _CFOP.match(campos["cfop"].strip())
    if not cfop:
        raise ValueError(f"CFOP não reconhecido: {campos['cfop']!r}")
    cst, csosn = _tributacao(campos["tributacao"])
    inicio = _data(campos["vigencia_inicio"])
    if inicio is None:
        raise ValueError("Vigência inicial ausente.")
    return RegraFigura(
        cfop=cfop[1], ufs_origem=_lista(campos["ufs_origem"]), ufs_destino=_lista(campos["ufs_destino"]),
        ramos_fornecedor=_lista(campos.get("ramos_fornecedor", "")), ramos_loja=_lista(campos.get("ramos_loja", "")),
        regimes=_regimes(campos["regimes"]), tributacao=campos["tributacao"].strip(), cst=cst, csosn=csosn,
        vigencia_inicio=inicio, vigencia_fim=_data(campos.get("vigencia_fim", "")),
        codigo=campos.get("codigo", "").strip() or None, tipo_regra=campos.get("tipo_regra", "Entrada").strip() or "Entrada",
        operacao_fiscal=campos.get("operacao_fiscal", "").strip(), tipo_operacao=campos.get("tipo_operacao", "").strip(),
        destinacao=campos.get("destinacao", "").strip(), fornecedor_cliente=campos.get("fornecedor_cliente", "").strip(),
        basica=_sim_nao(campos.get("basica", "")), aliquota=(a[1] if (a := _ALIQUOTA.search(campos["tributacao"])) else None),
        status=_chave(campos["status"]) if campos.get("status", "").strip() else None,
        ativa=_sim_nao(campos.get("ativa", "")))


def importar_grade(texto: str) -> list[RegraFigura]:
    """Lê a grade copiada do Bluesoft com cabeçalho, separada por tabulação (como sai ao copiar a tabela)."""
    linhas = [linha for linha in texto.splitlines() if linha.strip()]
    if not linhas or "\t" not in linhas[0]:
        raise ValueError("Cole a grade inteira, com a linha de cabeçalho, copiada da tabela (colunas separadas por tabulação).")
    campos = [CABECALHOS.get(_chave(nome)) for nome in linhas[0].split("\t")]
    faltam = [c for c in OBRIGATORIOS if c not in campos]
    if faltam:
        raise ValueError("Colunas obrigatórias ausentes no cabeçalho: " + ", ".join(faltam))
    regras = []
    for numero, linha in enumerate(linhas[1:], start=2):
        celulas = linha.split("\t")
        celulas += [""] * (len(campos) - len(celulas))
        try:
            regras.append(_regra({campo: valor for campo, valor in zip(campos, celulas) if campo}))
        except ValueError as exc:
            raise ValueError(f"Linha {numero}: {exc}") from exc
    return regras


_CAMPOS_CALCULO = ("aliquotaInterna", "ivaSt", "ivaStAjustado", "ivaStAjustado4", "baseIcms", "pautaFiscal",
                   "geraGuiaNoRecebimento", "icmsAntecipado", "reducaoBaseST", "beneficiado")


def importar_json(texto: str) -> list[RegraFigura]:
    """Lê as regras no formato interno da grade do Bluesoft (lista de objetos com 30 campos, 02/12/2026).

    Traz o que a grade não mostra: chaves de fornecedor das exceções (``pessoasKeys``), os campos de cálculo
    e a chave composta ``chave``, de onde saem operação fiscal, destinação e tipo de cliente.
    """
    dados = json.loads(texto)
    if not isinstance(dados, list) or not all(isinstance(x, dict) for x in dados):
        raise ValueError("Esperava uma lista de regras em JSON.")
    regras = []
    for numero, x in enumerate(dados, start=1):
        try:
            cfop = _CFOP.match(str(x["cfopDescricao"]))
            if not cfop:
                raise ValueError(f"CFOP não reconhecido: {x['cfopDescricao']!r}")
            cst, csosn = _tributacao(x["icms"])
            chave = dict(re.findall(r'"(\w+)"="([^"]*)"', x.get("chave", "")))
            textos = lambda campo: frozenset(str(i.get("text", "")).strip().casefold() for i in x.get(campo) or [])
            regras.append(RegraFigura(
                cfop=cfop[1], ufs_origem=frozenset(str(i["id"]).casefold() for i in x.get("estadosDeOrigem") or []),
                ufs_destino=frozenset(str(i["id"]).casefold() for i in x.get("estadosDeDestino") or []),
                ramos_fornecedor=textos("ramosDeAtividade"), ramos_loja=textos("ramosDeAtividadeLoja"),
                regimes=_regimes(",".join(i["text"] for i in x.get("regimesTributarios") or [])),
                tributacao=x["icms"].strip(), cst=cst, csosn=csosn, vigencia_inicio=_data(x["vigenciaInicial"]) or date.min,
                codigo=str(x.get("regraFiscalKey") or "") or None, tipo_regra=x.get("tipoRegra", "Entrada"),
                operacao_fiscal=chave.get("operacoesFiscais", ""), destinacao=chave.get("destinacoesFiscais", ""),
                fornecedor_cliente=chave.get("tipoCliente", ""), basica=x.get("basica"),
                aliquota=(a[1] if (a := _ALIQUOTA.search(x["icms"])) else None),
                pessoas=frozenset(str(k) for k in x.get("pessoasKeys") or []),
                calculo=tuple((c, x[c]) for c in _CAMPOS_CALCULO if x.get(c) not in (None, 0, False, "")),
                status=_chave(x["status"]) if x.get("status") else None, ativa=x.get("ativa")))
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Regra {numero}: {exc}") from exc
    return regras


def importar_regras(texto: str) -> list[RegraFigura]:
    """Formato legado: 9 linhas por regra (CFOP, UFs, ramos, regime, ICMS, Básica, vigência), sem Status/Ativa."""
    linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    inicios = [i for i, linha in enumerate(linhas) if _CFOP.match(linha)]
    if not inicios:
        raise ValueError("Nenhuma regra encontrada: cada bloco deve começar com o CFOP, ex.: '1.102 - Compra no Estado'.")
    regras = []
    for posicao, inicio in enumerate(inicios):
        fim = inicios[posicao + 1] if posicao + 1 < len(inicios) else len(linhas)
        bloco = linhas[inicio:fim]
        if len(bloco) != CAMPOS_BLOCO_LEGADO:
            raise ValueError(f"Regra {bloco[0]!r}: esperava {CAMPOS_BLOCO_LEGADO} linhas, encontrei {len(bloco)}.")
        regras.append(_regra(dict(zip(("cfop", "ufs_origem", "ufs_destino", "ramos_fornecedor", "ramos_loja", "regimes",
                                       "tributacao", "basica", "vigencia_inicio"), bloco))))
    return regras


def _casa(criterio: str, valor: str) -> bool:
    """Chaves numéricas comparam por igualdade de item da lista; textos livres, por trecho."""
    itens = {_chave(parte) for parte in valor.split(",")}
    return _chave(criterio) in itens or (not valor.replace(",", "").strip().isdigit() and _chave(criterio) in _chave(valor))


def regras_aplicaveis(regras: list[RegraFigura], *, cfop: str, uf_origem: str, uf_destino: str, data: date,
                      regime_fornecedor: str, ramo_fornecedor: str | None = None, ramo_loja: str | None = None,
                      operacao_fiscal: str | None = None, tipo_operacao: str | None = None,
                      destinacao: str | None = None, fornecedor: str | None = None) -> dict:
    """Separa as regras que casam, as que dependem de critério não informado e as descartadas."""
    criterios = {"operação fiscal": operacao_fiscal, "tipo de operação": tipo_operacao,
                 "destinação": destinacao, "fornecedor/cliente": fornecedor}
    casadas, dependentes = [], []
    descartadas = {"inativas": 0, "não aprovadas": 0, "fora da vigência": 0}
    for r in regras:
        if _chave(r.tipo_regra) != "entrada":
            continue
        if r.ativa is False:
            descartadas["inativas"] += 1
        elif r.status is not None and r.status != "aprovado":
            descartadas["não aprovadas"] += 1
        elif not (r.vigencia_inicio <= data and (r.vigencia_fim is None or data <= r.vigencia_fim)):
            descartadas["fora da vigência"] += 1
        elif not (r.cfop == cfop and (not r.ufs_origem or uf_origem.casefold() in r.ufs_origem)
                  and (not r.ufs_destino or uf_destino.casefold() in r.ufs_destino)
                  and (not r.regimes or regime_fornecedor in r.regimes)
                  and (not r.ramos_fornecedor or not ramo_fornecedor or ramo_fornecedor.casefold() in r.ramos_fornecedor)
                  and (not r.ramos_loja or not ramo_loja or ramo_loja.casefold() in r.ramos_loja)):
            continue
        else:
            faltando = [nome for nome in r.restricoes if not criterios[nome]]
            diferentes = [nome for nome, valor in r.restricoes.items()
                          if criterios[nome] and not _casa(criterios[nome], valor)]
            if diferentes:
                continue
            (dependentes if faltando else casadas).append(r)
    # Premissa: a exceção por fornecedor prevalece sobre a regra geral de mesmas condições.
    base = lambda r: (r.cfop, r.ufs_origem, r.ufs_destino, r.ramos_fornecedor, r.ramos_loja, r.regimes)
    excecoes = {base(r) for r in casadas if r.pessoas}
    casadas = [r for r in casadas if r.pessoas or base(r) not in excecoes]
    unicas = {(r.codigo, r.cst, r.csosn, r.tributacao): r for r in casadas}
    pendencias = list(PENDENCIAS_BASE)
    if excecoes:
        pendencias.append("Exceção por fornecedor aplicada sobre a regra geral de mesmas condições (premissa).")
    if any(r.ativa is None or r.status is None for r in unicas.values()):
        pendencias.append("Status/Ativa não vieram no texto importado: regras inativas podem estar sendo consideradas.")
    return {"regras": list(unicas.values()), "dependentes": dependentes, "descartadas": descartadas,
            "criterios_nao_informados": [n for n, v in (("ramo do fornecedor", ramo_fornecedor), ("ramo da loja", ramo_loja)) if not v],
            "pendencias": pendencias}


def conferir_com_xml(aplicaveis: dict, item: dict) -> dict:
    """Compara o CST/CSOSN esperado pelo ERP com o declarado no XML do fornecedor, sem escolher entre regras."""
    regras = aplicaveis["regras"]
    declarado = {"cst": str(int(item["cst"])) if item.get("cst") else None, "csosn": item.get("csosn") or None}
    if not regras:
        estado = "depende_de_criterio" if aplicaveis["dependentes"] else "sem_regra"
        resumo = ("Só regras com restrição (operação, destinação ou fornecedor) casam: informe o critério para concluir."
                  if aplicaveis["dependentes"] else
                  "Nenhuma regra da figura casa com esta operação: peça a revisão da figura fiscal.")
    else:
        def igual(r: RegraFigura) -> bool:
            return r.csosn == declarado["csosn"] if declarado["csosn"] else (declarado["cst"] == r.cst and r.csosn is None)
        compativeis = [r for r in regras if igual(r)]
        if len(compativeis) == len(regras):
            estado, resumo = "compativel", "O tratamento do XML coincide com o esperado pela figura."
        elif not compativeis:
            estado, resumo = "divergente", "O tratamento do XML difere do esperado pela figura: confira a figura antes de lançar a entrada."
        else:
            estado, resumo = "ambiguo", "Mais de uma regra casa e só parte coincide com o XML: confirme qual o ERP aplica."
    return {"estado": estado, "resumo": resumo, "declarado_no_xml": declarado,
            "esperado_pelo_erp": [{"codigo": r.codigo, "tributacao": r.tributacao, "cst": r.cst, "csosn": r.csosn,
                                   "vigencia_inicio": r.vigencia_inicio.isoformat()} for r in regras],
            "regras_dependentes": [r.codigo or r.tributacao for r in aplicaveis["dependentes"]],
            "descartadas": aplicaveis["descartadas"],
            "criterios_nao_informados": aplicaveis["criterios_nao_informados"], "pendencias": aplicaveis["pendencias"]}
