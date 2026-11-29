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
    "Formato do CFOP": "CFOP",
    "CFOP × operação": "CFOP",
}
REGRAS_DETERMINISTICAS = frozenset({
    *COBERTURAS_DETERMINISTICAS.values(), "CHAVE_ACESSO", "CNPJ", "PROTOCOLO",
    "TOTAIS", "PRODUTO",
})


def _texto_evidencia(regra: str, item: dict[str, Any], dados: dict[str, Any]) -> str:
    if regra == "GRUPO_ICMS":
        return (f"Grupo declarado: {item.get('grupo_icms') or 'ausente'}; "
                f"CST: {item.get('cst') or 'ausente'}; CSOSN: {item.get('csosn') or 'ausente'}.")
    if regra in {"ICMS_PROPRIO", "BASE_ICMS", "ICMS_ST"}:
        chave = {"ICMS_PROPRIO": "conferencia_icms", "BASE_ICMS": "conferencia_base_icms",
                 "ICMS_ST": "conferencia_icms_st"}[regra]
        conferencia = item.get(chave, {})
        campos = ("vBC", "pICMS", "vICMS", "calculado", "diferenca", "tolerancia") if regra == "ICMS_PROPRIO" else (
            ("base_integral", "vBC", "calculado", "diferenca", "tolerancia") if regra == "BASE_ICMS" else
            ("vBCST", "pICMSST", "vICMS", "vICMSST", "calculado", "diferenca", "tolerancia"))
        valores = ", ".join(f"{nome}={conferencia[nome]}" for nome in campos if nome in conferencia)
        return f"{valores}. {conferencia.get('motivo', '')}".strip()
    if regra == "CFOP":
        return (f"CFOP {item.get('cfop') or 'ausente'}; UF do emitente {dados.get('uf_emitente') or 'não informada'}; "
                f"UF do destinatário {dados.get('uf_destinatario') or 'não informada'}.")
    return "Dados da regra registrados pelo motor."


def _conclusao(estado: str) -> str:
    if estado in {"verificado", "localizado"}:
        return "A conferência mecânica passou nos critérios implementados; isso não confirma enquadramento tributário além deste teste."
    if estado == "divergente":
        return "O motor identificou divergência nos dados comparados; confira o XML e o apontamento correspondente."
    if estado in {"não aplicável", "fora do recorte", "fora de cobertura"}:
        return "Esta regra não conclui o item porque ele não se enquadra no recorte implementado."
    return "A conferência não permite conclusão com os dados ou limites disponíveis."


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
            regra = REGRAS[regra_id]
            linhas.extend((
                f"Item {numero} · {nome} ({estado}) · {regra.fonte} · vigência: {regra.vigencia}.",
                f"Evidência: {_texto_evidencia(regra_id, item, dados)}",
                f"Critério: {regra.descricao}. Limite: {regra.limites} {regra.pendente}".strip(),
                f"Conclusão: {_conclusao(estado)}",
            ))
    for achado in dados.get("achados", []):
        if not isinstance(achado, dict) or achado.get("regra") not in REGRAS_DETERMINISTICAS:
            continue
        if achado.get("item") is not None and achado.get("regra") in COBERTURAS_DETERMINISTICAS.values():
            continue  # a cobertura acima já detalha essa mesma verificação do item
        regra = REGRAS[achado["regra"]]
        item = achado.get("item")
        cabecalho = f"Item {item} · " if item is not None else "Nota · "
        linhas.extend((
            f"{cabecalho}{regra.descricao} ({achado.get('severidade', 'apontamento')}) · "
            f"{achado.get('fonte', regra.fonte)} · vigência: {achado.get('vigencia', regra.vigencia)}.",
            f"Evidência: {achado.get('mensagem', '')}",
            f"Critério: {regra.descricao}. Limite: {regra.limites} {regra.pendente}".strip(),
            f"Conclusão: {('Divergência registrada pelo motor; revisar antes de lançar.' if achado.get('severidade') == 'erro' else 'Alerta registrado pelo motor; conferir a pendência descrita antes de lançar.')}",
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
                            if a.get("regra") not in REGRAS_DETERMINISTICAS]
    return contexto
