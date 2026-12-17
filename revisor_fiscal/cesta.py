"""Triagem documental da cesta básica paulista na edição de setembro de 2026."""
from decimal import Decimal
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from .cadastro import Contexto
from .icms import conferir_carga
from .models import Item, Nota, Regime
from .prova import prova
from .vigencias import aviso_sem_vigencia, vigencia_cobre

ART3 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx"
ART39 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"
RC_ALHO = "https://legislacao.fazenda.sp.gov.br/Paginas/RC6411_2015.aspx"
RC_CEBOLA = "https://legislacao.fazenda.sp.gov.br/Paginas/RC32896_2025.aspx"
CAMINHO_MAPA_ART39 = Path(__file__).resolve().parents[1] / "mapa-art39.json"


def _carregar_mapa_art39() -> dict[str, Any]:
    """Carrega o mapa de triagem versionado sem criar novos enquadramentos."""
    dados = json.loads(CAMINHO_MAPA_ART39.read_text(encoding="utf-8"))
    if (dados.get("versao") != 1 or not str(dados.get("fonte", "")).startswith("https://")
            or set(dados.get("incisos", {})) != set(("I", "II", "III", "IV", "V", "VI", "VII", "VIII",
                                                        "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI"))):
        raise ValueError("Mapa do art. 39 ausente ou inválido.")
    return dados


MAPA_ART39: dict[str, Any] = _carregar_mapa_art39()


CAMINHO_ART3 = Path(__file__).resolve().parents[1] / "anexo2-art3-art39.json"
# Incisos do art. 3º com NCM no texto: a lista vem do JSON da Sefaz (redação vigente, consulta de 16/12/2026).
_ART3_NCM: dict[str, list[str]] = {
    i["inciso"]: [re.sub(r"\D", "", n) for n in i["ncm"]]
    for artigo in json.loads(CAMINHO_ART3.read_text(encoding="utf-8"))["artigos"] if artigo["artigo"] == "3"
    for i in artigo["incisos"] if i["ncm"]}
# Incisos sem NCM no texto: casados pela descrição (primeira palavra ou expressão), com o NCM só onde a palavra é ambígua.
# Simplificação: palavras escolhidas a partir do texto literal de cada inciso. Pendente: validação pelo contador.
_ART3_DESCRICAO: list[tuple[str, str, str]] = [  # (inciso, regex na descrição normalizada, prefixo de NCM exigido)
    ("II", r"\bLEITE (EM )?PO\b", ""),
    ("IV", r"^OLEO\b(?!.*\b(OLIVA|AZEITE)\b)", "15"),
    ("VI", r"^ALHO\b", ""),
    ("VII", r"^(FUBA|FLOCAO|FARINHA (DE )?MILHO|FLOCOS? DE MILHO)\b", ""),
    ("IX", r"^(MANTEIGA|MARGARINA|CREME VEGETAL)\b", ""),
    ("X", r"^APRESUNTADO\b", ""),
    ("XI", r"^(MACA|PERA)\b", "0808"),
    ("XII", r"^OVOS? (DE )?CODORNA\b", ""),
    ("XXII", r"^(FARINHA (DE )?MANDIOCA|CHARQUE)\b", ""),
    ("XXII", r"^SAL\b", "2501"),
    ("XXIII", r"^(LINGUICA|LING|MORTADELA|SALSICHA|VINAGRE)\b", ""),
    ("XXIII", r"^SARDINHA\b", "1604"),
    ("XXIV", r"\b(PARACETAMOL|TRAMADOL|MONTELUCAST|AMOXICILINA|LEVONORGESTREL|CARBAMAZEPINA|IBUPROFENO|GLICOSAMINA)", ""),
    ("XXV", r"^AGUA MINERAL\b.*\b(10|20) ?(L|LT|LITROS?)\b", ""),
    ("XXVI", r"^ARROZ\b", ""),
    ("XXVII", r"^FEIJAO\b", ""),
]
def textos_art3() -> dict[str, str]:
    """Texto literal de cada inciso (e alínea) do art. 3º, para o casamento semântico (revisor_fiscal/semantica.py)."""
    return {i["inciso"] + (f"-{i['alinea']}" if i["alinea"] else ""): i["descricao"]
            for artigo in json.loads(CAMINHO_ART3.read_text(encoding="utf-8"))["artigos"] if artigo["artigo"] == "3"
            for i in artigo["incisos"]}


