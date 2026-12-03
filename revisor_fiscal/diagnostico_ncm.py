"""Diagnóstico do cadastro de produtos do Bluesoft: NCM possivelmente errado, GTIN inválido e duplicados.

Heurística de triagem, sem alcance legal: não prova que o NCM está errado nem define o NCM correto. A sugestão
vem do próprio cadastro da loja: palavras do nome do produto que aparecem quase sempre com o mesmo NCM em outros
produtos. NCMs que concentram parte grande do cadastro (valor padrão, como 6904.1000 "tijolos") ficam de fora
das referências e têm todos os seus produtos listados para revisão. A classificação final é do fiscal/contador.
O módulo só lê; não escreve no ERP.
"""
from collections import Counter, defaultdict
import csv
import io
import math
import re
import unicodedata

from .cest import CatalogoCEST
from .catalogo_erp import LIMITE_CONCENTRACAO_NCM, ProdutoERP
from .gtin import gtin_valido

# Palavras que descrevem embalagem, medida ou promoção e não o produto.
_IGNORAR = frozenset("""PROMOCAO PROMO TRADICIONAL UNID UNIDADE UNIDADES PACOTE CAIXA PCTE EMBALAGEM GRANDE PEQUENO MEDIO MINI SORTIDO
SORTIDOS BRANCO BRANCA PRETO PRETA AZUL VERDE VERMELHO AMARELO ROSA CINZA LITRO LITROS PECA PECAS COM SEM PARA TIPO KIT""".split())
MIN_APOIO = 5          # produtos de referência que sustentam a palavra
MIN_PUREZA = 0.7       # parcela dos produtos com a palavra que usa o NCM sugerido
MAX_SUSPEITOS = 5000


def _palavras(nome: str) -> set[str]:
    texto = unicodedata.normalize("NFD", nome.upper()).encode("ascii", "ignore").decode()
    return {p for p in re.findall(r"[A-Z]{4,}", texto) if p not in _IGNORAR}


def _nivel(atual: str, sugerido: str) -> str:
    """Até onde o NCM sugerido concorda com o atual: capítulo (2 dígitos), posição (4) ou só o subitem."""
    return "capitulo" if atual[:2] != sugerido[:2] else "posicao" if atual[:4] != sugerido[:4] else "subitem"


