"""Gera ``cclasstrib-oficial.json`` a partir do banco da calculadora oficial da reforma (Receita Federal/Serpro).

Uso: monte o SQLite com as migrações de ``flyway/sql`` do repositório público
https://github.com/ReceitaFederal/calculadora-rtc-regime-regular (beforeMigrate, B0001, V0002 em diante e
afterMigrate, nessa ordem) e rode ``python tools/importar_cclasstrib.py banco.sqlite3 <commit>``.
Só entram as situações de IBS/CBS (SITUACAO_TRIBUTARIA 1 a 18); as de 19 em diante são do Imposto Seletivo,
que reutiliza os mesmos códigos com outro significado.
Pendente: ajustes, redutores e apropriação de crédito, que não são usados na conferência documental.
"""
import json
from pathlib import Path
import sqlite3
import sys

TRIBUTOS = {2: "CBS", 3: "IBSUF", 4: "IBSMun"}
DESTINO = Path(__file__).resolve().parents[1] / "cclasstrib-oficial.json"


def exportar(banco: str, commit: str) -> dict:
    """Uma entrada por classificação de IBS/CBS, com vigência e reduções por tributo."""
    db = sqlite3.connect(banco)
    classes = []
    for cltr_id, cst, codigo, descricao, tipo, inicio, fim in db.execute(
            "select c.CLTR_ID, s.SITR_CD, c.CLTR_CD, c.CLTR_DESCRICAO, c.CLTR_TIPO_ALIQUOTA, c.CLTR_INICIO_VIGENCIA, "
            "c.CLTR_FIM_VIGENCIA from CLASSIFICACAO_TRIBUTARIA c join SITUACAO_TRIBUTARIA s on s.SITR_ID = c.CLTR_SITR_ID "
            "where s.SITR_ID <= 18 order by c.CLTR_CD, c.CLTR_INICIO_VIGENCIA"):
        reducoes = [{"tributo": TRIBUTOS[t], "percentual": f"{valor:g}", "inicio": i, "fim": f}
                    for t, valor, i, f in db.execute(
                        "select PERE_TBTO_ID, PERE_VALOR, PERE_INICIO_VIGENCIA, PERE_FIM_VIGENCIA from PERCENTUAL_REDUCAO "
                        "where PERE_CLTR_ID = ? order by PERE_TBTO_ID, PERE_INICIO_VIGENCIA", (cltr_id,)) if t in TRIBUTOS]
        classes.append({"cst": cst, "cclasstrib": codigo, "descricao": descricao, "tipo_aliquota": tipo,
                        "inicio": inicio, "fim": fim, "reducoes": reducoes})
    return {"_fonte": "Calculadora oficial do IBS/CBS (Receita Federal/Serpro), tabela CLASSIFICACAO_TRIBUTARIA "
                      "e PERCENTUAL_REDUCAO; espelha a tabela de cClassTrib do Portal da NF-e (dfe-portal.svrs.rs.gov.br).",
            "fonte": f"https://github.com/ReceitaFederal/calculadora-rtc-regime-regular/tree/{commit}/flyway/sql",
            "_pendente": "Conferir contra a publicação do Portal da NF-e a cada atualização da tabela.",
            "classes": classes}


if __name__ == "__main__":
    dados = exportar(sys.argv[1], sys.argv[2])
    DESTINO.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(dados["classes"]), "classificações")
