"""cBenef de Goiás (IN 1.518/2022-GSE), para notas de emitente goiano.

Fonte oficial: IN nº 1.518/2022-GSE, tabelas importadas por tools/importar_cbenef_go.py
(arquivo cbenef-go-20261217.json, consultado em 17/12/2026).
Pendente: conferir o dispositivo do RCTE (Anexo IX) de cada código; a coleta não trouxe
o RCTE integral nem o Anexo IX, então a regra confere só código, CST e vigência.
"""
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from .models import Item

# Decreto 9.952/2021, art. 2º, redação do Decreto 10.226/2023, arts. 1º e 2º.
# https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_10226.htm
INICIO_OBRIGATORIEDADE_CBENEF = date(2023, 7, 1)

ARQUIVO = Path(__file__).resolve().parents[1] / "cbenef-go-20261217.json"
ARQUIVO_ANEXO_IX = Path(__file__).resolve().parents[1] / "anexo-ix-go-20261217.json"


def carregar(caminho: Path = ARQUIVO) -> dict:
    """Lê a tabela goiana normalizada pelo importador."""
    return json.loads(caminho.read_text(encoding="utf-8"))


def carregar_anexo_ix(caminho: Path = ARQUIVO_ANEXO_IX) -> dict:
    """Lê os cBenef do Anexo IX restritos à operação interna (tools/importar_anexo_ix_go.py)."""
    return json.loads(caminho.read_text(encoding="utf-8"))


def alertas_interna_go(item: Item, anexo: dict) -> list[str]:
    """Benefício goiano restrito à saída interna declarado em operação interestadual (CFOP 6xxx).

    Fonte: RCTE Anexo IX, texto vigente do inciso. Pendente: validação jurídica dos incisos VERIFICAR.
    """
    dados = anexo["codigos"].get((item.cbenef or "").strip())
    if not dados or not item.cfop.startswith("6"):
        return []
    return [f"cBenef {item.cbenef} ({dados['dispositivo']}) restrito à saída interna em GO; "
            f"operação interestadual com CFOP {item.cfop} não está amparada pelo benefício."]


def _conferir_codigo(item: Item, emissao: date, tabela: dict) -> list[str]:
    """Confere um cBenef declarado (literal, UF, tabela, vigência do código e CST)."""
    codigo, cst = (item.cbenef or "").strip(), item.cst
    if codigo.upper() == "SEM CBENEF":
        if cst in tabela["csts_sem_cbenef_literal"]:
            return []
        return [f"Literal SEM CBENEF não admitido para CST {cst} em GO (IN 1.518/2022-GSE)."]
    if not codigo.startswith("GO"):
        return [f"cBenef {codigo} de outra UF em nota de emitente goiano (IN 1.518/2022-GSE)."]
    dados = tabela["codigos"].get(codigo)
    if dados is None:
        return [f"cBenef {codigo} não consta da tabela goiana (IN 1.518/2022-GSE)."]
    erros = []
    if dados.get("inicio") and emissao < date.fromisoformat(dados["inicio"]):
        erros.append(f"cBenef {codigo} fora da vigência em {emissao:%d/%m/%Y}: início em {dados['inicio']}.")
    if dados.get("revogado_em") and emissao >= date.fromisoformat(dados["revogado_em"]):
        erros.append(f"cBenef {codigo} revogado desde {dados['revogado_em']} (IN 1.518/2022-GSE).")
    if cst and cst not in dados["csts"]:
        erros.append(f"cBenef {codigo} incompatível com CST {cst} na tabela goiana ({', '.join(dados['csts'])}).")
    return erros


def _obrigatoriedade(tabela: dict) -> date:
    """Data a partir da qual a falta do cBenef é erro (auditoria A01); sem o campo, o início da tabela."""
    return date.fromisoformat((tabela.get("obrigatoriedade") or {}).get("inicio") or tabela["inicio_tabela"])


