"""Regras puras de validação e pontos de conferência fiscal."""
import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from .catalogs import BENEFICIOS_SP, CBENEF_GENERICOS, NCM_CEST, Beneficio
from .cest import CatalogoCEST, avaliar_enquadramento_cest
from .models import Item, Regime

INICIO_CBENEF_SP = date(2026, 4, 6)
FIM_SEM_C_BENEF = date(2026, 7, 1)
CST_COM_CBENEF = frozenset({"20", "30", "40", "41", "50", "51", "53", "70", "90"})
CRT_POR_REGIME = {
    Regime.NORMAL: frozenset({"3"}),
    Regime.SIMPLES_NACIONAL: frozenset({"1", "2"}),
    Regime.MEI: frozenset({"4"}),
    Regime.LUCRO_PRESUMIDO: frozenset({"3"}),
    Regime.LUCRO_REAL: frozenset({"3"}),
}
# TODO: ampliar com a tabela oficial de CFOP e regras de ST por mercadoria e operação.
CFOP_ST = frozenset({"5401", "5402", "5403", "5405", "6401", "6402", "6403", "6404"})


def validar_ncm_cest(
    item: Item, tabela: Mapping[str, frozenset[str]] = NCM_CEST,
) -> list[str]:
    """Confere o formato e os pares de NCM/CEST cobertos pelo catálogo."""
    if not re.fullmatch(r"[0-9]{8}|00", item.ncm):
        return ["NCM deve conter oito dígitos ou o código 00 do leiaute da NF-e."]
    if item.cest is None:
        return []
    if not re.fullmatch(r"[0-9]{7}", item.cest):
        return ["CEST deve conter sete dígitos."]
    if item.ncm in tabela and item.cest not in tabela[item.ncm]:
        return [f"CEST {item.cest} incompatível com NCM {item.ncm} no catálogo carregado."]
    return []


def validar_crt(regime: Regime, crt: str | None) -> list[str]:
    """Aponta divergência entre o regime informado e o CRT do emitente."""
    permitidos = CRT_POR_REGIME.get(regime)
    if permitidos is None:
        return []  # regime a confirmar: não há o que comparar com o CRT
    if crt is not None and crt not in permitidos:
        return [f"CRT {crt} incompatível com o regime informado ({regime})."]
    return []


# MOC 7.0, grupos N do ICMS, e NT 2023.001 (monofásico).
MONOFASICOS = {"02", "15", "53", "61"}
GRUPOS_CST = {
    **{"ICMS" + c: {c} for c in ("00", "10", "20", "30", "51", "60", "70", "90", *MONOFASICOS)},
    "ICMS40": {"40", "41", "50"}, "ICMSPart": {"10", "90"}, "ICMSST": {"41", "60"},
}
GRUPOS_CSOSN = {
    "ICMSSN101": {"101"}, "ICMSSN102": {"102", "103", "300", "400"},
    "ICMSSN201": {"201"}, "ICMSSN202": {"202", "203"},
    "ICMSSN500": {"500"}, "ICMSSN900": {"900"},
}


def validar_grupo_icms(item: Item) -> list[str]:
    """Confere o código declarado no grupo de ICMS efetivamente lido."""
    if not item.grupo_icms:
        return ["Grupo de ICMS ausente."]
    permitidos = GRUPOS_CST.get(item.grupo_icms) or GRUPOS_CSOSN.get(item.grupo_icms)
    if permitidos is None:
        return []
    codigo = item.cst if item.grupo_icms in GRUPOS_CST else item.csosn
    if codigo not in permitidos:
        return [f"Grupo {item.grupo_icms} incompatível com o código declarado. Esperado: {', '.join(sorted(permitidos))}."]
    return []


# Grupos sem redução da base própria e grupos com cobrança de ST nesta saída (MOC 7.0, Anexo I, N02–N10h).
# Fonte: https://www.nfe.fazenda.gov.br/portal/listaConteudo.aspx?tipoConteudo=ndIjl+iEFdE%3D
# Pendente: mapa completo de campos obrigatórios/proibidos por grupo, versão do leiaute e regras de validação da UF.
GRUPOS_SEM_REDUCAO = frozenset({"ICMS00", "ICMS10"})
GRUPOS_COM_REDUCAO = frozenset({"ICMS20", "ICMS70"})
GRUPOS_COBRANCA_ST = frozenset({"ICMS10", "ICMS30", "ICMS70", "ICMSSN201", "ICMSSN202"})
GRUPOS_RETENCAO_ANTERIOR = frozenset({"ICMS60", "ICMSSN500"})


