"""Gera a parte mecânica do parecer sem depender de um modelo de linguagem."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from .regras import REGRAS


COBERTURAS_DETERMINISTICAS = {
    "Grupo e código ICMS": "GRUPO_ICMS",
    "ICMS em reais": "ICMS_PROPRIO",
    "Base do ICMS": "BASE_ICMS",
    "ICMS-ST": "ICMS_ST",
    "Carga efetiva × declarada": "CARGA_EFETIVA",
    "Alíquota interestadual": "ALIQUOTA_INTERESTADUAL",
    "Alíquota interna de MG": "MG_ALIMENTOS_ALIQUOTA",
    "IBS/CBS (cálculo)": "IBSCBS",
    "PIS/COFINS (cálculo)": "PIS_COFINS",
    "IPI (cálculo)": "IPI",
    "Crédito do Simples (cálculo)": "CREDITO_SIMPLES",
    "ICMS-ST retido anteriormente": "ST_RETIDO",
    "ICMS-ST do Simples (limites)": "ST_SIMPLES",
    "ICMS desonerado (limites)": "DESONERACAO",
    "Base ICMS-ST por PMPF": "PMPF",
    "Base ICMS-ST por MVA declarada": "BASE_MVA",
    "IVA-ST de referência": "IVA_REFERENCIA",
    "Formato do CFOP": "CFOP",
    "CFOP × operação": "CFOP",
}
REGRAS_DETERMINISTICAS = frozenset({
    *COBERTURAS_DETERMINISTICAS.values(), "MG_ARROZ_ALIQUOTA", "BASE_MVA_MG", "CHAVE_ACESSO", "CNPJ", "PROTOCOLO",
    "TOTAIS", "PRODUTO", "COBRANCA",
})

CONFERENCIAS_ICMS = {
    "ICMS_PROPRIO": ("conferencia_icms", "vICMS", ("vBC", "pICMS", "vICMS")),
    "BASE_ICMS": ("conferencia_base_icms", "vBC", ("base_integral", "vBC")),
    "ICMS_ST": ("conferencia_icms_st", "vICMSST", ("vBCST", "pICMSST", "vICMS", "vICMSST")),
    "BASE_MVA_MG": ("conferencia_base_mva", "vBCST",
                    ("base_operacao", "pMVAST", "pRedBCST", "vBCST")),
    "BASE_MVA": ("conferencia_base_mva", "vBCST",
                 ("vProd", "vFrete", "vSeg", "vOutro", "vIPI", "base_operacao", "pMVAST", "pRedBCST", "vBCST")),
}


def _referencia_aliquota_mg(item: dict[str, Any]) -> str:
    conf = item.get("conferencia_aliquota_interna_mg") or {}
    if not conf:
        return "Referência detalhada indisponível nesta revisão."
    if conf.get("motivo"):
        return conf["motivo"] + "."
    produto = str(conf.get("produto") or "arroz").capitalize()
    return f"{produto}: pICMS do XML {conf.get('pICMS', 'ausente')}%; referência {conf.get('esperada', 'ausente')}%."


def _texto_evidencia(regra: str, item: dict[str, Any], dados: dict[str, Any]) -> str:
    if regra == "IVA_REFERENCIA":
        iva = item.get("conferencia_iva", {})
        if "ato_iva" not in iva:
            return iva.get("motivo", "Referência documental pendente.")
        return (f"{iva['ato_iva']}. Item {iva['linha']} da lista de PMPF. Atividade declarada: {iva['atividade_declarada']}. "
                f"Operação R$ {iva['valor_operacao']}; 90% da referência: R$ {iva['limite_operacao']}.")
    if regra == "PMPF":
        pmpf = item.get("conferencia_pmpf", {})
        if "linha" not in pmpf:
            return pmpf.get("motivo", "Referência documental pendente.")
        return (f"{pmpf['ato']}, item {pmpf['linha']}. Preço R$ {pmpf['preco']} por pack. "
                f"qCom={pmpf['q_com']} {pmpf['u_com']}; qTrib={pmpf['q_trib']} {pmpf['u_trib']}.")
    if regra == "CARGA_EFETIVA":
        carga = item.get("conferencia_carga", {})
        return (f"pICMS={carga.get('pICMS')}, pRedBC={carga.get('pRedBC')}, vBC={item.get('base_icms')}, "
                f"vICMS={item.get('valor_icms')}, base integral={carga.get('base_integral')}; base aplicada "
                f"{carga.get('base_aplicada_percentual')}% da integral.")
    if regra == "ALIQUOTA_INTERESTADUAL":
        conf = item.get("conferencia_aliquota_interestadual", {})
        if conf.get("motivo"):
            return conf["motivo"]
        return (f"Origem {conf.get('origem')}; pICMS {conf.get('pICMS')}%; UF {dados.get('uf_emitente')} → {dados.get('uf_destinatario', 'SP')}; "
                f"alíquota esperada {conf.get('esperada')}%.")
    if regra == "PIS_COFINS":
        conf = item.get("conferencia_pis_cofins", {})
        partes = [f"{nome} CST {conf.get(nome, {}).get('CST')}: XML R$ {conf.get(nome, {}).get('valor', '0.00')}, "
                  f"calculado R$ {conf.get(nome, {}).get('calculado', '—')}" for nome in ("PIS", "COFINS")]
        return "; ".join(partes) + (f"; base {conf['composicao_base']}." if conf.get("composicao_base") else ".")
    if regra == "IPI":
        conf = item.get("conferencia_ipi", {})
        return (f"IPI CST {conf.get('CST')} ({conf.get('grupo')}): XML R$ {conf.get('vIPI', '—')}, "
                f"calculado R$ {conf.get('calculado', '—')} ({conf.get('formula', 'sem valores')}).")
    if regra == "CREDITO_SIMPLES":
        conf = item.get("conferencia_credito_simples", {})
        contas = "; ".join(f"R$ {valor} sobre {nome}" for nome, valor in (conf.get("calculos") or {}).items())
        return (f"CSOSN {conf.get('CSOSN')}: pCredSN {conf.get('pCredSN') or 'ausente'}%, vCredICMSSN R$ "
                f"{conf.get('vCredICMSSN') or 'ausente'}" + (f"; calculado {contas}." if contas else ".")
                + (f" {conf['motivo']}" if conf.get("motivo") else ""))
    if regra == "ST_SIMPLES":
        conf = item.get("conferencia_st_simples", {})
        return (f"CSOSN {conf.get('CSOSN')}: vBCST={conf.get('vBCST')}, pICMSST={conf.get('pICMSST')}, vICMSST={conf.get('vICMSST')}; "
                f"ICMS próprio implícito R$ {conf.get('proprio_implicito')}, teto R$ {conf.get('teto_proprio')}."
                + (f" {conf['motivo']}" if conf.get("motivo") else ""))
    if regra == "DESONERACAO":
        conf = item.get("conferencia_desoneracao", {})
        return (f"CST {conf.get('CST')}: vICMSDeson={conf.get('vICMSDeson')}, motDesICMS={conf.get('motDesICMS')}, "
                f"indDeduzDeson={conf.get('indDeduzDeson')}; valor da operação R$ {conf.get('valor_operacao')}."
                + (f" {conf['motivo']}" if conf.get("motivo") else ""))
    if regra == "ST_RETIDO":
        conf = item.get("conferencia_st_retido", {})
        campos = ", ".join(f"{nome}={valor}" for nome, valor in (conf.get("campos") or {}).items() if valor is not None)
        return (f"{campos}" + (f"; calculado R$ {conf['calculado']} ({conf.get('leitura')})." if conf.get("calculado") else ".")
                + (f" {conf['motivo']}" if conf.get("motivo") else ""))
    if regra == "IBSCBS":
        conf = item.get("conferencia_ibscbs", {})
        parcelas = "; ".join(f"{nome} {p['aliquota']}% = R$ {p['calculado']} (XML R$ {p['xml']})"
                             for nome, p in conf.get("parcelas", {}).items())
        return f"Base IBS/CBS R$ {conf.get('base')}. {parcelas}." if parcelas else conf.get("motivo", "")
    if regra == "GRUPO_ICMS":
        return (f"Grupo declarado: {item.get('grupo_icms') or 'ausente'}; "
                f"CST: {item.get('cst') or 'ausente'}; CSOSN: {item.get('csosn') or 'ausente'}.")
    if regra in {"MG_ALIMENTOS_ALIQUOTA", "MG_ARROZ_ALIQUOTA"}:
        return _referencia_aliquota_mg(item)
    if regra in CONFERENCIAS_ICMS:
        chave, _, campos = CONFERENCIAS_ICMS[regra]
        conferencia = item.get(chave, {})
        valores = ", ".join(f"{nome}={conferencia[nome]}" for nome in (*campos, "calculado", "diferenca", "tolerancia")
                            if nome in conferencia)
        return " ".join(parte for parte in (f"{valores}." if valores else "", conferencia.get("motivo")) if parte)
    if regra == "CFOP":
        return (f"CFOP {item.get('cfop') or 'ausente'}; UF do emitente {dados.get('uf_emitente') or 'não informada'}; "
                f"UF do destinatário {dados.get('uf_destinatario') or 'não informada'}.")
    return "Dados da regra registrados pelo motor."


def _conclusao(estado: str, regra: str, item: dict[str, Any]) -> str:
    if regra == "IVA_REFERENCIA":
        iva = item.get("conferencia_iva", {})
        if "ato_iva" not in iva:
            return "Inconclusivo. " + iva.get("motivo", "Referência documental pendente.")
        rotulo = "Divergência frente à referência" if estado == "divergente" else "Percentual coincide com a referência"
        return (f"{rotulo}. XML {iva['margem_xml']}%; referência {iva['margem_referencia']}%. "
                "Confirme a aplicabilidade do ato à operação.")
    if regra == "PMPF":
        pmpf = item.get("conferencia_pmpf", {})
        if "base_referencia" not in pmpf:
            return "Inconclusivo. " + pmpf.get("motivo", "Referência documental pendente.")
        rotulo = "Divergência frente à referência" if estado == "divergente" else "Base coincide com a referência"
        return (f"{rotulo}. R$ {pmpf['preco']} × {pmpf['quantidade_packs']} packs = "
                f"R$ {pmpf['base_referencia']}; vBCST no XML R$ {pmpf['base_xml']}. "
                f"Diferença: R$ {pmpf['diferenca']}. Confirme a aplicabilidade do ato à operação.")
    if regra == "CARGA_EFETIVA":
        carga = item.get("conferencia_carga", {})
        if carga.get("estado") == "coerente":
            return (f"Carga conferida. Efetiva {carga['carga_efetiva']}% e declarada {carga['carga_nominal']}% "
                    "coincidem; o enquadramento no benefício exige conclusão própria.")
        if carga.get("estado") == "predbc_invertido":
            return (f"Divergência de preenchimento. pRedBC {carga['pRedBC']}% corresponde à base aplicada; "
                    f"a redução coerente seria {carga['predbc_esperado']}%. Carga efetiva {carga['carga_efetiva']}%, "
                    f"declarada {carga['carga_nominal']}%.")
        return (f"Divergência identificada. Carga efetiva {carga.get('carga_efetiva')}% e declarada "
                f"{carga.get('carga_nominal')}%; confira vBC e a composição da base.")
    if regra in {"MG_ALIMENTOS_ALIQUOTA", "MG_ARROZ_ALIQUOTA"}:
        rotulo = {"verificado": "Alíquota coincide com a referência", "divergente": "Alíquota diverge da referência"}
        return rotulo.get(estado, "Alíquota inconclusiva") + ". " + _referencia_aliquota_mg(item)
    if regra in CONFERENCIAS_ICMS:
        chave, campo, _ = CONFERENCIAS_ICMS[regra]
        conferencia = item.get(chave, {})
        valores = [conferencia.get(nome) for nome in (campo, "calculado", "diferenca", "tolerancia")]
        if estado in {"verificado", "divergente"} and all(valor is not None for valor in valores):
            xml, esperado, diferenca, tolerancia = (str(valor).replace(".", ",") for valor in valores)
            rotulo = "Divergência identificada" if estado == "divergente" else "Aritmética conferida"
            return (f"{rotulo}. {campo} no XML: R$ {xml}. Calculado: R$ {esperado}. "
                    f"Diferença (XML menos cálculo): R$ {diferenca}. Limite usado: R$ {tolerancia}.")
        if estado == "inconclusivo" and conferencia.get("motivo"):
            return f"Inconclusivo. {conferencia['motivo']}"
    if estado in {"verificado", "localizado"}:
        return "A conferência mecânica passou nos critérios implementados; isso não confirma enquadramento tributário além deste teste."
    if estado == "divergente":
        return "O motor identificou divergência nos dados comparados; confira o XML e o apontamento correspondente."
    if estado == "sem dados":
        return "O XML não traz todos os campos da conta; informativo, sem efeito no crédito nem na entrada."
    if estado in {"não aplicável", "fora do recorte", "fora de cobertura"}:
        return "Esta regra não conclui o item porque ele não se enquadra no recorte implementado."
    return "A conferência não permite conclusão com os dados ou limites disponíveis."


def _regra_do_item(regra: str, item: dict[str, Any]) -> str:
    if regra == "BASE_MVA" and (item.get("conferencia_base_mva") or {}).get("dispositivo"):
        return "BASE_MVA_MG"
    if (regra == "MG_ALIMENTOS_ALIQUOTA"
            and (item.get("conferencia_aliquota_interna_mg") or {}).get("produto") == "arroz"):
        return "MG_ARROZ_ALIQUOTA"
    return regra


def gerar_fundamentos(dados: dict[str, Any]) -> str:
    """Redige evidência, critério e conclusão para cobertura determinística e achados globais."""
    linhas: list[str] = []
    for item in dados.get("itens", []):
        numero = item.get("numero")
        for nome, regra_id in COBERTURAS_DETERMINISTICAS.items():
            cobertura = item.get("cobertura", {})
            if nome not in cobertura:
                continue
            estado = str(cobertura[nome])
            regra_id = _regra_do_item(regra_id, item)
            regra = REGRAS[regra_id]
            linhas.extend((
                f"Item {numero} · {nome} ({estado}) · {regra.fonte} · vigência: {regra.vigencia}.",
                f"Evidência: {_texto_evidencia(regra_id, item, dados)}",
                f"Critério: {regra.descricao}. Limite: {regra.limites} {regra.pendente}".strip(),
                f"Conclusão: {_conclusao(estado, regra_id, item)}",
            ))
            # Conta conferida (confere ou diverge) é fato; sem referência ou dado, falta o que decide.
            if estado in {"verificado", "divergente", "coerente", "localizado"}:
                linhas.append("Certeza: Comprovado pela nota")
            elif estado not in {"não aplicável", "fora do recorte", "fora de cobertura", "sem dados"}:
                linhas.append("Certeza: Falta dado para concluir")
                linhas.append(f"Para concluir: {regra.pendente or 'Referência documental aplicável à operação.'}")
    for achado in dados.get("achados", []):
        if (not isinstance(achado, dict) or achado.get("regra") not in REGRAS_DETERMINISTICAS
                or achado.get("severidade") == "cobertura"):
            continue
        decisao = dados.get("decisoes_alertas", {}).get(achado.get("mensagem"))
        if not decisao and achado.get("item") is not None and achado.get("regra") in {*COBERTURAS_DETERMINISTICAS.values(), "BASE_MVA_MG", "MG_ARROZ_ALIQUOTA"}:
            continue  # a cobertura acima já detalha essa mesma verificação do item
        regra = REGRAS[achado["regra"]]
        item = achado.get("item")
        cabecalho = f"Item {item} · " if item is not None else "Nota · "
        estado = "divergente" if decisao == "divergente" else (
            "verificado" if decisao == "correto" else achado.get("severidade", "apontamento")
        )
        if decisao in {"correto", "divergente"}:
            quem = ("Decisão da pesquisa da IA (não do revisor)" if achado.get("mensagem") in dados.get("alertas_decididos_pela_ia", [])
                    else "Decisão registrada pelo revisor")
            conclusao = f"{quem}: {decisao}."
        elif estado == "erro":
            conclusao = "Divergência registrada pelo motor; revisar antes de lançar."
        else:
            conclusao = "Alerta registrado pelo motor; conferir a pendência descrita antes de lançar."
        linhas.extend((
            f"{cabecalho}{regra.descricao} ({estado}) · "
            f"{achado.get('fonte', regra.fonte)} · vigência: {achado.get('vigencia', regra.vigencia)}.",
            f"Evidência: {achado.get('mensagem', '')}",
            f"Critério: {regra.descricao}. Limite: {regra.limites} {regra.pendente}".strip(),
            f"Conclusão: {conclusao}",
        ))
    return "\n".join(linhas)


def contexto_interpretativo(dados: dict[str, Any]) -> dict[str, Any]:
    """Clona o resultado para a IA, removendo coberturas e achados resolvidos pelo motor."""
    contexto = deepcopy(dados)
    contexto["itens"] = []
    for original in dados.get("itens", []):
        item = deepcopy(original)
        cobertura = item.get("cobertura", {})
        item["cobertura"] = {nome: estado for nome, estado in cobertura.items()
                             if nome not in COBERTURAS_DETERMINISTICAS}
        if item["cobertura"] or not cobertura:
            contexto["itens"].append(item)

    def interpretar(mensagem: str) -> bool:
        achado = next((a for a in dados.get("achados", []) if a.get("mensagem") == mensagem), None)
        return not achado or achado.get("regra") not in REGRAS_DETERMINISTICAS

    for campo in ("erros", "alertas"):
        contexto[campo] = [mensagem for mensagem in dados.get(campo, []) if interpretar(mensagem)]
    contexto["achados"] = [a for a in dados.get("achados", [])
                            if a.get("regra") not in REGRAS_DETERMINISTICAS and a.get("severidade") != "cobertura"]
    return contexto
