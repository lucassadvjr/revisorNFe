"""Orientação de conferência da entrada no ERP, por item, a partir do resultado da revisão.

Separa três camadas pedidas pelo fluxo de entrada:
1. o que o fornecedor declarou no XML (CFOP, CST/CSOSN, cBenef, carga);
2. a regra que se aplica à loja destinatária (CFOP de entrada e crédito, pela finalidade e regime);
3. o que confrontar com o pedido de compra (vínculo xPed/nItemPed, unidades, carga efetiva).

Regra simplificada e não exaustiva. Fontes: Tabela de CFOP (Convênio s/nº de 1970 e Ajustes
SINIEF), LC 87/1996 arts. 20 e 33 e LC 123/2006 art. 23. A indicação de Simples com ICMS no DAS
pressupõe o enquadramento vigente da loja. Pendências: CFOPs de operações especiais (remessas,
devoluções, consignação), crédito de ICMS-ST por ressarcimento e regras próprias da loja no ERP.
O Revisor orienta a conferência; não efetua lançamento.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from .acordos_st import vencimento_entrada, vencimento_entrada_rpa, vencimento_entrada_simples
from .aliquotas_sp import avisos as avisos_aliquota
from .iva_st_sp import iva_st_oficial
from .interestadual import ALIQUOTA_INTERNA_PADRAO, difal_contribuinte, st_na_entrada
from .tabela_loja import carregar, consultar, resumo
from .embalagem import analisar_embalagem, observacoes_gtin
from .pis_cofins import credito_entrada
from typing import Any

FINALIDADES = {
    "revenda": "Revenda",
    "industrializacao": "Industrialização",
    "uso_consumo": "Uso e consumo",
    "ativo": "Ativo imobilizado",
}
# Sufixo do CFOP de entrada (após o dígito 1 interno / 2 interestadual): (sem ST, com ST).
SUFIXOS = {
    "revenda": ("102", "403"),
    "industrializacao": ("101", "401"),
    "uso_consumo": ("556", "407"),
    "ativo": ("551", "406"),
}
CFOP_ST = frozenset({"5401", "5402", "5403", "5405", "6401", "6402", "6403", "6404"})
CST_ST = frozenset({"10", "30", "60", "70"})
CSOSN_ST = frozenset({"201", "202", "203", "500"})
CST_SEM_DESTAQUE = frozenset({"40", "41", "50"})
CSOSN_SEM_CREDITO = frozenset({"102", "103", "300", "400"})


def _moeda(valor: Any) -> str | None:
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return None
    if not numero.is_finite():
        return None
    return f"R$ {numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _quantidade(valor: Any) -> str:
    try:
        numero = Decimal(str(valor)).normalize()
    except (InvalidOperation, ValueError):
        return str(valor)
    if not numero.is_finite():
        return str(valor)
    return f"{numero:f}".replace(".", ",")


def _percentual(valor: Any) -> str:
    return str(valor).replace(".", ",") + "%"


def _com_st(item: dict) -> bool:
    return (item.get("cfop") in CFOP_ST or item.get("cst") in CST_ST or item.get("csosn") in CSOSN_ST
            or item.get("icms_st") is not None or item.get("icms_st_retido") is not None)


def _declarado(item: dict) -> str:
    """CFOP, CST/CSOSN, cBenef, carga, ST e CST do PIS/COFINS declarados pelo fornecedor."""
    partes = [f"CFOP {item.get('cfop')}"]
    if item.get("cst"):
        partes.append(f"CST {item['cst']}")
    if item.get("csosn"):
        partes.append(f"CSOSN {item['csosn']}")
    if item.get("cbenef"):
        partes.append(f"cBenef {item['cbenef']}")
    carga = item.get("carga_efetiva_xml") or item.get("carga_nominal_xml")
    if carga is not None:
        partes.append(f"carga {_percentual(carga)}")
    if item.get("valor_icms") not in (None, ""):
        partes.append(f"ICMS próprio no XML {_moeda(item['valor_icms'])}")
    if item.get("icms_st"):
        partes.append(f"ICMS-ST {_moeda(item['icms_st'])}")
    if (pis := item.get("pis") or {}).get("CST"):
        partes.append(f"PIS/COFINS CST {pis['CST']}")
    return " · ".join(partes)


# CFOPs de saída do fornecedor cuja entrada não segue a regra de venda (Convênio s/nº de 15/12/1970,
# Anexo II, CFOP). Valor: (sufixo da entrada por finalidade, ou fixo; motivo).
DEVOLUCOES = {"201": "Devolução de venda de produção própria", "202": "Devolução de venda de mercadoria de terceiros",
              "410": "Devolução de venda de produção própria com ST", "411": "Devolução de venda de mercadoria com ST"}
ESPECIAIS = {
    "116": ({"revenda": "117", "industrializacao": "116"}, "Compra originada de encomenda para recebimento futuro: "
            "entrada real da mercadoria faturada antes no CFOP 1.922/2.922; confira a nota de simples faturamento."),
    "117": ({"revenda": "117", "industrializacao": "116"}, "Compra originada de encomenda para recebimento futuro: "
            "entrada real da mercadoria faturada antes no CFOP 1.922/2.922; confira a nota de simples faturamento."),
    "922": ("922", "Simples faturamento de compra para recebimento futuro: registra a compra sem entrada de "
            "mercadoria; o estoque entra na nota de remessa (1.116/1.117)."),
    "118": ({"revenda": "118"}, "Venda à ordem: compra pelo adquirente originário, entregue pelo vendedor remetente "
            "ao destinatário; confira a nota de remessa vinculada."),
    "119": ({"revenda": "121", "industrializacao": "120"}, "Venda à ordem: compra já recebida do vendedor remetente "
            "(nota 1.923); vincule as duas notas."),
    "120": ({"revenda": "121", "industrializacao": "120"}, "Venda à ordem: compra já recebida do vendedor remetente "
            "(nota 1.923); vincule as duas notas."),
    "923": ("923", "Remessa do vendedor remetente em venda à ordem: a compra é registrada na nota do adquirente "
            "originário (1.120/1.121)."),
}
TRANSFERENCIA = ("Transferência entre estabelecimentos do mesmo titular: não é fato gerador do ICMS desde 01/01/2024 "
                 "(LC 87/96, art. 12, § 4º, incluído pela LC 204/2023). Em remessa interestadual, o valor no campo do "
                 "ICMS é a transferência de crédito; confira o tratamento adotado (art. 12, § 5º).")
# Na transferência, o CFOP de entrada segue a destinação no estabelecimento que recebe (tabela de CFOP, Convênio
# s/nº de 15/12/1970, anexo do Ajuste SINIEF 07/2001): (sem ST, com ST); uso, consumo e ativo não têm código com ST.
TRANSFERENCIAS = frozenset({"151", "152", "408", "409", "552", "557"})
SUFIXOS_TRANSFERENCIA = {
    "revenda": ("152", "409"),
    "industrializacao": ("151", "408"),
    "uso_consumo": ("557", "557"),
    "ativo": ("552", "552"),
}
SEM_ENTRADA_9 = frozenset({"929", "931", "932", "933"})
NOMES_9 = {"908": "comodato", "909": "retorno de comodato", "910": "bonificação, doação ou brinde",
           "911": "amostra grátis", "912": "demonstração", "913": "retorno de demonstração", "915": "conserto",
           "916": "retorno de conserto", "920": "vasilhame ou sacaria", "921": "devolução de vasilhame ou sacaria",
           "949": "outra saída não especificada"}


# Combustíveis e lubrificantes têm grupo próprio na tabela de CFOP: saídas 5/6.651 a 5/6.656 e 5/6.667; entradas
# 1/2.651 (industrialização), 1/2.652 (comercialização) e 1/2.653 (consumidor ou usuário final).
COMBUSTIVEIS = frozenset({"651", "652", "653", "654", "655", "656", "667"})
COMBUSTIVEL_CONSUMIDOR_FINAL = frozenset({"653", "656", "667"})
SUFIXOS_COMBUSTIVEL = {"industrializacao": "651", "revenda": "652", "uso_consumo": "653"}


def _combustivel(cfop: str, digito: str, finalidade: str) -> tuple[str | None, str]:
    motivo = "Compra de combustível ou lubrificante: a entrada usa o grupo 1/2.65x da tabela de CFOP."
    if finalidade not in SUFIXOS_COMBUSTIVEL:
        return None, (motivo + " Para ativo ou sem finalidade informada, confirme o CFOP com o contador "
                      "(1/2.653 para consumo próprio).")
    if finalidade != "uso_consumo" and cfop[1:] in COMBUSTIVEL_CONSUMIDOR_FINAL:
        motivo += (f" O fornecedor emitiu {cfop[0]}.{cfop[1:]}, venda a consumidor ou usuário final: confirme a "
                   "destinação antes de lançar como revenda ou industrialização.")
    return f"{digito}.{SUFIXOS_COMBUSTIVEL[finalidade]}", motivo


def _transferencia(cfop: str, digito: str, finalidade: str, st: bool) -> tuple[str | None, str]:
    sufixo = cfop[1:]
    st = st or sufixo in ("408", "409")
    if finalidade not in SUFIXOS_TRANSFERENCIA:
        sugestao = SUFIXOS_TRANSFERENCIA["revenda"][st]
        return None, f"Informe a finalidade da compra. Se for revenda: {digito}.{sugestao}. {TRANSFERENCIA}"
    destino = SUFIXOS_TRANSFERENCIA[finalidade][st]
    if destino == sufixo:
        return f"{digito}.{destino}", TRANSFERENCIA
    return f"{digito}.{destino}", (f"{FINALIDADES[finalidade]}: o fornecedor transferiu como {cfop[0]}.{sufixo}, mas a "
                                   "entrada segue a destinação no estabelecimento que recebe; confirme a destinação. "
                                   + TRANSFERENCIA)


def _cfop_especial(cfop: str, digito: str, finalidade: str, st: bool = False) -> tuple[str | None, str] | None:
    """Entrada para devoluções, transferências, entrega futura, venda à ordem e outras saídas (grupo 9)."""
    sufixo = cfop[1:]
    if sufixo in TRANSFERENCIAS:
        return _transferencia(cfop, digito, finalidade, st)
    if sufixo in COMBUSTIVEIS:
        return _combustivel(cfop, digito, finalidade)
    if sufixo in DEVOLUCOES:
        return f"{digito}.{sufixo}", (DEVOLUCOES[sufixo] + ": vincule a NF-e de venda referenciada; o crédito do "
                                       "ICMS fica limitado ao débito da venda original.")
    if sufixo in ESPECIAIS:
        destino, motivo = ESPECIAIS[sufixo]
        if isinstance(destino, dict):
            if finalidade not in destino:
                return None, motivo + " Para uso, consumo ou ativo, confirme o CFOP com o contador."
            destino = destino[finalidade]
        return f"{digito}.{destino}", motivo
    if cfop[1] == "9":
        if sufixo in SEM_ENTRADA_9:
            return None, f"CFOP {cfop} não gera entrada de mercadoria; confira a natureza da operação."
        nome = NOMES_9.get(sufixo, "operação sem venda")
        return f"{digito}.{sufixo}", f"Operação sem venda ({nome}): confira o pedido, o estoque e o retorno previsto."
    return None


def _cfop_entrada(item: dict, interna: bool, finalidade: str, finalidade_nfe: str | None = None,
                  tipo_operacao: str | None = None) -> tuple[str | None, str]:
    cfop = str(item.get("cfop") or "")
    digito = "1" if interna else "2"
    if tipo_operacao == "0" and len(cfop) == 4 and cfop[0] in "123":
        return f"{cfop[0]}.{cfop[1:]}", ("Nota de entrada emitida pela própria loja (tpNF 0): o CFOP do XML já é o "
                                         "da entrada. Confirme que a loja é a emitente e que o destinatário é o vendedor.")
    if len(cfop) != 4 or cfop[0] not in "56":
        return None, f"CFOP {cfop or 'ausente'} não é de saída para o destinatário; confira a natureza da operação."
    if finalidade_nfe == "3":
        return None, ("Nota de ajuste (finNFe 3): não há circulação de mercadoria; trate o lançamento com o contador "
                      "e vincule a NF-e referenciada.")
    if (especial := _cfop_especial(cfop, digito, finalidade, _com_st(item))) is not None:
        if finalidade_nfe == "4" and cfop[1:] not in DEVOLUCOES:
            return especial[0], "Nota de devolução (finNFe 4) com CFOP que não é de devolução: confira. " + especial[1]
        return especial
    if finalidade_nfe == "4":
        return None, f"Nota de devolução (finNFe 4) com CFOP {cfop} de venda: confira a natureza antes da entrada."
    if cfop[1] not in "14":
        return None, f"CFOP {cfop} não é de venda; confira remessa, devolução ou outra natureza antes da entrada."
    st = _com_st(item)
    if not finalidade:
        sufixo = SUFIXOS["revenda"][st]
        return None, (f"Informe a finalidade da compra. Se for revenda: {digito}.{sufixo}"
                      + (" (mercadoria com ST)." if st else "."))
    sufixo = SUFIXOS[finalidade][st]
    motivo = f"{FINALIDADES[finalidade]}{' de mercadoria com ST' if st else ''}, operação {'interna' if interna else 'interestadual'}."
    if finalidade_nfe == "2":
        motivo = ("Nota complementar (finNFe 2): lance como complemento da entrada da NF-e referenciada, sem "
                  "movimentar estoque. " + motivo)
    return f"{digito}.{sufixo}", motivo


def _credito(item: dict, finalidade: str, regime_destinatario: str) -> str:
    if regime_destinatario in ("simples_nacional", "mei"):
        return ("Loja no Simples Nacional com ICMS no DAS: crédito de ICMS na entrada de R$ 0,00 "
                "(LC 123/2006, art. 23). Preserve os valores do XML no confronto com o pedido.")
    if finalidade == "uso_consumo":
        return "Sem crédito de ICMS: material de uso e consumo (LC 87/96, art. 33, I)."
    if regime_destinatario in ("", "a_confirmar", None):
        return "Confirme o regime da loja na data da operação antes de definir o crédito de ICMS."
    if item.get("csosn"):
        return _credito_simples(item, finalidade)
    if item.get("cst") == "51":
        return _credito_diferimento(item)
    if _com_st(item) and item.get("cst") not in ("00", "20"):
        if finalidade == "ativo":
            return ("Ativo imobilizado com ICMS-ST: o crédito via CIAP (1/48 por mês) do imposto próprio "
                              "destacado e do retido segue regra própria do RICMS/SP; confirme com o contador.")
        return "Sem crédito: mercadoria com ICMS-ST; a saída subsequente não tem débito próprio."
    if item.get("cst") in CST_SEM_DESTAQUE:
        return "Sem ICMS destacado no item; não há crédito a apropriar."
    if item.get("valor_icms"):
        texto = f"Crédito do ICMS destacado: {_moeda(item['valor_icms'])}"
        carga = item.get("carga_efetiva_xml")
        if carga:
            texto += f" (carga efetiva {_percentual(carga)})"
        if finalidade == "ativo":
            texto += ", apropriado em 1/48 por mês no CIAP (LC 87/96, art. 20, § 5º)"
        return texto + "."
    return "Sem valor de ICMS no item; confira a regra de crédito no pedido."


# LC 123/2006, art. 23, § 1º: a transferência do crédito do Simples pressupõe aquisição para comercialização
# ou industrialização. CSOSN 201, 202 e 203 indicam cobrança por ST (MOC 7.0, tabela de CSOSN).
FINALIDADES_CREDITO_SIMPLES = frozenset({"revenda", "industrializacao"})
CSOSN_COM_ST = frozenset({"201", "202", "203"})


def _credito_simples(item: dict, finalidade: str) -> str:
    """Crédito de fornecedor do Simples: finalidade, permissão no XML, valor e ST avaliados separadamente."""
    csosn = item["csosn"]
    st = csosn in CSOSN_COM_ST or _com_st(item)
    retencao = " A mercadoria tem ICMS-ST, que é tratado à parte do crédito próprio." if st else ""
    if csosn in CSOSN_SEM_CREDITO | {"202", "203"}:
        return f"Fornecedor do Simples sem permissão de crédito no item (CSOSN {csosn}).{retencao}"
    valor = item.get("credito_simples")
    if not valor:
        return (f"Fornecedor do Simples (CSOSN {csosn}) sem vCredICMSSN no item: o crédito é só o "
                "valor informado nesse campo (LC 123/2006, art. 23); sem ele, não há crédito." + retencao)
    from .credito_simples import campos_credito_invalidos

    invalidos = campos_credito_invalidos(valor, item.get("percentual_credito"))
    conferencia = item.get("conferencia_credito_simples") or {}
    if invalidos or conferencia.get("estado") in {"sem dados", "incompleto"}:
        detalhe = ", ".join(invalidos) or "base de cálculo"
        return f"Crédito do Simples a confirmar: confira {detalhe} antes de apropriar.{retencao}"
    informado = _moeda(valor) + (f" ({_percentual(item['percentual_credito'])})" if item.get("percentual_credito") else "")
    if not finalidade:
        return (f"Informe a finalidade da compra: o XML informa crédito do Simples de {informado} (CSOSN {csosn}), que só "
                "se transfere em compra para comercialização ou industrialização (LC 123/2006, art. 23, § 1º).")
    if finalidade not in FINALIDADES_CREDITO_SIMPLES:
        return (f"Sem crédito do Simples: o XML informa {informado} (CSOSN {csosn}), mas a transferência do art. 23, "
                f"§ 1º, da LC 123/2006 vale para comercialização ou industrialização, não para {FINALIDADES[finalidade].lower()}.")
    if st:
        return (f"O XML informa crédito do Simples de {informado} (vCredICMSSN, CSOSN {csosn}) e ICMS-ST retido. São "
                "questões separadas: a permissão no XML não basta, porque na revenda de mercadoria com ST a saída "
                "seguinte não tem débito próprio. Confirme com o contador antes de apropriar o crédito.")
    if conferencia.get("estado") == "divergente":
        return (f"Crédito do Simples a confirmar: o XML informa {informado}, mas a conta não fecha "
                f"({' '.join(conferencia.get('motivos') or [])}). Aproprie no máximo o valor informado e só depois "
                "de o fornecedor confirmar o cálculo (LC 123/2006, art. 23, § 1º: limite do ICMS devido no Simples).")
    return f"Crédito do Simples permitido: {informado}."


def _credito_diferimento(item: dict) -> str:
    """CST 51: separa diferimento total, parcial (com ICMS próprio destacado) e dados insuficientes."""
    campos = (item.get("conferencia_diferimento") or {}).get("campos") or {}
    try:
        destacado = Decimal(str(item.get("valor_icms") or "0"))
        percentual = Decimal(campos["pDif"]) if campos.get("pDif") else None
    except InvalidOperation:
        destacado, percentual = Decimal(0), None
    if destacado > 0:
        parcela = f", diferimento de {_percentual(percentual)}" if percentual is not None else ""
        return (f"Diferimento parcial (CST 51{parcela}): crédito do ICMS destacado de {_moeda(item['valor_icms'])}, "
                "sujeito às condições de apropriação da operação; a parcela diferida não gera crédito.")
    if percentual is not None and percentual >= 100:
        return ("ICMS com diferimento total (CST 51): sem imposto destacado, não há crédito; o imposto diferido é "
                "devido na etapa seguinte, conforme a regra do diferimento.")
    return ("Dados insuficientes do diferimento (CST 51): confira vICMSOp, pDif e vICMS no XML antes de definir "
            "o crédito.")


def _ressalva_credito(item: dict, erros: list[str]) -> str:
    """Aviso de que o motor registrou divergência no item; o valor do crédito vem do XML e não foi validado."""
    numero = item.get("numero")
    com_erro = any(str(msg).startswith(f"Item {numero}: ") for msg in erros)
    carga_invertida = (item.get("conferencia_carga") or {}).get("estado") == "predbc_invertido"
    if com_erro or carga_invertida:
        return " Atenção: o motor registrou divergência neste item. Confirme o valor do crédito antes de lançar."
    return ""


def _confrontos(item: dict) -> list[str]:
    conferir = []
    if item.get("pedido"):
        conferir.append(f"Pedido {item['pedido']}" + (f", item {item['item_pedido']}" if item.get("item_pedido") else "")
                        + " informado pelo fornecedor.")
    else:
        conferir.append("XML sem número do pedido (xPed): vincule o pedido manualmente.")
    carga = item.get("conferencia_carga") or {}
    if carga.get("estado") == "predbc_invertido":
        conferir.append(f"pRedBC do XML não explica o destaque: configure a regra pela carga efetiva "
                        f"{_percentual(carga['carga_efetiva'])}, não por redução de {_percentual(carga['pRedBC'])}.")
    return conferir


def _data_emissao(valor: object) -> date | None:
    try:
        return date.fromisoformat(str(valor)[:10]) if valor else None
    except ValueError:
        return None


def _detalhes(item: dict) -> tuple[list[str], dict[str, Any]]:
    """Linhas próprias do item (quantidade, embalagem, custo e GTIN), que não se agrupam com outros itens."""
    embalagem = analisar_embalagem(item)
    linhas = []
    if item.get("v_prod") and item.get("q_com"):
        linhas.append(" ".join(filter(None, ("Quantidade", _quantidade(item["q_com"]), item.get("u_com"))))
                      + f" · valor {_moeda(item['v_prod'])}.")
    linhas += embalagem.pop("linhas")
    linhas += observacoes_gtin(item.get("gtin"), item.get("gtin_trib"), item.get("codigo_produto"))
    return linhas, embalagem


@dataclass(frozen=True)
class _Contexto:
    """Dados da nota e da loja que valem para todos os itens da orientação."""
    finalidade: str
    regime: str
    interna: bool
    uf_emitente: str
    finalidade_nfe: str | None
    emissao: date | None
    erros: tuple[str, ...] = ()
    tipo_operacao: str | None = None


def _texto_tabela(linha: dict) -> str:
    """Resumo da linha da tabela da loja aplicada ao item."""
    return (f"Tabela da loja ({linha['tipo']} {linha['chave']}): alíquota interna {_percentual(linha['aliquota_interna'])}"
            + (f", carga efetiva {_percentual(linha['carga_efetiva'])}" if linha.get("carga_efetiva") else "")
            + {True: ", na ST em SP", False: ", fora da ST em SP", None: ""}[linha.get("st")]
            + (f", IVA-ST {_percentual(linha['iva_st'])}" if linha.get("iva_st") else "") + ".")


def _impostos_na_entrada(item: dict, ctx: _Contexto, linha: dict | None, detalhes: list[str],
                         cfop: str | None, motivo: str) -> tuple[dict | None, dict | None, str | None, str]:
    """DIFAL (uso e consumo, ativo) e ICMS-ST na entrada (art. 426-A); ajusta o CFOP quando a tabela indica ST."""
    aliquota = Decimal(linha["aliquota_interna"]) if linha else ALIQUOTA_INTERNA_PADRAO
    referencia = linha["referencia"] if linha else None
    na_st = linha.get("st") if linha else None
    origem_st = "Tabela da loja"
    iva = Decimal(linha["iva_st"]) if linha and linha.get("iva_st") else None
    # Sem IVA na tabela da loja: IVA-ST oficial da portaria do segmento (CEST listado = mercadoria na ST em SP).
    if iva is None and na_st is not False and (oficial := iva_st_oficial(item.get("cest"), ctx.emissao)):
        iva, ato = oficial
        referencia = f"{referencia}; {ato}" if referencia else ato
        if na_st is None:
            origem_st = ato.split(",")[0]
        na_st = True
    difal = st_entrada = None
    revenda = ctx.finalidade in ("revenda", "")
    if not ctx.interna and ctx.uf_emitente not in ("", "EX"):
        if ctx.finalidade in ("uso_consumo", "ativo") and (difal := difal_contribuinte(item, aliquota, referencia)):
            detalhes.append(difal["texto"] + (" Se o ICMS-ST retido já incluir o diferencial (Convênio ICMS 142/2018),"
                                              " não recolha em duplicidade." if _com_st(item) else "")
                            + (" Loja do Simples: confirme a forma de cálculo do diferencial (LC 123/2006, art. 13,"
                               " § 1º, XIII, h)." if ctx.regime in ("simples_nacional", "mei") else ""))
            if not linha:
                detalhes.extend(avisos_aliquota(item.get("ncm")))
        elif (revenda and not _com_st(item) and str(item.get("cfop", "")).startswith("6")
              and na_st is True
              and (st_entrada := st_na_entrada(item, aliquota, iva, referencia))):
            detalhes.append(st_entrada["texto"])
            simples = ctx.regime in ("simples_nacional", "mei")
            if venc := (vencimento_entrada_simples(ctx.emissao) if simples
                         else vencimento_entrada(ctx.emissao) or vencimento_entrada_rpa(ctx.emissao)):
                st_entrada["vencimento"] = venc
                detalhes.append(f"Vencimento do ICMS-ST na entrada: {_data_br(venc['data'])} ({venc['regra']}, "
                                f"contado da {venc['base']}; {venc['fonte']}).")
            else:
                detalhes.append("Prazo de recolhimento do ICMS-ST na entrada não configurado (acordos-st-sp.json, "
                                "prazos.entrada_426a): confirme o vencimento com o contador.")
            if cfop and cfop.endswith(".102"):
                cfop = cfop[:2] + "403"
                motivo = (f"Compra para comercialização de mercadoria na ST em SP (pela {"tabela da loja" if origem_st == "Tabela da loja" else origem_st}), "
                          "operação interestadual.")
        elif revenda and na_st is None and item.get("cest") and not _com_st(item) and str(item.get("cfop", "")).startswith("6"):
            detalhes.append("Enquadramento em ST a confirmar. Confira a descrição, o segmento e a vigência da regra em SP "
                            "antes de orientar o recolhimento (Convênio ICMS 142/18 e RICMS/SP, art. 426-A).")
    elif ctx.interna and na_st and revenda and not _com_st(item):
        detalhes.append(f"{origem_st} indica ST em SP, mas o fornecedor paulista não reteve o ICMS-ST: confirme "
                        "se ele é o substituto tributário ou se a retenção ocorreu em etapa anterior (CST 60). "
                        "Se ele era o substituto, peça a NF complementar com o ICMS-ST; enquanto ela não vier, "
                        "confirme com o contador se a loja deve recolher.")
    return difal, st_entrada, cfop, motivo



def _data_br(iso: str) -> str:
    ano, mes, dia = iso.split("-")
    return f"{dia}/{mes}/{ano}"

def _orientar_item(item: dict, ctx: _Contexto) -> dict[str, Any]:
    """Orientação de entrada de um item: CFOP, créditos, confrontos e detalhes próprios."""
    cfop, motivo = _cfop_entrada(item, ctx.interna, ctx.finalidade, ctx.finalidade_nfe, ctx.tipo_operacao)
    detalhes, embalagem = _detalhes(item)
    linha = consultar(item.get("ncm"), item.get("cest"), ctx.emissao)
    if linha:
        detalhes.append(_texto_tabela(linha))
    difal, st_entrada, cfop, motivo = _impostos_na_entrada(item, ctx, linha, detalhes, cfop, motivo)
    return {
        "numero": item.get("numero"), "descricao": item.get("descricao"),
        "fornecedor": _declarado(item), "cfop_entrada": cfop, "motivo": motivo,
        "credito": _credito(item, ctx.finalidade, ctx.regime) + _ressalva_credito(item, list(ctx.erros)),
        "conferir": _confrontos(item),
        "credito_pis_cofins": credito_entrada(item, ctx.regime, ctx.finalidade),
        "detalhes": detalhes, "embalagem": embalagem, "difal": difal, "st_entrada": st_entrada,
        "tabela_loja": linha and {k: linha[k] for k in ("tipo", "chave", "aliquota_interna", "st", "iva_st")},
    }


def orientar_entrada(dados: dict[str, Any]) -> dict[str, Any] | None:
    """Monta a orientação por item; None quando a revisão não é de nota destinada a SP."""
    if dados.get("status") != "revisada" or dados.get("uf_destinatario") != "SP":
        return None
    finalidade = dados.get("finalidade_compra") or ""
    # Na nota de entrada emitida pela loja (tpNF 0) o fornecedor é o destinatário do XML.
    fornecedor = dados.get("uf_fornecedor") or dados.get("uf_emitente")
    ctx = _Contexto(finalidade=finalidade if finalidade in FINALIDADES else "",
                    regime=str(dados.get("regime_destinatario") or ""),
                    interna=fornecedor == dados.get("uf_destinatario"),
                    uf_emitente=str(fornecedor or ""), finalidade_nfe=dados.get("finalidade_nfe"),
                    emissao=_data_emissao(dados.get("emissao")), erros=tuple(dados.get("erros") or ()),
                    tipo_operacao=(dados.get("operacao") or {}).get("tipo"))
    tabela = resumo(carregar())
    aliquota = ("a alíquota interna da tabela da loja" if tabela else "alíquota interna presumida de 18%")
    return {
        "finalidade": ctx.finalidade or None,
        "rotulo_finalidade": FINALIDADES.get(ctx.finalidade, "Não informada"),
        "operacao": "interna" if ctx.interna else "interestadual",
        "regime_destinatario": ctx.regime or None,
        "itens": [_orientar_item(item, ctx) for item in dados.get("itens", [])],
        "tabela_loja": tabela and {k: tabela[k] for k in ("fonte", "sha256", "importado_em", "linhas")},
        "limites": ("Orientação de conferência. CFOPs especiais, ressarcimento de ST e regras próprias da loja "
                    "no ERP não são avaliados." + ("" if ctx.interna else
                    " Operação interestadual: o crédito fica limitado ao ICMS destacado; benefício concedido pela UF "
                    f"de origem sem convênio pode ser cobrado do adquirente (RICMS/SP, art. 426-C). DIFAL e ICMS-ST "
                    f"na entrada usam {aliquota}.")),
    }