def diagnosticar(produtos: list[ProdutoERP], *, limite_concentracao: float = LIMITE_CONCENTRACAO_NCM,
                 catalogo_cest: CatalogoCEST | None = None, mantidos: set[tuple[str, str]] | None = None) -> dict:
    """Resumo, NCMs concentrados, produtos suspeitos com sugestão e problemas de GTIN do cadastro."""
    total = len(produtos)
    por_ncm = Counter(p.ncm for p in produtos)
    concentrados = {n for n, q in por_ncm.items() if total and q / total >= limite_concentracao}
    referencias = [p for p in produtos if p.ncm not in concentrados and p.nome]
    votos: dict[str, Counter] = defaultdict(Counter)
    exemplos: dict[tuple[str, str], list[str]] = defaultdict(list)
    for p in referencias:
        for palavra in _palavras(p.nome):
            votos[palavra][p.ncm] += 1
            if len(exemplos[(palavra, p.ncm)]) < 3:
                exemplos[(palavra, p.ncm)].append(p.nome)
    # Palavra presente em muitos produtos (ex.: marca da loja) não informa o NCM.
    teto = max(50, len(referencias) // 50)
    suspeitos = []
    for p in produtos:
        if not p.nome:
            continue
        candidatos: Counter = Counter()
        evidencias: dict[str, list[dict]] = defaultdict(list)
        for palavra in _palavras(p.nome):
            contagem = votos.get(palavra)
            if not contagem:
                continue
            apoio = sum(contagem.values())
            ncm, qtd = contagem.most_common(1)[0]
            if apoio < MIN_APOIO or apoio > teto or qtd / apoio < MIN_PUREZA:
                continue
            candidatos[ncm] += math.log(apoio) * (qtd / apoio)
            evidencias[ncm].append({"palavra": palavra, "apoio": apoio, "no_ncm_sugerido": qtd,
                                    "exemplos": exemplos[(palavra, ncm)]})
        concentrado = p.ncm in concentrados
        # O CEST do cadastro vem de tabela oficial (Convênio ICMS 142/18) e diz a que NCM o item pertence.
        if concentrado and catalogo_cest and p.cest in catalogo_cest.por_cest:
            prefixos = list(dict.fromkeys(f for r in catalogo_cest.por_cest[p.cest] for f in r.prefixos))
            suspeitos.append({"codigo": p.codigo, "nome": p.nome, "ncm_atual": p.ncm, "ncm_sugerido": prefixos[0],
                              "ncm_pelo_cest": prefixos[:5], "confianca": "pelo CEST", "nivel": _nivel(p.ncm, prefixos[0]),
                              "evidencia": [], "motivo": (f"NCM {p.ncm} é valor padrão do cadastro e o CEST {p.cest} do produto "
                                                          f"pertence ao NCM {', '.join(prefixos[:5])} no Convênio ICMS 142/18.")})
            continue
        if not candidatos:
            if concentrado:  # todo produto do NCM padrão vai para revisão, mesmo sem sugestão
                suspeitos.append({"codigo": p.codigo, "nome": p.nome, "ncm_atual": p.ncm, "ncm_sugerido": None,
                                  "confianca": "sem sugestão", "nivel": None, "evidencia": [],
                                  "motivo": f"NCM {p.ncm} concentra {por_ncm[p.ncm] / total:.0%} do cadastro (provável valor padrão)."})
            continue
        sugerido = candidatos.most_common(1)[0][0]
        if sugerido == p.ncm:
            continue
        confirmacoes = len(evidencias[sugerido])
        # Fora dos NCMs concentrados só entra o que duas palavras sustentam: reduz falso alarme.
        if not concentrado and confirmacoes < 2:
            continue
        suspeitos.append({
            "codigo": p.codigo, "nome": p.nome, "ncm_atual": p.ncm, "ncm_sugerido": sugerido,
            "confianca": "alta" if confirmacoes >= 2 else "média", "nivel": _nivel(p.ncm, sugerido),
            "motivo": (f"NCM {p.ncm} concentra {por_ncm[p.ncm] / total:.0%} do cadastro (provável valor padrão)."
                       if concentrado else "Outros produtos com as mesmas palavras do nome usam outro NCM."),
            "evidencia": sorted(evidencias[sugerido], key=lambda e: -e["apoio"])[:3],
        })
    # Capítulo diferente é o erro grosseiro (bala com NCM de plástico); só o subitem difere costuma ser variação legítima.
    ordem = {"capitulo": 0, "posicao": 1, "subitem": 2, None: 3}
    ranking = {"pelo CEST": -1, "alta": 0, "média": 1, "sem sugestão": 2}
    # O fiscal já disse que o NCM atual está certo: some da lista enquanto o NCM do produto for o decidido.
    mantidos = mantidos or set()
    ocultos = [s for s in suspeitos if (s["codigo"], s["ncm_atual"]) in mantidos]
    suspeitos = [s for s in suspeitos if (s["codigo"], s["ncm_atual"]) not in mantidos]
    suspeitos.sort(key=lambda s: (ordem[s["nivel"]], ranking[s["confianca"]], s["ncm_atual"], s["nome"]))
    sem_valido = [p for p in produtos if not gtin_valido(p.gtin)]
    por_gtin: dict[str, list[str]] = defaultdict(list)
    for p in produtos:
        if gtin_valido(p.gtin):
            por_gtin[p.gtin.zfill(14)].append(p.codigo)
    duplicados = [{"gtin": g, "produtos": c} for g, c in por_gtin.items() if len(c) > 1]
    return {
        "resumo": {"produtos": total, "ncm_concentrados": len(concentrados), "suspeitos": len(suspeitos),
                   "pelo_cest": sum(s["confianca"] == "pelo CEST" for s in suspeitos), "suspeitos_em_concentrados": sum(s["ncm_atual"] in concentrados for s in suspeitos),
                   "sem_nome": sum(not p.nome for p in produtos),
                   "mantidos_pelo_fiscal": len(ocultos), "capitulo_diferente": sum(s["nivel"] == "capitulo" for s in suspeitos), "sem_gtin_valido": len(sem_valido),
                   "gtin_duplicados": len(duplicados), "suspeitos_truncados": max(0, len(suspeitos) - MAX_SUSPEITOS)},
        "concentrados": [{"ncm": n, "produtos": por_ncm[n], "fracao": round(por_ncm[n] / total, 3),
                          "exemplos": [p.nome for p in produtos if p.ncm == n][:5]}
                         for n in sorted(concentrados, key=lambda n: -por_ncm[n])],
        "suspeitos": suspeitos[:MAX_SUSPEITOS],
        "gtin_duplicados": duplicados[:200],
        "limites": ("Triagem pelo próprio cadastro: palavras do nome que aparecem quase sempre com o mesmo NCM. Não prova erro "
                    "nem define o NCM correto; confirme a classificação com o contador antes de alterar o cadastro."),
    }


def para_csv(diagnostico: dict) -> str:
    """Planilha dos suspeitos para o fiscal revisar (separador ';', UTF-8 com BOM para abrir no Excel)."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["Código", "Produto", "NCM atual", "NCM sugerido", "Confiança", "Divergência", "Motivo", "Palavras e apoio no cadastro"])
    for s in diagnostico["suspeitos"]:
        apoio = "; ".join(f'{e["palavra"]}: {e["no_ncm_sugerido"]} de {e["apoio"]}' for e in s["evidencia"])
        escritor.writerow([s["codigo"], s["nome"], s["ncm_atual"], s["ncm_sugerido"], s["confianca"], s["nivel"] or "", s["motivo"], apoio])
    return "﻿" + saida.getvalue()