_ART3_XX_FORA = re.compile(r"CHOC|CACAU|RECHEA|COBERT|AMANTEIG|WAFER")
_ART3_XXI = re.compile(r"\b(FRANCES|PAO DE SAL|CARIOQUINHA)\b")
_ART3_XVIII = re.compile(r"PANIF|MISTURA (PARA |P/ ?)?PAO")


def _normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper()
                  .replace(".", " ")).strip()


def inciso_art3(ncm: str, descricao: str) -> tuple[str, str | None] | None:
    """Inciso do art. 3º do Anexo II (cesta básica, 7%) que abrange o produto, com a ressalva a conferir; None se nenhum.

    Incisos com NCM: prefixo do código e as ressalvas do texto que o NCM não resolve (XX: sem cacau, recheio,
    cobertura; XXI: pão francês; XVIII: mistura para panificação). VIII (pescados) por NCM 0302 a 0305, que já
    exclui crustáceos e moluscos (0306/0307) e enlatados (1604). Fonte: ART3, tabela completa da Sefaz.
    """
    texto = re.sub(r"^(?:\S*\d\S*\s+)+", "", _normalizar(descricao))  # tira códigos internos do início
    if re.fullmatch(r"030[2-5][0-9]{4}", ncm):
        return "VIII", "ncm"
    for inciso, prefixos in _ART3_NCM.items():
        if not any(ncm.startswith(p) for p in prefixos):
            continue
        if inciso == "XX" and _ART3_XX_FORA.search(texto):
            continue
        if inciso == "XXI" and not _ART3_XXI.search(texto):
            continue
        if inciso == "XVIII" and not _ART3_XVIII.search(texto):
            continue
        if inciso == "XIV":
            continue  # tratado à parte em _art3_inciso_xiv (bisnaga e ressalva de frutas e chocolate)
        return inciso, ("descricao" if inciso in ("XX", "XXI", "XVIII") else "ncm")
    for inciso, padrao, prefixo in _ART3_DESCRICAO:
        if re.search(padrao, texto) and ncm.startswith(prefixo):
            return inciso, "descricao"
    return None


def prova_art3(item: Item) -> dict[str, str] | None:
    """Grau de prova do enquadramento no art. 3º (SP020030); None sem esse cBenef. Critério: revisor_fiscal/prova.py."""
    if item.cbenef != "SP020030":
        return None
    if item.ncm in _ART3_XIV:
        return prova("presumido", "inciso XIV pelo NCM; bisnaga e ressalva de frutas e chocolate pelas palavras da "
                                  "descrição (ficha técnica não lida)")
    achado = inciso_art3(item.ncm, item.descricao)
    if achado is None:
        return prova("presumido", "nenhum inciso casou pelo NCM nem pelas palavras da descrição")
    inciso, base = achado
    if base == "ncm":
        return prova("comprovado_norma", f"NCM citado no inciso {inciso} do art. 3º")
    return prova("presumido", f"inciso {inciso} do art. 3º pelas palavras da descrição")


def prova_art39(item: Item) -> dict[str, str] | None:
    """Art. 39 aceito sem alerta: inciso pelo capítulo do NCM; a descrição exigida pelo inciso não é conferida."""
    inciso = classificar_inciso_art39(item.ncm) if item.cbenef == "SP020390" else None
    return prova("presumido", f"inciso {inciso} do art. 39 pelo capítulo do NCM; descrição exigida não conferida") \
        if inciso else None


def classificar_inciso_art39(ncm: str) -> str | None:
    """Aplica literalmente o mapa de capítulos legado e suas exclusões declaradas."""
    if not re.fullmatch(r"[0-9]{8}", ncm):
        return None
    for exclusao in MAPA_ART39.get("exclusoes_gerais", []):
        if exclusao.get("ncm") == ncm or ncm.startswith(exclusao.get("prefixo_ncm", "!")):
            return None
    for inciso, regra in MAPA_ART39["incisos"].items():
        if ncm in regra.get("ncm_exatos", ()):
            return inciso
        if any(ncm.startswith(prefixo) for prefixo in regra.get("prefixos_ncm", ())):
            if any(ncm == excluido for excluido in regra.get("exclusoes_ncm", ())):
                return None
            if any(ncm.startswith(prefixo) for prefixo in regra.get("exclusoes_prefixo_ncm", ())):
                return None
            return inciso
        posicao = ncm[:4]
        if any(intervalo["inicio"] <= posicao <= intervalo["fim"]
               for intervalo in regra.get("posicoes_ncm", ())):
            return inciso
    return None


