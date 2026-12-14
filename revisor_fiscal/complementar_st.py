"""NF-e complementar (finNFe 2) de ICMS-ST conferida contra a revisão da NF-e original.

Quando o fornecedor omite a retenção ou retém a menor, a correção é a NF complementar dele, com refNFe para a
nota original; a carta de correção não corrige valor de imposto (Convênio SINIEF s/nº de 1970, art. 7º, § 1º-A, I).
Esta função pura recebe a complementar e as revisões já gravadas das notas referenciadas (pelo painel, a partir do
histórico) e confere:
- a presença de refNFe (MOC 7.0, Anexo I, BA02; finNFe 2 exige a nota referenciada);
- o mesmo emitente na complementar e na original;
- o ICMS-ST complementado (soma de vICMSST dos itens) contra a ST a menor apurada na revisão da original:
  diferenças negativas da conferência do ICMS-ST (XML menos calculado) e, nos itens sem retenção, o valor
  estimado na orientação de entrada (art. 426-A), quando calculado. Tolerância de R$ 0,01 por item somado.
Fontes: https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf;
https://www.confaz.fazenda.gov.br/legislacao/ajustes/2005/AJ_007_05 (NF-e e CC-e). URLs registradas em
14/12/2026 sem abertura nesta sessão; conferir.
Limites: sem a revisão da original no histórico a conta não é refeita; ST a maior não se corrige por complementar
(fica só registrada); a base e a MVA corretas da original continuam dependendo das conferências de cada item.
Pendente: validar com o contador multa e juros, que não aparecem no XML e não são conferidos.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from .models import Nota

CENTAVO = Decimal("0.01")


def _dec(valor: object) -> Decimal | None:
    try:
        numero = Decimal(str(valor)) if valor not in (None, "") else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def _fmt(valor: Decimal) -> str:
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def st_a_menor(original: Mapping) -> dict[str, object]:
    """ST que faltou na revisão da original: diferenças negativas e ST estimada na entrada para itens sem retenção."""
    faltante, itens, sem_valor, a_maior = Decimal(0), [], [], Decimal(0)
    estimativas = {e.get("numero"): e.get("st_entrada") for e in ((original.get("orientacao_entrada") or {})
                                                                   .get("itens") or [])}
    for item in original.get("itens") or []:
        conferencia = item.get("conferencia_icms_st") or {}
        diferenca = _dec(conferencia.get("diferenca"))
        if conferencia.get("estado") == "divergente" and diferenca is not None:
            if diferenca < 0:
                faltante -= diferenca
                itens.append(item.get("numero"))
            else:
                a_maior += diferenca
        elif item.get("acordo_st"):  # item recebido de outra UF sem retenção
            estimada = _dec((estimativas.get(item.get("numero")) or {}).get("ia"))
            if estimada is not None:
                faltante += estimada
                itens.append(item.get("numero"))
            else:
                sem_valor.append(item.get("numero"))
    return {"valor": faltante, "itens": itens, "itens_sem_valor": sem_valor, "a_maior": a_maior}


def conferir_complementar(nota: Nota, originais: Mapping[str, Mapping] | None = None
                          ) -> tuple[dict[str, object] | None, list[str]]:
    """Conferência da NF complementar e alertas; ``(None, [])`` quando a nota não é complementar (finNFe 2)."""
    if nota.finalidade_nfe != "2":
        return None, []
    originais = originais or {}
    valores = [v for item in nota.itens if (v := _dec(item.icms_st)) is not None]
    complementado = sum(valores, Decimal(0))
    conferencia: dict[str, object] = {"referencias": list(nota.referencias), "st_complementado": str(complementado),
                                      "originais": []}
    alertas: list[str] = []
    if not nota.referencias:
        conferencia["estado"] = "sem_referencia"
        alertas.append("NF complementar (finNFe 2) sem refNFe: não há como ligar o complemento à nota original. "
                       "Peça ao fornecedor a chave da NF-e complementada antes de lançar.")
        return conferencia, alertas
    estados = []
    for chave in nota.referencias:
        original = originais.get(chave)
        registro: dict[str, object] = {"chave": chave}
        conferencia["originais"].append(registro)
        if not original:
            registro["estado"] = "original_nao_revisada"
            estados.append("original_nao_revisada")
            continue
        registro["revisao"] = original.get("id_historico")
        emitente = original.get("cnpj_emitente")
        if emitente and nota.cnpj_emitente and emitente != nota.cnpj_emitente:
            registro["estado"] = "emitente_diferente"
            estados.append("emitente_diferente")
            alertas.append(f"NF complementar: a NF-e referenciada {chave} foi emitida por outro CNPJ. "
                           "Confirme a chave com o fornecedor.")
            continue
        apurado = st_a_menor(original)
        registro.update(st_a_menor=str(apurado["valor"]), itens=apurado["itens"],
                        itens_sem_valor=apurado["itens_sem_valor"], st_a_maior=str(apurado["a_maior"]))
        estados.append("apurado")
    apurados = [r for r in conferencia["originais"] if "st_a_menor" in r]
    if not apurados:
        conferencia["estado"] = estados[0] if len(set(estados)) == 1 else "inconclusivo"
        return conferencia, alertas
    faltante = sum((Decimal(str(r["st_a_menor"])) for r in apurados), Decimal(0))
    sem_valor = [n for r in apurados for n in r["itens_sem_valor"]]
    conferencia["st_a_menor_apurado"] = str(faltante)
    folga = CENTAVO * max(1, len(valores))
    if complementado == 0:
        conferencia["estado"] = "sem_st"
    elif faltante == 0 and not sem_valor:
        conferencia["estado"] = "sem_diferenca_apurada"
        alertas.append(f"NF complementar com ICMS-ST de R$ {_fmt(complementado)}, mas a revisão da NF-e original não "
                       "apurou ST a menor. Confirme com o fornecedor o motivo do complemento antes de lançar.")
    elif sem_valor and faltante < complementado:
        conferencia["estado"] = "inconclusivo"
        conferencia["motivo"] = ("Itens da original sem retenção e sem ST estimada: "
                                 + ", ".join(map(str, sem_valor)) + ". Informe o IVA-ST para estimar.")
    elif abs(complementado - faltante) <= folga:
        conferencia["estado"] = "fecha"
    else:
        conferencia["estado"] = "divergente"
        alertas.append(f"NF complementar: ICMS-ST complementado R$ {_fmt(complementado)}, ST a menor apurada na "
                       f"revisão da NF-e original R$ {_fmt(faltante)}; diferença R$ {_fmt(complementado - faltante)}. "
                       "Confira base, MVA e alíquota usadas no complemento.")
    return conferencia, alertas
