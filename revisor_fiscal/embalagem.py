"""GTIN, embalagem e custo por unidade: apoio ao cadastro e à entrada no ERP.

GTIN (cEAN e cEANTrib, MOC 7.0, campos I03 e I12): 8, 12, 13 ou 14 dígitos com dígito verificador
módulo 10 da GS1 (https://www.gs1.org/services/how-calculate-check-digit-manually), ou o literal
"SEM GTIN". O cEANTrib identifica a unidade tributável; um GTIN-14 (caixa) costuma repetir os 12
primeiros dígitos do GTIN-13 da unidade, com o indicador de embalagem à frente.

Embalagem: fator de unidades por embalagem obtido do XML (qTrib ÷ qCom quando a unidade tributável é
unitária), da descrição ("12X500G", "CX C/12", "CAIXA COM 12") ou, por último, do conteúdo de uma
unidade na descrição contra o peso ou volume tributável (5,4 KG ÷ 300G = 18), aceito só quando o
resultado é inteiro com tolerância de 1% (peso declarado arredondado). A descrição é texto livre do
fornecedor: o fator lido dela é indício a confirmar no cadastro, não prova.

Custo pela nota: vProd − vDesc + vFrete + vSeg + vOutro + vIPI + vICMSST + vFCPST, antes de créditos
de ICMS e PIS/COFINS; serve para confrontar o preço do pedido, não substitui o custo calculado no ERP.
Pendências: unidades por peso variável, kits e brindes; GTIN restrito (prefixo 2) e cadastro GS1 não
consultados.
"""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .gtin import digito_verificador_ok, uso_restrito
from .memoria_calculo import moeda

SEM_GTIN = "SEM GTIN"
UNITARIAS = frozenset({"UN", "UND", "UNID", "UNI", "UNIDADE", "PC", "PÇ", "PCA", "PECA", "PEÇA"})
MASSA = {"KG": Decimal(1), "G": Decimal("0.001"), "GR": Decimal("0.001")}
VOLUME = {"L": Decimal(1), "LT": Decimal(1), "ML": Decimal("0.001")}
_MULTIPLO = re.compile(r"\b(\d{1,3})\s*[X×]\s*(\d+(?:[.,]\d+)?)\s*(KG|GR|G|ML|LT|L)\b")
_CONTAGEM = re.compile(r"\b(?:(?:CX|CAIXA|FD|FARDO|PCT|PACOTE|DP|DISPLAY|EMB)\s*(?:C/|COM|/)?|C/)\s*(\d{1,3})"
                       r"\s*(?:UN|UND|UNID|UNIDADES)?\b")
_CONTEUDO = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(KG|GR|G|ML|LT|L)\b")
TOLERANCIA = Decimal("0.005")
TOLERANCIA_PESO = Decimal("0.01")