def carga_xml(item: Item) -> Decimal | None:
    """Calcula a carga sobre a base integral, usando os percentuais do XML.

    No CST 00 o leiaute não tem pRedBC (MOC N02), então a redução ausente vale 0.
    Nos demais CST com redução (20, 70), a ausência de pRedBC deixa a carga inconclusiva.
    """
    if item.cst in {"40", "41"}:
        return None
    reducao = "0" if item.cst == "00" and item.reducao is None else item.reducao
    valores = (item.aliquota, reducao)
    if not all(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,4})?", v or "") for v in valores):
        return None
    aliquota, reducao = map(Decimal, valores)
    return aliquota * (1 - reducao / 100) if max(aliquota, reducao) <= 100 else None


def carga_operacao(item: Item) -> tuple[Decimal, str] | None:
    """Carga usada na comparação com a carga legal: a efetiva quando diverge da declarada.

    A carga efetiva (vICMS ÷ base integral) mostra o imposto realmente destacado. Se coincide
    com a nominal, mantém-se a nominal (pICMS e pRedBC do XML), que dispensa vProd.
    """
    carga = conferir_carga(item)
    if carga and carga["estado"] != "coerente":
        return Decimal(carga["carga_efetiva"]), "efetiva"
    nominal = carga_xml(item)
    return (nominal, "nominal") if nominal is not None else None


_ART3_XIV = {"19059010": "pão de forma", "19052090": "pão de especiarias", "19059090": "pão tipo bisnaga"}
_ADICOES_XIV = {"FRUTA", "FRUTAS", "PASSA", "PASSAS", "CHOCOLATE", "CACAU", "COBERTO", "RECOBERTO", "RECOBERTA", "COBERTURA", "RECHEADO"}


def _art3_inciso_xiv(ncm: str, palavras: set[str]) -> list[str] | None:
    """Art. 3º, XIV: pão de forma (1905.90.10), de especiarias (1905.20.90) e tipo bisnaga (1905.90.90).

    Simplificação: enquadra por NCM e, no 1905.90.90, pela palavra BISNAGA na descrição; a ficha técnica não é lida.
    A ressalva "sem adição de frutas e chocolate e nem recobertos" vale para o pão de forma e o de especiarias
    (decisão do usuário em 15/12/2026, conferida no texto do PDF oficial do art. 3º); detectada por palavras da descrição.
    Pendente: lista de palavras (castanhas e grãos não entram) e a DN SRE-01/22 (pão de alho). Fonte: ART3, inciso XIV.
    """
    produto = _ART3_XIV.get(ncm)
    if produto is None:
        return None
    codigo = f"{ncm[:4]}.{ncm[4:6]}.{ncm[6:]}"
    if ncm == "19059090" and not any(p.startswith("BISNAG") for p in palavras):
        return [f"O código {codigo} consta no inciso XIV do art. 3º só para pão tipo bisnaga; a descrição não indica "
                f"bisnaga. Conferir o produto antes de aceitar SP020030. {ART3}"]
    adicoes = sorted(palavras & _ADICOES_XIV)
    if ncm in ("19059010", "19052090") and adicoes:
        return [f"Produto fora do inciso XIV do art. 3º: a descrição indica {', '.join(a.lower() for a in adicoes)}, e o inciso "
                f"exige {produto} \"sem adição de frutas e chocolate e nem recobertos\". SP020030 (carga de 7%) não se "
                f"aplica por esse fundamento: confirme com o fornecedor ou peça carta de correção/NF-e complementar. {ART3}"]
    return []  # compatível com o inciso XIV pelo NCM e pela descrição (ficha técnica não lida)


