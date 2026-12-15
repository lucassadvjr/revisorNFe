"""Recupera trechos de legislação no Qdrant para os itens de uma NF-e.

Filtro exato: UF de destino (ou norma nacional ``*``), vigência na data de emissão e mesmo modelo de
embeddings usado na ingestão. A similaridade só ordena o que passa no filtro. O resultado tem o formato de
``fontes_legais`` com ``origem: "rag"``: a IA só cita esses códigos e trata o trecho como referência
candidata; nenhuma regra determinística muda por causa dele.

Envio externo: a consulta leva apenas descrição, NCM, CEST e CFOP do item (sem CNPJ, chave ou valores).
Trabalho pendente: cópia local de reserva quando o Qdrant estiver fora (docs/rag-qdrant.md, etapa 6).
"""
from __future__ import annotations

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


class RecuperadorLegislacao:
    def __init__(self, cliente, vetorizador, colecao: str = COLECAO_ALIAS) -> None:
        self.cliente = cliente
        self.vetorizador = vetorizador
        self.colecao = colecao

    def buscar(self, nota: Nota, ja_presentes: set[str] = frozenset()) -> list[dict]:
        """Devolve fontes no formato de ``fontes_legais``; levanta QdrantIndisponivel/EmbeddingsIndisponiveis."""
        if not nota.itens or nota.emissao is None:
            return []
        vetores = self.vetorizador.gerar([consulta_do_item(i) for i in nota.itens], "RETRIEVAL_QUERY")
        dia = nota.emissao.toordinal()
        filtro = {"must": [
            {"key": "uf_destinatario", "match": {"any": [nota.uf_destinatario, "*"]}},
            {"key": "modelo_embeddings", "match": {"value": self.vetorizador.modelo}},
            {"key": "inicio_dia", "range": {"lte": dia}},
            {"key": "fim_dia", "range": {"gte": dia}},
        ]}
        resultados = self.cliente.buscar_lote(self.colecao, [
            {"query": vetor, "filter": filtro, "limit": POR_ITEM, "score_threshold": nota_minima(self.vetorizador.modelo)}
            for vetor in vetores])
        fontes: dict[str, dict] = {}
        for item, pontos in zip(nota.itens, resultados):
            for ponto in pontos:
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
                        "uf_destinatario": p.get("uf_destinatario"), "regra": p.get("regra"),
                        "geral": False, "origem": "rag", "itens": [], "similaridade": 0.0,
                    }
                if item.numero not in fonte["itens"]:
                    fonte["itens"].append(item.numero)
                fonte["similaridade"] = max(fonte["similaridade"], round(float(ponto.get("score", 0)), 3))
        melhores = sorted(fontes.values(), key=lambda f: -f["similaridade"])[:MAXIMO_FONTES]
        return sorted(melhores, key=lambda f: f["codigo"])


__all__ = ["RecuperadorLegislacao", "QdrantIndisponivel", "consulta_do_item"]
