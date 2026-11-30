"""Conferências de integridade da NF-e: chave, CNPJ, protocolo, totais e CFOP.

Todas as funções são puras e devolvem listas de mensagens. Campos ausentes no XML não
geram erro por si: a ausência só vira alerta onde o documento autorizado deveria tê-los.
"""
import re
from decimal import Decimal
from .evidencias import evidencia_calculo, operando

from .models import Item, Nota
from .tolerancias import PADRAO, Tolerancias

FONTE_LEIAUTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
FONTE_CFOP = "Tabela de CFOP do CONFAZ (Convênio s/nº de 1970 e ajustes SINIEF)"
# Status de uso autorizado: 100 (autorizado) e 150 (autorizado fora de prazo).
# TODO: citar a tabela oficial de cStat do MOC com link direto.
CSTAT_AUTORIZADO = frozenset({"100", "150"})

# CFOPs de mercadoria sujeita a ST. Regra simplificada, pendente de validação com a tabela vigente.
CFOP_ST_SUBSTITUIDO = frozenset({"5405", "6404"})
CFOP_ST_SUBSTITUTO = frozenset({"5401", "5403", "6401", "6403"})


def _dec(valor: str | None) -> Decimal | None:
    if valor is None or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", valor):
        return None
    return Decimal(valor)


def dv_cnpj_valido(cnpj: str) -> bool:
    """Confere o dígito verificador de um CNPJ numérico de 14 dígitos (módulo 11)."""
    if not re.fullmatch(r"[0-9]{14}", cnpj) or len(set(cnpj)) == 1:
        return False
    for tamanho in (12, 13):
        pesos = ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if tamanho == 12
                 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
        resto = sum(int(d) * p for d, p in zip(cnpj[:tamanho], pesos)) % 11
        if int(cnpj[tamanho]) != (0 if resto < 2 else 11 - resto):
            return False
    return True


def dv_chave_valido(chave: str) -> bool:
    """Confere o dígito verificador da chave de acesso de 44 dígitos (módulo 11, pesos 2 a 9)."""
    if not re.fullmatch(r"[0-9]{44}", chave):
        return False
    soma = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(chave[:43])))
    resto = soma % 11
    return int(chave[43]) == (0 if resto < 2 else 11 - resto)


def validar_chave(nota: Nota) -> tuple[list[str], list[str]]:
    """Confere a chave de acesso e sua consistência com os campos do XML.

    Composição: cUF(2) AAMM(4) CNPJ(14) mod(2) série(3) nNF(9) tpEmis(1) cNF(8) DV(1).
    Fonte: MOC Anexo I. Retorna (erros, alertas).
    """
    if not nota.chave:
        return [], ["Chave de acesso ausente no XML (atributo Id de infNFe)."]
    chave = nota.chave
    if not re.fullmatch(r"[0-9]{44}", chave):
        return ["Chave de acesso deve conter 44 dígitos."], []
    erros = []
    if not dv_chave_valido(chave):
        erros.append("Dígito verificador da chave de acesso inválido.")
    comparacoes = (
        ("UF (cUF)", nota.c_uf, chave[0:2]),
        ("CNPJ do emitente", nota.cnpj_emitente, chave[6:20]),
        ("modelo", nota.modelo, chave[20:22]),
    )
    if nota.emissao is not None:
        comparacoes += (("mês de emissão (AAMM)", f"{nota.emissao:%y%m}", chave[2:6]),)
    if nota.serie and nota.serie.isdecimal():
        comparacoes += (("série", str(int(nota.serie)), str(int(chave[22:25]))),)
    if nota.numero_nota and nota.numero_nota.isdecimal():
        comparacoes += (("número da nota (nNF)", str(int(nota.numero_nota)), str(int(chave[25:34]))),)
    for nome, declarado, na_chave in comparacoes:
        if declarado is not None and declarado != na_chave:
            erros.append(f"A chave de acesso diverge do XML em {nome}: XML {declarado}, chave {na_chave}.")
    return erros, []


def validar_cnpjs(nota: Nota) -> list[str]:
    """Confere o dígito verificador dos CNPJs do emitente e do destinatário."""
    erros = []
    for papel, cnpj in (("emitente", nota.cnpj_emitente), ("destinatário", nota.cnpj_destinatario)):
        if cnpj is not None and not dv_cnpj_valido(cnpj):
            erros.append(f"CNPJ do {papel} inválido (dígito verificador ou formato).")
    return erros


def validar_autorizacao(nota: Nota) -> list[str]:
    """Alerta quando o XML não traz protocolo de uso autorizado. Não consulta a SEFAZ."""
    if nota.c_stat is None:
        return ["XML sem protocolo de autorização (protNFe). Confirme a autorização da nota na SEFAZ antes de lançar a entrada."]
    if nota.c_stat not in CSTAT_AUTORIZADO:
        return [f"Protocolo com cStat {nota.c_stat}, que não é de uso autorizado. Confirme a situação da nota na SEFAZ."]
    return []


