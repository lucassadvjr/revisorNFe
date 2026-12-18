"""Gera anexo-ix-go-AAAAMMDD.json: cBenef goianos cujo inciso do RCTE Anexo IX se restringe à saída interna.

Uso: python -m tools.importar_anexo_ix_go <anexo-ix-dispositivos.json> [saida] [--fechado anexo-ix-fechado.json]
Entrada: coleta complementar GO de 17/12/2026 (texto vigente por inciso, extraído do HTML oficial
https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_09_Beneficio_Fiscal.htm).
Critério conservador: o inciso começa por "saída/operação/prestação interna" e o texto não menciona
"interestadual". Com --fechado (coleta de fechamento de 18/12/2026) entram também os incisos com
interestadual=NÃO e status CONFIRMADO, e sai o que o fechamento marcar com interestadual VERIFICAR ou SIM.
Pendente: validação jurídica linha a linha dos incisos ainda VERIFICAR.
"""
import json
import re
import sys
from pathlib import Path

INTERNA = re.compile(r"^[IVXLCl]+(?:-[A-Z])?\s*-\s*(?:a |o |as |os |na |nas |no |em )?"
                     r"(?:sa[ií]da|opera[cç][aã]o|fornecimento|presta[cç][aã]o)s? intern", re.I)


def importar(dispositivos: list[dict]) -> dict:
    """Seleciona os códigos cBenef de incisos restritos a operação interna."""
    codigos = {}
    for d in dispositivos:
        texto = (d.get("texto_vigente") or "").strip()
        if not INTERNA.search(texto) or re.search("interestadu", texto, re.I):
            continue
        for ref in d.get("cbenef", []):
            codigos[ref["cbenef"]] = {
                "dispositivo": f"RCTE Anexo IX, art. {d['artigo']}º, inciso {d['inciso']}",
                "somente_interna": True, "status_coleta": d.get("status"), "trecho": texto[:200],
            }
    return codigos


def aplicar_fechamento(codigos: dict, dispositivos: list[dict]) -> dict:
    """Ajusta a seleção textual pelo parecer da coleta de fechamento (campo interestadual por inciso)."""
    resultado = dict(codigos)
    for d in dispositivos:
        for ref in d.get("cbenef", []):
            cod = ref["cbenef"]
            if d.get("interestadual") in ("VERIFICAR", "SIM"):
                resultado.pop(cod, None)
            elif d.get("interestadual") == "NÃO" and d.get("status") == "CONFIRMADO":
                resultado.setdefault(cod, {
                    "dispositivo": f"RCTE Anexo IX, art. {d['artigo']}º, inciso {d['inciso']}",
                    "somente_interna": True, "status_coleta": "CONFIRMADO (fechamento)",
                    "trecho": (d.get("texto_vigente") or "").strip()[:200],
                })
    return resultado


def main(argv: list[str]) -> None:
    """Lê a coleta e grava o JSON consumido por revisor_fiscal.cbenef_go.carregar_anexo_ix."""
    fechado = None
    if "--fechado" in argv:
        i = argv.index("--fechado")
        fechado = json.loads(Path(argv[i + 1]).read_text(encoding="utf-8"))
        argv = argv[:i] + argv[i + 2:]
    entrada = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    saida = Path(argv[1]) if len(argv) > 1 else Path("anexo-ix-go-20261217.json")
    dados = {"fonte": entrada["fonte_url"], "consultado_em": entrada["consultado_em"],
             "criterio": "inciso iniciado por saída/operação/prestação interna, sem menção a interestadual",
             "codigos": importar(entrada["dispositivos"])}
    if fechado:
        dados["codigos"] = aplicar_fechamento(dados["codigos"], fechado["dispositivos"])
        dados["criterio"] += "; ajustado pelo fechamento de 18/12/2026 (interestadual NÃO confirmado entra; VERIFICAR/SIM sai)"
    saida.write_text(json.dumps(dados, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(dados['codigos'])} códigos restritos à operação interna")


if __name__ == "__main__":
    main(sys.argv[1:])
