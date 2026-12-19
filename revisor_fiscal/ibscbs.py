"""Aritmética e recorte de classificação de IBS/CBS na NF-e.

Confere somente o leiaute: valor = base × alíquota (a efetiva, pAliqEfet, quando há gRed), vIBS = vIBSUF + vIBSMun e a soma dos itens
contra IBSCBSTot. Fonte: NT 2025.002 (grupos IBSCBS e IBSCBSTot), Portal Nacional da NF-e.
O recorte CST/cClassTrib e a hipótese do art. 125 são avaliados separadamente.
Redução por cClassTrib: tabela oficial completa em cclasstrib-oficial.json (calculadora da Receita/Serpro).
Pendente: tratar os demais regimes, validar a composição
da base e obter elementos da operação para concluir o enquadramento jurídico.
"""
import json
import re
import unicodedata
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path

from .models import Item, Nota
from .prova import prova

FONTE = "https://www.nfe.fazenda.gov.br/portal/principal.aspx"
FONTE_NT = "https://www.nfe.fazenda.gov.br/portal/exibirArquivo.aspx?conteudo=B7DBKw%2BUPbs%3D"
FONTE_CLASSIFICACAO = "https://dfe-portal.svrs.rs.gov.br/Cff/ClassificacaoTributaria"
FONTE_CESTA_IBSCBS = "https://www2.camara.leg.br/legin/fed/leicom/2025/leicomplementar-214-16-janeiro-2025-796905-normaatualizada-pl.pdf#page=261"
TABELA_CCLASSTRIB = Path(__file__).resolve().parents[1] / "cclasstrib-oficial.json"
# Anexos I, VII, VIII e XV da LC 214/2025, texto compilado do Planalto (consulta de 16/12/2026), com o cClassTrib de
# cada anexo pelo campo NroAnexo da tabela oficial. Pendente: anexos de outros benefícios (saúde, educação etc.).
TABELA_ANEXOS_LC214 = Path(__file__).resolve().parents[1] / "lc214-anexos.json"
# Requisito genérico de conformidade sanitária: o produto regularmente vendido o atende; não exige prova na nota.
_REQUISITO_GENERICO = re.compile(r"^em conformidade com os requisitos da legisla[çc][ãa]o espec[íi]fica", re.I)
CENTAVO = Decimal("0.01")
_NUMERO = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,4})?")
PARES = (("IBS UF", "pIBSUF", "vIBSUF", "IBSUF"), ("IBS município", "pIBSMun", "vIBSMun", "IBSMun"),
         ("CBS", "pCBS", "vCBS", "CBS"))


@lru_cache(maxsize=1)
def _classes() -> dict[tuple[str, str], list[dict]]:
    """Tabela oficial de cClassTrib (tools/importar_cclasstrib.py), agrupada por (cClassTrib, CST)."""
    grupos: dict[tuple[str, str], list[dict]] = {}
    for classe in json.loads(TABELA_CCLASSTRIB.read_text(encoding="utf-8"))["classes"]:
        grupos.setdefault((classe["cclasstrib"], classe["cst"]), []).append(classe)
    return grupos


@lru_cache(maxsize=1)
def _anexos_lc214() -> dict[str, dict]:
    """Anexos da LC 214/2025 indexados pelo cClassTrib que dá o benefício."""
    anexos = json.loads(TABELA_ANEXOS_LC214.read_text(encoding="utf-8"))["anexos"]
    return {classe: anexo for anexo in anexos for classe in anexo["cclasstrib"]}


def _prefixo_ncm(referencia: str) -> str:
    """Grafia da lei → prefixo de dígitos; capítulo citado sem zero à esquerda ("7") vira "07"."""
    digitos = re.sub(r"\D", "", referencia)
    return digitos.zfill(2) if "." not in referencia and len(digitos) <= 2 else digitos


def linha_anexo_lc214(ncm: str, classe: str) -> dict | None:
    """Linha do anexo da LC 214/2025 ligado ao cClassTrib que abrange o NCM (prefixo mais longo); None se não houver."""
    anexo = _anexos_lc214().get(classe)
    if anexo is None:
        return None
    candidatas = [(len(_prefixo_ncm(ref)), linha) for linha in anexo["itens"] for ref in linha["ncm"]
                  if ncm.startswith(_prefixo_ncm(ref))]
    if not candidatas:
        return None
    linha = max(candidatas, key=lambda c: c[0])[1]
    return {**linha, "anexo": anexo["anexo"], "artigo": anexo["artigo"]}


