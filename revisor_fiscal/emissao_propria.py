"""Nota de entrada emitida pela própria loja (tpNF 0): hipótese, CFOP, referência, FUNRURAL, isenção e PIS/COFINS.

Funções puras: recebem a ``Nota`` e devolvem a conferência (dict) e as mensagens. O vendedor aparece no XML
como destinatário.

Fontes, vigência e limites
- RICMS/SP, art. 136, I, "a": o contribuinte, exceto o produtor, emite a nota na entrada de mercadoria remetida
  por produtor ou por pessoa não obrigada a emitir documento fiscal, ainda que o produtor tenha emitido NF-e
  (RC 33929/2026; RC 26791/2022). Mercadoria comprada de empresa agropecuária constituída como sociedade não
  entra nessa hipótese (RC 22418/2020). A inscrição do produtor no CNPJ não o descaracteriza como pessoa física
  (Portaria CAT 117/2010, art. 2º). As demais hipóteses do art. 136 não são classificadas: ficam pendentes.
- RICMS/SP, Anexo I, art. 36: isenção de hortifrutigranjeiros em estado natural, exceto quando destinados à
  industrialização. O produto fora do estado natural é tributado (DN CAT-16/2009), e as operações internas com
  alho não são isentas (RC 20836/2019). O motor não confere a lista do artigo: sinaliza o NCM que indica produto
  congelado, seco ou conservado transitoriamente (posições 0710 a 0712 e 0811 a 0813 da TIPI) e o alho.
- FUNRURAL (Lei 8.212/1991, art. 25; LC 224/2025, art. 4º, § 4º, VI): pessoa física 1,50% até 31/03/2026 e
  1,63% a partir de 01/04/2026; pessoa jurídica 2,05% e 2,23%. Faixa carregada até 28/02/2027; fora dela, o
  cálculo fica inconclusivo. O valor é lido do texto livre (infCpl) e comparado com vNF e vProd (R$ 0,01).
- PIS/COFINS: na nota de entrada o CST é de entrada (50 a 99, tabela de CST do PIS/COFINS da EFD-Contribuições).
  CST 73 (aquisição a alíquota zero) é comparado com o mapa local de NCM (``pis_cofins.regra_ncm``).
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .models import Nota
from .pis_cofins import regra_ncm

ART136 = "https://legislacao.fazenda.sp.gov.br/Paginas/art136.aspx"
ART36 = "https://legislacao.fazenda.sp.gov.br/Paginas/an1art036.aspx"
LC224 = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp224.htm"

FUNRURAL = (  # (início, fim, pessoa física, pessoa jurídica) em %
    (date(2018, 1, 1), date(2026, 3, 31), Decimal("1.50"), Decimal("2.05")),
    (date(2026, 4, 1), date(2027, 2, 28), Decimal("1.63"), Decimal("2.23")),
)
NAO_NATURAL = {
    "0710": "produto hortícola congelado", "0711": "produto hortícola conservado transitoriamente",
    "0712": "produto hortícola seco", "0811": "fruta congelada", "0812": "fruta conservada transitoriamente",
    "0813": "fruta seca",
}
ALHO = "070320"
CST_ENTRADA_TRIBUTADA = frozenset({"50", "51", "52", "53", "54", "55", "56"})

_CITACAO = re.compile(r"nota\s+fiscal\s+n[º°o.]*\s*(\d{1,9})(?:\s*-\s*(\d{1,3}))?"
                      r"(?:\s+emitida\s+em\s+(\d{2})/(\d{2})/(\d{4}))?", re.I)
_FUNRURAL_VALOR = re.compile(r"funrural[^0-9%]{0,40}?(?:R\$\s*)?(\d{1,3}(?:\.\d{3})*,\d{2})(?!\d|\s*%)", re.I)
_FUNRURAL_ALIQUOTA = re.compile(r"funrural\s+de\s+(\d{1,2},\d{1,2})\s*%", re.I)


def _decimal(texto: str | None) -> Decimal | None:
    try:
        return Decimal(texto) if texto else None
    except InvalidOperation:
        return None


def _brl(texto: str) -> Decimal:
    return Decimal(texto.replace(".", "").replace(",", "."))


def _fmt(valor: Decimal) -> str:
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def hipotese(nota: Nota) -> dict[str, str]:
    """Hipótese de emissão da nota de entrada identificada pelos dados do XML."""
    texto = (nota.informacoes_complementares or "").lower()
    cfops = {item.cfop for item in nota.itens}
    if nota.referencias_produtor or "produtor" in texto:
        return {"codigo": "produtor", "descricao": "mercadoria remetida por produtor rural (art. 136, I, \"a\")",
                "fonte": ART136}
    if cfops and all(cfop.startswith("3") for cfop in cfops):
        return {"codigo": "importacao", "descricao": "importação (CFOP 3.xxx); confira a hipótese do art. 136",
                "fonte": ART136}
    if nota.finalidade_nfe == "4":
        return {"codigo": "devolucao", "descricao": "devolução recebida (finNFe 4); confira se o remetente não é "
                "obrigado a emitir nota", "fonte": ART136}
    return {"codigo": "nao_identificada", "descricao": "hipótese não identificada nos dados do XML", "fonte": ART136}


def _cfop(nota: Nota) -> list[str]:
    exterior = nota.uf_destinatario == "EX" or nota.destino_operacao == "3"
    mensagens = []
    for item in nota.itens:
        if not re.fullmatch(r"[0-9]{4}", item.cfop):
            continue
        if item.cfop[0] not in "123":
            mensagens.append(f"Item {item.numero}: Emissão própria: CFOP {item.cfop} é de saída, mas a nota é de "
                             "entrada (tpNF 0). Confira a natureza da operação antes de escriturar.")
        elif (item.cfop[0] == "3") != exterior:
            mensagens.append(f"Item {item.numero}: Emissão própria: CFOP {item.cfop} "
                             + ("indica importação, mas o remetente não está no exterior." if item.cfop[0] == "3"
                                else "não é de importação, mas o remetente está no exterior."))
    return mensagens


def _documento_da_chave(chave: str) -> dict[str, str]:
    return {"cuf": chave[0:2], "aamm": chave[2:6], "documento": chave[6:20], "modelo": chave[20:22],
            "serie": chave[22:25], "numero": chave[25:34]}


def _referencias(nota: Nota) -> tuple[list[dict[str, object]], list[str]]:
    remetente = nota.cnpj_destinatario or nota.cpf_destinatario or ""
    docs = [{"origem": "refNFe", "chave": chave, **_documento_da_chave(chave)} for chave in nota.referencias]
    docs += [{"origem": "refNFP", "documento": ref.get("CNPJ") or ref.get("CPF") or "", "numero": ref.get("nNF", ""),
              "serie": ref.get("serie", ""), "aamm": ref.get("AAMM", ""), "modelo": ref.get("mod", "")}
             for ref in nota.referencias_produtor]
    mensagens = []
    for doc in docs:
        if remetente and doc["documento"] and not str(doc["documento"]).endswith(remetente):
            mensagens.append(f"Emissão própria: referência {doc['origem']} de nº {int(doc['numero'] or 0)} pertence ao "
                             f"documento {doc['documento']}, diferente do remetente {remetente}. Confira o vínculo.")
    for citacao in _CITACAO.finditer(nota.informacoes_complementares or ""):
        numero, serie, _dia, mes, ano = citacao.groups()
        candidatos = [doc for doc in docs if doc["numero"] and int(doc["numero"]) == int(numero)]
        if not candidatos:
            mensagens.append(f"Emissão própria: referência ausente. O texto cita a nota nº {numero} do remetente, mas "
                             "o XML não a referencia (refNFe ou refNFP). Vincule o documento do produtor.")
            continue
        doc = candidatos[0]
        problemas = []
        if serie and doc["serie"] and int(doc["serie"]) != int(serie):
            problemas.append(f"série {int(doc['serie'])} na referência e {int(serie)} no texto")
        if ano and doc["aamm"] and doc["aamm"] != f"{ano[2:]}{mes}":
            problemas.append(f"emissão {mes}/{ano} no texto e {doc['aamm'][2:]}/20{doc['aamm'][:2]} na chave")
        if problemas:
            mensagens.append(f"Emissão própria: referência da nota nº {numero} diverge do texto ({'; '.join(problemas)}).")
        doc["citada"] = True
    return docs, mensagens


def _funrural(nota: Nota) -> tuple[dict[str, object] | None, list[str]]:
    texto = nota.informacoes_complementares or ""
    valores = list(dict.fromkeys(_brl(v) for v in _FUNRURAL_VALOR.findall(texto)))
    if not valores:
        return None, []
    faixa = next((f for f in FUNRURAL if nota.emissao and f[0] <= nota.emissao <= f[1]), None)
    bases = [b for b in (_decimal(nota.totais.get("vNF")), _decimal(nota.totais.get("vProd"))) if b]
    declarada = _FUNRURAL_ALIQUOTA.search(texto)
    resultado: dict[str, object] = {"valores": [str(v) for v in valores], "fonte": LC224,
                                    "aliquota_declarada": declarada[1].replace(",", ".") if declarada else None}
    if faixa is None or not bases:
        resultado["estado"] = "inconclusivo"
        resultado["motivo"] = "emissão fora da faixa de alíquotas carregada" if faixa is None else "valor da nota ausente"
        return resultado, []
    _, _, pf, pj = faixa
    resultado.update(aliquotas={"pessoa_fisica": str(pf), "pessoa_juridica": str(pj)}, base=str(bases[0]))

    def enquadra(valor: Decimal) -> str | None:
        for rotulo, aliquota in (("pessoa física", pf), ("pessoa jurídica", pj)):
            if any(abs(valor - (base * aliquota / 100).quantize(Decimal("0.01"))) <= Decimal("0.01") for base in bases):
                return f"{_fmt(aliquota)}% ({rotulo})"
        return None

    leituras = {v: enquadra(v) for v in valores}
    resultado["leituras"] = {str(v): leitura for v, leitura in leituras.items()}
    resultado["estado"] = "verificado" if len(valores) == 1 and leituras[valores[0]] else "divergente"
    if resultado["estado"] == "verificado":
        return resultado, []
    partes = [f"R$ {_fmt(v)} " + (f"corresponde a {leitura} de R$ {_fmt(bases[0])}" if leitura else
                                  f"equivale a {_fmt(v / bases[0] * 100)}% e não corresponde às alíquotas vigentes")
              for v, leitura in leituras.items()]
    inicio = ("o texto cita valores diferentes de FUNRURAL" if len(valores) > 1 else "o valor de FUNRURAL citado")
    return resultado, [f"Emissão própria: FUNRURAL: {inicio}: {'; '.join(partes)}. Alíquotas vigentes: "
                       f"{_fmt(pf)}% (pessoa física) e {_fmt(pj)}% (pessoa jurídica), LC 224/2025. Confira o valor "
                       f"retido e corrija o texto da nota. {LC224}"]


def _isencao(nota: Nota) -> list[str]:
    mensagens = []
    for item in nota.itens:
        if item.cst not in ("40", "41"):
            continue
        if item.ncm.startswith(ALHO) and nota.uf_destinatario == nota.uf_emitente:
            mensagens.append(f"Item {item.numero}: Emissão própria: isenção do art. 36 (Anexo I) não alcança alho "
                             f"em operação interna (RC 20836/2019), mas o item veio no CST {item.cst}. {ART36}")
        elif estado := NAO_NATURAL.get(item.ncm[:4]):
            mensagens.append(f"Item {item.numero}: Emissão própria: isenção do art. 36 (Anexo I) exige produto em "
                             f"estado natural, e o NCM {item.ncm} indica {estado}. Se o produto é fresco, corrija o "
                             "NCM; se não é, a operação é tributada (DN CAT-16/2009). Confira também as exceções "
                             f"do § 3º do artigo. {ART36}")
    return mensagens


def _pis_cofins(nota: Nota) -> list[str]:
    mensagens = []
    for item in nota.itens:
        cst = item.pis.get("CST") or item.cofins.get("CST")
        if not cst:
            continue
        if cst < "50":
            mensagens.append(f"Item {item.numero}: Emissão própria: PIS/COFINS com CST {cst}, que é de saída, em nota de "
                             "entrada. Use o CST de entrada (50 a 99) que corresponde à aquisição.")
            continue
        regra = regra_ncm(item.ncm)
        zero = regra is not None and regra["tratamento"] == "aliquota_zero" and not regra.get("condicao")
        if cst == "73" and regra is None:
            mensagens.append(f"Item {item.numero}: Emissão própria: PIS/COFINS CST 73 (aquisição a alíquota zero), mas "
                             f"o mapa local não traz alíquota zero para o NCM {item.ncm}. Confira o fundamento ou o NCM.")
        elif cst in CST_ENTRADA_TRIBUTADA and zero:
            mensagens.append(f"Item {item.numero}: Emissão própria: PIS/COFINS CST {cst} (aquisição com crédito), mas o "
                             f"NCM {item.ncm} tem alíquota zero ({regra['norma']}). Sem contribuição na venda, não há "
                             "crédito: confira o CST 73.")
    return mensagens


def conferir_emissao_propria(nota: Nota) -> tuple[dict[str, object] | None, list[str]]:
    """Conferência da nota de entrada emitida pela loja e mensagens para os alertas. None fora de tpNF 0."""
    if not nota.emissao_propria:
        return None, []
    tipo = hipotese(nota)
    referencias, msg_referencias = _referencias(nota)
    funrural, msg_funrural = _funrural(nota)
    mensagens = []
    if tipo["codigo"] == "nao_identificada":
        mensagens.append("Emissão própria: hipótese não identificada. A loja emitiu a nota da própria entrada (tpNF 0), "
                         "mas o XML não indica produtor rural, importação ou devolução. Confira se a operação está "
                         f"entre as hipóteses do art. 136 do RICMS/SP; se o vendedor emite nota, a entrada é a dele. {ART136}")
    mensagens += _cfop(nota) + msg_referencias + msg_funrural + _isencao(nota) + _pis_cofins(nota)
    conferencia: dict[str, object] = {
        "hipotese": tipo,
        "remetente": {"nome": nota.nome_destinatario, "cnpj": nota.cnpj_destinatario, "cpf": nota.cpf_destinatario,
                      "ie": nota.ie_destinatario, "uf": nota.uf_destinatario},
        "referencias": referencias,
        "funrural": funrural,
    }
    if tipo["codigo"] == "produtor":
        observacoes = [
            "A nota de entrada é obrigatória mesmo quando o produtor emitiu NF-e (RC 33929/2026).",
            "CNPJ do produtor não o descaracteriza como pessoa física (Portaria CAT 117/2010, art. 2º); empresa "
            "agropecuária constituída como sociedade emite a própria nota e não cabe a nota de entrada (RC 22418/2020).",
        ]
        if not referencias:
            observacoes.append("Nenhum documento do produtor referenciado: confirme se ele emitiu NF-e ou nota de "
                               "produtor e, se emitiu, vincule-o.")
        conferencia["observacoes"] = observacoes
    return conferencia, mensagens
