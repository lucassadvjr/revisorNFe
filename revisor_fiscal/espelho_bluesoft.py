"""Espelho somente leitura das regras fiscais de uma figura fiscal do Bluesoft ERP.

Modelo observado nas telas do ERP (Cadastro de produto > Figura Fiscal; Fiscal > Regras Fiscais):
produto -> figura fiscal -> várias regras. Cada regra casa por CFOP de entrada, UF de origem e destino,
ramo de atividade do fornecedor, ramo da loja, regime tributário e vigência, e resulta em um CST/CSOSN.
O ERP informa que as regras fiscais valem, por ora, apenas para a movimentação de entrada.

Fonte: telas e texto copiados do Bluesoft pelo usuário (02/12/2026). Não há documentação oficial lida.

Premissas NÃO confirmadas (cada uma aparece no resultado em ``pendencias``):
- "Regime Tributário" da regra é o do fornecedor (CSOSN 900 aparece só em regras "Simples").
- A coluna de valor "Não" entre a tributação e a vigência não foi identificada e é guardada sem interpretação.
- Precedência: entre regras de mesmas condições, vale a de início de vigência mais recente até a data da
  nota. Fim de vigência, regras por fornecedor/NCM/portaria e a escolha quando duas condições
  diferentes casam não foram observados.
O módulo orienta a conferência; não escreve no ERP.
"""
from dataclasses import dataclass
from datetime import date, datetime
import re

_CFOP = re.compile(r"^(\d\.\d{3}) - ")
_TRIBUTACAO = re.compile(r"^(\d{2,3}) - (?:SN (\d{3}) - )?")
CAMPOS_BLOCO = 9
PENDENCIAS = (
    "Regime tributário da regra tratado como o do fornecedor (a confirmar).",
    "Precedência entre regras que casam ao mesmo tempo não foi observada no ERP.",
    "Regras por fornecedor, NCM, portaria CAT e fim de vigência não estão no texto importado.",
)


@dataclass(frozen=True)
class RegraFigura:
    """Uma linha de "Regras fiscais da figura fiscal" do Bluesoft."""
    cfop: str
    uf_origem: str
    uf_destino: str
    ramos_fornecedor: frozenset[str]
    ramo_loja: str
    regime: str  # "simples" ou "normal"
    tributacao: str  # texto original, ex.: "040 - SN 102 - Aliq. Zero"
    cst: str  # sem zero à esquerda: "40", "90"
    csosn: str | None
    coluna_nao_identificada: str
    vigencia_inicio: date

    @property
    def condicoes(self) -> tuple:
        return (self.cfop, self.uf_origem, self.uf_destino, self.ramos_fornecedor, self.ramo_loja, self.regime)


def _regime(texto: str) -> str:
    chave = texto.strip().casefold()
    if chave.startswith("simples"):
        return "simples"
    if chave.startswith("regime normal") or chave == "normal":
        return "normal"
    raise ValueError(f"Regime tributário desconhecido: {texto!r}")


def importar_regras(texto: str) -> list[RegraFigura]:
    """Lê o texto copiado da grade de regras (9 linhas por regra, começando no CFOP)."""
    linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    inicios = [i for i, linha in enumerate(linhas) if _CFOP.match(linha)]
    if not inicios:
        raise ValueError("Nenhuma regra encontrada: cada bloco deve começar com o CFOP, ex.: '1.102 - Compra no Estado'.")
    regras = []
    for posicao, inicio in enumerate(inicios):
        fim = inicios[posicao + 1] if posicao + 1 < len(inicios) else len(linhas)
        bloco = linhas[inicio:fim]
        if len(bloco) != CAMPOS_BLOCO:
            raise ValueError(f"Regra {bloco[0]!r}: esperava {CAMPOS_BLOCO} linhas, encontrei {len(bloco)}.")
        cfop, origem, destino, ramos, loja, regime, tributacao, coluna, vigencia = bloco
        trib = _TRIBUTACAO.match(tributacao)
        if not trib:
            raise ValueError(f"Tributação não reconhecida: {tributacao!r}")
        regras.append(RegraFigura(
            cfop=_CFOP.match(cfop)[1], uf_origem=origem.upper(), uf_destino=destino.upper(),
            ramos_fornecedor=frozenset(r.strip().casefold() for r in ramos.split(",")),
            ramo_loja=loja.strip().casefold(), regime=_regime(regime), tributacao=tributacao,
            cst=str(int(trib[1])), csosn=trib[2], coluna_nao_identificada=coluna,
            vigencia_inicio=datetime.strptime(vigencia, "%d/%m/%Y").date()))
    return regras


def regras_aplicaveis(regras: list[RegraFigura], *, cfop: str, uf_origem: str, uf_destino: str, data: date,
                      regime_fornecedor: str, ramo_fornecedor: str | None = None,
                      ramo_loja: str | None = None) -> dict:
    """Regras que casam com a operação. Critérios não informados não filtram e ficam listados."""
    nao_informados = [nome for nome, valor in (("ramo do fornecedor", ramo_fornecedor), ("ramo da loja", ramo_loja)) if not valor]
    casadas = [r for r in regras
               if r.cfop == cfop and r.uf_origem == uf_origem.upper() and r.uf_destino == uf_destino.upper()
               and r.regime == regime_fornecedor and r.vigencia_inicio <= data
               and (not ramo_fornecedor or ramo_fornecedor.casefold() in r.ramos_fornecedor)
               and (not ramo_loja or ramo_loja.casefold() == r.ramo_loja)]
    # Mesmas condições em vigências diferentes: fica a de início mais recente até a data (premissa).
    ultima: dict[tuple, date] = {}
    for r in casadas:
        ultima[r.condicoes] = max(ultima.get(r.condicoes, r.vigencia_inicio), r.vigencia_inicio)
    vigentes = [r for r in casadas if r.vigencia_inicio == ultima[r.condicoes]]
    unicas = list(dict.fromkeys((r.condicoes, r.cst, r.csosn, r.vigencia_inicio) for r in vigentes))
    resultados = [next(r for r in vigentes if (r.condicoes, r.cst, r.csosn, r.vigencia_inicio) == chave) for chave in unicas]
    return {"regras": resultados, "criterios_nao_informados": nao_informados, "pendencias": list(PENDENCIAS)}


def conferir_com_xml(aplicaveis: dict, item: dict) -> dict:
    """Compara o CST/CSOSN esperado pelo ERP com o declarado no XML do fornecedor, sem escolher entre regras."""
    regras = aplicaveis["regras"]
    declarado = {"cst": str(int(item["cst"])) if item.get("cst") else None, "csosn": item.get("csosn") or None}
    if not regras:
        estado, resumo = "sem_regra", "Nenhuma regra da figura casa com esta operação: peça a revisão da figura fiscal."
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
            "esperado_pelo_erp": [{"tributacao": r.tributacao, "cst": r.cst, "csosn": r.csosn,
                                   "vigencia_inicio": r.vigencia_inicio.isoformat()} for r in regras],
            "criterios_nao_informados": aplicaveis["criterios_nao_informados"], "pendencias": aplicaveis["pendencias"]}