_CODIGO_NCM = re.compile(r"\b\d{2}\.\d{2}(?:\.\d{1,2}(?:\.\d{2})?|\.?\d{1,2})?\b|\b\d{4}\.\d{1,2}(?:\.\d{2})?\b")
_SEM_ACUCAR = re.compile(r"sem adi[çc][ãa]o de a[çc][úu]car", re.I)
_COM_ACUCAR = re.compile(r"A[CÇ]UCAR|ADO[CÇ]AD|XAROPE|CALDA|EDULCOR|\bC/\s*ACUC", re.I)
_RESSALVA_ANEXOS = re.compile(r"ressalvad[oa]s .*?produtos relacionados nos? Anexos? ([IVX]+)(?: e ([IVX]+))?", re.I)


def _normalizar(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.upper()) if not unicodedata.combining(c))


def _no_anexo(ncm: str, numero: str) -> bool:
    return any(ncm.startswith(_prefixo_ncm(ref)) for anexo in _anexos_lc214().values() if anexo["anexo"] == numero
               for linha in anexo["itens"] for ref in linha["ncm"])


def _avaliar_condicoes(ncm: str, descricao: str, condicao: str) -> tuple[str | None, list[str]]:
    """Resolve pelo código o que a lei exclui por NCM; devolve (motivo de exclusão, condições que ficam pendentes).

    Linhas "a) 03.02; exceto 0302.1…" valem só para o NCM da sua alínea. A ressalva por espécie sem código
    ("exceto salmonídeos…") é o resumo das exclusões codificadas e só pesa quando não há código na linha.
    "Sem adição de açúcar" é presumida quando a descrição não cita açúcar, xarope ou calda (simplificação).
    """
    todos = [c.strip() for c in condicao.split("\n") if c.strip()]
    presuncoes = ["requisito da legislação específica presumido atendido"] if any(
        _REQUISITO_GENERICO.match(c) for c in todos) else []
    segmentos = [c for c in todos if not _REQUISITO_GENERICO.match(c)]
    tem_codigo = any(re.search(r"exce(?:to|tuad)", c, re.I) and _CODIGO_NCM.search(c) for c in segmentos)
    pendentes = []
    for segmento in segmentos:
        if (m := _RESSALVA_ANEXOS.search(segmento)):
            em_outro = [n for n in m.groups() if n and _no_anexo(ncm, n)]
            if em_outro:
                pendentes.append(f"o NCM também consta do Anexo {' e '.join(em_outro)} (ressalva da linha)")
            segmento = segmento[:m.start()] + segmento[m.end():]
        partes = re.split(r"exce(?:to|tuad[oa]s?)", segmento, maxsplit=1, flags=re.I)
        if len(partes) == 2 and _CODIGO_NCM.search(partes[1]):
            alinea = [_prefixo_ncm(c) for c in _CODIGO_NCM.findall(partes[0])]
            if alinea and not any(ncm.startswith(a) for a in alinea):
                continue  # exclusão de outra alínea da linha
            excluidos = [c for c in _CODIGO_NCM.findall(partes[1]) if ncm.startswith(_prefixo_ncm(c))]
            if excluidos:
                # "exceto os cogumelos e trufas classificados no código X": só a espécie nomeada sai do código.
                if (especie := re.match(r"\s*(?:os |as )?(.+?)\s+classificad", partes[1], re.I)):
                    raizes = [_normalizar(w)[:4] for w in re.split(r"[ ,]+", especie.group(1)) if len(w) > 3]
                    if any(r in _normalizar(descricao) for r in raizes):
                        return f"a espécie está entre as excluídas ({especie.group(1)})", [], presuncoes
                    presuncoes.append(f"espécie excluída ({especie.group(1)}) afastada pela descrição")
                    continue
                return f"o NCM está entre os excluídos ({', '.join(excluidos)})", [], presuncoes
            continue
        if re.match(r"^exce(?:to|tuad)", segmento, re.I) and tem_codigo:
            continue
        if _SEM_ACUCAR.search(segmento):
            if _COM_ACUCAR.search(descricao):
                pendentes.append(segmento)
            elif re.search(r"conservante", segmento, re.I):
                pendentes.append("sem conservantes")
            else:
                presuncoes.append("sem adição de açúcar presumida pela descrição")
            continue
        if segmento.strip(" ;,.e"):
            pendentes.append(segmento)
    return None, pendentes, presuncoes


