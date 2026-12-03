"""Cadastro de produtos do Bluesoft ERP, lido do relatório "Relatório de Figura Fiscal" (Classificação Fiscal).

Fonte: PDF gerado pelo ERP em 02/12/2026 (colunas Código Interno, Produto, GTIN, NCM, EX, CEST, descrição do NCM).
O relatório NÃO traz a figura fiscal de cada produto; serve para localizar o produto da loja pelo GTIN do XML
e comparar NCM e CEST do fornecedor com o cadastro. Converta o PDF em texto com ``pdftotext -layout``.

Limites: só os itens com GTIN válido (dígito verificador, fora das faixas internas) são localizados; no
relatório lido, 54% dos produtos. O restante usa códigos internos no campo GTIN ou fica sem ele. A leitura do
layout é heurística: confira a contagem importada contra o total do ERP. O módulo não escreve no ERP.
"""
from collections import Counter
from dataclasses import dataclass
import re
import unicodedata

from .similaridade import similaridade, vetor_descricao
from .gtin import gtin_valido

# NCM presente em mais que esta fração do cadastro é apontado como concentração (heurística, não prova de erro).
LIMITE_CONCENTRACAO_NCM = 0.10


@dataclass(frozen=True)
class ProdutoERP:
    codigo: str
    gtin: str
    ncm: str
    cest: str = ""
    nome: str = ""


def importar_relatorio(texto: str) -> list[ProdutoERP]:
    """Extrai código, GTIN, NCM e CEST das linhas do relatório; nomes que quebram em várias linhas são ignorados."""
    produtos = []
    for linha in texto.splitlines():
        if not re.match(r"^\s{0,25}\d{1,8}\s", linha) or "Página" in linha or "Usuário" in linha:
            continue
        tokens = [t.strip() for t in re.split(r"\s{2,}", linha.strip()) if t.strip()]
        if not tokens or not tokens[0].isdigit():
            continue
        posicao = None
        for i, token in enumerate(tokens[1:], start=1):
            if re.fullmatch(r"\d{8}", token):
                posicao = i
                seguinte = tokens[i + 1] if i + 1 < len(tokens) else ""
                if not seguinte or re.fullmatch(r"\d{1,3}|\d{7}", seguinte) or not seguinte.isdigit():
                    break
        if posicao is None:
            continue
        gtin = next((m[1] for t in reversed(tokens[1:posicao]) if (m := re.search(r"(\d{4,14})$", t))), "")
        cest = next((t for t in tokens[posicao + 1:] if re.fullmatch(r"\d{7}", t)), "")
        produtos.append(ProdutoERP(tokens[0], gtin, tokens[posicao], cest))
    return produtos


def importar_tabela(texto: str) -> list[ProdutoERP]:
    """Lê uma tabela com cabeçalho separada por tabulação (cópia da grade ou planilha salva como texto)."""
    linhas = [linha.split("\t") for linha in texto.splitlines() if linha.strip()]
    if not linhas or len(linhas[0]) < 3:
        raise ValueError("Cole a tabela com cabeçalho, colunas separadas por tabulação.")
    nomes = [re.sub(r"[^a-z]", "", unicodedata.normalize("NFD", c).encode("ascii", "ignore").decode().casefold()) for c in linhas[0]]
    def coluna(*opcoes: str) -> int | None:
        return next((i for i, n in enumerate(nomes) if n in opcoes), None)
    codigo, gtin, ncm, cest = coluna("codigo", "codigointerno", "cod"), coluna("gtin", "ean"), coluna("ncm"), coluna("cest", "cestcodigo")
    nome = coluna("produto", "descricao", "nome")
    if None in (codigo, ncm) or gtin is None:
        raise ValueError("O cabeçalho precisa ter Código, GTIN e NCM (CEST é opcional).")
    pegar = lambda linha, i: linha[i].strip() if i is not None and i < len(linha) else ""
    return [ProdutoERP(pegar(l, codigo), re.sub(r"\D", "", pegar(l, gtin)), re.sub(r"\D", "", pegar(l, ncm)),
                       re.sub(r"\D", "", pegar(l, cest)), pegar(l, nome)) for l in linhas[1:] if pegar(l, codigo)]


