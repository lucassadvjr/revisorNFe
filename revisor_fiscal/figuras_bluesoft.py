"""Leitura dos nomes das figuras fiscais do Bluesoft ERP e busca da figura compatível com um item do XML.

Fonte: lista de 161 figuras do ERP (campo "Escolha uma figura fiscal"), copiada pelo usuário em 02/12/2026. O
nome de cada figura é digitado por pessoas e carrega o tratamento: ``ST MVA 64,95% CST 10 [RED 00,00%] [PC 10%]``,
``TB 12% CST 20 18% RED 33,33%``, ``IST CST 40``, ``ST PAUTA 18% CST 10 BEBIDAS`` etc. O nome é um atalho: a
verdade do cálculo está nas regras da figura (campos ivaSt, reducaoBaseST...). Use este módulo para sugerir a
figura e apontar nomes incoerentes, não para decidir sozinho.

Premissas NÃO confirmadas (aparecem em ``pendencias``):
- "RED" nas figuras ST é lida como a redução da base de ST (pRedBCST). Segundo o usuário, pRedBC é a redução da
  base própria, não necessariamente de produto ST, e pRedBCST é a dos produtos ST. Coincidir só com pRedBC vira
  um estado próprio, para o analista confirmar; o módulo informa com qual das duas a figura coincide.
- "PC 10%"/"PIS COFINS 10%" marca uma variante de PIS/COFINS: o significado do 10% não foi explicado.
- O "12%" de "TB 12%" é lido como a carga efetiva; a conta alíquota × (1 − redução) confere nos nomes lidos.
"""
from dataclasses import dataclass, field
from decimal import Decimal
import re

PENDENCIAS = (
    "RED da figura ST comparada primeiro com pRedBCST; coincidir só com pRedBC pede confirmação do analista.",
    "Variante PC/PIS COFINS 10% não é comparada com o XML (significado não confirmado).",
)
_NUM = r"(\d+(?:,\d+)?)"
_IGNORADAS = {"ST", "MVA", "PAUTA", "CST", "RED", "RED.", "PC", "P/C", "PIS", "COFINS", "TB", "TRIB", "IST", "COMPRA",
              "ISENTO", "TRIBUTADO", "DIFERIDO", "USO", "CONSUMO", "ATIVO", "IMOBILIZADO"}


def _dec(texto: str) -> Decimal:
    return Decimal(texto.replace(",", "."))


@dataclass(frozen=True)
class Figura:
    nome: str
    familia: str  # ST_MVA, ST_PAUTA, TRIBUTADA, ISENTA, DIFERIDA, USO_CONSUMO, ATIVO_IMOBILIZADO, OUTRA
    cst: str | None = None
    mva: Decimal | None = None
    reducao: Decimal | None = None
    aliquota_efetiva: Decimal | None = None  # "TB 12%": o primeiro percentual do nome
    aliquota_cheia: Decimal | None = None  # "CST 20 18% RED 33,33%"
    pauta: Decimal | None = None
    pis_cofins: bool = False
    compra_cst: str | None = None  # "COMPRA 12% CST 20"
    compra_aliquota: Decimal | None = None
    complemento: str = ""  # BEBIDAS, PEIXES, EMBALAGENS...
    avisos: tuple[str, ...] = field(default=())