def _merito_anexo_lc214(ncm: str, classe: str, descricao: str = "") -> tuple[str | None, str | None, dict | None, dict | None]:
    """(divergência, pendência, linha, prova) do mérito do cClassTrib pelo anexo da LC 214/2025."""
    anexo = _anexos_lc214().get(classe)
    if anexo is None or not ncm:
        return None, None, None, None
    linha = linha_anexo_lc214(ncm, classe)
    exclusao, pendentes, presuncoes = (_avaliar_condicoes(ncm, descricao, linha["condicao"] or "") if linha
                                       else (None, [], []))
    if linha is None or exclusao:
        motivo = f" ({exclusao})" if exclusao else ""
        base = "pela descrição" if exclusao and "espécie" in exclusao else "pelo NCM"
        return (f"cClassTrib {classe} exige produto do Anexo {anexo['anexo']} da LC 214/2025 (art. {anexo['artigo']}); "
                f"o NCM {ncm} não consta do Anexo {anexo['anexo']} da LC 214/2025{motivo}."), None, linha, prova(
            "refutado", f"Anexo {anexo['anexo']} da LC 214/2025 afasta o produto {base}")
    referencia = f"Anexo {linha['anexo']}, item {linha['item']}, da LC 214/2025"
    if pendentes:
        return None, (f"NCM {ncm} consta do {referencia} sob condição: "
                      f"\"{'; '.join(pendentes)}\". Confirme pela descrição do produto."), linha, prova(
            "hipotese", f"{referencia}: condição pendente")
    if presuncoes:
        return None, None, linha, prova("presumido", f"{referencia}; " + "; ".join(presuncoes))
    return None, None, linha, prova("comprovado_norma", f"NCM no {referencia}, sem condição")


def _vigente(registro: dict, emissao: date) -> bool:
    return registro["inicio"] <= emissao.isoformat() and (registro["fim"] is None or emissao.isoformat() <= registro["fim"])


