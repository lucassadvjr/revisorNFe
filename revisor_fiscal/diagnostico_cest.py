"""Confere o CEST do cadastro de produtos do Bluesoft contra o recorte do Convênio ICMS 142/18 (CONFAZ).

Fonte: cest-confaz.json (extração local do Convênio ICMS 142/18; ver `snapshot_sha256` e a data da consulta no
próprio arquivo). Limites: o snapshot não traz vigência por registro, e a correspondência é pelo prefixo do NCM,
mas a obrigatoriedade do CEST depende também da descrição do item no anexo, que este módulo não avalia.
Por isso "pode exigir CEST" é apontamento de triagem e não conclusão. O módulo só lê; não altera o ERP.
"""
from collections import defaultdict
import csv
import io

from .catalogo_erp import ProdutoERP
from .cest import CatalogoCEST

MAX_CANDIDATOS = 5
MAX_GRUPOS = 300


def _ficha(p: ProdutoERP, catalogo: CatalogoCEST) -> dict:
    """Produto com CEST incompatível; os prefixos de NCM do CEST informado mostram o NCM que o Convênio esperaria."""
    prefixos = list(dict.fromkeys(f for r in catalogo.por_cest.get(p.cest, []) for f in r.prefixos))
    return {"codigo": p.codigo, "nome": p.nome, "ncm": p.ncm, "cest": p.cest, "ncm_do_cest": prefixos[:MAX_CANDIDATOS]}


def _correspondentes(catalogo: CatalogoCEST, ncm: str) -> list:
    return [r for r in catalogo.buscar(ncm, None) if ncm.startswith(r.prefixos)]


def conferir_cest_cadastro(produtos: list[ProdutoERP], catalogo: CatalogoCEST, *,
                           mantidos: dict[str, set[tuple[str, str]]] | None = None) -> dict:
    """Produtos sem CEST cujo NCM consta no Convênio 142/18, e CEST informado incompatível com o NCM."""
    mantidos = mantidos or {}
    sem_cest: dict[str, list[ProdutoERP]] = defaultdict(list)
    incompativeis, inexistentes = [], []
    ocultos = 0
    com_ncm = 0
    for p in produtos:
        if len(p.ncm) != 8 or not p.ncm.isdecimal():
            continue
        com_ncm += 1
        if p.cest:
            registros = catalogo.por_cest.get(p.cest)
            if (p.codigo, p.cest) in mantidos.get("cest", set()):
                ocultos += 1
            elif registros is None:
                inexistentes.append(p)
            elif not any(p.ncm.startswith(r.prefixos) for r in registros):
                incompativeis.append(p)
        elif _correspondentes(catalogo, p.ncm):
            sem_cest[p.ncm].append(p)
    grupos = []
    for ncm, lista in sem_cest.items():
        if (ncm, "") in mantidos.get("sem_cest", set()):
            ocultos += len(lista)
            continue
        registros = _correspondentes(catalogo, ncm)
        mais_longo = max(len(prefixo) for r in registros for prefixo in r.prefixos if ncm.startswith(prefixo))
        grupos.append({"ncm": ncm, "produtos": len(lista), "exemplos": [p.nome or p.codigo for p in lista[:3]],
                       "codigos": [p.codigo for p in lista],
                       "candidatos": [{"cest": r.rotulo, "descricao": r.descricao}
                                      for r in {r.rotulo: r for r in registros}.values()][:MAX_CANDIDATOS],
                       "prefixo_mais_longo": mais_longo})
    # Prefixo longo (NCM inteiro ou 6 dígitos) é correspondência forte; só 4 dígitos é ampla.
    grupos.sort(key=lambda g: (-g["prefixo_mais_longo"], -g["produtos"]))
    return {
        "resumo": {"produtos_com_ncm": com_ncm, "sem_cest_que_pode_exigir": sum(g["produtos"] for g in grupos),
                   "ncms_sem_cest": len(grupos), "cest_incompativel_com_ncm": len(incompativeis),
                   "cest_inexistente_no_snapshot": len(inexistentes),
                   "mantidos_pelo_fiscal": ocultos},
        "sem_cest": grupos[:MAX_GRUPOS],
        "cest_incompativel": [_ficha(p, catalogo) for p in incompativeis[:500]],
        "cest_inexistente": [{"codigo": p.codigo, "nome": p.nome, "ncm": p.ncm, "cest": p.cest} for p in inexistentes[:500]],
        "fonte": {"url": catalogo.fonte, "consulta": catalogo.consulta, "snapshot_sha256": catalogo.snapshot_sha256},
        "limites": ("O Convênio ICMS 142/18 associa o CEST ao NCM e à descrição do item no anexo; aqui só o prefixo do NCM é "
                    "comparado e o snapshot não traz vigência por registro. Confira a descrição no anexo e a data da operação "
                    "antes de preencher ou trocar o CEST."),
    }


def para_csv(diagnostico: dict) -> str:
    """Planilha para o fiscal (separador ';', UTF-8 com BOM)."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["Situação", "NCM", "Produtos", "Exemplos / códigos", "CEST informado", "Candidatos no Convênio 142/18 / NCM esperado para o CEST"])
    for g in diagnostico["sem_cest"]:
        escritor.writerow(["Sem CEST", g["ncm"], g["produtos"], " | ".join(g["exemplos"]), "", " | ".join(f'{c["cest"]} {c["descricao"]}'.strip() for c in g["candidatos"])])
    for rotulo, chave in (("CEST incompatível com o NCM", "cest_incompativel"), ("CEST inexistente no snapshot", "cest_inexistente")):
        for p in diagnostico[chave]:
            escritor.writerow([rotulo, p["ncm"], 1, f'{p["codigo"]} {p["nome"]}', p["cest"],
                               ("NCM que o Convênio associa a esse CEST: " + ", ".join(p["ncm_do_cest"])) if p.get("ncm_do_cest") else ""])
    return "﻿" + saida.getvalue()
