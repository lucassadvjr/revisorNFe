"""Recupera trechos de legislação no Qdrant para os itens de uma NF-e.

Filtro exato: UF de destino (ou norma nacional ``*``), vigência na data de emissão e mesmo modelo de
embeddings usado na ingestão. A similaridade só ordena o que passa no filtro. O resultado tem o formato de
``fontes_legais`` com ``origem: "rag"``: a IA só cita esses códigos e trata o trecho como referência
candidata; nenhuma regra determinística muda por causa dele.

Envio externo: a consulta leva apenas descrição, NCM, CEST e CFOP do item (sem CNPJ, chave ou valores).
Trabalho pendente: cópia local de reserva quando o Qdrant estiver fora (docs/rag-qdrant.md, etapa 6).
"""
from __future__ import annotations

from datetime import date

from ..models import Nota
from .ingestao import COLECAO_ALIAS
from .qdrant import QdrantIndisponivel

POR_ITEM = 4
NOTA_MINIMA = 0.55
# Escala de similaridade varia por modelo. nemotron-3.5-embed-1b (NVIDIA): trecho certo ~0,45 e relacionados
# 0,23–0,34 nos testes de 15/12/2026 (avaliação: pass@5 91,8%). Pendente: calibrar com o gabarito do contador.
# Calibrado em 2026-12-15 (avaliacao --calibrar 0.97, 294 perguntas cBenef): mantém 97% dos trechos certos
# do top 10, corta ~43% dos errados e mantém pass@5 em 90,5% (0,39 derrubava para 89,1%). Pendente: recalibrar com perguntas reais de notas.
NOTA_MINIMA_POR_MODELO = {"nvidia/": 0.37}


def nota_minima(modelo: str) -> float:
    """Similaridade mínima para aceitar um trecho, conforme o modelo de embeddings."""
    return next((nota for prefixo, nota in NOTA_MINIMA_POR_MODELO.items() if modelo.startswith(prefixo)), NOTA_MINIMA)
MAXIMO_FONTES = 20
LIMITE_RESUMO = 1200


def consulta_do_item(item) -> str:
    """Texto da consulta de um item: só dados de produto e operação."""
    partes = [item.descricao, f"NCM {item.ncm}"]
    if item.cest:
        partes.append(f"CEST {item.cest}")
    partes.append(f"CFOP {item.cfop}")
    return " | ".join(partes)


def filtro_da_rota(origem: str, destino: str, emissao: date, modelo: str) -> dict:
    """Filtro exato de rota, vigência, horizonte documentado e modelo.

    Pontos antigos sem UF emitente ou consulta continuam compatíveis.
    A data de consulta não é data de revogação. Fonte do formato de filtro:
    https://qdrant.tech/documentation/concepts/filtering/
    """
    dia = emissao.toordinal()
    return {"must": [
        {"key": "uf_destinatario", "match": {"any": [destino, "*"]}},
        {"should": [{"key": "uf_emitente", "match": {"any": [origem, "*"]}},
                    {"is_empty": {"key": "uf_emitente"}}]},
        {"key": "modelo_embeddings", "match": {"value": modelo}},
        {"key": "inicio_dia", "range": {"lte": dia}},
        {"key": "fim_dia", "range": {"gte": dia}},
        {"should": [{"key": "consultado_dia", "range": {"gte": dia}},
                    {"is_empty": {"key": "consultado_dia"}}]},
    ]}


def mesclar_origem(gerais: list[dict], da_origem: list[dict], limite: int) -> list[dict]:
    """Preserva o melhor global e reserva até duas posições a normas da origem.

    Não relaxa filtro ou score, nem altera a evidência fiscal. Se a origem
    não tiver achados, devolve o ranking global; não duplica códigos.
    """
    vistos = set()
    mesclados = []
    for ponto in [*gerais[:1], *da_origem[:2], *gerais[1:], *da_origem[2:]]:
        codigo = (ponto.get("payload") or {}).get("codigo")
        if isinstance(codigo, str) and codigo not in vistos:
            vistos.add(codigo)
            mesclados.append(ponto)
    return mesclados[:limite]