def ler_nome(nome: str) -> Figura:
    """Interpreta o nome de uma figura. Nomes fora dos padrões voltam como OUTRA, com aviso."""
    partes = [p.strip() for p in re.split(r"\s+-\s+", nome.strip()) if p.strip()]
    curto, completo = partes[0], " | ".join(partes)
    maiusculo = curto.upper()
    avisos: list[str] = []
    cst = (m[1] if (m := re.search(r"CST (\d{2})", maiusculo)) else None)
    # "COMPRA 12% CST 20" é o CST da entrada de uma figura de saída tributada: não conta como segundo CST.
    csts = {m[1] for m in re.finditer(r"CST (\d{2})", re.sub(r"COMPRA \d+(?:,\d+)?% CST \d{2}", "", completo.upper()))}
    if len(csts) > 1:
        avisos.append("Nome cita mais de um CST: " + ", ".join(sorted(csts)))
    reducoes = {_dec(m[1]) for m in re.finditer(rf"RED\.?\s*{_NUM}", completo.upper())}
    reducao = _dec(m[1]) if (m := re.search(rf"RED\.?\s*{_NUM}", maiusculo)) else (
        _dec(m[1]) if (m := re.search(rf"RED\.?\s*{_NUM}", completo.upper())) else None)
    if len(reducoes) > 1:
        avisos.append("Nome cita reduções diferentes: " + ", ".join(sorted(str(r) for r in reducoes)))
    if re.search(r"%%|RED\.? \d+,\d+(?!\d|%)\s*(?:-|$)", completo.upper()):
        avisos.append("Formato irregular do percentual no nome (%% ou sem %).")
    mva = _dec(m[1]) if (m := re.search(rf"MVA {_NUM}%", maiusculo)) else None
    pauta = _dec(m[1]) if (m := re.search(rf"PAUTA {_NUM}%", maiusculo)) else None
    pis_cofins = bool(re.search(r"\bP/?C\s*\d+%|PIS COFINS \d+%", completo.upper()))
    compra = re.search(rf"COMPRA {_NUM}% CST (\d{{2}})", maiusculo)
    efetiva = cheia = None
    if re.match(r"(TB|TRIB)\b", maiusculo):
        efetiva = _dec(m[1]) if (m := re.search(rf"(?:TB|TRIB) {_NUM}%", maiusculo)) else None
        if (m := re.search(rf"CST 20 {_NUM}% RED\.? {_NUM}", maiusculo)):
            cheia, reducao = _dec(m[1]), _dec(m[2])
            if efetiva is not None and abs(cheia * (1 - reducao / 100) - efetiva) > Decimal("0.05"):
                avisos.append(f"Carga {efetiva}% não confere com {cheia}% reduzido em {reducao}%.")
    if "ST MVA" in maiusculo:
        familia = "ST_MVA"
        if cst in ("10", "60") and reducao not in (None, 0):
            avisos.append(f"CST {cst} com redução {reducao}%.")
        if cst == "70" and reducao in (None, 0):
            avisos.append("CST 70 sem redução no nome.")
    elif "ST PAUTA" in maiusculo:
        familia = "ST_PAUTA"
    elif re.match(r"(TB|TRIB)\b", maiusculo):
        familia = "TRIBUTADA"
    elif maiusculo.startswith("IST"):
        familia = "ISENTA"
    elif maiusculo.startswith("DIFERIDO"):
        familia = "DIFERIDA"
    elif maiusculo.startswith("USO CONSUMO"):
        familia = "USO_CONSUMO"
    elif maiusculo.startswith("ATIVO IMOBILIZADO"):
        familia = "ATIVO_IMOBILIZADO"
    else:
        familia = "OUTRA"
        avisos.append("Nome fora dos padrões conhecidos.")
    sobras = re.sub(r"[\d,.%/()]+", " ", maiusculo).split()
    complemento = " ".join(p for p in sobras if p not in _IGNORADAS)
    return Figura(nome=nome.strip(), familia=familia, cst=cst, mva=mva, reducao=reducao, aliquota_efetiva=efetiva,
                  aliquota_cheia=cheia, pauta=pauta, pis_cofins=pis_cofins,
                  compra_cst=compra[2] if compra else None, compra_aliquota=_dec(compra[1]) if compra else None,
                  complemento=complemento, avisos=tuple(avisos))


def _fmt(valor: Decimal) -> str:
    return f"{valor:.2f}".replace(".", ",")


def nome_sugerido_st(cst: str, mva: Decimal, reducao: Decimal = Decimal(0), *, pis_cofins: bool = False) -> str:
    """Nome no padrão da loja para uma figura ST nova. Para CST 70 inclui a redução, como nas figuras existentes."""
    nome = f"ST MVA {_fmt(mva)}% CST {cst}"
    if cst == "70" and reducao:
        nome += f" RED {_fmt(reducao)}%"
    return nome + (" PC 10%" if pis_cofins else "")


