"""Converte o PDF "Relatório de Figura Fiscal" do Bluesoft em tabela TSV (Código, Produto, GTIN, NCM, CEST).

Usa as coordenadas das palavras (``pdftotext -bbox``, do pacote poppler), porque o nome do produto quebra em
várias linhas ao redor da linha do código. Cada palavra vai para a linha de código mais próxima na vertical.
Também grava a descrição do NCM que o ERP mostra (uma por NCM). Ferramenta de linha de comando, não faz parte do painel.

Uso: python tools/extrair_catalogo_relatorio.py Relatorio.pdf catalogo.tsv
"""
from collections import Counter
from pathlib import Path
import html
import re
import subprocess
import sys

# Limites horizontais das colunas, em pontos do PDF (layout observado em 02/12/2026; confira se o relatório mudar).
COLUNAS = {"codigo": (0, 100), "produto": (100, 229), "gtin": (229, 326), "ncm": (326, 422),
           "cest": (518, 615), "ncm_descricao": (711, 2000)}
PALAVRA = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+" yMax="[\d.]+">(.*?)</word>')


def coluna(x: float) -> str | None:
    return next((nome for nome, (a, b) in COLUNAS.items() if a <= x < b), None)


def extrair(pdf: Path) -> tuple[list[dict], dict[str, str]]:
    bruto = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], check=True, capture_output=True).stdout.decode("utf-8")
    produtos, descricoes = [], {}
    for pagina in bruto.split("<page ")[1:]:
        todas = [(float(x), float(y), html.unescape(t)) for x, y, t in PALAVRA.findall(pagina)]
        # A tabela começa logo abaixo do cabeçalho "Codigo Interno" (a primeira página tem os filtros antes dele).
        cabecalho = next((y for x, y, t in todas if t == "Codigo" and coluna(x) == "codigo"), None)
        if cabecalho is None:
            continue
        palavras = [p for p in todas if p[1] > cabecalho + 4]
        ancoras = sorted({round(y, 1): t for x, y, t in palavras if coluna(x) == "codigo" and t.isdigit()}.items())
        if not ancoras:
            continue
        linhas = [{"y": y, "codigo": t, "produto": [], "gtin": [], "ncm": [], "cest": [], "ncm_descricao": []} for y, t in ancoras]
        for x, y, t in sorted(palavras, key=lambda p: (p[1], p[0])):
            campo = coluna(x)
            if campo and campo != "codigo":
                min(linhas, key=lambda l: abs(l["y"] - y))[campo].append((y, x, t))
        for l in linhas:
            texto = {c: " ".join(t for _, _, t in sorted(l[c])) for c in ("produto", "gtin", "ncm", "cest", "ncm_descricao")}
            ncm = re.sub(r"\D", "", texto["ncm"])
            produtos.append({"codigo": l["codigo"], "produto": texto["produto"], "gtin": re.sub(r"\D", "", texto["gtin"]),
                             "ncm": ncm, "cest": re.sub(r"\D", "", texto["cest"])[:7]})
            if len(ncm) == 8 and texto["ncm_descricao"]:
                descricoes.setdefault(ncm, texto["ncm_descricao"])
    return produtos, descricoes


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    produtos, descricoes = extrair(Path(sys.argv[1]))
    destino = Path(sys.argv[2])
    destino.write_text("Código\tProduto\tGTIN\tNCM\tCEST\n" + "".join(
        f"{p['codigo']}\t{p['produto']}\t{p['gtin']}\t{p['ncm']}\t{p['cest']}\n" for p in produtos), encoding="utf-8")
    destino.with_suffix(".ncm.tsv").write_text("NCM\tDescrição\n" + "".join(f"{n}\t{d}\n" for n, d in sorted(descricoes.items())), encoding="utf-8")
    sem_ncm = sum(len(p["ncm"]) != 8 for p in produtos)
    print(f"{len(produtos)} produtos; {len(descricoes)} NCMs com descrição; {sem_ncm} sem NCM de 8 dígitos")


if __name__ == "__main__":
    main()