def buscar_com_reserva_origem(cliente, colecao: str, consultas: list[dict],
                               origens: list[str]) -> list[list[dict]]:
    """Agrupa buscas global e de origem GO no mesmo lote, sem novo embedding.

    O segundo filtro é mais restritivo, não substitui o primeiro. A reserva
    só opera para GO, estado com corpus de origem documentado nesta etapa.
    """
    fila = []
    pares = []
    for consulta, origem in zip(consultas, origens, strict=True):
        principal = len(fila)
        fila.append(consulta)
        secundaria = None
        if origem == "GO":
            secundaria = len(fila)
            fila.append({**consulta, "filter": {"must": [
                *consulta["filter"]["must"], {"key": "uf_emitente", "match": {"value": "GO"}}]}})
        pares.append((principal, secundaria, consulta.get("limit", POR_ITEM)))
    resultados = []
    for inicio in range(0, len(fila), 64):
        lote = fila[inicio:inicio + 64]
        pontos = cliente.buscar_lote(colecao, lote)
        if len(pontos) != len(lote):
            raise QdrantIndisponivel("Número de resultados de consulta incompatível.")
        resultados.extend(pontos)
    return [mesclar_origem(resultados[a], resultados[b], k) if b is not None else resultados[a]
            for a, b, k in pares]


class RecuperadorLegislacao:
    def __init__(self, cliente, vetorizador, colecao: str = COLECAO_ALIAS) -> None:
        self.cliente = cliente
        self.vetorizador = vetorizador
        self.colecao = colecao

    def buscar(self, nota: Nota, ja_presentes: set[str] = frozenset()) -> list[dict]:
        """Devolve fontes no formato de ``fontes_legais``; levanta QdrantIndisponivel/EmbeddingsIndisponiveis."""
        if not nota.itens or nota.emissao is None:
            return []
        consultas = [consulta_do_item(item) for item in nota.itens]
        unicas = list(dict.fromkeys(consultas))
        vetores = self.vetorizador.gerar(unicas, "RETRIEVAL_QUERY")
        if len(vetores) != len(unicas):
            raise QdrantIndisponivel("Número de vetores de consulta incompatível.")
        filtro = filtro_da_rota(nota.uf_emitente, nota.uf_destinatario, nota.emissao, self.vetorizador.modelo)
        resultados = buscar_com_reserva_origem(self.cliente, self.colecao, [
            {"query": vetor, "filter": filtro, "limit": POR_ITEM, "score_threshold": nota_minima(self.vetorizador.modelo)}
            for vetor in vetores], [nota.uf_emitente] * len(vetores))
        por_consulta = dict(zip(unicas, resultados, strict=True))
        fontes: dict[str, dict] = {}
        for item, consulta in zip(nota.itens, consultas, strict=True):
            for ponto in por_consulta[consulta]:
                p = ponto.get("payload") or {}
                codigo = p.get("codigo")
                if not isinstance(codigo, str) or codigo in ja_presentes:
                    continue
                fonte = fontes.get(codigo)
                if fonte is None:
                    fonte = fontes[codigo] = {
                        "codigo": codigo, "dispositivo": str(p.get("dispositivo", codigo)),
                        "url": str(p.get("url", "")), "inicio": p.get("inicio"), "fim": p.get("fim"),
                        "resumo": "Trecho recuperado por similaridade (confira se se aplica ao item): "
                                  + str(p.get("texto", ""))[:LIMITE_RESUMO],
                        "uf_destinatario": p.get("uf_destinatario"), "uf_emitente": p.get("uf_emitente", "*"),
                        "consultado_em": p.get("consultado_em"), "regra": p.get("regra"),
                        "geral": False, "origem": "rag", "itens": [], "similaridade": 0.0,
                    }
                if item.numero not in fonte["itens"]:
                    fonte["itens"].append(item.numero)
                fonte["similaridade"] = max(fonte["similaridade"], round(float(ponto.get("score", 0)), 3))
        melhores = sorted(fontes.values(), key=lambda f: -f["similaridade"])[:MAXIMO_FONTES]
        return sorted(melhores, key=lambda f: f["codigo"])


__all__ = ["RecuperadorLegislacao", "QdrantIndisponivel", "consulta_do_item"]
