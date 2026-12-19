"""Conferências de integridade da NF-e: chave, CNPJ, protocolo, totais e CFOP.

Todas as funções são puras e devolvem listas de mensagens. Campos ausentes no XML não
geram erro por si: a ausência só vira alerta onde o documento autorizado deveria tê-los.
"""
import re
from decimal import Decimal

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
CFOP_SEM_ST = frozenset({"5101", "5102", "6101", "6102"})


def _dec(valor: str | None) -> Decimal | None:
    if valor is None or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", valor):
        return None
    return Decimal(valor)


# CNPJ alfanumérico (em vigor desde julho de 2026): 12 posições [0-9A-Z] e 2 dígitos verificadores
# numéricos. Fonte: Receita Federal, Nota Técnica conjunta COCAD/SUARA/RFB nº 49/2024 (cálculo do DV
# com valor ASCII - 48 de cada caractere); MOC/NT 2025.001 para a chave de acesso.
PADRAO_CNPJ = r"[0-9A-Z]{12}[0-9]{2}"
PADRAO_CHAVE = r"[0-9]{6}[0-9A-Z]{12}[0-9]{26}"


def _valor_dv(caractere: str) -> int:
    return ord(caractere) - 48


def dv_cnpj_valido(cnpj: str) -> bool:
    """Confere o dígito verificador do CNPJ (numérico ou alfanumérico, módulo 11)."""
    if not re.fullmatch(PADRAO_CNPJ, cnpj) or len(set(cnpj)) == 1:
        return False
    for tamanho in (12, 13):
        pesos = ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if tamanho == 12
                 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
        resto = sum(_valor_dv(d) * p for d, p in zip(cnpj[:tamanho], pesos)) % 11
        if int(cnpj[tamanho]) != (0 if resto < 2 else 11 - resto):
            return False
    return True


def dv_chave_valido(chave: str) -> bool:
    """Confere o dígito verificador da chave de acesso de 44 dígitos (módulo 11, pesos 2 a 9)."""
    if not re.fullmatch(PADRAO_CHAVE, chave):
        return False
    soma = sum(_valor_dv(d) * (2 + i % 8) for i, d in enumerate(reversed(chave[:43])))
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
    if not re.fullmatch(PADRAO_CHAVE, chave):
        return ["Chave de acesso deve conter 44 posições (CNPJ numérico ou alfanumérico)."], []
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
    if not nota.chave or not nota.chave_protocolo:
        return ["Vínculo do protocolo inconclusivo: chave ausente em infNFe ou infProt. Confira a autorização na SEFAZ."]
    if nota.chave != nota.chave_protocolo:
        return ["A chave em infProt/chNFe diverge da chave da NF-e. Confira a autorização na SEFAZ."]
    return []