def conferir_totais(nota: Nota, *, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Retorna os alertas de soma dos itens contra ICMSTot."""
    return avaliar_totais(nota, tolerancias=tolerancias)[0]


def avaliar_totais(nota: Nota, *, tolerancias: Tolerancias = PADRAO) -> tuple[list[str], dict[str, dict]]:
    """Compara a soma dos itens com ICMSTot (vProd, vBC, vICMS, vST).

    Limite: itens sem o campo entram como zero e vNF não é recomposta, pois a fórmula
    depende do leiaute vigente.
    """
    if not nota.totais:
        return [], {}
    soma_itens = {
        "vProd": [i.v_prod for i in nota.itens], "vBC": [i.base_icms for i in nota.itens],
        "vICMS": [i.valor_icms for i in nota.itens], "vST": [i.icms_st for i in nota.itens],
    }
    alertas = []
    conferencias = {}
    for campo, valores in soma_itens.items():
        if campo not in nota.totais:
            continue
        bruto = nota.totais[campo]
        total = _dec(bruto)
        parcelas = [_dec(valor) for valor in valores]
        soma_incompleta = campo == "vProd" and None in parcelas
        soma = None if soma_incompleta else sum((p or Decimal(0) for p in parcelas), Decimal(0))
        campo_item = "vICMSST" if campo == "vST" else campo
        local = "prod/vProd" if campo == "vProd" else f"imposto/ICMS/{campo_item}"
        operandos = [operando(f"{campo_item} do item {item.numero}", valor, f"det/{local}")
                     for item, valor in zip(nota.itens, valores)]
        if total is None:
            operandos.append(operando(campo, bruto, f"total/ICMSTot/{campo}"))
        evidencia = evidencia_calculo(f"Soma de {campo_item} dos itens", operandos,
                                     esperado=soma, observado=total, tolerancia=tolerancias.totais_reais)
        conferencia = {"fonte": FONTE_LEIAUTE, "regra": f"ICMSTot/{campo}", "evidencia": evidencia}
        conferencias[campo] = conferencia
        if total is None or soma is None:
            conferencia["estado"] = "inconclusivo"
            conferencia["motivo"] = (f"ICMSTot/{campo} inválido ou ausente." if total is None
                                     else "vProd ausente ou inválido em pelo menos um item.")
            continue
        conferencia["estado"] = "verificado" if evidencia["dentro_da_tolerancia"] else "divergente"
        if conferencia["estado"] == "divergente":
            alertas.append(f"ICMSTot/{campo} R$ {total:.2f} difere da soma dos itens R$ {soma:.2f} "
                           f"(diferença R$ {total - soma:.2f}). Itens sem o campo entram como zero.")
    return alertas, conferencias


def conferir_produto(item: Item, *, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Confere qCom × vUnCom contra vProd, com a tolerância de triagem informada."""
    return avaliar_produto(item, tolerancias=tolerancias)[0]


def avaliar_produto(item: Item, *, tolerancias: Tolerancias = PADRAO) -> tuple[list[str], dict]:
    """Devolve o alerta legado e a evidência da multiplicação comercial."""
    valores = {"qCom": item.q_com, "vUnCom": item.v_un_com, "vProd": item.v_prod}
    q, unitario, produto = map(_dec, valores.values())
    esperado = q * unitario if q is not None and unitario is not None else None
    operandos = [operando(campo, valor, f"det/prod/{campo}") for campo, valor in valores.items()
                 if campo != "vProd" or produto is None]
    evidencia = evidencia_calculo("qCom × vUnCom", operandos, esperado=esperado, observado=produto,
                                  tolerancia=tolerancias.produto_reais)
    base = {"fonte": FONTE_LEIAUTE, "regra": "vProd", "evidencia": evidencia}
    if esperado is None or produto is None:
        faltas = [campo for campo, valor in zip(valores, (q, unitario, produto)) if valor is None]
        return [], {**base, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(faltas)}
    if evidencia["dentro_da_tolerancia"]:
        return [], {**base, "estado": "verificado"}
    return [f"vProd R$ {produto:.2f} difere de qCom × vUnCom R$ {esperado:.2f}."], {**base, "estado": "divergente"}


def validar_cfop_uf(item: Item, uf_emitente: str, uf_destinatario: str) -> list[str]:
    """Confere o primeiro dígito do CFOP contra a UF do emitente e a do destinatário.

    5xxx para operação interna, 6xxx para interestadual e 7xxx para exterior. O formato do
    CFOP é conferido por `validar_cfop`. Fonte: tabela de CFOP do CONFAZ.
    """
    cfop = item.cfop
    if not re.fullmatch(r"[0-9]{4}", cfop):
        return []
    if cfop[0] in "123":
        return [f"CFOP {cfop} é de entrada. Confirme se é uma nota de entrada emitida pelo próprio destinatário."]
    if cfop[0] == "7":
        return [f"CFOP {cfop} indica operação com o exterior, mas o destinatário está em {uf_destinatario}."]
    esperado = "5" if uf_emitente == uf_destinatario else "6"
    if cfop[0] in "56" and cfop[0] != esperado:
        return [f"CFOP {cfop} incompatível com a operação {uf_emitente} → {uf_destinatario}: esperado iniciar por {esperado}."]
    return []


def alertas_cfop_cst(item: Item) -> list[str]:
    """Sinaliza combinações de CFOP de ST e CST/CSOSN que costumam divergir.

    Regra simplificada, só alerta. Pendente de validação contra a tabela de CFOP vigente e de
    parecer contábil sobre exceções (ex.: operações com tratamento próprio por convênio).
    """
    codigo = item.csosn if item.csosn is not None else item.cst
    if item.cfop in CFOP_ST_SUBSTITUIDO and codigo not in {"60", "500"}:
        return [f"CFOP {item.cfop} indica mercadoria sujeita a ST na condição de substituído, mas o item declara "
                f"CST/CSOSN {codigo}. O padrão é CST 60 ou CSOSN 500. Confirme o tratamento ({FONTE_CFOP})."]
    if item.cfop in CFOP_ST_SUBSTITUTO and codigo not in {"10", "30", "70", "201", "202", "203"}:
        return [f"CFOP {item.cfop} indica ST na condição de substituto, mas o item declara CST/CSOSN {codigo}. "
                f"O padrão é CST 10, 30 ou 70, ou CSOSN 201, 202 ou 203. Confirme o tratamento ({FONTE_CFOP})."]
    return []