def conferir_cesta(nota: Nota, item: Item, destinatario: Regime, contexto: Contexto = Contexto()) -> list[str]:
    """Confronta a declaração com um recorte datado e sinaliza lacunas."""
    if item.cbenef != "SP020030" or nota.uf_emitente != "SP" or nota.uf_destinatario != "SP":
        return []
    if not nota.emissao:
        return ["Revisar a vigência do rol da cesta básica para a emissão."]
    if not vigencia_cobre("cesta_art3", nota.emissao):
        return [aviso_sem_vigencia("cesta_art3", nota.emissao)]
    if not item.cfop.startswith("5"):
        return ["Confirmar a natureza da operação antes de aplicar a cesta básica."]
    palavras = set(re.findall(r"[A-Z0-9]+", unicodedata.normalize("NFKD", item.descricao)
                              .encode("ascii", "ignore").decode().upper()))
    if item.ncm == "07122000" and "CEBOLA" in palavras:
        mensagens = [f"Cebola não consta como tal no rol do art. 3º. Revisar SP020030. {ART3}",
                     f"Conferir secagem e ingredientes na ficha técnica. A RC 32896/2025 examina cebola seca mecanicamente e a isenção do Anexo I. {RC_CEBOLA}"]
    elif item.ncm == "07032090" and "ALHO" in palavras:
        mensagens = [f"Alho consta no inciso VI. Conferir ingredientes do produto picado: conservantes ou temperos podem afastar o enquadramento. {ART3} {RC_ALHO}"]
    elif (xiv := _art3_inciso_xiv(item.ncm, palavras)) is not None:
        mensagens = xiv
    elif inciso_art3(item.ncm, item.descricao):
        mensagens = []  # produto em inciso do art. 3º: resta a conferência da carga de 7%
    else:
        codigo = f"{item.ncm[:4]}.{item.ncm[4:6]}.{item.ncm[6:]}"
        mensagens = [f"Produto sem correspondência verificada no art. 3º: o NCM {codigo} e a descrição não se enquadram "
                     f"em nenhum inciso da redação vigente. SP020030 (carga de 7%) não se aplica por esse fundamento: "
                     f"confirme com o fornecedor ou peça carta de correção/NF-e complementar. {ART3}"]
    referencia = carga_operacao(item)
    if referencia is not None:
        carga, tipo = referencia
        aliquota, reducao = item.aliquota, item.reducao
        if abs(carga - 7) > Decimal("0.01"):
            detalhe = (f"alíquota {aliquota}% e redução {reducao}%" if tipo == "nominal"
                       else "vICMS ÷ base integral; os percentuais do XML não explicam o valor destacado")
            mensagem = (f"Carga {tipo} de {carga:.2f}% ({detalhe}). Diverge dos 7% do art. 3º associado a SP020030.")
            if abs(carga - 12) <= Decimal("0.01") and classificar_inciso_art39(item.ncm):
                mensagem += " A carga coincide com os 12% do art. 39 (SP020390): confira qual benefício o fornecedor aplicou."
            mensagens.append(f"{mensagem} {ART3}")
    elif item.cst not in {"40", "41"}:
        mensagens.append("Conferir pICMS e pRedBC para apurar a carga nominal do item.")
    if referencia is not None and abs(referencia[0] - 7) <= Decimal("0.01"):
        # O benefício declarado explica a carga destacada (7%, mais favorável que os 12% do art. 39).
        # O art. 39 só volta à triagem se a cesta for afastada pela conferência do produto.
        return mensagens
    return mensagens + conferir_art39(nota, item, destinatario, contexto)


def _sp020390_fora_do_artigo(item: Item) -> list[str]:
    """SP020390 declarado em NCM que o mapa do art. 39 não enquadra (exclusão expressa ou fora dos incisos).

    Simplificação: usa o mapa de triagem por NCM (mapa-art39.json); a descrição do produto não é avaliada.
    Pendente: validar o mapa inciso a inciso com o contador.
    """
    if item.cbenef != "SP020390":
        return []
    excecao = next((e for e in MAPA_ART39.get("exclusoes_gerais", [])
                    if e.get("ncm") == item.ncm or item.ncm.startswith(e.get("prefixo_ncm", "!"))), None)
    if excecao:
        prefixo = excecao.get("prefixo_ncm") or excecao.get("ncm", "")
        codigo = f"{prefixo[:4]}.{prefixo[4:]}" if len(prefixo) > 4 else prefixo
        motivo = f"o NCM está na exceção do art. 39 ({excecao['motivo']}, código {codigo})"
    else:
        motivo = "o NCM não se enquadra em nenhum inciso do art. 39 no mapa local"
    return [f"SP020390 declarado, mas {motivo}. A redução para carga de 12% não se aplica por esse fundamento: "
            f"confirme com o fornecedor o benefício usado ou peça carta de correção/NF-e complementar. {ART39}"]