def conferir_totais(nota: Nota, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Compara a soma dos itens com ICMSTot (vProd, vBC, vICMS, vST, vBCST, vIPI, vFrete, vSeg, vOutro,
    vDesc, vICMSDeson, vFCP, vFCPST e vFCPSTRet; MOC Anexo I, grupo W02).

    MOC Anexo I, W07-10: só itens com indTot=1 compõem vProd.
    Nos demais campos, valores ausentes entram como zero. vNF segue fora do recorte.
    """
    if not nota.totais:
        # ICMSTot é obrigatório no leiaute da NF-e: sem ele a soma dos itens e o vNF não foram conferidos.
        return ["ICMSTot ausente no XML: a soma dos itens e o vNF não foram conferidos. Confira os totais no DANFE ou na SEFAZ."]
    soma_itens = {
        "vProd": [i.v_prod for i in nota.itens if i.ind_tot == "1"], "vBC": [i.base_icms for i in nota.itens],
        "vICMS": [i.valor_icms for i in nota.itens], "vST": [i.icms_st for i in nota.itens],
        "vIPI": [i.v_ipi for i in nota.itens], "vFrete": [i.v_frete for i in nota.itens],
        "vDesc": [i.v_desc for i in nota.itens], "vICMSDeson": [i.v_icms_deson for i in nota.itens],
        "vSeg": [i.v_seg for i in nota.itens], "vOutro": [i.v_outro for i in nota.itens],
        "vBCST": [i.base_icms_st for i in nota.itens],
        **{campo: [i.fcp.get(campo) for i in nota.itens] for campo in ("vFCP", "vFCPST", "vFCPSTRet")},
    }
    alertas = []
    for campo, valores in soma_itens.items():
        total = _dec(nota.totais.get(campo))
        if total is None:
            if campo in nota.totais:
                alertas.append(f"ICMSTot/{campo} inconclusivo: total declarado inválido.")
            elif campo == "vICMS" and "vNF" in nota.totais and any(_dec(v) for v in valores):
                alertas.append("ICMSTot/vICMS inconclusivo: há ICMS nos itens, mas falta o total.")
            continue
        if campo == "vProd":
            if any(i.ind_tot not in {"0", "1"} for i in nota.itens):
                alertas.append("ICMSTot/vProd inconclusivo: indTot ausente ou inválido em item da nota.")
                continue
            if any(_dec(v) is None for v in valores):
                alertas.append("ICMSTot/vProd inconclusivo: vProd ausente ou inválido em item com indTot=1.")
                continue
        elif any(v is not None and _dec(v) is None for v in valores):
            # Campo ausente vale zero; campo presente e ilegível não pode ser somado como zero.
            alertas.append(f"ICMSTot/{campo} inconclusivo: valor inválido em item da nota.")
            continue
        soma = sum((_dec(v) or Decimal(0) for v in valores), Decimal(0))
        if abs(total - soma) > tolerancias.totais_reais:
            criterio = "Somente itens com indTot=1." if campo == "vProd" else "Itens sem o campo entram como zero."
            alertas.append(f"ICMSTot/{campo} R$ {total:.2f} difere da soma dos itens R$ {soma:.2f} "
                           f"(diferença R$ {total - soma:.2f}). {criterio}")
    return alertas


PARCELAS_VNF_SOMA = ("vProd", "vST", "vFCPST", "vFrete", "vSeg", "vOutro", "vII", "vIPI", "vIPIDevol", "vServ")


def conferir_vnf(nota: Nota, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Recompõe ICMSTot/vNF a partir dos totais declarados (MOC, Anexo I, regra de validação W16).

    vNF = vProd − vDesc − vICMSDeson(*) + vST + vFCPST + vFrete + vSeg + vOutro + vII + vIPI
    + vIPIDevol + vServ. (*) A dedução da desoneração segue indDeduzDeson dos itens (NT 2023.004);
    sem o indicador, aceitam-se as duas composições. Limite: grupos da Reforma Tributária (vNFTot) ficam fora.
    """
    if not nota.totais:
        return []  # a ausência de ICMSTot já foi apontada por conferir_totais
    total = _dec(nota.totais.get("vNF"))
    if total is None:
        return ["ICMSTot/vNF ausente ou inválido: a recomposição do valor da nota não foi conferida."]
    valores = {campo: _dec(nota.totais.get(campo, "0")) for campo in (*PARCELAS_VNF_SOMA, "vDesc", "vICMSDeson")}
    invalidos = [campo for campo, valor in valores.items() if valor is None]
    if invalidos:
        return [f"ICMSTot/vNF inconclusivo: total inválido em {', '.join(invalidos)}."]
    base = sum((valores[c] for c in PARCELAS_VNF_SOMA), Decimal(0)) - valores["vDesc"]
    aceitos = {base, base - valores["vICMSDeson"]}
    if any(i.ind_deduz_deson in ("0", "1") for i in nota.itens):
        # Com indDeduzDeson nos itens (NT 2023.004), só deduz a desoneração marcada com 1.
        deduzido = Decimal(0)
        for item in nota.itens:
            if item.ind_deduz_deson != "1":
                continue
            parcela = _dec(item.v_icms_deson)
            if parcela is None:
                return ["ICMSTot/vNF inconclusivo: vICMSDeson ausente ou inválido em item com indDeduzDeson=1."]
            deduzido += parcela
        aceitos = {base - deduzido}
    referencia = min(aceitos, key=lambda valor: (abs(total - valor), -valor))
    if abs(total - referencia) <= tolerancias.totais_reais:
        return []
    return [f"ICMSTot/vNF R$ {total:.2f} difere da recomposição dos totais R$ {referencia:.2f} "
            f"(diferença R$ {total - referencia:.2f}). Confira o valor a pagar antes de lançar a entrada (MOC W16)."]


def conferir_produto(item: Item, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Confere qCom × vUnCom e qTrib × vUnTrib contra vProd, com a tolerância de arredondamento configurada (padrão R$ 0,01)."""
    q, unitario, produto = _dec(item.q_com), _dec(item.v_un_com), _dec(item.v_prod)
    if produto is None:
        return []
    alertas = []
    if q is not None and unitario is not None:
        esperado = q * unitario
        if abs(esperado - produto) > tolerancias.produto_reais:
            alertas.append(f"vProd R$ {produto:.2f} difere de qCom × vUnCom R$ {esperado:.2f}.")
    # Unidade tributável (I13 a I14a): base das contas por unidade, como pauta e PMPF.
    q_trib, unitario_trib = _dec(item.q_trib), _dec(item.v_un_trib)
    if q_trib is not None and unitario_trib is not None:
        tributavel = q_trib * unitario_trib
        if abs(tributavel - produto) > tolerancias.produto_reais:
            alertas.append(f"Unidade tributável: qTrib × vUnTrib R$ {tributavel:.2f} difere de vProd R$ {produto:.2f} "
                           f"(qTrib {q_trib} {item.u_trib or ''}). Confira a unidade e a quantidade tributáveis, "
                           "usadas na base por unidade (pauta, PMPF).")
    return alertas


def validar_cfop_uf(item: Item, uf_emitente: str, uf_destinatario: str, tipo_operacao: str | None = None) -> list[str]:
    """Confere o primeiro dígito do CFOP contra a UF do emitente e a do destinatário.

    5xxx para operação interna, 6xxx para interestadual e 7xxx para exterior. O formato do
    CFOP é conferido por `validar_cfop`. Fonte: tabela de CFOP do CONFAZ.
    """
    cfop = item.cfop
    if not re.fullmatch(r"[0-9]{4}", cfop):
        return []
    if tipo_operacao == "0":
        # NF-e de entrada emitida pelo próprio emitente (ex.: devolução, retorno): 1xxx ou 2xxx.
        esperado = "1" if uf_emitente == uf_destinatario else "2"
        if cfop[0] in "12" and cfop[0] != esperado:
            return [f"CFOP {cfop} incompatível com a operação {uf_emitente} → {uf_destinatario}: esperado iniciar por {esperado}."]
        if cfop[0] in "12":
            return []
    if cfop[0] in "123":
        return [f"CFOP {cfop} é de entrada. Confirme se é uma nota de entrada emitida pelo próprio destinatário."]
    if cfop[0] == "7":
        return [f"CFOP {cfop} indica operação com o exterior, mas o destinatário está em {uf_destinatario}."]
    esperado = "5" if uf_emitente == uf_destinatario else "6"
    if cfop[0] in "56" and cfop[0] != esperado:
        return [f"CFOP {cfop} incompatível com a operação {uf_emitente} → {uf_destinatario}: esperado iniciar por {esperado}."]
    return []


# idDest (MOC B11a) × primeiro dígito do CFOP numa nota de saída (tpNF 1): 1 interna → 5, 2 interestadual → 6,
# 3 exterior → 7. Fonte: MOC 7.0, Anexo I, e Ajuste SINIEF 07/05 (tabela de CFOP). Pendente: tpNF 0 (entrada
# emitida pela loja) e exceções de operações com exterior pelo destinatário nacional.
_CFOP_POR_ID_DEST = {"1": "5", "2": "6", "3": "7"}


def conferir_sentido_operacao(nota: Nota) -> list[str]:
    """Matriz de cruzamentos, C32: idDest coerente com as UFs e com o primeiro dígito do CFOP dos itens."""
    if nota.tipo_operacao != "1" or nota.destino_operacao not in _CFOP_POR_ID_DEST:
        return []
    erros = []
    mesma_uf = nota.uf_emitente == nota.uf_destinatario
    if nota.destino_operacao == "1" and not mesma_uf:
        erros.append(f"idDest 1 (operação interna) com emitente em {nota.uf_emitente} e destinatário em "
                     f"{nota.uf_destinatario}.")
    if nota.destino_operacao == "2" and mesma_uf:
        erros.append(f"idDest 2 (interestadual) com emitente e destinatário na mesma UF ({nota.uf_emitente}).")
    digito = _CFOP_POR_ID_DEST[nota.destino_operacao]
    for item in nota.itens:
        if re.fullmatch(r"[0-9]{4}", item.cfop or "") and item.cfop[0] != digito:
            erros.append(f"Item {item.numero}: CFOP {item.cfop} incompatível com idDest {nota.destino_operacao} "
                         f"(esperado CFOP iniciado por {digito}).")
    return erros


def conferir_consumidor_final(nota: Nota, finalidade: str) -> list[str]:
    """Matriz de cruzamentos, C33: indFinal e indIEDest coerentes com a finalidade declarada e com a IE.

    indFinal=1 numa compra para revenda ou industrialização altera IPI na base, DIFAL e benefícios condicionados a
    contribuinte; indIEDest 9 com IE informada contradiz o próprio cadastro do destinatário. Fonte: MOC 7.0, B25a e
    E16a. Pendente: casos de contribuinte isento de IE (indIEDest 2) e produtor rural.
    """
    alertas = []
    if nota.ind_final == "1" and finalidade in {"revenda", "industrializacao"}:
        alertas.append(f"indFinal=1 (consumidor final) numa compra declarada para {finalidade}. Confirme com o "
                       "fornecedor: o indicador afeta o IPI na base do ICMS, o DIFAL e benefícios condicionados.")
    if nota.ind_ie_destinatario == "9" and nota.ie_destinatario and nota.destino_operacao == "1":
        alertas.append(f"indIEDest 9 (não contribuinte) com IE do destinatário informada ({nota.ie_destinatario}). "
                       "Confira o cadastro do destinatário no fornecedor.")
    return alertas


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
                f"O padrão é CST 10, 30 ou 70, ou CSOSN 201, 202 ou 203. Confirme o tratamento ({FONTE_CFOP}). "
                "Se a retenção era devida, peça ao fornecedor a NF complementar com o ICMS-ST; a carta de correção "
                "não corrige valor de imposto."]
    if item.cfop in CFOP_SEM_ST and codigo in {"10", "30", "70", "201", "202", "203"}:
        return [f"CST/CSOSN {codigo} cobra ICMS-ST nesta saída, mas o CFOP {item.cfop} é de venda sem ST. "
                f"O padrão para o substituto é 5401, 5403, 6401 ou 6403. Confirme o CFOP ({FONTE_CFOP})."]
    if item.cfop in CFOP_SEM_ST and codigo in {"60", "500"}:
        return [f"CST/CSOSN {codigo} indica ICMS retido anteriormente por ST, mas o CFOP {item.cfop} é de venda sem ST. "
                f"O padrão para mercadoria sujeita a ST é 5405 ou 6404. Confirme o tratamento ({FONTE_CFOP})."]
    return []