def validar_cbenef_go(item: Item, emissao: date, crt: str | None, tabela: dict) -> list[str]:
    """Confere o cBenef de um item emitido em GO; devolve mensagens de erro.

    A tabela (IN 1.518/2022) vale desde ``inicio_tabela``; a falta do código só é erro a partir de
    ``obrigatoriedade.inicio`` (RCTE art. 167-C § 13; Decreto 10.226/2023). Código declarado depois do
    início da tabela é sempre conferido, mesmo antes da obrigação. Antes da tabela, ver ``alertas_cbenef_go``.
    Pendente: confirmar a data da obrigação no texto oficial do Decreto 10.226/2023.
    """
    if emissao < date.fromisoformat(tabela["inicio_tabela"]):
        return []
    codigo, cst = (item.cbenef or "").strip(), item.cst
    if not codigo:
        if emissao >= _obrigatoriedade(tabela) and cst and cst not in tabela["csts_sem_cbenef"] \
                and cst not in tabela["csts_sem_cbenef_literal"] and crt not in tabela["dispensa"]["crts"]:
            return [f"cBenef GO ausente para CST {cst} (RCTE art. 167-C § 13; IN 1.518/2022-GSE)."]
        return []
    return _conferir_codigo(item, emissao, tabela)


def alertas_cbenef_go(item: Item, emissao: date, crt: str | None, tabela: dict) -> list[str]:
    """cBenef declarado antes do início da tabela goiana: confere como alerta, não como erro.

    Antes de 01/01/2023 (IN 1.518/2022, art. 2º) não havia tabela oficial; o código voluntário é comparado
    com a tabela posterior só para chamar a atenção. Pendente: decisão do responsável fiscal sobre a gravidade.
    """
    if not (item.cbenef or "").strip() or emissao >= date.fromisoformat(tabela["inicio_tabela"]):
        return []
    inicio = date.fromisoformat(tabela["inicio_tabela"])
    return [f"{mensagem} Emissão anterior à tabela goiana (vigente desde {inicio:%d/%m/%Y}); conferência apenas indicativa."
            for mensagem in _conferir_codigo(item, emissao, tabela)]


# --- vICMSDeson (IN 1.563/2023-GSE, arts. 1º a 6º, efeitos desde 01/07/2023) ---
INICIO_DESON = date(2023, 7, 1)
CST_ISENCAO, CST_REDUCAO = {"40"}, {"20", "70"}
ORIGENS_4 = {"1", "2", "3", "8"}  # RSF 13/2012


def _dec(valor: str | None) -> Decimal | None:
    try:
        numero = Decimal(valor) if valor not in (None, "") else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def _exige_deson(item: Item, emissao: date, crt: str | None, finalidade: str | None, tabela: dict) -> bool:
    return (emissao >= INICIO_DESON and crt not in tabela["dispensa"]["crts"] and finalidade != "4"
            and (item.cbenef or "").startswith("GO") and item.cst in CST_ISENCAO | CST_REDUCAO)


def erros_deson_go(item: Item, emissao: date, crt: str | None, finalidade: str | None, tabela: dict) -> list[str]:
    """Isenção e redução com cBenef goiano exigem vICMSDeson (IN 1.563/2023, arts. 3º a 5º).

    Dispensas: Simples Nacional (art. 1º par. único), devolução e não incidência (art. 6º).
    """
    if not _exige_deson(item, emissao, crt, finalidade, tabela):
        return []
    valor = _dec(item.v_icms_deson)
    if valor is None or valor <= 0:
        return [f"vICMSDeson ausente para cBenef {item.cbenef} com CST {item.cst} (IN 1.563/2023-GSE, arts. 3º e 4º)."]
    return []