def figuras_compativeis(figuras: list[Figura], item: dict) -> dict:
    """Figuras cujo CST e MVA coincidem com o item ST do XML; informa com qual redução do XML a figura bate.

    Item sem ST ou sem MVA no XML não é comparado. O resultado diz também se a figura exata não existe.
    """
    cst = str(item.get("cst") or "").zfill(2)[-2:] or None
    mva_texto = item.get("mva_st")
    if cst in ("00", "20", "40", "41", "50") and mva_texto in (None, ""):
        return _figuras_sem_st(figuras, item, cst)
    if cst not in ("10", "30", "60", "70") or mva_texto in (None, ""):
        return {"estado": "nao_se_aplica", "figuras": [], "pendencias": list(PENDENCIAS),
                "resumo": "Item sem ST e MVA no XML: a figura precisa ser indicada pelo analista."}
    mva = Decimal(str(mva_texto))
    xml = {nome: Decimal(str(item[campo])) for nome, campo in (("pRedBC", "reducao"), ("pRedBCST", "reducao_st"))
           if item.get(campo) not in (None, "")}
    achadas = []
    for f in figuras:
        if f.familia != "ST_MVA" or f.cst != cst or f.mva != mva:
            continue
        valor = f.reducao or Decimal(0)
        casa = [nome for nome, reducao in xml.items() if valor == reducao]
        if not xml and not valor:
            casa = ["sem redução no XML e na figura"]
        achadas.append({"nome": f.nome, "pis_cofins": f.pis_cofins, "reducao_figura": None if f.reducao is None else str(f.reducao),
                        "reducao_coincide_com": casa, "avisos": list(f.avisos)})
    exatas = [a for a in achadas if a["reducao_coincide_com"] and a["reducao_coincide_com"] != ["pRedBC"]]
    so_base_propria = [a for a in achadas if a["reducao_coincide_com"] == ["pRedBC"]]
    if not exatas and so_base_propria:
        return {"estado": "reducao_so_na_base_propria", "figuras": so_base_propria, "pendencias": list(PENDENCIAS),
                "resumo": "A redução do XML está na base própria (pRedBC) e a figura ST usa a redução da ST "
                          "(pRedBCST): confirme o enquadramento antes de vincular."}
    if exatas:
        return {"estado": "encontrada", "figuras": exatas, "pendencias": list(PENDENCIAS),
                "resumo": "Há figura com o mesmo CST e MVA do XML: confira se é a vinculada ao produto."}
    if achadas:
        return {"estado": "reducao_diferente", "figuras": achadas, "pendencias": list(PENDENCIAS),
                "resumo": "Há figura com a MVA do XML, mas a redução da base não coincide: confira antes de vincular."}
    return {"estado": "inexistente", "figuras": [], "pendencias": list(PENDENCIAS),
            "sugestao_nome": nome_sugerido_st(cst, mva, xml.get("pRedBCST", xml.get("pRedBC", Decimal(0)))),
            "resumo": "Não há figura ST com esse CST e MVA: solicite o cadastro da figura."}


def _figuras_sem_st(figuras: list[Figura], item: dict, cst: str) -> dict:
    """Figuras isentas (CST 40/41/50) e tributadas (CST 00/20) pela carga declarada no XML.

    A figura "IST CST 40" reúne as regras que resultam em 040 e 041 nas regras observadas; por isso CST 40, 41 e 50
    sugerem as figuras isentas. Para CST 00 compara a alíquota; para CST 20, a alíquota cheia e a redução.
    """
    aliquota = Decimal(str(item["aliquota"])) if item.get("aliquota") not in (None, "") else None
    reducao = Decimal(str(item["reducao"])) if item.get("reducao") not in (None, "") else None
    if cst in ("40", "41", "50"):
        achadas = [f for f in figuras if f.familia == "ISENTA"]
    elif cst == "00" and str(item.get("cfop") or "").startswith(("6", "7")):
        # Operação interestadual: a alíquota (4%, 7%, 12%) vem da regra da figura por UF de origem, não do nome da figura.
        achadas = [f for f in figuras if f.familia == "TRIBUTADA" and f.cst == "00" and f.compra_cst is None]
        lista = [{"nome": f.nome, "pis_cofins": f.pis_cofins, "complemento": f.complemento, "avisos": list(f.avisos)} for f in achadas]
        if lista:
            return {"estado": "depende_da_regra", "figuras": lista, "pendencias": list(PENDENCIAS),
                    "resumo": "Operação interestadual: a alíquota vem das regras da figura por UF de origem. Confira a regra, "
                              "não o percentual do nome da figura."}
        return {"estado": "inexistente", "figuras": [], "pendencias": list(PENDENCIAS),
                "resumo": "Não há figura tributada com CST 00: solicite o cadastro da figura."}
    elif cst == "00" and aliquota is not None:
        achadas = [f for f in figuras if f.familia == "TRIBUTADA" and f.cst == "00" and f.compra_cst is None
                   and f.aliquota_efetiva == aliquota]
    elif cst == "20" and aliquota is not None and reducao is not None:
        achadas = [f for f in figuras if f.familia == "TRIBUTADA" and f.cst == "20" and f.aliquota_cheia == aliquota
                   and f.reducao == reducao]
    else:
        return {"estado": "nao_se_aplica", "figuras": [], "pendencias": list(PENDENCIAS),
                "resumo": "Faltam alíquota ou redução no XML para sugerir a figura."}
    lista = [{"nome": f.nome, "pis_cofins": f.pis_cofins, "complemento": f.complemento, "avisos": list(f.avisos)}
             for f in achadas]
    if lista:
        return {"estado": "encontrada", "figuras": lista, "pendencias": list(PENDENCIAS),
                "resumo": "Figuras com o mesmo tratamento do XML: confira qual está vinculada ao produto."}
    return {"estado": "inexistente", "figuras": [], "pendencias": list(PENDENCIAS),
            "resumo": "Não há figura com esse tratamento: solicite o cadastro da figura."}
