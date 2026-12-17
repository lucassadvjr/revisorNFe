"""cBenef de Goiás (IN 1.518/2022-GSE), para notas de emitente goiano.

Fonte oficial: IN nº 1.518/2022-GSE, tabelas importadas por tools/importar_cbenef_go.py
(arquivo cbenef-go-20261217.json, consultado em 17/12/2026).
Pendente: conferir o dispositivo do RCTE (Anexo IX) de cada código; a coleta não trouxe
o RCTE integral nem o Anexo IX, então a regra confere só código, CST e vigência.
"""
import json
from datetime import date
from pathlib import Path

from .models import Item

ARQUIVO = Path(__file__).resolve().parents[1] / "cbenef-go-20261217.json"


def carregar(caminho: Path = ARQUIVO) -> dict:
    """Lê a tabela goiana normalizada pelo importador."""
    return json.loads(caminho.read_text(encoding="utf-8"))


def validar_cbenef_go(item: Item, emissao: date, crt: str | None, tabela: dict) -> list[str]:
    """Confere o cBenef de um item emitido em GO; devolve mensagens de erro."""
    if emissao < date.fromisoformat(tabela["inicio_tabela"]):
        return []
    codigo, cst = (item.cbenef or "").strip(), item.cst
    if not codigo:
        if cst and cst not in tabela["csts_sem_cbenef"] and cst not in tabela["csts_sem_cbenef_literal"] \
                and crt not in tabela["dispensa"]["crts"]:
            return [f"cBenef GO ausente para CST {cst} (IN 1.518/2022-GSE)."]
        return []
    if codigo.upper() == "SEM CBENEF":
        if cst in tabela["csts_sem_cbenef_literal"]:
            return []
        return [f"Literal SEM CBENEF não admitido para CST {cst} em GO (IN 1.518/2022-GSE)."]
    if not codigo.startswith("GO"):
        return [f"cBenef {codigo} de outra UF em nota de emitente goiano (IN 1.518/2022-GSE)."]
    dados = tabela["codigos"].get(codigo)
    if dados is None:
        return [f"cBenef {codigo} não consta da tabela goiana (IN 1.518/2022-GSE)."]
    erros = []
    if dados.get("inicio") and emissao < date.fromisoformat(dados["inicio"]):
        erros.append(f"cBenef {codigo} fora da vigência em {emissao:%d/%m/%Y}: início em {dados['inicio']}.")
    if dados.get("revogado_em") and emissao >= date.fromisoformat(dados["revogado_em"]):
        erros.append(f"cBenef {codigo} revogado desde {dados['revogado_em']} (IN 1.518/2022-GSE).")
    if cst and cst not in dados["csts"]:
        erros.append(f"cBenef {codigo} incompatível com CST {cst} na tabela goiana ({', '.join(dados['csts'])}).")
    return erros
