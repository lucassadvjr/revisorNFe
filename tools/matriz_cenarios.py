"""Matriz de cenários sintéticos: cada combinação passa pelo motor e pela orientação de entrada.

Uso: python tools/matriz_cenarios.py [--detalhe]
Imprime, por cenário, a cobertura do grupo de ICMS, a CFOP de entrada sugerida, o crédito e as
lacunas encontradas (exceção, grupo sem cobertura, CFOP de entrada indefinida sem motivo). Os
cenários são fictícios e montados em memória; nenhum XML real é usado.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from revisor_fiscal.entrada import orientar_entrada  # noqa: E402
from revisor_fiscal.models import Item, Nota, Regime  # noqa: E402
from revisor_fiscal.reviewer import revisar  # noqa: E402
from revisor_fiscal.validators import CST_COM_CBENEF  # noqa: E402

# MOC 7.0: um grupo pode servir a vários códigos.
GRUPOS = {"41": "ICMS40", "50": "ICMS40", "103": "ICMSSN102", "300": "ICMSSN102", "400": "ICMSSN102",
          "203": "ICMSSN202"}
EMISSAO, HOJE = date(2026, 11, 20), date(2026, 11, 30)
BASE = Decimal("1000.00")


def _icms(cst: str | None, csosn: str | None, interestadual: bool) -> dict:
    """Campos de ICMS coerentes com o código, para uma base de R$ 1.000,00."""
    aliquota = Decimal(12 if interestadual else 18)
    proprio = {"aliquota": f"{aliquota:.2f}", "base_icms": f"{BASE:.2f}", "valor_icms": f"{BASE * aliquota / 100:.2f}"}
    st = {"base_icms_st": "1400.00", "mva_st": "40.00", "aliquota_st": "18.00", "modalidade_base_st": "4"}
    st["icms_st"] = f"{Decimal('1400.00') * Decimal('0.18') - (BASE * aliquota / 100 if cst in ('10', '70') or csosn == '201' else 0):.2f}"
    retido = {"icms_st_retido": "72.00", "base_st_retido": "1400.00", "aliquota_st_retido": "18.00"}
    if cst == "00":
        return proprio
    if cst == "10":
        return {**proprio, **st}
    if cst == "20":
        base = BASE * Decimal("0.6667")
        return {"aliquota": f"{aliquota:.2f}", "reducao": "33.33", "base_icms": f"{base:.2f}",
                "valor_icms": f"{base * aliquota / 100:.2f}"}
    if cst == "30":
        return {**st, "icms_st": f"{Decimal('1400.00') * Decimal('0.18'):.2f}"}
    if cst == "51":
        return {"diferimento": {"vICMSOp": "180.00", "pDif": "100.0000", "vICMSDif": "180.00", "vICMS": "0.00"},
                "aliquota": "18.00", "base_icms": "1000.00", "valor_icms": "0.00"}
    if cst == "60" or csosn == "500":
        return retido
    if cst == "70":
        base = BASE * Decimal("0.6667")
        return {"aliquota": f"{aliquota:.2f}", "reducao": "33.33", "base_icms": f"{base:.2f}",
                "valor_icms": f"{base * aliquota / 100:.2f}", **st,
                "icms_st": f"{Decimal('1400.00') * Decimal('0.18') - base * aliquota / 100:.2f}"}
    if cst == "90":
        return proprio
    if csosn == "101":
        return {"credito_simples": "12.50", "percentual_credito": "1.25"}
    if csosn in ("201", "202", "203"):
        return {**st, "icms_st": f"{Decimal('1400.00') * Decimal('0.18') - BASE * aliquota / 100:.2f}",
                **({"credito_simples": "12.50", "percentual_credito": "1.25"} if csosn == "201" else {})}
    if csosn == "900":
        return proprio
    return {}


def _cfop(cst: str | None, csosn: str | None, interestadual: bool, finalidade_nfe: str) -> str:
    digito = "6" if interestadual else "5"
    if finalidade_nfe == "4":
        return digito + "202"
    if cst in ("10", "30", "70") or csosn in ("201", "202", "203"):
        return digito + "403" if interestadual else "5403"
    if cst == "60" or csosn == "500":
        return digito + ("403" if interestadual else "405")
    return digito + "102"


def cenarios():
    """Gera (rótulo, nota, finalidade da compra) para a matriz."""
    codigos = [("cst", c) for c in ("00", "10", "20", "30", "40", "41", "50", "51", "60", "70", "90")]
    codigos += [("csosn", c) for c in ("101", "102", "103", "201", "202", "203", "300", "400", "500", "900")]
    for interestadual in (False, True):
        for campo, codigo in codigos:
            for finalidade in ("revenda", "uso_consumo", "ativo", "industrializacao"):
                for finalidade_nfe in (("1", "2", "3", "4") if finalidade == "revenda" else ("1",)):
                    cst = codigo if campo == "cst" else None
                    csosn = codigo if campo == "csosn" else None
                    item = Item(1, "PRODUTO TESTE", "21069090", "1700100" if (cst in ("10", "30", "60", "70") or csosn in ("201", "202", "203", "500")) else None,
                                cst, csosn, None, _cfop(cst, csosn, interestadual, finalidade_nfe), None, None, None, None,
                                origem="0", v_prod=f"{BASE:.2f}", q_com="1", v_un_com=f"{BASE:.2f}", u_com="UN")
                    if not interestadual and cst in CST_COM_CBENEF:
                        item = replace(item, cbenef="SP999999")  # formato válido, fora do catálogo
                    item = replace(item, grupo_icms=GRUPOS.get(codigo, f"ICMS{'SN' + codigo if csosn else codigo}"),
                                   **_icms(cst, csosn, interestadual))
                    nota = Nota("55", "MG" if interestadual else "SP", "SP", True, EMISSAO, "1" if csosn else "3",
                                (item,), ind_final="1" if finalidade in ("uso_consumo", "ativo") else "0",
                                finalidade_nfe=finalidade_nfe)
                    rotulo = (f"{'inter' if interestadual else 'interna'} {campo.upper()} {codigo} "
                              f"{finalidade} finNFe {finalidade_nfe}")
                    yield rotulo, nota, finalidade


CFOPS_ESPECIAIS = {"5152": "1.152", "6152": "2.152", "5409": "1.409", "5557": "1.152", "5910": "1.910",
                   "5908": "1.908", "5920": "1.920", "5949": "1.949", "5117": "1.117", "5922": "1.922",
                   "5119": "1.121", "5923": "1.923", "6108": "2.102"}


def cenarios_cfop():
    """CFOPs que não são venda simples: transferência, remessas, entrega futura, venda à ordem."""
    for cfop, esperado in CFOPS_ESPECIAIS.items():
        interestadual = cfop.startswith("6")
        item = Item(1, "PRODUTO TESTE", "21069090", None, "00" if cfop[1:] not in ("152", "409", "557") else "41",
                    None, None, cfop, None, None, None, None, origem="0", v_prod=f"{BASE:.2f}", q_com="1",
                    v_un_com=f"{BASE:.2f}", u_com="UN")
        item = replace(item, grupo_icms="ICMS00" if item.cst == "00" else "ICMS40",
                       **(_icms("00", None, interestadual) if item.cst == "00" else {}))
        if not interestadual and item.cst in CST_COM_CBENEF:
            item = replace(item, cbenef="SP999999")
        nota = Nota("55", "MG" if interestadual else "SP", "SP", True, EMISSAO, "3", (item,), ind_final="0",
                    finalidade_nfe="1")
        yield f"CFOP {cfop} revenda", nota, "revenda", esperado


def avaliar(rotulo: str, nota: Nota, finalidade: str) -> list[str]:
    """Lacunas do cenário: exceção, grupo sem cobertura, entrada sem CFOP e sem motivo."""
    lacunas = []
    regime = Regime.SIMPLES_NACIONAL if nota.crt == "1" else Regime.NORMAL
    try:
        resultado = revisar(nota, regime, Regime.LUCRO_REAL, demonstracao=False, hoje=HOJE)
    except Exception as exc:  # noqa: BLE001 - a matriz registra qualquer falha
        return [f"exceção: {type(exc).__name__}: {exc}"]
    item = resultado.itens[0] if resultado.itens else {}
    cobertura = item.get("cobertura", {})
    if cobertura.get("Grupo e código ICMS") == "sem cobertura":
        lacunas.append("grupo ICMS sem cobertura")
    if any(e for e in resultado.erros):
        lacunas.append("erro do motor: " + resultado.erros[0][:120])
    dados = {"status": resultado.status,
             "uf_emitente": nota.uf_emitente, "uf_destinatario": "SP", "finalidade_compra": finalidade,
             "regime_destinatario": "lucro_real", "itens": resultado.itens, "finalidade_nfe": nota.finalidade_nfe}
    orientacao = orientar_entrada(dados)
    if orientacao is None:
        return lacunas + ["sem orientação de entrada"]
    entrada = orientacao["itens"][0]
    if not entrada["cfop_entrada"] and not entrada["motivo"]:
        lacunas.append("CFOP de entrada indefinida sem motivo")
    esperado = CFOPS_ESPECIAIS.get(nota.itens[0].cfop)
    if esperado and entrada["cfop_entrada"] != esperado:
        lacunas.append(f"CFOP de entrada {entrada['cfop_entrada']}, esperado {esperado}")
    if not entrada["cfop_entrada"] and nota.finalidade_nfe in ("1", "2"):
        lacunas.append("venda sem CFOP de entrada: " + entrada["motivo"][:80])
    if nota.finalidade_nfe == "4" and not (entrada["cfop_entrada"] or "").endswith(("201", "202", "410", "411")):
        lacunas.append("devolução sem CFOP de devolução")
    if not entrada["credito"]:
        lacunas.append("crédito de ICMS sem orientação")
    return lacunas


def main() -> int:
    detalhe = "--detalhe" in sys.argv
    total, com_lacuna = 0, 0
    especiais = [(r, n, f) for r, n, f, _ in cenarios_cfop()]
    for rotulo, nota, finalidade in [*cenarios(), *especiais]:
        total += 1
        lacunas = avaliar(rotulo, nota, finalidade)
        if lacunas:
            com_lacuna += 1
        if lacunas or detalhe:
            print(f"{rotulo:55s} {'; '.join(lacunas) or 'ok'}")
    print(f"\n{total} cenários; {com_lacuna} com lacuna.")
    return 1 if com_lacuna else 0


if __name__ == "__main__":
    raise SystemExit(main())
