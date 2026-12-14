"""Confronto das observações do rodapé da NF-e (grupo Z, infAdic) com os dados estruturados da nota.

O texto livre costuma trazer o embasamento legal do faturamento: "ICMS retido por substituição tributária",
"isenção conforme art. X", "documento emitido por ME ou EPP optante pelo Simples Nacional", "permite o
aproveitamento do crédito de ICMS no valor de R$ ...", "diferimento", "redução da base de cálculo", a chave da
nota de origem ou o pedido de compra. Cada declaração reconhecida é comparada com os campos do XML e recebe um
estado: ``confirmado`` (o XML sustenta a declaração), ``divergente`` (o XML contradiz a declaração),
``a_verificar`` (o XML não permite concluir) ou ``informado`` (dado só registrado, sem campo para comparar).

Funções puras: recebem a ``Nota`` e devolvem a conferência (dict) e as mensagens de alerta.

Campos lidos (MOC 7.0, Anexo I, grupo Z): infAdFisco (Z02), infCpl (Z03), obsCont (Z04, xCampo e xTexto) e
obsFisco (Z07). Campos comparados: CST/CSOSN do ICMS (N12, N12a), CRT (C21), pCredSN e vCredICMSSN (N29, N30),
CST do IPI (O09), CST do PIS/COFINS (Q06, S06), refNFe (BA02) e xPed (I60).
Fontes:
- MOC 7.0, Anexo I: https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf
- LC 123/2006, art. 23 (crédito do Simples): https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm
- Resolução CGSN 140/2018, art. 59 (texto do crédito no documento):
  http://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=92278

Regra simplificada e trabalho pendente:
- O reconhecimento é por expressões usuais (regex sobre o texto sem acentos). Redação fora do padrão não é
  reconhecida; frase com negação só é tratada para ST e Simples Nacional (as demais são ignoradas).
- A declaração vale para a nota inteira: basta um item compatível para "confirmado". O texto raramente diz a
  quais itens se aplica, então a ligação item a item fica com o revisor.
- O tributo de isenção, suspensão, diferimento, redução e alíquota zero é inferido pela menção mais próxima
  (ICMS, IPI, PIS/COFINS); sem menção, presume ICMS (PIS/COFINS para alíquota zero e monofásico).
- O mérito do dispositivo citado não é avaliado aqui; a vigência das citações fica em ``referencias_declaradas``.
- Pendente: validar com o contador as expressões e os códigos esperados; ampliar para DIFAL, FCP, imunidade
  e não incidência.
URLs registradas em 14/12/2026 sem abertura nesta sessão (rede sem acesso aos portais); conferir.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from .models import Item, Nota

MOC = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
LC123 = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm"

CST_ST = frozenset({"10", "30", "60", "70"})
CSOSN_ST = frozenset({"201", "202", "203", "500"})
CENTAVO = Decimal("0.01")

# Códigos que sustentam cada declaração, por tributo. ICMS: CST (regime normal) e CSOSN (Simples).
ESPERADOS: dict[tuple[str, str], dict[str, frozenset[str]]] = {
    ("isencao", "ICMS"): {"cst": frozenset({"40", "30"}), "csosn": frozenset({"103", "300", "400"})},
    ("suspensao", "ICMS"): {"cst": frozenset({"50"}), "csosn": frozenset()},
    ("diferimento", "ICMS"): {"cst": frozenset({"51"}), "csosn": frozenset()},
    ("reducao_base", "ICMS"): {"cst": frozenset({"20", "70"}), "csosn": frozenset()},
    ("isencao", "IPI"): {"ipi": frozenset({"02", "52"})},
    ("suspensao", "IPI"): {"ipi": frozenset({"05", "55"})},
    ("aliquota_zero", "IPI"): {"ipi": frozenset({"01", "51"})},
    ("isencao", "PIS/COFINS"): {"pis": frozenset({"07", "71"})},
    ("suspensao", "PIS/COFINS"): {"pis": frozenset({"09", "72"})},
    ("aliquota_zero", "PIS/COFINS"): {"pis": frozenset({"06", "73"})},
    ("monofasico", "PIS/COFINS"): {"pis": frozenset({"04", "05"})},
}
TEMAS_POR_TRIBUTO = frozenset(tema for tema, _ in ESPERADOS)
DESCRICOES = {
    "st": "ICMS retido ou recolhido por substituição tributária",
    "sem_st": "operação não sujeita à substituição tributária",
    "simples": "emitente optante pelo Simples Nacional",
    "nao_simples": "emitente não optante pelo Simples Nacional",
    "credito_simples": "crédito de ICMS do Simples Nacional",
    "isencao": "isenção", "suspensao": "suspensão", "diferimento": "diferimento",
    "reducao_base": "redução da base de cálculo", "aliquota_zero": "alíquota zero",
    "monofasico": "incidência monofásica (concentrada)",
    "chave_referenciada": "chave de NF-e citada no texto", "pedido": "pedido de compra citado no texto",
}
ESTADOS = ("confirmado", "divergente", "a_verificar", "informado")

# Expressões sobre o texto em minúsculas e sem acentos.
_TEMAS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("st", re.compile(r"substituicao\s+tributaria|\bicms[\s-]*st\b|\bicms\s+retido|"
                      r"retid[oa]\s+(?:anteriormente|por\s+(?:st|substituicao))|recolhid[oa]\s+anteriormente")),
    ("simples", re.compile(r"optante\s+pelo\s+simples|simples\s+nacional|\bme\s+ou\s+epp\b|"
                           r"microempresa\s+ou\s+empresa\s+de\s+pequeno\s+porte")),
    ("isencao", re.compile(r"\bisen(?:cao|to|ta|tos|tas)\b")),
    ("suspensao", re.compile(r"\bsuspens(?:ao|o|a)\b")),
    ("diferimento", re.compile(r"\bdiferi(?:mento|do|da)\b")),
    ("reducao_base", re.compile(r"reducao\s+(?:da\s+|na\s+|de\s+)?(?:sua\s+)?base\s+de\s+calculo|"
                                r"base\s+de\s+calculo\s+(?:do\s+icms\s+)?reduzida")),
    ("aliquota_zero", re.compile(r"aliquota\s+(?:zero|0(?:[,.]0+)?\s*%)")),
    ("monofasico", re.compile(r"monofasic|incidencia\s+concentrada")),
)
_NEGACAO = re.compile(r"(?:\bnao\b|\bsem\b|\bexceto\b|\bdispensad[oa]s?\b)[^.;|,]{0,25}$")
_FIM_FRASE = re.compile(r"[;|\n]|(?<!\bart)(?<!\barts)(?<!\bn)(?<!\bno)(?<!\binc)(?<!\bpar)(?<!\bref)(?<!\bdec)"
                        r"(?<!\bcf)(?<!\bnf)\.(?=\s|$)")
_TRIBUTO = re.compile(r"\b(icms|ipi|pis|cofins)\b")
_CREDITO = re.compile(r"credito\s+(?:de\s+|do\s+)?icms")
_VALOR = re.compile(r"r\$\s*(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2})")
_ALIQUOTA = re.compile(r"aliquota\s+(?:de\s+)?(\d{1,2}(?:,\d{1,4})?)\s*%")
_CHAVE = re.compile(r"(?<!\d)((?:\d{4}[\s.]?){10}\d{4})(?!\d)")
_PEDIDO = re.compile(r"\bpedido(?:\s+de\s+compra)?\s*(?:n[o.]*|numero|num\.?|#)?\s*[:.\-]?\s*(\d{3,15})\b")


def _sem_acentos(texto: str) -> str:
    """Minúsculas sem acentos, com o mesmo comprimento do original para recortar o trecho."""
    return "".join(unicodedata.normalize("NFKD", c)[0] if c.strip() else " " for c in texto.lower())


def _decimal(texto: str | None) -> Decimal | None:
    try:
        numero = Decimal(texto) if texto else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def _brl(texto: str) -> Decimal:
    return Decimal(texto.replace(".", "").replace(",", "."))


def _fmt(valor: Decimal) -> str:
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def textos_observacao(nota: Nota) -> list[dict[str, str]]:
    """Textos livres do grupo Z com a origem de cada um (infCpl, infAdFisco, obsCont, obsFisco)."""
    textos = []
    if nota.informacoes_complementares:
        textos.append({"origem": "infCpl", "texto": nota.informacoes_complementares})
    if nota.informacoes_fisco:
        textos.append({"origem": "infAdFisco", "texto": nota.informacoes_fisco})
    for obs in nota.observacoes_campos:
        rotulo = obs.get("grupo", "obsCont") + (f" ({obs['campo']})" if obs.get("campo") else "")
        textos.append({"origem": rotulo, "texto": obs.get("texto", "")})
    return [t for t in textos if t["texto"]]


def _trecho(texto: str, inicio: int, fim: int) -> str:
    """Frase que contém a expressão, limitada a 200 caracteres. Abreviaturas (art., nº, inc.) não fecham a frase."""
    normal = _sem_acentos(texto)
    anteriores = [m.end() for m in _FIM_FRASE.finditer(normal, max(0, inicio - 120), inicio)]
    posterior = _FIM_FRASE.search(normal, fim, min(len(texto), fim + 120))
    esquerda = anteriores[-1] if anteriores else max(0, inicio - 120)
    direita = posterior.start() if posterior else min(len(texto), fim + 120)
    trecho = " ".join(texto[esquerda:direita].split())
    return trecho if len(trecho) <= 200 else trecho[:197] + "..."


def _tributo(normal: str, inicio: int, fim: int, padrao: str) -> str:
    """Tributo citado mais perto da expressão, numa janela de 60 caracteres de cada lado."""
    base = max(0, inicio - 60)
    mencoes = [(min(abs(base + m.start() - inicio), abs(base + m.start() - fim)), m[1])
               for m in _TRIBUTO.finditer(normal[base:fim + 60])]
    if not mencoes:
        return padrao
    return {"icms": "ICMS", "ipi": "IPI"}.get(min(mencoes)[1], "PIS/COFINS")


def _codigos_item(item: Item, tributo: str) -> dict[str, str | None]:
    if tributo == "ICMS":
        return {"cst": item.cst, "csosn": item.csosn}
    if tributo == "IPI":
        return {"ipi": item.ipi.get("CST")}
    return {"pis": item.pis.get("CST")}


def _tem_st(item: Item) -> bool:
    valores = (_decimal(item.icms_st), _decimal(item.icms_st_retido))
    return item.cst in CST_ST or item.csosn in CSOSN_ST or any(v is not None and v > 0 for v in valores)


def _declaracao(tema: str, tributo: str | None, origem: str, trecho: str) -> dict[str, object]:
    descricao = DESCRICOES[tema] + (f" de {tributo}" if tributo and tema in TEMAS_POR_TRIBUTO else "")
    return {"tema": tema, "tributo": tributo, "descricao": descricao, "origem": origem, "trecho": trecho,
            "fonte": MOC, "itens": []}


def _avaliar_st(nota: Nota, dec: dict[str, object], negada: bool) -> None:
    itens = [i.numero for i in nota.itens if _tem_st(i)]
    dec["itens"] = itens
    com_st = f"ST nos itens {', '.join(map(str, itens))}"
    if negada:
        dec.update(estado="divergente" if itens else "confirmado",
                   esperado="nenhum item com CST 10/30/60/70, CSOSN 201/202/203/500 ou ICMS-ST",
                   encontrado=com_st if itens else "nenhum item com ST")
        return
    dec.update(estado="confirmado" if itens else "divergente",
               esperado="CST 10/30/60/70, CSOSN 201/202/203/500 ou vICMSST/vICMSSTRet",
               encontrado=com_st if itens else "nenhum item com CST/CSOSN de ST nem valor de ICMS-ST")


def _avaliar_simples(nota: Nota, dec: dict[str, object], negada: bool) -> None:
    if nota.crt is None:
        dec.update(estado="a_verificar", esperado="CRT do emitente", encontrado="CRT ausente")
        return
    optante = nota.crt in {"1", "2", "4"}
    confirma = optante != negada
    dec.update(estado="confirmado" if confirma else "divergente",
               esperado="CRT 3" if negada else "CRT 1, 2 ou 4", encontrado=f"CRT {nota.crt}")


def _avaliar_codigos(nota: Nota, dec: dict[str, object]) -> None:
    tema, tributo = str(dec["tema"]), str(dec["tributo"])
    esperado = ESPERADOS.get((tema, tributo))
    if esperado is None:
        dec.update(estado="a_verificar", esperado="—",
                   encontrado=f"sem código no XML que indique {DESCRICOES[tema]} de {tributo}")
        return
    itens: list[int] = []
    lidos: set[str] = set()
    for item in nota.itens:
        codigos = _codigos_item(item, tributo)
        lidos.update(c for c in codigos.values() if c)
        if any(codigo and codigo in esperado.get(campo, ()) for campo, codigo in codigos.items()):
            itens.append(item.numero)
        elif tema == "reducao_base" and (_decimal(item.reducao) or 0) > 0:
            itens.append(item.numero)
    rotulos = {"cst": "CST", "csosn": "CSOSN", "ipi": "CST do IPI", "pis": "CST do PIS/COFINS"}
    dec["esperado"] = " ou ".join(f"{rotulos[c]} {'/'.join(sorted(v))}" for c, v in esperado.items() if v)
    if tema == "reducao_base":
        dec["esperado"] += " ou pRedBC maior que zero"
    dec["itens"] = itens
    encontrados = ", ".join(sorted(lidos))
    if itens:
        dec.update(estado="confirmado", encontrado=f"itens {', '.join(map(str, itens))} compatíveis")
    elif not lidos:
        dec.update(estado="a_verificar", encontrado=f"itens sem código de {tributo}")
    elif tributo == "ICMS" and not esperado["csosn"] and all(i.csosn for i in nota.itens):
        dec.update(estado="a_verificar",
                   encontrado=f"CSOSN {encontrados}, sem código próprio do Simples para {DESCRICOES[tema]}")
    else:
        dec.update(estado="divergente", encontrado=f"códigos {encontrados}")


def _avaliar_credito(nota: Nota, texto: str, normal: str, origem: str) -> dict[str, object] | None:
    """Valor e percentual do crédito do Simples declarados no texto contra vCredICMSSN e pCredSN."""
    mencao = _CREDITO.search(normal)
    if not mencao:
        return None
    janela = normal[mencao.end():mencao.end() + 200]
    valor, aliquota = _VALOR.search(janela), _ALIQUOTA.search(janela)
    if not valor and not aliquota:
        return None
    dec = _declaracao("credito_simples", None, origem, _trecho(texto, mencao.start(), mencao.end()))
    dec["fonte"] = LC123
    creditos = [v for i in nota.itens if (v := _decimal(i.credito_simples)) is not None]
    percentuais = {p.quantize(CENTAVO) for i in nota.itens if (p := _decimal(i.percentual_credito)) is not None}
    declarado: dict[str, str] = {}
    motivos: list[str] = []
    divergente = False
    if valor:
        declarado["valor"] = valor[1]
        if creditos:
            soma = sum(creditos, Decimal(0))
            if abs(soma - _brl(valor[1])) > CENTAVO * len(creditos):
                divergente = True
                motivos.append(f"texto R$ {valor[1]}, soma de vCredICMSSN R$ {_fmt(soma)}")
            else:
                motivos.append(f"soma de vCredICMSSN R$ {_fmt(soma)} confere")
    if aliquota:
        declarado["aliquota"] = aliquota[1]
        if percentuais:
            pct = _brl(aliquota[1] if "," in aliquota[1] else aliquota[1] + ",00").quantize(CENTAVO)
            if pct not in percentuais:
                divergente = True
                motivos.append(f"texto {aliquota[1]}%, pCredSN {', '.join(sorted(map(str, percentuais)))}%")
            else:
                motivos.append(f"pCredSN {pct}% confere")
    dec.update(declarado=declarado, esperado="vCredICMSSN e pCredSN dos itens",
               itens=[i.numero for i in nota.itens if i.credito_simples or i.percentual_credito])
    if not creditos and not percentuais:
        dec.update(estado="divergente" if nota.crt == "3" else "a_verificar",
                   encontrado=f"nenhum item com vCredICMSSN ou pCredSN (CRT {nota.crt or 'ausente'})")
    elif not motivos:
        dec.update(estado="a_verificar", encontrado="o XML não traz o campo correspondente ao valor citado")
    else:
        dec.update(estado="divergente" if divergente else "confirmado", encontrado="; ".join(motivos))
    return dec


def _avaliar_chaves(nota: Nota, texto: str, origem: str) -> list[dict[str, object]]:
    registros = []
    for chave in dict.fromkeys(re.sub(r"\D", "", m[1]) for m in _CHAVE.finditer(texto)):
        if chave == nota.chave:
            continue
        achado = next(m for m in _CHAVE.finditer(texto) if re.sub(r"\D", "", m[1]) == chave)
        dec = _declaracao("chave_referenciada", None, origem, _trecho(texto, achado.start(), achado.end()))
        dec.update(declarado={"chave": chave}, esperado="refNFe (BA02)")
        if chave in nota.referencias:
            dec.update(estado="confirmado", encontrado="chave presente em refNFe")
        else:
            dec.update(estado="a_verificar",
                       encontrado="refNFe não informado" if not nota.referencias else "chave ausente de refNFe")
        registros.append(dec)
    return registros


def _avaliar_pedidos(nota: Nota, texto: str, normal: str, origem: str) -> list[dict[str, object]]:
    pedidos_itens = {numero for i in nota.itens if i.pedido and (numero := re.sub(r"\D", "", i.pedido).lstrip("0"))}
    registros = []
    for numero in dict.fromkeys(m[1] for m in _PEDIDO.finditer(normal)):
        achado = next(m for m in _PEDIDO.finditer(normal) if m[1] == numero)
        dec = _declaracao("pedido", None, origem, _trecho(texto, achado.start(), achado.end()))
        dec.update(declarado={"pedido": numero}, esperado="xPed dos itens (I60)")
        if not pedidos_itens:
            dec.update(estado="informado", encontrado="itens sem xPed; confronte com o pedido no ERP")
        elif numero.lstrip("0") in pedidos_itens:
            dec.update(estado="confirmado", encontrado="pedido igual ao xPed dos itens",
                       itens=[i.numero for i in nota.itens
                              if i.pedido and re.sub(r"\D", "", i.pedido).lstrip("0") == numero.lstrip("0")])
        else:
            dec.update(estado="a_verificar", encontrado=f"xPed dos itens {', '.join(sorted(pedidos_itens))}")
        registros.append(dec)
    return registros


def _declaracoes_do_texto(nota: Nota, texto: str, origem: str, vistos: set[tuple[object, ...]]) -> list[dict[str, object]]:
    normal = _sem_acentos(texto)
    declaracoes = []
    for tema, padrao in _TEMAS:
        for achado in padrao.finditer(normal):
            antes = normal[max(0, achado.start() - 40):achado.start()]
            negada = bool(_NEGACAO.search(antes))
            if negada and tema not in ("st", "simples"):
                continue
            tema_final = {"st": "sem_st", "simples": "nao_simples"}[tema] if negada else tema
            tributo = (_tributo(normal, achado.start(), achado.end(),
                                "PIS/COFINS" if tema in ("aliquota_zero", "monofasico") else "ICMS")
                       if tema in TEMAS_POR_TRIBUTO else None)
            if (tema_final, tributo) in vistos:
                continue
            vistos.add((tema_final, tributo))
            dec = _declaracao(tema_final, tributo, origem, _trecho(texto, achado.start(), achado.end()))
            if tema == "st":
                _avaliar_st(nota, dec, negada)
            elif tema == "simples":
                _avaliar_simples(nota, dec, negada)
            else:
                _avaliar_codigos(nota, dec)
            declaracoes.append(dec)
    if ("credito_simples",) not in vistos and (credito := _avaliar_credito(nota, texto, normal, origem)):
        vistos.add(("credito_simples",))
        declaracoes.append(credito)
    return declaracoes + _avaliar_chaves(nota, texto, origem) + _avaliar_pedidos(nota, texto, normal, origem)


def _alerta(dec: dict[str, object]) -> str | None:
    if dec["estado"] == "divergente":
        return (f"Observações da nota: {dec['origem']} declara {dec['descricao']}, mas o XML traz "
                f"{dec['encontrado']} (esperado: {dec['esperado']}). Trecho: \"{dec['trecho']}\". "
                "Confirme com o fornecedor qual informação vale e se a nota precisa de correção.")
    if dec["estado"] != "a_verificar":
        return None
    declarado = dec.get("declarado") or {}
    if dec["tema"] == "chave_referenciada":
        return (f"Observações da nota: chave {declarado['chave']} citada em {dec['origem']}, "
                f"{dec['encontrado']}. Confira o documento de origem (devolução, complemento ou remessa).")
    if dec["tema"] == "pedido":
        return (f"Observações da nota: pedido {declarado['pedido']} citado em {dec['origem']} difere do "
                f"{dec['encontrado']}. Confronte com o pedido de compra no ERP.")
    return None


def conferir_observacoes(nota: Nota) -> tuple[dict[str, object] | None, list[str]]:
    """Declarações reconhecidas no rodapé, o estado de cada uma frente ao XML e os alertas.

    Devolve ``(None, [])`` quando a nota não traz texto no grupo Z.
    """
    textos = textos_observacao(nota)
    if not textos:
        return None, []
    vistos: set[tuple[object, ...]] = set()
    declaracoes = [dec for registro in textos
                   for dec in _declaracoes_do_texto(nota, registro["texto"], registro["origem"], vistos)]
    alertas = [alerta for dec in declaracoes if (alerta := _alerta(dec))]
    estados = [str(d["estado"]) for d in declaracoes]
    conferencia: dict[str, object] = {
        "textos": textos,
        "declaracoes": declaracoes,
        "referencias_legais": list(dict.fromkeys((*nota.referencias_informacoes, *nota.referencias_fisco))),
        "resumo": {estado: estados.count(estado) for estado in ESTADOS if estado in estados},
        "limites": ("Reconhecimento por expressões usuais; a declaração vale para a nota inteira e o mérito do "
                    "dispositivo citado não é avaliado. Leia o texto integral antes de decidir."),
    }
    return conferencia, alertas
