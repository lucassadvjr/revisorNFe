"""Aritmética e recorte de classificação de IBS/CBS na NF-e.

Confere somente o leiaute: valor = base × alíquota (a efetiva, pAliqEfet, quando há gRed), vIBS = vIBSUF + vIBSMun e a soma dos itens
contra IBSCBSTot. Fonte: NT 2025.002 (grupos IBSCBS e IBSCBSTot), Portal Nacional da NF-e.
O recorte CST/cClassTrib e a hipótese do art. 125 são avaliados separadamente.
Pendente: importar a tabela oficial versionada completa, tratar os demais regimes, validar a composição
da base e obter elementos da operação para concluir o enquadramento jurídico.
"""
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .models import Item, Nota

FONTE = "https://www.nfe.fazenda.gov.br/portal/principal.aspx"
FONTE_NT = "https://www.nfe.fazenda.gov.br/portal/exibirArquivo.aspx?conteudo=B7DBKw%2BUPbs%3D"
FONTE_CLASSIFICACAO = "https://dfe-portal.svrs.rs.gov.br/Cff/ClassificacaoTributaria"
FONTE_CESTA_IBSCBS = "https://www2.camara.leg.br/legin/fed/leicom/2025/leicomplementar-214-16-janeiro-2025-796905-normaatualizada-pl.pdf#page=261"
# Recorte explícito de classificações consultadas na tabela técnica. Não é catálogo de vigência integral.
_REDUCAO_POR_CLASSE = {"000001": Decimal(0), "200003": Decimal(100)}
CENTAVO = Decimal("0.01")
_NUMERO = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,4})?")
PARES = (("IBS UF", "pIBSUF", "vIBSUF", "IBSUF"), ("IBS município", "pIBSMun", "vIBSMun", "IBSMun"),
         ("CBS", "pCBS", "vCBS", "CBS"))


def _dec(valor: str | None) -> Decimal | None:
    return Decimal(valor) if valor is not None and _NUMERO.fullmatch(valor) else None