def deson_esperado(item: Item, com_ipi: bool = False) -> Decimal | None:
    """Fórmula da IN 1.563/2023 para operação interestadual; None quando faltar dado.

    Preço NF = vProd + vFrete + vSeg + vOutro - vDesc (+ vIPI com com_ipi). O IPI fica fora quando a
    operação entre contribuintes for para comercialização ou industrialização (RCTE art. 14, I; CTE art. 21, I).
    Pendente: AlíqN de operação interna goiana (com adicional do PROTEGE), fora do escopo destinatária SP.
    """
    preco = _dec(item.v_prod)
    if preco is None or not item.cfop.startswith("6"):
        return None
    for campo, sinal in ((item.v_frete, 1), (item.v_seg, 1), (item.v_outro, 1), (item.v_desc, -1)):
        preco += sinal * (_dec(campo) or 0)
    if com_ipi:
        preco += _dec(item.v_ipi) or 0
    if item.cst in CST_ISENCAO:
        aliq = Decimal("0.04") if item.origem in ORIGENS_4 else Decimal("0.12")
        valor = preco / (1 - aliq) * aliq
    else:
        aliq, red = _dec(item.aliquota), _dec(item.reducao)
        if aliq is None or red is None:
            return None
        aliq, red = aliq / 100, red / 100
        valor = preco * (1 - aliq * (1 - red)) / (1 - aliq) - preco
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def alertas_deson_go(item: Item, emissao: date, crt: str | None, finalidade: str | None, tabela: dict) -> list[str]:
    """Compara o vICMSDeson declarado com a fórmula oficial (tolerância de R$ 0,05 ou 0,5%)."""
    if not _exige_deson(item, emissao, crt, finalidade, tabela):
        return []
    declarado, esperado = _dec(item.v_icms_deson), deson_esperado(item)
    if declarado is None or declarado <= 0 or esperado is None:
        return []
    # A destinação (revenda x uso/consumo) não está no XML: aceita o Preço NF com ou sem IPI.
    for candidato in {esperado, deson_esperado(item, com_ipi=True)}:
        if abs(declarado - candidato) <= max(Decimal("0.05"), candidato * Decimal("0.005")):
            return []
    return [f"vICMSDeson {declarado:.2f} difere do calculado pela IN 1.563/2023-GSE ({esperado:.2f}) "
            f"para cBenef {item.cbenef}."]


# --- PROTEGE GOIÁS (RCTE Anexo IX, art. 1º §§ 3º e 3º-A; Lei 14.469/2003, art. 9º) ---
# Redação vigente na coleta de 17/12/2026: (artigo, inciso) -> (percentual, vigente desde).
# Pendente: redações anteriores às datas abaixo; casos por contribuinte (§ 3º II-A b-d e III b:
# soja/milho, abate de aves e suínos, frigorífico, Produzir/ProGoiás), que dependem de cadastro.
_PROTEGE: dict[tuple[str, str], tuple[str, date]] = {}
for _art, _incisos, _pct, _desde in (
    ("7", "LXVIII LXX", "15", date(2019, 12, 6)),
    ("8", "VIII XIII XXIII XXVII XXIX LVI", "15", date(2023, 3, 10)),
    ("9", "XXXIX", "15", date(2023, 3, 10)),
    ("11", "III V VIII IX XIII XV XVIII XIX XXIII XXV XXVIII XXXI XXXII XXXIV XXXV XL XLI LI LII LIII LIV "
           "LX LX-A LXI LXIII LXV LXVI LXX LXXI LXXII", "15", date(2023, 1, 19)),
    ("12", "VIII", "15", date(2016, 3, 1)),
    ("11", "XXXI-A LV LVI LVII LVII-A LVIII", "10", date(2025, 5, 1)),
    ("11", "XII", "5", date(2025, 5, 1)),
    ("11", "LXXVIII", "4", date(2024, 4, 25)),
    ("11", "LXXIX", "7", date(2025, 6, 17)),
):
    for _inciso in _incisos.split():
        _PROTEGE[(_art, _inciso)] = (_pct, _desde)

_DISPOSITIVO = re.compile(r"Anexo IX, Art (\d+)º?, Inciso ([IVXLC]+(?:-[A-Z])?)")


def exigencia_protege(dispositivo: str, emissao: date) -> tuple[str, str] | None:
    """Percentual e fundamento da contribuição ao PROTEGE exigida pelo dispositivo, se houver."""
    achado = _DISPOSITIVO.search(dispositivo or "")
    if not achado or not (regra := _PROTEGE.get(achado.groups())) or emissao < regra[1]:
        return None
    paragrafo = "3º-A" if achado.group(2) in {"LXXVIII", "LXXIX"} else "3º"
    return regra[0], f"RCTE Anexo IX, art. 1º, § {paragrafo}"


def alertas_protege_go(item: Item, emissao: date, tabela: dict) -> list[str]:
    """Aviso: o benefício do cBenef é condicionado ao PROTEGE, recolhido na apuração (fora do XML)."""
    dados = tabela["codigos"].get((item.cbenef or "").strip())
    if not dados or not (regra := exigencia_protege(dados["dispositivo"], emissao)):
        return []
    return [f"cBenef {item.cbenef} ({dados['dispositivo']}) condicionado à contribuição de {regra[0]}% ao "
            f"PROTEGE GOIÁS ({regra[1]}); recolhimento na apuração do emitente, não verificável no XML."]
