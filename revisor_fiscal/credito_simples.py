"""Conferência do crédito de ICMS informado por fornecedor do Simples Nacional (CSOSN 101, 201 e 900).

O destinatário só pode apropriar o crédito informado no documento (vCredICMSSN, MOC 7.0, Anexo I, N29;
pCredSN, N28), em compra para comercialização ou industrialização (LC 123/2006, art. 23, §§ 1º e 2º;
Resolução CGSN 140/2018, art. 59). O percentual corresponde à parcela do ICMS na faixa do fornecedor,
nos Anexos I ou II da LC 123/2006.

Regra simplificada (função pura):
- vCredICMSSN contra pCredSN × base, aceitando duas bases usuais: vProd e o valor da operação
  (vProd + vFrete + vSeg + vOutro − vDesc). O leiaute não fixa qual composição usar.
- pCredSN acima de 4,79% é implausível: é o maior produto entre alíquota nominal e parcela do ICMS nas
  faixas 1 a 5 dos Anexos I (14,30% × 33,50%) e II (14,70% × 32,00%) da LC 123/2006, na redação da
  LC 155/2016. A alíquota efetiva da faixa é sempre menor que a nominal.
Fontes: https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm (art. 23 e Anexos I e II);
http://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=92278 (Resolução CGSN 140/2018, art. 59);
https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf.
Pendente: validar com o contador a base usada pelos fornecedores e a alíquota efetiva da faixa
(que exige a receita bruta do fornecedor, fora do XML).
URLs registradas em 13/12/2026 sem abertura nesta sessão (rede sem acesso aos portais); conferir.
"""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .models import Item

FONTE = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm"
CSOSN_COM_CREDITO = frozenset({"101", "201", "900"})
CSOSN_CREDITO_OBRIGATORIO = frozenset({"101", "201"})  # no 900 os campos são opcionais
TETO_PERCENTUAL = Decimal("4.79")
CENTAVO = Decimal("0.01")


def _dec(valor: str | None) -> Decimal | None:
    try:
        numero = Decimal(valor) if valor else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def _bases(item: Item) -> dict[str, Decimal]:
    """Bases candidatas do crédito, só com os valores numéricos presentes no XML."""
    produto = _dec(item.v_prod)
    if produto is None:
        return {}
    bases = {"vProd": produto}
    extras = [(_dec(campo) or Decimal(0)) for campo in (item.v_frete, item.v_seg, item.v_outro)]
    operacao = produto + sum(extras) - (_dec(item.v_desc) or Decimal(0))
    if operacao != produto:
        bases["valor da operação"] = operacao
    return bases


def campos_credito_invalidos(valor: str | None, percentual: str | None) -> list[str]:
    """Identifica campos ausentes ou fora da representação decimal não negativa."""
    return [nome for nome, dado in (("vCredICMSSN", valor), ("pCredSN", percentual))
            if dado is None or not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", str(dado))]


def conferir_credito_simples(item: Item) -> dict[str, object] | None:
    """Estado da conferência do crédito do Simples; None quando o item não informa crédito."""
    valor_texto, percentual_texto = item.credito_simples, item.percentual_credito
    if item.csosn in CSOSN_CREDITO_OBRIGATORIO and valor_texto is None and percentual_texto is None:
        # Matriz de cruzamentos, C24: o grupo ICMSSN101/201 traz pCredSN e vCredICMSSN (MOC N29/N30).
        return {"CSOSN": item.csosn, "pCredSN": None, "vCredICMSSN": None, "fonte": FONTE, "estado": "incompleto",
                "motivos": [f"CSOSN {item.csosn} declara crédito do Simples, mas o XML não traz pCredSN nem "
                            "vCredICMSSN."]}
    if not item.csosn or (valor_texto is None and percentual_texto is None):
        return None
    motivos: list[str] = []
    resultado: dict[str, object] = {"CSOSN": item.csosn, "pCredSN": percentual_texto, "vCredICMSSN": valor_texto,
                                    "fonte": FONTE, "motivos": motivos}
    if item.csosn not in CSOSN_COM_CREDITO:
        motivos.append(f"CSOSN {item.csosn} não admite crédito do Simples, mas o XML traz pCredSN ou vCredICMSSN.")
        resultado["estado"] = "divergente"
        return resultado
    invalidos = campos_credito_invalidos(valor_texto, percentual_texto)
    if invalidos:
        motivo = f"CSOSN {item.csosn} declara crédito do Simples, mas há campo ausente ou inválido: {', '.join(invalidos)}."
        motivos.append(motivo)
        resultado.update(estado="incompleto", motivo=motivo)
        return resultado
    valor, percentual = _dec(valor_texto), _dec(percentual_texto)
    if valor is None or percentual is None:
        ausente = "vCredICMSSN" if valor is None else "pCredSN"
        resultado.update(estado="sem dados", motivo=f"{ausente} ausente ou inválido; a conta não pode ser refeita.")
        return resultado
    if percentual > TETO_PERCENTUAL:
        motivos.append(f"pCredSN {percentual}% acima do maior percentual de ICMS possível no Simples "
                       f"({TETO_PERCENTUAL}%, Anexos I e II da LC 123/2006).")
    bases = _bases(item)
    if not bases:
        resultado.update(estado="sem dados", motivo="vProd ausente ou inválido; a conta não pode ser refeita.")
        return resultado
    calculos = {nome: (base * percentual / 100).quantize(CENTAVO, ROUND_HALF_UP) for nome, base in bases.items()}
    resultado["calculos"] = {nome: str(calculado) for nome, calculado in calculos.items()}
    confere = next((nome for nome, calculado in calculos.items() if abs(valor - calculado) <= CENTAVO), None)
    escolhida = confere or min(calculos, key=lambda nome: abs(valor - calculos[nome]))
    resultado.update(base_usada=escolhida, base=str(bases[escolhida]), calculado=str(calculos[escolhida]),
                     diferenca=f"{valor - calculos[escolhida]:.2f}")
    if not confere:
        contas = "; ".join(f"R$ {calculos[nome]} sobre {nome} R$ {bases[nome]}" for nome in calculos)
        motivos.append(f"vCredICMSSN R$ {valor} difere de pCredSN {percentual}% × base ({contas}).")
    resultado["estado"] = "divergente" if motivos else "verificado"
    return resultado


def alertas_credito_simples(conferencia: dict[str, object] | None) -> list[str]:
    """Mensagens do crédito do Simples; só divergências viram alerta."""
    if not conferencia or conferencia["estado"] not in ("divergente", "incompleto"):
        return []
    return [f"Crédito do Simples: {motivo} Confirme com o fornecedor antes de apropriar: o crédito é limitado ao "
            "ICMS devido no Simples e valor não se corrige por carta de correção (Convênio SINIEF s/nº de 1970, "
            "art. 7º, § 1º-A, I)." for motivo in conferencia["motivos"]]  # type: ignore[union-attr]