def importar(texto: str) -> list[ProdutoERP]:
    """Aceita a tabela com cabeçalho ou o texto do PDF; falha se nada for reconhecido."""
    primeira = next((l for l in texto.splitlines() if l.strip()), "")
    produtos = importar_tabela(texto) if "\t" in primeira else importar_relatorio(texto)
    if not produtos:
        raise ValueError("Nenhum produto reconhecido no texto.")
    return produtos


class CatalogoERP:
    """Índice por GTIN válido. Só consulta; não altera o cadastro."""

    def __init__(self, produtos: list[ProdutoERP]) -> None:
        self.produtos = produtos
        self.total = len(produtos)
        self._por_gtin: dict[str, list[ProdutoERP]] = {}
        for p in produtos:
            if gtin_valido(p.gtin):
                self._por_gtin.setdefault(re.sub(r"\D", "", p.gtin).zfill(14), []).append(p)
        self.com_gtin_valido = sum(len(v) for v in self._por_gtin.values())
        contagem = Counter(p.ncm for p in produtos)
        self.ncm_concentrados = {ncm: n / self.total for ncm, n in contagem.items()
                                 if self.total and n / self.total >= LIMITE_CONCENTRACAO_NCM}

    def parecidos(self, descricao: str, *, limite: int = 3, minimo: float = 0.5) -> list[dict]:
        """Produtos do cadastro com nome parecido (cosseno de termos); pista para achar cadastro já existente.

        Só compara nomes: não prova que é o mesmo produto, e o nome do XML costuma ser mais longo que o do ERP.
        """
        if not hasattr(self, "_vetores"):
            self._vetores = [(p, vetor_descricao(p.nome)) for p in self.produtos if p.nome]
            self._postings: dict[str, list[int]] = {}
            for indice, (_, vetor) in enumerate(self._vetores):
                for termo in vetor:
                    self._postings.setdefault(termo, []).append(indice)
        alvo = vetor_descricao(descricao)
        # Só compara com produtos que dividem algum termo (índice invertido); termos em milhares de produtos não ajudam.
        candidatos = {i for termo in alvo if len(self._postings.get(termo, ())) <= 2000 for i in self._postings.get(termo, ())}
        pontuados = sorted(((similaridade(alvo, self._vetores[i][1]), self._vetores[i][0]) for i in candidatos),
                           key=lambda t: -t[0])[:limite]
        return [{"codigo": p.codigo, "nome": p.nome, "ncm": p.ncm, "cest": p.cest, "gtin": p.gtin, "similaridade": round(n, 2)}
                for n, p in pontuados if n >= minimo]

    def conferir_item(self, item: dict) -> dict:
        """Compara NCM e CEST do XML com o produto da loja localizado pelo GTIN comercial do item."""
        gtin = re.sub(r"\D", "", str(item.get("gtin") or ""))
        if not gtin_valido(gtin):
            return {"estado": "sem_gtin_valido",
                    "resumo": "O item não tem GTIN válido: localize o produto pelo código do fornecedor no ERP."}
        encontrados = self._por_gtin.get(gtin.zfill(14), [])
        if not encontrados:
            return {"estado": "nao_encontrado", "resumo": "GTIN não consta no cadastro de produtos ativos de SP."}
        if len(encontrados) > 1:
            return {"estado": "ambiguo", "resumo": "O GTIN consta em mais de um produto do cadastro.",
                    "produtos": [p.codigo for p in encontrados]}
        produto = encontrados[0]
        ncm_xml, cest_xml = str(item.get("ncm") or ""), str(item.get("cest") or "")
        ncm = {"xml": ncm_xml, "erp": produto.ncm, "igual": ncm_xml == produto.ncm}
        cest = {"xml": cest_xml, "erp": produto.cest,
                "igual": cest_xml == produto.cest, "faltando": "xml" if not cest_xml else "erp" if not produto.cest else None}
        observacoes = []
        if produto.ncm in self.ncm_concentrados:
            observacoes.append(f"O NCM {produto.ncm} concentra {self.ncm_concentrados[produto.ncm]:.0%} do cadastro: "
                               "pode ser um NCM genérico; confirme a classificação do produto.")
        divergente = not ncm["igual"] or (not cest["igual"] and cest["faltando"] is None)
        return {"estado": "divergente" if divergente else "compativel", "produto": produto.codigo, "ncm": ncm,
                "cest": cest, "observacoes": observacoes,
                "resumo": "NCM ou CEST do XML diferem do cadastro: confirme antes de lançar a entrada." if divergente
                else "NCM e CEST do XML coincidem com o cadastro."}