def conferir_campos_grupo_icms(item: Item) -> tuple[list[str], list[str]]:
    """(erros, alertas) dos campos esperados pelo grupo de ICMS: pRedBC fora do grupo, redução anunciada sem
    percentual e cobrança de ST sem o trio vBCST/pICMSST/vICMSST. Ausente e zero são estados distintos."""
    erros: list[str] = []
    alertas: list[str] = []
    grupo = item.grupo_icms or ""
    if grupo in GRUPOS_SEM_REDUCAO and item.reducao is not None:
        erros.append(f"pRedBC {item.reducao} informado no grupo {grupo}, que não admite redução da base própria. "
                     "A redução da base da ST é o campo pRedBCST.")
    if grupo in GRUPOS_COM_REDUCAO:
        try:
            percentual = Decimal(item.reducao) if item.reducao is not None else None
        except ArithmeticError:
            percentual = None
        if percentual is None or not percentual.is_finite() or percentual <= 0:
            situacao = "ausente" if item.reducao is None else f"igual a {item.reducao}"
            alertas.append(f"CST {item.cst} anuncia redução da base própria, mas pRedBC está {situacao}. "
                           "A redução não se comprova pelo XML: confirme o enquadramento com o fornecedor.")
    if grupo in GRUPOS_RETENCAO_ANTERIOR and (item.icms_st is not None or item.base_icms_st is not None):
        erros.append(f"Grupo {grupo} é de ICMS-ST retido anteriormente (vBCSTRet/vICMSSTRet), mas traz "
                     "vBCST/vICMSST de cobrança nesta saída: retenção anterior e cobrança atual não se confundem.")
    if grupo in GRUPOS_COBRANCA_ST and item.icms_st_retido is not None:
        erros.append(f"Grupo {grupo} cobra ICMS-ST nesta saída, mas traz vICMSSTRet de retenção anterior.")
    if grupo in GRUPOS_COBRANCA_ST:
        faltantes = [nome for nome, valor in (("vBCST", item.base_icms_st), ("pICMSST", item.aliquota_st),
                                               ("vICMSST", item.icms_st)) if valor is None]
        if faltantes:
            erros.append(f"Grupo {grupo} cobra ICMS-ST nesta saída, mas faltam {', '.join(faltantes)}.")
    return erros, alertas


def validar_regime(item: Item, regime: Regime, crt: str | None) -> list[str]:
    """Confere o grupo de ICMS esperado, incluindo excesso de sublimite (CRT 2)."""
    usa_csosn = regime in {Regime.SIMPLES_NACIONAL, Regime.MEI}
    if crt in {"1", "4"} and item.cst in MONOFASICOS:
        usa_csosn = False
    if regime == Regime.SIMPLES_NACIONAL and crt == "2":
        usa_csosn = False

    esperado, extra, tamanho, campo = (
        (item.csosn, item.cst, 3, "CSOSN") if usa_csosn
        else (item.cst, item.csosn, 2, "CST")
    )
    if extra is not None or not re.fullmatch(rf"[0-9]{{{tamanho}}}", esperado or ""):
        return [f"O regime informado exige somente {campo} de {tamanho} dígitos no ICMS."]
    return []


def validar_cbenef(
    item: Item, uf_emitente: str, emissao: date,
    tabela: Mapping[str, Beneficio] = BENEFICIOS_SP,
    *, exigir_ausente: bool = True,
) -> list[str]:
    """Aplica o catálogo paulista; pode validar somente códigos declarados."""
    if uf_emitente != "SP" or emissao < INICIO_CBENEF_SP:
        return []
    codigo = item.cbenef
    if codigo is None:
        return [f"cBenef ausente para CST {item.cst}."] if exigir_ausente and item.cst in CST_COM_CBENEF else []
    if re.sub(r"[\s_]", "", codigo.upper()) == "SEMCBENEF":  # "SEM CBENEF", "SEM C BENEF" e variações de espaço
        if emissao >= FIM_SEM_C_BENEF:
            return [f"O preenchimento {codigo.strip()!r} (sem cBenef) deixou de ser permitido em 01/07/2026."]
        if item.cst is not None and item.cst not in CST_COM_CBENEF:
            return [f"{codigo.strip()!r} (sem cBenef) incompatível com o CST {item.cst} na tabela paulista."]
        return []
    if codigo in CBENEF_GENERICOS:
        return []
    if not re.fullmatch(r"SP[0-9]{6}", codigo):
        return [f"Formato de cBenef paulista inválido: {codigo!r}."]

    beneficio = tabela.get(codigo)
    if beneficio is None:
        return []
    if item.cst is not None and item.cst not in beneficio.csts:
        return [f"cBenef {codigo} incompatível com CST {item.cst} no catálogo paulista."]
    if item.csosn is not None and not beneficio.simples:
        return [f"cBenef {codigo} sem indicação de aplicabilidade ao Simples no catálogo paulista."]
    return []


def validar_cfop(item: Item) -> list[str]:
    """Confere o formato do CFOP em qualquer modo de revisão."""
    if not re.fullmatch(r"[0-9]{4}", item.cfop):
        return ["CFOP deve conter quatro dígitos."]
    return []


def validar_st(item: Item) -> list[str]:
    """Aplica a triagem demonstrativa de ST aos CFOPs selecionados."""
    erros = validar_cfop(item)
    if erros:
        return erros
    if item.cfop in CFOP_ST and item.cest is None:
        return [f"CEST ausente para o CFOP de ST {item.cfop} coberto pela regra inicial."]
    return []