def conferir_ibscbs(item: Item) -> dict[str, object] | None:
    """Recalcula cada parcela pela base do grupo; None quando o item não traz o grupo IBSCBS."""
    campos = item.ibscbs
    if not campos or "vBC" not in campos:
        return None
    base = _dec(campos.get("vBC"))
    if base is None:
        return {"estado": "inconclusivo", "motivo": "vBC do IBS/CBS ausente ou inválido."}
    parcelas, divergentes = {}, []
    for nome, aliquota, valor, sufixo in PARES:
        p, v = _dec(campos.get(aliquota)), _dec(campos.get(valor))
        if p is None or v is None:
            continue
        efetiva = _dec(campos.get(f"pAliqEfet{sufixo}"))  # gRed: redução de alíquota da esfera
        aplicada = efetiva if efetiva is not None else p
        calculado = (base * aplicada / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        parcelas[nome] = {"aliquota": str(aplicada), "xml": str(v), "calculado": str(calculado)}
        if efetiva is not None:
            parcelas[nome]["aliquota_cheia"] = str(p)
            parcelas[nome]["reducao"] = campos.get(f"pRedAliq{sufixo}", "")
        if abs(v - calculado) > CENTAVO:
            divergentes.append(f"{nome} XML R$ {v} × calculado R$ {calculado}")
    uf, municipio, total = (_dec(campos.get(c)) for c in ("vIBSUF", "vIBSMun", "vIBS"))
    if total is not None and uf is not None and abs(total - uf - (municipio or 0)) > CENTAVO:
        divergentes.append(f"vIBS R$ {total} × vIBSUF + vIBSMun R$ {uf + (municipio or 0)}")
    if not parcelas:
        return {"estado": "inconclusivo", "motivo": "Alíquotas ou valores do IBS/CBS ausentes."}
    return {"estado": "divergente" if divergentes else "verificado", "base": str(base),
            "parcelas": parcelas, "divergencias": divergentes, "fonte": FONTE}


def _hipotese_cesta(ncm: str, emissao: date | None) -> dict[str, str] | None:
    if emissao is None or emissao.year != 2026 or not re.fullmatch(r"0304[0-9]{4}", ncm):
        return None
    # As subposições abaixo contêm exceções por espécie e não podem ser decididas por posição.
    exige_especie = ncm[:5] in {"03044", "03045", "03047", "03048", "03049"}
    return {
        "fonte": FONTE_CESTA_IBSCBS,
        "dispositivo": "LC 214/2025, art. 125 e Anexo I, item 20(c)",
        "classe_candidata": "200003",
        "estado": "condicional",
        "motivo": (
            "O NCM declarado pertence à posição 03.04. Confirme NCM, descrição, venda e destinação à alimentação humana."
            + (" Confirme também a espécie, pois a subposição contém exceções no item 20(c)." if exige_especie else "")
        ),
    }


def conferir_enquadramento_ibscbs(item: Item, emissao: date | None) -> dict[str, object] | None:
    """Triagem estrutural e jurídica independente do valor calculado.

    Compara formatos, coerência CST/cClassTrib e percentuais nos dois códigos do recorte técnico de 2026.
    O art. 125 gera uma hipótese condicional, inclusive quando o XML omite IBSCBS.
    """
    campos = item.ibscbs
    hipotese = _hipotese_cesta(item.ncm, emissao)
    if not campos and not hipotese:
        return None
    cst, classe = campos.get("CST", ""), campos.get("cClassTrib", "")
    evidencias = []
    pendencias = []
    if campos:
        if not re.fullmatch(r"[0-9]{3}", cst) or not re.fullmatch(r"[0-9]{6}", classe):
            pendencias.append("CST ou cClassTrib ausente ou com formato inválido.")
        elif classe[:3] != cst:
            evidencias.append(f"CST {cst} incompatível com cClassTrib {classe}.")
    esperado = _REDUCAO_POR_CLASSE.get(classe) if emissao and emissao.year == 2026 else None
    for nome, _, _, sufixo in PARES:
        campo = f"pRedAliq{sufixo}"
        if campo not in campos:
            if esperado == 100:
                pendencias.append(f"{nome}: percentual de redução não localizado no XML.")
            continue
        declarado = _dec(campos[campo])
        if declarado is None or declarado > 100:
            evidencias.append(f"{nome}: percentual de redução inválido no XML.")
        elif esperado is not None and declarado != esperado:
            evidencias.append(f"{nome}: redução de {declarado}% incompatível com cClassTrib {classe}, referência {esperado}%.")
        elif declarado == 100 and (efetiva := _dec(campos.get(f"pAliqEfet{sufixo}"))) is not None and efetiva != 0:
            evidencias.append(f"{nome}: redução de 100% com alíquota efetiva declarada de {efetiva}%.")
    sem_tributo = cst == "410" and classe[:3] == "410"
    if sem_tributo:
        # CST 410 (imunidade e não incidência, NT 2025.002): o grupo não leva imposto. Valor positivo é divergência;
        # sem valor, a classificação fecha sem depender da tabela de reduções. Pendente: hipótese de cada 410xxx.
        positivos = [tag for tag in ("vBC", "vIBS", "vCBS") if (_dec(campos.get(tag)) or 0) > 0]
        if positivos:
            evidencias.append(f"CST 410 (sem incidência) com valor em {', '.join(positivos)}.")
    if campos and esperado is None and not sem_tributo:
        # Fora da tabela local: confere só a coerência interna (mesma redução nas três parcelas e alíquota efetiva
        # = alíquota × (1 − redução)); o percentual legal da classe fica para a pesquisa (Gemini).
        reducoes = {nome: _dec(campos.get(f"pRedAliq{sufixo}")) for nome, _, _, sufixo in PARES
                    if f"pRedAliq{sufixo}" in campos}
        if len({r for r in reducoes.values() if r is not None}) > 1:
            evidencias.append("Redução diferente entre as parcelas do mesmo cClassTrib: "
                              + ", ".join(f"{nome} {valor}%" for nome, valor in reducoes.items()) + ".")
        for nome, aliquota, _, sufixo in PARES:
            base, reducao, efetiva = (_dec(campos.get(c)) for c in (aliquota, f"pRedAliq{sufixo}", f"pAliqEfet{sufixo}"))
            if None not in (base, reducao, efetiva) and abs(base * (100 - reducao) / 100 - efetiva) > Decimal("0.0001"):
                evidencias.append(f"{nome}: alíquota efetiva {efetiva}% difere de {base}% × (1 − {reducao}%).")
        pendencias.append("O cClassTrib não está coberto pelo recorte da tabela oficial para a data de emissão"
                          + (f"; redução declarada de {next(iter(reducoes.values()))}%, coerente entre as parcelas."
                             if reducoes and not evidencias else "."))
    if hipotese:
        pendencias.append("A hipótese de alíquota zero da cesta básica depende de comprovação do enquadramento.")
    elif classe == "200003":
        pendencias.append("Confira o enquadramento do produto e da venda no art. 125 e Anexo I da LC 214/2025.")
    return {
        "estado": "divergente" if evidencias else "inconclusivo" if pendencias else "verificado",
        "cst": cst,
        "cclasstrib": classe,
        "reducao_tabela": str(esperado) if esperado is not None else None,
        "divergencias": evidencias,
        "pendencias": pendencias,
        "hipotese_cesta": hipotese,
        "fonte": FONTE_NT,
        "fonte_tabela": FONTE_CLASSIFICACAO,
        "alcance": "Compatibilidade documental de CST/cClassTrib e percentuais no recorte de 2026.",
    }


def alertas_enquadramento_ibscbs(conferencia: dict[str, object]) -> list[str]:
    """Mantém incompatibilidades e pendências relevantes distintas da checagem de valores."""
    divergencias = conferencia["divergencias"]
    if isinstance(divergencias, list) and divergencias:
        return ["IBS/CBS: inconsistência de classificação ou redução. " + " ".join(divergencias)]
    pendencias = conferencia["pendencias"]
    if not isinstance(pendencias, list) or not pendencias:
        return []
    return ["IBS/CBS: enquadramento não concluído. " + " ".join(pendencias)]


def conferir_totais_ibscbs(nota: Nota) -> list[str]:
    """Soma dos itens contra IBSCBSTot (vBCIBSCBS, vIBS, vCBS), com tolerância de R$ 0,01."""
    alertas = []
    for total, campo in (("vBCIBSCBS", "vBC"), ("vIBS", "vIBS"), ("vCBS", "vCBS")):
        declarado = _dec(nota.totais.get(f"IBSCBSTot.{total}"))
        if declarado is None:
            continue
        soma = sum((_dec(i.ibscbs.get(campo)) or Decimal(0) for i in nota.itens), Decimal(0))
        if abs(declarado - soma) > CENTAVO:
            alertas.append(f"IBSCBSTot/{total} R$ {declarado:.2f} difere da soma dos itens R$ {soma:.2f}. "
                           "Valores informativos em 2026; confira com o fornecedor.")
    return alertas
