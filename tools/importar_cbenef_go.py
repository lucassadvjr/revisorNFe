"""Gera cbenef-go-AAAAMMDD.json a partir da tabela da IN 1.518/2022-GSE (Anexo Único, texto compilado de GO).

Entrada: o JSON ``in-1518-2022-gse-tabelas-fonte.json`` da coleta de GO (transcrição das células da tabela oficial).
Saída (lida por revisor_fiscal/cbenef_go.py):
    {"ato", "fonte", "consultado_em", "inicio_tabela", "dispensa": {...}, "csts_sem_cbenef": [...],
     "csts_sem_cbenef_literal": [...], "codigos": {"GO821019": {"csts": [...], "dispositivo", "descricao",
     "inicio": "AAAA-MM-DD" | null, "revogado_em": "AAAA-MM-DD" | null, "nota": str | null}}}

Regras da leitura: colunas pela linha de títulos vigente (CST 00…90, dispositivo, descrição, observação); uma linha
"Redação com vigência de dd.mm.aa a dd.mm.aa" seguida de "REVOGADO" fecha o código no dia seguinte ao fim; "Redação
sem vigência ... retroagir" seguida de "REVOGADO" revoga desde o início; nota "acrescido ... VIGÊNCIA: dd.mm.aa"
dá o início do código. Fonte: https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1518_2022.htm
Pendente: conferir cada código contra o Anexo IX do RCTE (benefício, condições e vigência do dispositivo).

Uso: ``python -m tools.importar_cbenef_go <tabelas-fonte.json> [saida.json]``
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FONTE = "https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1518_2022.htm"
_DATA = re.compile(r"(\d{2})\.(\d{2})\.(\d{2,4})")


def _data(texto: str) -> date:
    dia, mes, ano = _DATA.fullmatch(texto).groups()
    return date(int(ano) + (2000 if len(ano) == 2 else 0), int(mes), int(dia))


def importar(tabelas: dict) -> dict:
    """Converte a transcrição da tabela no catálogo de códigos (ver docstring do módulo)."""
    linhas = [[c.get("texto", "").strip() for c in linha["celulas"]] for linha in tabelas["tabelas"][0]["linhas"]]
    titulos = next(l for l in linhas if l and l[0] == "CÓDIGO" and "CST 02" in l)
    colunas_cst = {i: t.removeprefix("CST ").strip() for i, t in enumerate(titulos) if t.startswith("CST ")}
    i_disp, i_desc = len(titulos) - 3, len(titulos) - 2
    codigos: dict[str, dict] = {}
    sem_cbenef: list[str] = []
    literal: list[str] = []
    nota_anterior = ""
    for celulas in linhas:
        if len(celulas) == 1:
            nota_anterior = celulas[0]
            continue
        codigo = celulas[0].upper() if celulas else ""
        csts = [colunas_cst[i] for i in colunas_cst if i < len(celulas) and celulas[i].upper() == "SIM"]
        if codigo == "NÃO PREENCHER":
            sem_cbenef = csts
        elif codigo == "SEM CBENEF" and len(celulas) >= len(titulos) - 1:
            literal = csts
        elif re.fullmatch(r"GO\d{6}", codigo):
            if len(celulas) <= 3 and "REVOGADO" in " ".join(celulas).upper():
                registro = codigos.get(codigo)
                if registro is None:
                    continue
                periodo = re.search(r"vig[êe]ncia de (\S+) a (\S+)", nota_anterior, re.I)
                if periodo:
                    registro["revogado_em"] = (_data(periodo.group(2)) + timedelta(days=1)).isoformat()
                else:  # "Redação sem vigência ... retroagir": o código nunca produziu efeito
                    registro["revogado_em"] = registro.get("inicio") or "2023-01-01"
                registro["nota"] = nota_anterior[:300] or None
                continue
            inicio = None
            if re.search(r"acrescid", nota_anterior, re.I) and (v := re.search(r"VIG[ÊE]NCIA:\s*(\S+?)[\s.]*$",
                                                                                   nota_anterior, re.I)):
                try:
                    inicio = _data(v.group(1).rstrip(".")).isoformat()
                except (AttributeError, ValueError):
                    inicio = None
            codigos[codigo] = {
                "csts": csts, "dispositivo": celulas[i_disp] if len(celulas) > i_disp else "",
                "descricao": celulas[i_desc] if len(celulas) > i_desc else "",
                "inicio": inicio, "revogado_em": None, "nota": None,
            }
        nota_anterior = ""
    return {
        "ato": "IN 1.518/2022-GSE, Anexo Único (texto compilado)", "fonte": FONTE,
        "consultado_em": tabelas.get("consultado_em"), "inicio_tabela": INICIO_TABELA,
        "obrigatoriedade": OBRIGATORIEDADE,
        "dispensa": {"simples_nacional": True, "crts": ["1", "2", "4"], "fonte": FONTE_DISPENSA},
        "csts_sem_cbenef": sem_cbenef, "csts_sem_cbenef_literal": literal,
        "_pendente": "Conferir cada código no RCTE, Anexo IX (benefício, condições e vigência do dispositivo).",
        "codigos": codigos,
    }


# Auditoria A01: a tabela vale desde 01/01/2023 (IN 1.518/2022, art. 2º), mas a obrigação de preencher o cBenef
# vem do RCTE (art. 167-C § 13 e art. 167-S-E, XIII, acrescidos pelo Decreto 9.952/2021), com efeitos a partir de
# 01/07/2023 pelo Decreto 10.226/2023. A dispensa do Simples Nacional é o § 14 do art. 167-C (Decreto 10.086/2022),
# repetida no parágrafo único do art. 1º da IN 1.518/2022 (IN 1.523/2022).
INICIO_TABELA = "2023-01-01"
OBRIGATORIEDADE = {
    "inicio": "2023-07-01",
    "fonte": "RCTE (Decreto 4.852/1997), art. 167-C § 13 e art. 167-S-E, XIII (Decreto 9.952/2021); "
             "efeitos a partir de 01/07/2023 pelo Decreto 10.226/2023",
    "historico": [{"inicio": "2023-01-01", "fonte": "IN 1.518/2022-GSE, art. 2º (início da tabela, usado "
                   "até a auditoria A01 como data da obrigação)"}],
    "_pendente": "Conferir no texto oficial do Decreto 10.226/2023 (portal da SEFAZ GO bloqueado na coleta; "
                 "data obtida em fonte secundária, LegisWeb id=442787).",
}
FONTE_DISPENSA = ("RCTE, art. 167-C § 14 (Decreto 10.086/2022); IN 1.518/2022-GSE, art. 1º, parágrafo único "
                  "(IN 1.523/2022)")


def main(argv: list[str]) -> int:
    """Lê a transcrição e grava o catálogo; imprime contagens para o registro no CHECKPOINT."""
    entrada = Path(argv[0])
    saida = Path(argv[1]) if len(argv) > 1 else RAIZ / "cbenef-go-20261217.json"
    catalogo = importar(json.loads(entrada.read_text(encoding="utf-8")))
    saida.write_text(json.dumps(catalogo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    revogados = sum(1 for c in catalogo["codigos"].values() if c["revogado_em"])
    print(f"{len(catalogo['codigos'])} códigos, {revogados} revogados, sem cBenef: {catalogo['csts_sem_cbenef']}, "
          f"literal SEM CBENEF: {catalogo['csts_sem_cbenef_literal']} -> {saida.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