def _dec(valor: object) -> Decimal | None:
    try:
        numero = Decimal(str(valor).replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    return numero if numero.is_finite() else None


def gtin_valido(codigo: str | None) -> bool:
    """Estrutura do campo da NF-e: só dígitos, 8/12/13/14 posições e dígito GS1 correto (gtin.py)."""
    return bool(codigo) and re.fullmatch(r"\d{8}|\d{12,14}", codigo) is not None and digito_verificador_ok(codigo)


def conferir_gtin(gtin: str | None, gtin_trib: str | None) -> list[str]:
    """Alertas de GTIN com formato ou dígito verificador inválido."""
    alertas = []
    for campo, codigo in (("cEAN", gtin), ("cEANTrib", gtin_trib)):
        if codigo and codigo.upper() != SEM_GTIN and not gtin_valido(codigo):
            alertas.append(f"GTIN: {campo} {codigo} tem formato ou dígito verificador inválido (GS1).")
    return alertas


def observacoes_gtin(gtin: str | None, gtin_trib: str | None, codigo_produto: str | None) -> list[str]:
    """Orientações de cadastro a partir do par cEAN/cEANTrib; não são divergências."""
    gtin, gtin_trib = (gtin or "").upper(), (gtin_trib or "").upper()
    if gtin in ("", SEM_GTIN) and gtin_trib in ("", SEM_GTIN):
        return [f"Sem GTIN no XML: localize o produto pelo código do fornecedor ({codigo_produto})."
                if codigo_produto else "Sem GTIN no XML: localize o produto pela descrição."]
    if not gtin_valido(gtin) or not gtin_valido(gtin_trib):
        return []
    restritos = [c for c in dict.fromkeys((gtin, gtin_trib)) if uso_restrito(c)]
    if restritos:
        return [f"GTIN {', '.join(restritos)} é de circulação restrita (prefixo 2 ou 02, código interno): não "
                "identifica o produto fora da empresa; localize-o pelo código do fornecedor."]
    if gtin == gtin_trib:
        return ([f"cEANTrib {gtin_trib} é GTIN-14 (embalagem); a unidade tributável costuma ter o GTIN da unidade."]
                if len(gtin_trib) == 14 else [f"GTIN {gtin}."])
    if len(gtin) == 14 and gtin[1:13] == gtin_trib.zfill(13)[:12]:
        return [f"GTIN da caixa {gtin} contém o da unidade {gtin_trib}: use o da unidade no cadastro de venda."]
    return [f"GTIN comercial {gtin} e tributável {gtin_trib} não derivam um do outro: confira o cadastro."]


def ler_embalagem(descricao: str | None) -> dict[str, object] | None:
    """Unidades por embalagem e conteúdo de cada unidade lidos da descrição."""
    texto = (descricao or "").upper()
    if achado := _MULTIPLO.search(texto):
        unidades, quantidade, medida = int(achado[1]), _dec(achado[2]), achado[3]
        if unidades > 1 and quantidade:
            fator, grandeza = (MASSA[medida], "KG") if medida in MASSA else (VOLUME[medida], "L")
            return {"unidades": unidades, "conteudo": f"{achado[2]}{medida}", "por_unidade": quantidade * fator,
                    "grandeza": grandeza, "trecho": achado[0]}
    if (achado := _CONTAGEM.search(texto)) and int(achado[1]) > 1:
        return {"unidades": int(achado[1]), "trecho": achado[0].strip()}
    return None


def _fator_pelo_conteudo(descricao: str | None, q_com: Decimal | None, q_trib: Decimal | None,
                         u_trib: str) -> tuple[Decimal, str] | None:
    """Unidades por embalagem = quantidade tributável por embalagem ÷ conteúdo de uma unidade (ex.: 5,4 KG ÷ 300G)."""
    if not q_com or not q_trib or u_trib not in ("KG", "L"):
        return None
    achados = _CONTEUDO.findall((descricao or "").upper())
    if not achados:
        return None
    numero, medida = achados[-1]
    conteudo = _dec(numero)
    tabela = MASSA if u_trib == "KG" else VOLUME
    if not conteudo or medida not in tabela:
        return None
    unidades = q_trib / q_com / (conteudo * tabela[medida])
    inteiro = unidades.to_integral_value(ROUND_HALF_UP)
    if inteiro < 2 or abs(unidades - inteiro) / inteiro > TOLERANCIA_PESO:
        return None
    return inteiro, f"{numero}{medida}"


def _formatar(numero: Decimal) -> str:
    texto = f"{numero.normalize():f}"
    return texto.replace(".", ",")


def analisar_embalagem(item: dict) -> dict[str, object]:
    """Fator de conversão, conferência com a quantidade tributável e custo por unidade.

    Retorna {"fator", "origem_fator", "linhas", "custo_total", "custo_comercial", "custo_unidade"}.
    """
    q_com, q_trib = _dec(item.get("q_com")), _dec(item.get("q_trib"))
    u_com, u_trib = (item.get("u_com") or "").upper(), (item.get("u_trib") or "").upper()
    descricao = ler_embalagem(item.get("descricao"))
    linhas: list[str] = []
    fator, origem = None, None
    if q_com and q_trib and u_trib in UNITARIAS and u_com != u_trib:
        fator, origem = q_trib / q_com, "XML"
        linhas.append(f"Fator do XML: {_formatar(q_com)} {u_com} = {_formatar(q_trib)} {u_trib} "
                      f"({_formatar(fator)} {u_trib} por {u_com}).")
    if descricao:
        unidades = Decimal(descricao["unidades"])
        if fator is not None and fator != unidades:
            linhas.append(f"A descrição indica {descricao['unidades']} por embalagem (\"{descricao['trecho']}\"), "
                          f"mas o XML dá {_formatar(fator)}: confira o fator no cadastro.")
        elif fator is None and u_com not in UNITARIAS:
            fator, origem = unidades, "descrição"
            linhas.append(f"Embalagem pela descrição: {descricao['unidades']} unidades por {u_com or 'embalagem'} "
                          f"(\"{descricao['trecho']}\"); confirme no cadastro.")
        if descricao.get("grandeza") == u_trib and q_com and q_trib and u_com not in UNITARIAS:
            esperado = q_com * unidades * descricao["por_unidade"]
            if esperado and abs(esperado - q_trib) / esperado <= TOLERANCIA:
                linhas.append(f"Conteúdo confere: {_formatar(q_com)} {u_com} × {descricao['unidades']} × "
                              f"{descricao['conteudo']} = {_formatar(q_trib)} {u_trib} tributáveis.")
            else:
                linhas.append(f"Conteúdo não confere: {_formatar(q_com)} {u_com} × {descricao['unidades']} × "
                              f"{descricao['conteudo']} = {_formatar(esperado)} {u_trib}, mas o XML traz "
                              f"{_formatar(q_trib)} {u_trib}.")
    elif fator is None and (estimado := _fator_pelo_conteudo(item.get("descricao"), q_com, q_trib, u_trib)):
        fator, origem = estimado[0], "peso"
        linhas.append(f"Embalagem estimada pelo conteúdo: {_formatar(q_trib / q_com)} {u_trib} por {u_com or 'embalagem'} "
                      f"÷ {estimado[1]} = {_formatar(fator)} unidades; confirme no cadastro.")
    elif fator is None and u_com and u_trib and u_com != u_trib and q_com and q_trib:
        linhas.append(f"Unidades diferentes: {_formatar(q_com)} {u_com} comercial × {_formatar(q_trib)} {u_trib} "
                      "tributável. Confira o fator de conversão no cadastro.")
    resultado: dict[str, object] = {"fator": str(fator) if fator is not None else None, "origem_fator": origem,
                                    "linhas": linhas, "custo_total": None, "custo_comercial": None, "custo_unidade": None}
    produto = _dec(item.get("v_prod"))
    if produto is None or not q_com:
        return resultado
    fcp = item.get("fcp") or {}
    parcelas = (produto, -(_dec(item.get("v_desc")) or 0), _dec(item.get("v_frete")), _dec(item.get("v_seg")),
                _dec(item.get("v_outro")), _dec(item.get("v_ipi")), _dec(item.get("icms_st")), _dec(fcp.get("vFCPST")))
    total = sum((p for p in parcelas if p), Decimal(0))
    centavo = Decimal("0.01")
    resultado["custo_total"] = str(total.quantize(centavo, ROUND_HALF_UP))
    resultado["custo_comercial"] = str((total / q_com).quantize(centavo, ROUND_HALF_UP))
    texto = f"Custo pela nota: {moeda(resultado['custo_total'])} ({moeda(resultado['custo_comercial'])} por {u_com or 'unidade'}"
    if fator and fator > 0 and u_com not in UNITARIAS:
        resultado["custo_unidade"] = str((total / (q_com * fator)).quantize(centavo, ROUND_HALF_UP))
        texto += f"; {moeda(resultado['custo_unidade'])} por unidade"
    linhas.append(texto + "), antes dos créditos. Confronte com o preço do pedido.")
    return resultado


_TIPOS_EMBALAGEM = (
    ("LONG NECK", ("LONG NECK", "LN")),
    ("GARRAFA NAO RETORNAVEL", ("ONE WAY", "OW")),
    ("LATA", ("LATA", "LT SLEEK", "LT")),
    ("PET", ("PET",)),
)
_AGRUPAMENTO = re.compile(r"\b(?:CXPAP|CX|CAIXA|SH|SHRINK|BANDEJA|PACK|FD)\s*(?:C/?\s*|COM\s+)?(\d{1,3})\b|\bC/?\s*(\d{1,3})\b")
_VARIANTES = ("ZERO", "CERO", "DIET", "LIGHT", "SEM ACUCAR")


def identificar_apresentacao(descricao: str | None, q_com: str | None = None, q_trib: str | None = None) -> dict[str, object]:
    """Interpreta a descrição comercial: tipo de embalagem, volume em mL, agrupamento e variante.

    Resultado é indício para escolher a linha da tabela, nunca prova de enquadramento: abreviações (LT = lata
    ou litro, OW, LN) são lidas pelo contexto e a evidência usada fica registrada. Unidades por embalagem
    comercial saem de qTrib ÷ qCom quando possível; o número na descrição (C/4, SH C15) pode ser sub-agrupamento.
    """
    texto = " " + re.sub(r"[^A-Z0-9,./ ]", " ", (descricao or "").upper().replace("Ç", "C")) + " "
    evidencias: list[str] = []
    tipo = None
    for nome, marcas in _TIPOS_EMBALAGEM:
        marca = next((m for m in marcas if f" {m} " in texto), None)
        if marca and not (marca == "LT" and re.search(r"\d\s*LT\b", texto)):  # "2 LT" é litro
            tipo = nome
            evidencias.append(f"{marca} → {nome.lower()}")
            break
    volume = None
    if achado := re.search(r"(\d+(?:[.,]\d+)?)\s*(ML|L|LT)\b", texto):
        numero = Decimal(achado[1].replace(",", "."))
        volume = int(numero if achado[2] == "ML" else numero * 1000)
        evidencias.append(f"{achado[0].strip()} → {volume} mL")
    agrupamentos = [int(a or b) for a, b in _AGRUPAMENTO.findall(texto)]
    if re.search(r"\bSIX\s*-?\s*PACK\b|\bSIXPACK\b", texto):
        agrupamentos.insert(0, 6)
        evidencias.append("SIX-PACK → 6 unidades")
    variante = next((v for v in _VARIANTES if f" {v} " in texto), None)
    unidades = None
    qc, qt = _dec(q_com), _dec(q_trib)
    if qc and qt and qc > 0 and (qt / qc) == (qt / qc).to_integral_value():
        unidades = int(qt / qc)
        evidencias.append(f"qTrib ÷ qCom = {unidades} unidade(s) por embalagem comercial")
    produto = 1
    for numero in agrupamentos:
        produto *= numero
    if agrupamentos and unidades and unidades not in agrupamentos:
        if produto == unidades:
            evidencias.append(f"agrupamentos {' × '.join(map(str, agrupamentos))} = {unidades}: embalagem aninhada coerente")
        else:
            evidencias.append(f"descrição indica {agrupamentos}, diferente de {unidades} unidades: confirme a embalagem")
    return {"tipo": tipo, "volume_ml": volume, "agrupamentos_descricao": agrupamentos,
            "unidades_por_embalagem": unidades, "variante": variante, "evidencias": evidencias}