def conferir_art39(nota: Nota, item: Item, destinatario: Regime, contexto: Contexto) -> list[str]:
    """Investiga o fundamento alternativo independentemente do código declarado."""
    if contexto.atividade == "atacadista" and item.cbenef and item.cbenef != "SP020390":
        # Outro código declarado exige validação própria, inclusive se desconhecido.
        return []
    if (item.cst in {"40", "41", "60"} or nota.uf_emitente != "SP" or nota.uf_destinatario != "SP" or not nota.emissao
            or not item.cfop.startswith("5") or not re.fullmatch(r"[0-9]{8}", item.ncm)):
        return []
    inciso = classificar_inciso_art39(item.ncm)
    if not inciso:
        return _sp020390_fora_do_artigo(item)
    if not vigencia_cobre("art39", nota.emissao):
        # Fora da janela carregada, o item não pode desaparecer da triagem sem aviso.
        return [aviso_sem_vigencia("art39", nota.emissao)]
    mensagens = []
    mensagens.extend(contexto.avaliar())
    if nota.ind_final == "1" or destinatario in (Regime.SIMPLES_NACIONAL, Regime.MEI):
        motivos = []
        if nota.ind_final == "1":
            motivos.append("o XML marca operação com consumidor final (indFinal=1); se a compra é para revenda, "
                           "confirme com o fornecedor se o indicador foi emitido por engano")
        if destinatario in (Regime.SIMPLES_NACIONAL, Regime.MEI):
            motivos.append(f"o destinatário foi informado como {destinatario.value}")
        mensagens.append(f"Art. 39 exclui consumidor final e destinatário do Simples. Impedimento: {'; '.join(motivos)}. {ART39}")
    elif contexto.atividade in ("varejista", "outra"):
        mensagens.append(f"Art. 39: impedimento pela atividade efetiva declarada. Conferir a atividade da saída. {ART39}")
    elif (item.cbenef == "SP020390" and destinatario != Regime.A_CONFIRMAR and (ref := carga_operacao(item)) is not None
          and ref[0].quantize(Decimal("0.01")) == 12 and not inciso_art3(item.ncm, item.descricao)):
        # Declarado, carga de 12% e produto no capítulo do inciso, sem impedimento de destinatário ou de atividade e
        # fora do art. 3º (benefício maior, § 1º): enquadramento conclusivo pelo NCM. Pendente: descrição exigida
        # pelos incisos com ressalva (II e XIII), conferida só pelo NCM no mapa-art39.json.
        pass
    else:
        mensagens.append(f"Hipótese SP020390, art. 39, inciso {inciso} (carga de 12%). Confirmar a descrição exigida pelo inciso e a ausência de outro benefício aplicável ao produto (§ 1º). Conferir as demais condições e exclusões dos §§ 1º, 4º e 5º. indFinal={nota.ind_final or 'ausente'}. {ART39}")
        if destinatario == Regime.A_CONFIRMAR:
            mensagens.append(f"Art. 39: análise pendente. Verifique se o destinatário era optante do Simples na emissão antes de concluir sobre o benefício. {ART39}")
        referencia = carga_operacao(item)
        if referencia is not None:
            carga, tipo = referencia
            comparacao = "coincide com" if carga.quantize(Decimal("0.01")) == 12 else "difere de"
            mensagens.append(f"Art. 39: a carga calculada de {carga:.2f}% ({tipo}) {comparacao} 12% após redução. "
                             f"Alíquota informada: {item.aliquota}%. A coincidência numérica não comprova o enquadramento.")
        else:
            mensagens.append("Art. 39: dados insuficientes para comparar a carga com 12%.")
    return mensagens
