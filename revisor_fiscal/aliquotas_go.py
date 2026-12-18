"""Recorte documental de alíquotas internas de GO e do adicional do PROTEGE.

CTE (Lei 11.651/1991), art. 27, I, II, a, III, b e § 5º; RCTE (Decreto
4.852/1997), art. 20, I, § 1º, I, c e II, a, 1, § 6º e Anexos I e XIV.
Decreto 9.290/2018, art. 1º: na dispensa dos campos FCP, pICMS e vICMS
incluem o adicional. A ADI 7371 invalidou a exceção da cerveja de mandioca.
Fontes oficiais abaixo, consultadas em 18/12/2026. Recorte de emissões de 2026
até a consulta, sem inferir vigência histórica/futura. NCM + descrição são
triagem, não prova de classificação. Não determina ST, DIFAL, benefícios,
regimes especiais, origem importada nem recolhimento da contribuição do Anexo IX.
"""
from datetime import date
from decimal import Decimal
import re
import unicodedata

from .fcp import conferir_fcp
from .models import Item, Nota
from .prova import prova

FONTE_CTE = "https://appasp.economia.go.gov.br/Legislacao/arquivos/Cte/CTE.htm"
FONTE_RCTE = "https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/RCTE.htm"
FONTE_ANEXO_I = (
    "https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_01_Aliquota_de_25.htm"
)
FONTE_ANEXO_XIV = (
    "https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/"
    "ANEXO_14_MERCADORIAS_SUJEITAS_AO_ADICIONAL_DE_2_POR_CENTO_OPERACOES_INTERNAS.htm"
)
FONTE_NFE = "https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_09290.htm"
FONTE_ADI = "https://portal.stf.jus.br/processos/listarProcessos.asp?classe=ADI&numeroProcesso=7371"
CONSULTADO_EM = date(2026, 12, 18)
INICIO_RECORTE = date(2026, 1, 1)

# O inciso II, a do art. 27 enumera produtos por nome, sem NCM. Os prefixos
# abaixo são identificadores conservadores para cruzar com o nome cadastral,
# NÃO códigos transcritos do dispositivo. O mesmo critério limita os itens
# dos anexos: não classificar por NCM sozinho, nem estender a toda a posição.
_PRODUTOS = (
    (r"1006[0-9]{4}", r"arroz\b", "arroz", 12, 0),
    (r"071333[0-9]{2}", r"feijao\b", "feijão", 12, 0),
    (r"09012[12][0-9]{2}", r"cafe\b", "café torrado", 12, 0),
    (r"11022000", r"fuba\b", "fubá", 12, 0),
    (r"19021900", r"macarrao\b", "macarrão", 12, 0),
    (r"48181000", r"papel higienico\b", "papel higiênico", 19, 0),
    (r"22021000", r"refrigerantes?\b", "refrigerante", 19, 2),
    (r"210500[0-9]{2}", r"(?:sorvetes?|picoles?|picole)\b", "sorvete/picolé", 19, 2),
    (r"33051000", r"(?:shampoo|xampu)\b", "shampoo", 19, 2),
    (r"330300[0-9]{2}", r"perfume\b", "perfume", 19, 2),
    (r"22029900", r"(?:bebida energetica|energetico|isotonico|bebida hidroeletrolitica)\b",
     "bebida energética/isotônica", 19, 2),
    (r"22029100", r"cerveja (?:sem alcool|zero alcool)\b", "cerveja sem álcool", 19, 2),
    (r"22030000", r"(?:cervejas?|chope|chopp)\b", "cerveja/chope", 25, 2),
    (r"2204[0-9]{4}", r"vinhos?\b", "vinho", 25, 2),
)


def _texto(descricao: str) -> str:
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", descricao.casefold())
                            if not unicodedata.combining(c)).split())


def _identificar(item: Item) -> tuple[str, int, int] | None:
    texto = _texto(item.descricao)
    # Ressalvas do Anexo XIV, item 2202.9, e identidades contraditórias.
    if item.ncm.startswith("2202") and re.search(
        r"\b(?:refrescos?|sucos?|nectar(?:es)?|soja|leite|cacau)\b", texto
    ):
        return None
    if item.ncm.startswith("2203") and re.search(r"\b(?:sem|zero|0(?:[.,]0)?%?)\s*alcool\b", texto):
        return None
    for ncm, descricao, produto, base, adicional in _PRODUTOS:
        if re.fullmatch(ncm, item.ncm) and re.match(descricao, texto):
            return produto, base, adicional
    return None


def _decimal(texto: str | None) -> Decimal | None:
    if texto is None or not re.fullmatch(r"[0-9]{1,13}(?:\.[0-9]{1,4})?", texto):
        return None
    return Decimal(texto)


def _inconclusivo(dados: dict, motivo: str) -> dict[str, object]:
    return {**dados, "estado": "inconclusivo", "forma": "inconclusiva", "motivo": motivo,
            "prova": prova("hipotese", motivo)}