def reducao_oficial(classe: str, cst: str, emissao: date | None) -> dict[str, Decimal] | None:
    """Percentual de redução por tributo (CBS, IBSUF, IBSMun) vigente na emissão; None se a classe não existir."""
    if emissao is None:
        return None
    for registro in _classes().get((classe, cst), []):
        if _vigente(registro, emissao):
            return {r["tributo"]: Decimal(r["percentual"]) for r in registro["reducoes"] if _vigente(r, emissao)}
    return None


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
    parcelas, divergentes, faltantes, devolucoes = {}, [], [], []
    for nome, aliquota, valor, sufixo in PARES:
        p, v = _dec(campos.get(aliquota)), _dec(campos.get(valor))
        if p is None or v is None:
            # Matriz de cruzamentos, C31: esfera incompleta não pode ficar escondida atrás das demais.
            faltantes.extend(tag for tag, numero in ((aliquota, p), (valor, v)) if numero is None)
            continue
        efetiva = _dec(campos.get(f"pAliqEfet{sufixo}"))  # gRed: redução de alíquota da esfera
        reducao = _dec(campos.get(f"pRedAliq{sufixo}"))
        if efetiva is None and reducao is not None and reducao <= 100:
            efetiva = p * (100 - reducao) / 100  # A06: gRed sem pAliqEfet — a redução declarada ainda vale no cálculo
        aplicada = efetiva if efetiva is not None else p
        cheio = base * aplicada / 100
        calculado = cheio.quantize(CENTAVO, rounding=ROUND_HALF_UP)
        parcelas[nome] = {"aliquota": str(aplicada), "xml": str(v), "calculado": str(calculado)}
        if efetiva is not None:
            parcelas[nome]["aliquota_cheia"] = str(p)
            parcelas[nome]["reducao"] = campos.get(f"pRedAliq{sufixo}", "")
        # A13: diferimento — vDif = vBC × alíquota × pDif e o valor destacado é o calculado menos o diferido
        # (LC 214/2025, art. 7º-A; calculadora oficial RTC). Fonte de campo: NT 2025.002, grupo gDif.
        p_dif, v_dif = _dec(campos.get(f"pDif{sufixo}")), _dec(campos.get(f"vDif{sufixo}"))
        if p_dif is not None and p_dif > 100:
            divergentes.append(f"{nome} pDif {p_dif}% fora da faixa de 0 a 100%.")
        elif p_dif is not None and v_dif is not None:
            esperado_dif = (cheio * p_dif / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
            if abs(v_dif - esperado_dif) > CENTAVO:
                divergentes.append(f"{nome} vDif R$ {v_dif} × calculado R$ {esperado_dif} ({p_dif}% diferido)")
            calculado -= v_dif
            parcelas[nome].update(calculado=str(calculado), diferido=str(v_dif), percentual_diferido=str(p_dif))
        # gDevTrib: a NT não está no corpus; aceita o valor com ou sem a devolução e deixa sem comprovação.
        v_dev = _dec(campos.get(f"vDevTrib{sufixo}"))
        if v_dev is not None and min(abs(v - calculado), abs(v - (calculado - v_dev))) <= CENTAVO:
            devolucoes.append(nome)
            parcelas[nome]["devolucao"] = str(v_dev)
        elif abs(v - calculado) > CENTAVO:
            divergentes.append(f"{nome} XML R$ {v} × calculado R$ {calculado}")
    uf, municipio, total = (_dec(campos.get(c)) for c in ("vIBSUF", "vIBSMun", "vIBS"))
    if total is not None and uf is not None and abs(total - uf - (municipio or 0)) > CENTAVO:
        divergentes.append(f"vIBS R$ {total} × vIBSUF + vIBSMun R$ {uf + (municipio or 0)}")
    if not parcelas:
        return {"estado": "inconclusivo", "motivo": "Alíquotas ou valores do IBS/CBS ausentes."}
    if faltantes and not divergentes:
        return {"estado": "inconclusivo", "base": str(base), "parcelas": parcelas, "faltantes": faltantes,
                "motivo": f"Esferas conferidas: {', '.join(parcelas)}. Faltam {', '.join(faltantes)}; "
                          "o grupo não fica comprovado por uma esfera só.", "fonte": FONTE}
    if devolucoes and not divergentes:
        return {"estado": "inconclusivo", "base": str(base), "parcelas": parcelas, "divergencias": [],
                "motivo": f"Devolução de tributo (vDevTrib) em {', '.join(devolucoes)}: a regra de cálculo da "
                          "NT 2025.002 não está no corpus local; valor não comprovado.", "fonte": FONTE_NT}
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


PARES_ALIQUOTA = {sufixo: aliquota for _, aliquota, _, sufixo in PARES}


def _registro_vigente(classe: str, cst: str, emissao: date | None) -> tuple[dict | None, str]:
    """Registro da tabela oficial vigente na emissão, ou o motivo de não haver (inexistente / fora de vigência)."""
    registros = _classes().get((classe, cst), [])
    if not registros:
        return None, (f"cClassTrib {classe} não localizado na cópia local da tabela oficial para o CST {cst} "
                      "(calculadora RTC, commit fixo); pode ser código posterior à cópia — confirme na tabela vigente.")
    if emissao is None:
        return None, ""
    vigente = next((r for r in registros if _vigente(r, emissao)), None)
    if vigente is None:
        janelas = "; ".join(f"{r['inicio']} a {r['fim'] or 'aberto'}" for r in registros)
        return None, f"cClassTrib {classe} fora de vigência em {emissao:%d/%m/%Y} (vigência {janelas})."
    return vigente, ""


def _grupos_exigidos(campos: dict, cst: str, classe: str, registro: dict) -> list[str]:
    """A06/A08: inconsistências de grupo e de modelo pela tabela oficial (indicadores do CST e TIPO_DFE).

    Fonte: tabela de cClassTrib da calculadora oficial RTC (SITR_IND_*, TIPO_DFE_CLASSIFICACAO), espelho da
    NT 2025.002. Pendente: conferir as regras de rejeição da NT quando o texto estiver no corpus.
    """
    evidencias = []
    modelos, grupos = registro.get("modelos"), registro.get("grupos") or {}
    if modelos is not None and 55 not in modelos:
        evidencias.append(f"cClassTrib {classe} não é admitido em NF-e (modelo 55) pela tabela oficial.")
    # CST 410 tem conferência própria em conferir_enquadramento_ibscbs (mensagem "CST 410 (sem incidência)").
    if grupos and not grupos.get("gIBSCBS") and not grupos.get("gIBSCBSMono") and cst != "410":
        positivos = [tag for tag in ("vBC", "vIBS", "vCBS") if (_dec(campos.get(tag)) or 0) > 0]
        if positivos:
            evidencias.append(f"CST {cst} não admite o grupo gIBSCBS; o XML traz valor em {', '.join(positivos)}.")
    return evidencias


def _grupos_pendentes(campos: dict, cst: str, grupos: dict) -> list[str]:
    """Grupos exigidos pelo CST que o XML não traz (diferimento e monofásico): pendência, não divergência."""
    pendencias = []
    if grupos.get("gDif") and not any(k.startswith("pDif") for k in campos):
        pendencias.append(f"CST {cst} exige o grupo gDif (diferimento) e o XML não o traz.")
    if grupos.get("gIBSCBSMono") and "gIBSCBSMono" not in campos:
        pendencias.append(f"CST {cst} exige o grupo gIBSCBSMono (monofásico) e o XML não o traz.")
    return pendencias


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
    registro, problema = _registro_vigente(classe, cst, emissao) if campos and not evidencias and not pendencias \
        else (None, "")
    if problema:
        # Ausente da cópia local: pendência (a tabela oficial recebe códigos novos); encerrado: inconsistência.
        (pendencias if "não localizado na cópia local" in problema else evidencias).append(problema)
    grupos = (registro or {}).get("grupos") or {}
    if registro:
        evidencias.extend(_grupos_exigidos(campos, cst, classe, registro))
        pendencias.extend(_grupos_pendentes(campos, cst, grupos))
    esperados = reducao_oficial(classe, cst, emissao) if campos else None
    esperado = esperados.get("CBS") if esperados else None
    for nome, _, _, sufixo in PARES:
        esperado = esperados.get(sufixo) if esperados else None
        campo = f"pRedAliq{sufixo}"
        if campo not in campos:
            # A06: redução da classe sem gRed é inconsistência, ainda que o valor bata com a alíquota cheia.
            if esperado and grupos.get("gRed") and _dec(campos.get(PARES_ALIQUOTA[sufixo])) is not None:
                evidencias.append(f"{nome}: cClassTrib {classe} tem redução de {esperado}% e o XML não traz gRed "
                                  "(pRedAliq e pAliqEfet).")
            elif esperado == 100:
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
    esperado = esperados.get("CBS") if esperados else None
    if esperados:
        # Classe da tabela oficial: além do percentual, confere alíquota efetiva = alíquota × (1 − redução).
        for nome, aliquota, _, sufixo in PARES:
            base, efetiva, reducao = _dec(campos.get(aliquota)), _dec(campos.get(f"pAliqEfet{sufixo}")), esperados.get(sufixo)
            # A05: sem pRedAliq a redução declarada é zero; a efetiva ainda precisa bater com a da tabela oficial.
            if None not in (base, efetiva, reducao) and \
                    abs(base * (100 - reducao) / 100 - efetiva) > Decimal("0.0001"):
                evidencias.append(f"{nome}: alíquota efetiva {efetiva}% difere de {base}% × (1 − {reducao}%).")
    if campos and not esperados and not sem_tributo and not problema:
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
    divergencia_anexo, pendencia_anexo, linha_anexo, prova_anexo = _merito_anexo_lc214(item.ncm, classe, item.descricao)
    if divergencia_anexo:
        evidencias.append(divergencia_anexo)
    elif pendencia_anexo and not hipotese:
        pendencias.append(pendencia_anexo)
    return {
        "estado": "divergente" if evidencias else "inconclusivo" if pendencias else "verificado",
        "cst": cst,
        "cclasstrib": classe,
        "reducao_tabela": f"{esperado:g}" if esperado is not None else None,
        "divergencias": evidencias,
        "pendencias": pendencias,
        "hipotese_cesta": hipotese,
        "anexo_lc214": linha_anexo,
        "prova": prova_anexo,
        "fonte": FONTE_NT,
        "fonte_tabela": FONTE_CLASSIFICACAO,
        "alcance": "Compatibilidade documental de CST/cClassTrib, vigência, grupos e percentuais com a tabela oficial "
                   "de cClassTrib." + ("" if prova_anexo or hipotese else
                                       " As condições de uso da classe não foram conferidas (sem regra local)."),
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


# --- A08: condições de uso verificáveis pelo próprio XML (LC 214/2025, arts. 4º, 5º, II, e 6º, II) ---
_CFOP_VENDA = {"101", "102", "103", "104", "105", "106", "401", "402", "403", "405"}
_CFOP_TRANSFERENCIA = {"151", "152", "155", "156", "408", "409", "552", "557"}


def alertas_condicao_uso_ibscbs(item: Item, nota: Nota) -> list[str]:
    """Indícios (não bloqueantes) de cClassTrib incompatível com a operação descrita no próprio XML.

    410999 (operação não onerosa) em CFOP de venda contraria o art. 4º da LC 214/2025 (operação onerosa incide);
    410001 (bonificação, art. 5º, II) em transferência entre estabelecimentos da mesma raiz de CNPJ deveria ser 410002
    (art. 6º, II). Pendente: gravidade definida pelo responsável fiscal; demais classes 410xxx sem regra local.
    """
    classe, cfop = (item.ibscbs or {}).get("cClassTrib", ""), item.cfop or ""
    if classe == "410999" and cfop[1:] in _CFOP_VENDA:
        return [f"IBS/CBS: indício de cClassTrib incompatível com a operação: 410999 (operação não onerosa) em CFOP "
                f"{cfop} de venda (LC 214/2025, art. 4º). Confirme a classificação com o fornecedor."]
    raiz = lambda cnpj: (cnpj or "")[:8]
    if classe == "410001" and cfop[1:] in _CFOP_TRANSFERENCIA and raiz(nota.cnpj_emitente) \
            and raiz(nota.cnpj_emitente) == raiz(nota.cnpj_destinatario):
        return [f"IBS/CBS: indício de cClassTrib incompatível com a operação: 410001 (bonificação) em CFOP {cfop} entre "
                "estabelecimentos da mesma raiz de CNPJ; transferência usa 410002 (LC 214/2025, arts. 5º, II, e 6º, II)."]
    return []


# --- A05: alíquota nominal por data (LC 214/2025, arts. 343, 344, 346 e 347) ---
TABELA_ALIQUOTAS = Path(__file__).resolve().parents[1] / "aliquotas-ibscbs.json"
_CAMPOS_ALIQUOTA = (("CBS", "pCBS"), ("IBS UF", "pIBSUF"), ("IBS município", "pIBSMun"))


@lru_cache(maxsize=1)
def _aliquotas_legais() -> tuple[dict, ...]:
    return tuple(json.loads(TABELA_ALIQUOTAS.read_text(encoding="utf-8"))["aliquotas"])


def conferir_aliquota_ibscbs(item: Item, emissao: date | None, tabela: tuple[dict, ...] | None = None,
                             crt: str | None = None) -> list[str]:
    """Compara a alíquota declarada (pCBS, pIBSUF, pIBSMun) com a nominal da LC 214/2025 na emissão.

    A nominal vem antes de redução e diferimento; monofásico (CST 620) e regimes específicos ficam fora.
    Sem alíquota legal publicada para a data (CBS de 2027 em diante, art. 347), devolve aviso não bloqueante.
    Pendente: Simples Nacional em 2026 (art. 348, III, c) e alíquotas de referência ainda não fixadas.
    """
    campos = item.ibscbs
    if not campos or emissao is None or str(campos.get("CST", "")).startswith("62"):
        return []
    if crt in {"1", "2", "4"} and emissao.year == 2026:
        return []  # LC 214/2025, art. 348, III, c: as alíquotas de 2026 não se aplicam ao Simples Nacional
    linhas = tabela if tabela is not None else _aliquotas_legais()
    mensagens = []
    for nome, campo in _CAMPOS_ALIQUOTA:
        declarada = _dec(campos.get(campo))
        if declarada is None:
            continue
        linha = next((l for l in linhas if l["campo"] == campo
                      and date.fromisoformat(l["inicio"]) <= emissao <= date.fromisoformat(l["fim"])), None)
        if linha is None or linha.get("aliquota") is None:
            dispositivo = f" ({linha['dispositivo']})" if linha else ""
            mensagens.append(f"IBS/CBS: alíquota legal sem vigência carregada para {nome} em {emissao:%d/%m/%Y}"
                             f"{dispositivo}; alíquota declarada {declarada}% não conferida.")
            continue
        nominal = Decimal(linha["aliquota"])
        if declarada != nominal:
            mensagens.append(f"IBS/CBS: alíquota declarada de {nome} {declarada}% difere da nominal {nominal:.2f}% "
                             f"em {emissao:%d/%m/%Y} ({linha['dispositivo']}). "
                             + ("Valores informativos em 2026; " if emissao.year == 2026 else "")
                             + "confira com o fornecedor.")
    return mensagens
