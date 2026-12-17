"""Alíquotas internas diferenciadas de SP citadas por NCM nos arts. 53 a 55-A do RICMS/SP.

Uso: aviso, não cálculo. Sem tabela da loja, o 426-A e o DIFAL usam 18% presumidos (art. 52, I); quando o NCM do
item aparece num inciso de 7%, 12%, 25% ou 30%, o revisor avisa e cita o inciso. Muitos incisos têm condições
(destinatário, uso, origem) ou valem só para parte do código, por isso a alíquota não é trocada automaticamente.
Códigos NBM de 10 dígitos (redação anterior a 1997) entram só pela subposição (6 dígitos); "capítulo NN" vira o
prefixo de 2 dígitos.
Fonte: RICMS/SP, Livro I, arts. 52 a 56, texto consolidado do LegisWeb (corpus/ricms-sp/livro_I.txt);
oficial em https://legislacao.fazenda.sp.gov.br/Paginas/art52.aspx.
Pendente: validar cada inciso com o contador (R15.5) e montar a tabela por NCM com as condições.
Gerar: ``python -m revisor_fiscal.aliquotas_sp`` grava ``aliquotas-internas-sp.json``.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ARQUIVO = RAIZ / "aliquotas-internas-sp.json"
FONTE = "https://legislacao.fazenda.sp.gov.br/Paginas/art52.aspx"
_ARTIGOS = {"53": "7", "53-A": "7", "54": "12", "55": "25", "55-A": "30"}
_ARTIGO = re.compile(r"^Art\. (\d+(?:-[A-Z])?)\.", re.M)
_CODIGO = re.compile(r"\b(\d{4})\.(\d{2})(?:\.(\d{2,4}))?\b|\bposição (\d{4})\b|\bcapítulo (\d{2})\b", re.I)


def _prefixo(m: re.Match) -> str:
    if m.group(5):
        return m.group(5)
    if m.group(4):
        return m.group(4)
    final = m.group(3) or ""
    return m.group(1) + m.group(2) + (final if len(final) == 2 else "")


def extrair(texto: str) -> list[dict]:
    """Uma linha por código citado nos arts. 53 a 55-A, com artigo, inciso e alíquota; ignora incisos revogados."""
    saida, vistos = [], set()
    inicios = [(m.start(), m.group(1)) for m in _ARTIGO.finditer(texto)] + [(len(texto), "")]
    for (ini, artigo), (fim, _) in zip(inicios, inicios[1:]):
        if artigo not in _ARTIGOS:
            continue
        inciso = ""
        for linha in texto[ini:fim].splitlines():
            if (m := re.match(r"^([IVXL]+) -", linha)):
                inciso = m.group(1)
            if re.search(r"revogad", linha, re.I):
                continue
            for codigo in _CODIGO.finditer(linha):
                prefixo = _prefixo(codigo)
                if (prefixo, artigo, inciso) in vistos:
                    continue
                vistos.add((prefixo, artigo, inciso))
                saida.append({"prefixo": prefixo, "aliquota": _ARTIGOS[artigo], "artigo": artigo, "inciso": inciso,
                              "trecho": linha.strip()[:240], "fonte": FONTE})
    return saida


@lru_cache(maxsize=1)
def carregar() -> tuple[dict, ...]:
    """Tabela gerada do corpus; ausente, vazia."""
    if not ARQUIVO.exists():
        return ()
    return tuple(json.loads(ARQUIVO.read_text(encoding="utf-8"))["linhas"])


def sugestoes(ncm: str | None, tabela=None) -> list[dict]:
    """Incisos cujo código é prefixo do NCM do item."""
    ncm = "".join(c for c in (ncm or "") if c.isdigit())
    if len(ncm) < 2:
        return []
    return [l for l in (carregar() if tabela is None else tabela) if ncm.startswith(l["prefixo"])]


def avisos(ncm: str | None, tabela=None) -> list[str]:
    """Mensagem por alíquota possível, para o item calculado com os 18% presumidos."""
    por_aliquota: dict[str, list[str]] = {}
    for s in sugestoes(ncm, tabela):
        por_aliquota.setdefault(s["aliquota"], []).append(f"art. {s['artigo']}" + (f", {s['inciso']}" if s["inciso"] else ""))
    return [f"O NCM aparece no RICMS/SP com alíquota interna de {aliquota}% ({'; '.join(dict.fromkeys(refs))}). "
            f"O cálculo usou 18% presumidos (art. 52, I): confira as condições do inciso e, se aplicável, informe a "
            f"alíquota na tabela da loja. {FONTE}" for aliquota, refs in por_aliquota.items()]


def conferir_aliquota_interna(item, uf_emitente: str | None, uf_destinatario: str | None, tabela=None) -> list[str]:
    """Matriz de cruzamentos, C10: CST 00/10 em operação interna de SP com pICMS abaixo de 18% (art. 52, I) e sem
    cBenef precisa de alíquota interna diferenciada para o NCM (arts. 53 a 55-A); sem ela, a carga reduzida não tem
    fundamento identificado. Pendente: condições de cada inciso e benefícios concedidos por crédito outorgado."""
    if uf_emitente != "SP" or uf_destinatario != "SP" or item.cst not in ("00", "10") or item.cbenef:
        return []
    if not (item.cfop or "").startswith("5") or not re.fullmatch(r"[0-9]{1,3}(\.[0-9]{1,4})?", item.aliquota or ""):
        return []
    aliquota = float(item.aliquota)
    if aliquota >= 18 or aliquota == 0:
        return []
    if any(float(s["aliquota"]) == aliquota for s in sugestoes(item.ncm, tabela)):
        return []
    return [f"pICMS {item.aliquota}% abaixo dos 18% da operação interna (RICMS/SP, art. 52, I) com CST {item.cst} e "
            f"sem cBenef, e o NCM {item.ncm} não aparece com essa alíquota nos arts. 53 a 55-A. Confirme o "
            f"fundamento da carga reduzida com o fornecedor. {FONTE}"]


def main() -> int:
    """Gera aliquotas-internas-sp.json a partir do Livro I do corpus."""
    linhas = extrair((RAIZ / "corpus" / "ricms-sp" / "livro_I.txt").read_text(encoding="utf-8"))
    ARQUIVO.write_text(json.dumps({"_aviso": "Gerado de corpus/ricms-sp/livro_I.txt (arts. 53 a 55-A). Só aviso: "
                                   "validar com o contador antes de usar como alíquota.", "linhas": linhas},
                                  ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(linhas)} códigos: " + ", ".join(f"{a}%: {sum(l['aliquota'] == a for l in linhas)}"
                                                  for a in ("7", "12", "25", "30")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