def alertas_item(
    item: Item, uf_emitente: str, emissao: date,
    ncm_cest: Mapping[str, frozenset[str]], beneficios: Mapping[str, Beneficio],
) -> list[str]:
    """Expõe lacunas das tabelas e casos que dependem da natureza da operação."""
    alertas = []
    if item.cest and item.ncm not in ncm_cest:
        alertas.append(f"NCM {item.ncm} sem cobertura no catálogo NCM/CEST.")
    if uf_emitente == "SP" and emissao >= INICIO_CBENEF_SP:
        if (item.cbenef and re.fullmatch(r"SP[0-9]{6}", item.cbenef) and item.cbenef not in beneficios
                and item.cbenef not in CBENEF_GENERICOS):
            alertas.append(f"cBenef {item.cbenef} sem cobertura no catálogo paulista.")
        if item.csosn in {"103", "400"} and item.cbenef is None:
            alertas.append(f"CSOSN {item.csosn} sem cBenef. Confirme se a operação exige o código.")
        if item.csosn and item.cbenef in beneficios and beneficios[item.cbenef].simples:
            alertas.append("A tabela indica aplicabilidade ao Simples. Confirme o CSOSN e a operação.")
    return alertas


CV142 = "Convênio ICMS 142/18"
CST_ST = frozenset({"10", "30", "60", "70"})
CSOSN_ST = frozenset({"201", "202", "203", "500"})


def indica_st(item: Item) -> bool:
    """Indica ST pelo CFOP, pelo CST/CSOSN ou por valores de ST declarados no item."""
    return (item.cfop in CFOP_ST or item.cst in CST_ST or item.csosn in CSOSN_ST
            or item.icms_st is not None or item.icms_st_retido is not None)


def conferir_enquadramento_cest(
    item: Item, catalogo: CatalogoCEST | None, emissao: date | None, semantica=None,
) -> dict[str, object]:
    """Dá um diagnóstico de CEST separado dos indícios documentais de ST (semântica opcional: semantica.py)."""
    return avaliar_enquadramento_cest(item, catalogo, emissao, indicio_st_xml=indica_st(item), semantica=semantica)


def alertas_cest(item: Item, registros: list, correspondencias: list[str],
                 dados: dict[str, object], *, diagnostico: dict[str, object] | None = None) -> list[str]:
    """Um único apontamento de CEST por item, proporcional ao que o snapshot permite afirmar.

    O documento fiscal com mercadoria dos Anexos II a XXVI do Convênio ICMS 142/18 deve conter
    o CEST ainda que a operação não esteja sujeita à ST. No recorte, a falta
    de candidato permanece registrada como cobertura insuficiente.
    """
    estado = diagnostico.get("estado") if diagnostico else None
    if estado == "obrigatorio_ausente":
        return [f"CEST não informado. {diagnostico['resumo']} A exigência independe da incidência de ST ({CV142})."]
    if estado == "sem_candidato_compativel":
        dados["pesquisa_cest"] = diagnostico["resumo"]
        return []
    if estado == "divergente":
        return [f"CEST {item.cest} sem correspondência vigente comprovada com o NCM e a descrição. "
                f"{diagnostico['resumo']} ({CV142})."]
    if estado == "a_verificar" and diagnostico.get("candidato_descricao"):
        return [f"{diagnostico['resumo']} ({CV142})."]
    if item.cest:
        if correspondencias:
            return []
        dados["pesquisa_cest"] = "Consulta restrita ao snapshot CEST local; nenhuma correspondência confirmada."
        if registros:
            return [f"O NCM não coincide com as linhas do snapshot local para o CEST {item.cest} informado. "
                    f"Confira o anexo, a descrição e a vigência ({CV142})."]
        return [f"CEST {item.cest} ausente do recorte local consultado. Confira o código no anexo vigente ({CV142})."]
    if correspondencias:
        # O snapshot repete o mesmo CEST em anexos distintos; a mensagem cita cada código uma vez.
        por_codigo: dict[str, str] = {}
        for referencia in correspondencias:
            por_codigo.setdefault(referencia.split(" ", 1)[0], referencia)
        por_codigo = list(por_codigo.values())
        candidatos = ", ".join(por_codigo[:4]) + ("…" if len(por_codigo) > 4 else "")
        if indica_st(item):
            return [f"CEST ausente em item com ST (CFOP {item.cfop}). Candidatos pelo NCM: {candidatos}. "
                    f"Confira a descrição do anexo ({CV142})."]
        return [f"CEST não informado. Há registros candidatos para este NCM: {candidatos}. Se a mercadoria "
                f"corresponder à descrição do anexo, o CEST é exigido mesmo sem ST ({CV142})."]
    dados["pesquisa_cest"] = "Consulta restrita ao snapshot CEST local; nenhuma correspondência confirmada."
    dados["candidatos_cest"] = []
    if indica_st(item):
        return [f"CEST ausente em item com ST (CFOP {item.cfop}) e nenhum candidato no snapshot local "
                f"para o NCM. Confira o anexo vigente ({CV142})."]
    return []