def conferir_aliquota_interna_go(nota: Nota, item: Item) -> dict[str, object] | None:
    """Compara a referência da alíquota própria no recorte GO→GO, sem determinar ST.

    A forma separada só é comparada se o FCP próprio estiver aritmeticamente
    coerente e usar a mesma base. Compatibilidade de percentuais não atesta
    a correção da operação, a classificação da mercadoria ou o recolhimento.
    """
    if ((nota.uf_emitente, nota.uf_destinatario) != ("GO", "GO")
            or nota.emissao is None or not INICIO_RECORTE <= nota.emissao <= CONSULTADO_EM
            or nota.crt != "3" or nota.finalidade_nfe != "1"
            or nota.tipo_operacao != "1" or nota.destino_operacao != "1"
            or (item.cst, item.grupo_icms, item.cfop) not in {
                ("00", "ICMS00", "5101"), ("00", "ICMS00", "5102"),
                ("10", "ICMS10", "5401"), ("10", "ICMS10", "5403"),
            }
            or item.origem != "0" or item.csosn is not None or item.cbenef
            or item.reducao is not None or item.v_icms_deson is not None
            or item.mot_des_icms is not None or item.diferimento):
        return None
    dados = {
        "pICMS": item.aliquota, "pFCP": item.fcp.get("pFCP"), "aliquota_geral": "19.00",
        "fonte": FONTE_CTE, "fonte_rcte": FONTE_RCTE, "fonte_protege": FONTE_ANEXO_XIV,
        "fonte_nfe": FONTE_NFE, "consultado_em": CONSULTADO_EM.isoformat(),
        "esperada": None,
    }
    identidade = _identificar(item)
    if identidade is None:
        return _inconclusivo(dados, "NCM e descrição fora do recorte seguro; 19% é referência geral, não conclusão.")
    produto, base, adicional = identidade
    dispositivo = (
        "CTE art. 27, II, a; RCTE art. 20, § 1º, II, a, 1" if base == 12 else
        "CTE art. 27, III, b; Anexo I; ADI 7371 quando aplicável" if base == 25 else
        "CTE art. 27, I; RCTE art. 20, I"
    )
    if adicional:
        dispositivo += "; CTE art. 27, § 5º; RCTE art. 20, § 6º e Anexo XIV"
    dados.update(produto=produto, aliquota_base=f"{base}.00",
                 adicional_protege=f"{adicional}.00", esperada=f"{base + adicional}.00",
                 dispositivo=dispositivo)
    if base == 25:
        dados.update(fonte_anexo_i=FONTE_ANEXO_I, fonte_adi=FONTE_ADI)
    taxa = _decimal(item.aliquota)
    if taxa is None or taxa > 100:
        return _inconclusivo(dados, "pICMS ausente ou inválido.")
    campos = item.fcp
    percentual = _decimal(campos.get("pFCP"))
    valor = _decimal(campos.get("vFCP"))
    bc_propria = _decimal(item.base_icms)
    if any(tag in campos for tag in ("pFCPDif", "vFCPDif", "vFCPEfet")):
        return _inconclusivo(dados, "FCP diferido/efetivo fora do recorte.")
    if not any(tag in campos for tag in ("pFCP", "vFCP", "vBCFCP")):
        forma, confere = "integrada", taxa == base + adicional
    elif percentual == 0 and valor == 0:
        forma, confere = "integrada", taxa == base + adicional
    else:
        bc_fcp = bc_propria if item.cst == "00" else _decimal(campos.get("vBCFCP"))
        if (percentual is None or percentual <= 0 or percentual > 100 or valor is None
                or bc_propria is None or bc_propria <= 0 or bc_fcp != bc_propria
                or conferir_fcp(campos, item.cst, item.base_icms)
                .get("FCP próprio", {}).get("estado") != "verificado"):
            return _inconclusivo(dados, "FCP próprio sem campos/base coerentes para comparar o adicional.")
        # Comparar os COMPONENTES, não somente a soma, para detectar duplicação.
        forma, confere = "separada", taxa == base and percentual == adicional
    return {**dados, "forma": forma, "estado": "verificado" if confere else "divergente",
            "prova": prova("presumido", "NCM e descrição compatíveis com recorte legal; "
                           "confirmar classificação e eventual benefício/regime especial.")}


def alertas_aliquota_interna_go(conferencia: dict[str, object]) -> list[str]:
    """Indício de divergência nominal em GO; não constitui irregularidade comprovada."""
    if conferencia.get("estado") != "divergente":
        return []
    return [
        f"Alíquota interna de GO para {conferencia['produto']}: XML pICMS "
        f"{conferencia['pICMS']}%, pFCP {conferencia['pFCP'] or 'não informado'}; "
        f"referência {conferencia['aliquota_base']}% + "
        f"{conferencia['adicional_protege']} p.p. de adicional "
        f"({conferencia['esperada']}% no total). {conferencia['dispositivo']}. "
        "Confirme a classificação, eventuais regimes especiais e a forma de destaque "
        "(Decreto 9.290/2018, art. 1º)."
    ]
