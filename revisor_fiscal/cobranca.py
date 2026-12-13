"""Conferência de fatura, duplicatas e pagamento da NF-e (função pura, só alertas).

Base: MOC 7.0, Anexo I, grupo Y (cobr: fat Y02-Y06 com vOrig, vDesc e vLiq; dup Y07-Y10 com nDup, dVenc e vDup)
e grupo YA (pag: detPag com tPag e vPag; vTroco), na redação da NT 2016.002 e da NT 2020.006.
https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf
São os valores que vão para o contas a pagar na entrada, por isso a conta é conferida antes do lançamento.

Regras simplificadas:
- vOrig − vDesc = vLiq na fatura;
- soma das duplicatas = vLiq (só quando há fatura) e nunca acima do vNF;
- vencimento de duplicata anterior à emissão;
- soma de vPag − vTroco = vNF, exceto com tPag 90 (sem pagamento: bonificação, remessa, degustação).
Pendente: a SEFAZ já rejeita parte dessas combinações na autorização; a conferência cobre notas lidas fora da
validação (contingência, XML editado) e não substitui o confronto com o pedido de compra e o boleto.
"""
from datetime import date
from decimal import Decimal, InvalidOperation

from .models import Nota
from .tolerancias import PADRAO, Tolerancias

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
SEM_PAGAMENTO = "90"


def _dec(valor: object) -> Decimal | None:
    try:
        numero = Decimal(str(valor)) if valor not in (None, "") else None
    except InvalidOperation:
        return None
    return numero if numero is not None and numero.is_finite() else None


def _moeda(valor: Decimal) -> str:
    return f"R$ {valor:.2f}"


def conferir_cobranca(nota: Nota, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Alertas de fatura, duplicatas e pagamento; lista vazia quando os grupos estão ausentes ou conferem."""
    dados = nota.cobranca or {}
    limite = tolerancias.totais_reais
    alertas: list[str] = []
    vnf = _dec(nota.totais.get("vNF"))
    fatura = dados.get("fatura") or {}
    liquido = _dec(fatura.get("vLiq"))
    original, desconto = _dec(fatura.get("vOrig")), _dec(fatura.get("vDesc") or "0")
    if original is not None and liquido is not None and desconto is not None:
        if abs(original - desconto - liquido) > limite:
            alertas.append(f"Fatura: vLiq {_moeda(liquido)} difere de vOrig {_moeda(original)} − vDesc {_moeda(desconto)}. "
                           "Confira o valor a pagar com o fornecedor (MOC, grupo Y).")
    duplicatas = dados.get("duplicatas") or []
    valores = [_dec(d.get("vDup")) for d in duplicatas]
    if duplicatas and None not in valores:
        soma = sum(valores, Decimal(0))
        if liquido is not None and abs(soma - liquido) > limite:
            alertas.append(f"Duplicatas: soma {_moeda(soma)} difere do valor líquido da fatura {_moeda(liquido)}. "
                           "Confira as parcelas antes de lançar o contas a pagar (MOC, grupo Y).")
        if vnf is not None and soma - vnf > limite:
            alertas.append(f"Duplicatas: soma {_moeda(soma)} maior que o valor da nota {_moeda(vnf)}. "
                           "A cobrança excede a NF-e; peça a justificativa ao fornecedor.")
    if nota.emissao:
        vencidas = []
        for dup in duplicatas:
            try:
                vencimento = date.fromisoformat(str(dup.get("dVenc") or ""))
            except ValueError:
                continue
            if vencimento < nota.emissao:
                vencidas.append(f"{dup.get('nDup') or '?'} ({vencimento:%d/%m/%Y})")
        if vencidas:
            alertas.append(f"Duplicatas: vencimento anterior à emissão {nota.emissao:%d/%m/%Y}: {', '.join(vencidas)}. "
                           "Confira as datas com o fornecedor antes de programar o pagamento.")
    pagamentos = dados.get("pagamentos") or []
    pagos = [_dec(p.get("vPag")) for p in pagamentos]
    troco = _dec(dados.get("troco") or "0")
    if (pagamentos and vnf is not None and troco is not None and None not in pagos
            and not any(p.get("tPag") == SEM_PAGAMENTO for p in pagamentos)):
        soma_pag = sum(pagos, Decimal(0)) - troco
        if abs(soma_pag - vnf) > limite:
            alertas.append(f"Pagamento: soma de vPag − vTroco {_moeda(soma_pag)} difere do valor da nota {_moeda(vnf)}. "
                           "Confira a forma e o valor do pagamento informados (MOC, grupo YA).")
    return alertas
