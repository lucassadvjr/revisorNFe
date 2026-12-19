"""Recupera trechos de legislação no Qdrant para os itens de uma NF-e.

Filtro exato: UF de destino (ou norma nacional ``*``), vigência na data de emissão e mesmo modelo de
embeddings usado na ingestão. A similaridade só ordena o que passa no filtro. O resultado tem o formato de
``fontes_legais`` com ``origem: "rag"``: a IA só cita esses códigos e trata o trecho como referência
candidata; nenhuma regra determinística muda por causa dele.

Envio externo: descrição, NCM, CEST, CFOP, CST/CSOSN e cBenef válidos no formato (sem CNPJ, chave ou valores).
Trabalho pendente: cópia local de reserva quando o Qdrant estiver fora (docs/rag-qdrant.md, etapa 6).
"""
from __future__ import annotations

import re
from datetime import date

from .vigencia import classificar_vigencia
from ..models import Nota
from .ingestao import COLECAO_ALIAS, normalizar_cbenef_literal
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
    if isinstance(item.cst, str) and re.fullmatch(r"[0-9]{2}", item.cst):
        partes.append(f"CST {item.cst}")
    if isinstance(item.csosn, str) and re.fullmatch(r"[0-9]{3}", item.csosn):
        partes.append(f"CSOSN {item.csosn}")
    if codigo := normalizar_cbenef_literal(item.cbenef):
        partes.append(f"cBenef {codigo}")
    return " | ".join(partes)


def filtro_da_rota(origem: str, destino: str, emissao: date, modelo: str) -> dict:
    """Filtro exato de rota, vigência, horizonte documentado e modelo.

    Pontos antigos sem UF emitente ou consulta continuam compatíveis.
    A data de consulta não é data de revogação. Fonte do formato de filtro:
    https://qdrant.tech/documentation/concepts/filtering/
    """
    dia = emissao.toordinal()
    # A02: recortes consolidados legados sem data própria de versão.
    # https://www.al.sp.gov.br/repositorio/legislacao/decreto/2026/decreto-70667-03.06.2026.html
    # https://www.al.sp.gov.br/repositorio/legislacao/decreto/2025/decreto-69292-03.01.2025.html
    excluir = []
    if emissao < date(2026, 6, 3):
        excluir.append("RICMS-SP-art391")
    if not date(2025, 1, 1) <= emissao <= date(2026, 12, 31):
        excluir.append("RICMS-SP-AnexoII-art39-p2")
    # Dentro de must para também valer nas buscas por origem e código literal.
    limites = [{"must_not": [{"key": "codigo", "match": {"any": excluir}}]}] if excluir else []
    return {"must": [
        *limites,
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


def mesclar_codigo_literal(semanticos: list[dict], literais: list[dict], codigo: str, limite: int) -> list[dict]:
    """Reserva uma referência com menção literal, sem chamá-la de prova de benefício."""
    literal = next((p for p in literais
                    if codigo in (p.get("payload") or {}).get("codigos_cbenef", [])
                    and isinstance((p.get("payload") or {}).get("codigo"), str)), None)
    if literal is None:
        return semanticos[:limite]
    identificador = literal["payload"]["codigo"]
    return ([{**literal, "criterio_busca": "cbenef_literal"}] + [
        p for p in semanticos if (p.get("payload") or {}).get("codigo") != identificador])[:limite]


def buscar_com_reserva_origem(cliente, colecao: str, consultas: list[dict],
                               origens: list[str], codigos_cbenef: list[str | None] | None = None) -> list[list[dict]]:
    """Agrupa ranking global, origem GO e menção literal de cBenef no mesmo lote.

    O vetor e filtros de vigência, rota e modelo são os mesmos. A busca
    literal não exige corte de similaridade: a ocorrência exata só indica
    referência candidata, não enquadramento nem autorização do código.
    Fonte do match em listas: https://qdrant.tech/documentation/filtering/.
    """
    fila = []
    pares = []
    codigos = codigos_cbenef if codigos_cbenef is not None else [None] * len(consultas)
    for consulta, origem, codigo in zip(consultas, origens, codigos, strict=True):
        principal = len(fila)
        fila.append(consulta)
        secundaria = None
        if origem == "GO":
            secundaria = len(fila)
            fila.append({**consulta, "filter": {"must": [
                *consulta["filter"]["must"], {"key": "uf_emitente", "match": {"value": "GO"}}]}})
        exata = None
        codigo = normalizar_cbenef_literal(codigo)
        if codigo:
            exata = len(fila)
            literal = {**consulta, "filter": {"must": [
                *consulta["filter"]["must"], {"key": "codigos_cbenef", "match": {"value": codigo}}]},
                "limit": 1}
            literal.pop("score_threshold", None)
            fila.append(literal)
        pares.append((principal, secundaria, exata, codigo, consulta.get("limit", POR_ITEM)))
    resultados = []
    for inicio in range(0, len(fila), 64):
        lote = fila[inicio:inicio + 64]
        pontos = cliente.buscar_lote(colecao, lote)
        if len(pontos) != len(lote):
            raise QdrantIndisponivel("Número de resultados de consulta incompatível.")
        resultados.extend(pontos)
    saida = []
    for a, b, exata, codigo, k in pares:
        ranking = mesclar_origem(resultados[a], resultados[b], k) if b is not None else resultados[a]
        if exata is not None and codigo:
            ranking = mesclar_codigo_literal(ranking, resultados[exata], codigo, k)
        saida.append(ranking)
    return saida


def selecionar_fontes(fontes: list[dict], limite: int = MAXIMO_FONTES) -> list[dict]:
    """Maximiza cobertura marginal de itens sob o teto, sem inventar fontes.

    Só considera referências já recuperadas. Desempata por similaridade e
    código estável; depois de cobrir os itens elegíveis, preenche por score.
    É seleção gulosa, não garantia de cobertura ótima nem prova fiscal.
    """
    restantes = [(fonte, set(fonte["itens"])) for fonte in fontes]
    descobertos = set().union(*(itens for _, itens in restantes))
    escolhidas = []
    while restantes and len(escolhidas) < limite:
        indice = min(range(len(restantes)), key=lambda i: (
            -len(restantes[i][1] & descobertos), -restantes[i][0]["similaridade"], restantes[i][0]["codigo"]))
        fonte, itens = restantes.pop(indice)
        descobertos.difference_update(itens)
        escolhidas.append(fonte)
    return escolhidas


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
        # A chave inclui o campo cBenef real: não autorizar busca literal a partir da descrição.
        chaves = [(texto, normalizar_cbenef_literal(item.cbenef))
                  for item, texto in zip(nota.itens, consultas, strict=True)]
        unicas = list(dict.fromkeys(chaves))
        textos = list(dict.fromkeys(texto for texto, _ in unicas))
        vetores = self.vetorizador.gerar(textos, "RETRIEVAL_QUERY")
        if len(vetores) != len(textos):
            raise QdrantIndisponivel("Número de vetores de consulta incompatível.")
        filtro = filtro_da_rota(nota.uf_emitente, nota.uf_destinatario, nota.emissao, self.vetorizador.modelo)
        por_texto = dict(zip(textos, vetores, strict=True))
        resultados = buscar_com_reserva_origem(self.cliente, self.colecao, [
            {"query": por_texto[texto], "filter": filtro, "limit": POR_ITEM, "score_threshold": nota_minima(self.vetorizador.modelo)}
            for texto, _ in unicas], [nota.uf_emitente] * len(unicas), [codigo for _, codigo in unicas])
        por_consulta = dict(zip(unicas, resultados, strict=True))
        fontes: dict[str, dict] = {}
        for item, consulta in zip(nota.itens, chaves, strict=True):
            for ponto in por_consulta[consulta]:
                p = ponto.get("payload") or {}
                codigo = p.get("codigo")
                if not isinstance(codigo, str) or codigo in ja_presentes:
                    continue
                # A02: o filtro do Qdrant confere a norma; aqui se confere a redação do trecho na emissão.
                estado_vigencia, motivo_vigencia = classificar_vigencia(p, nota.emissao)
                if estado_vigencia == "fora":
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
                if ponto.get("criterio_busca") == "cbenef_literal":
                    fonte["resumo"] = ("Trecho recuperado por menção literal do cBenef (não comprova aplicabilidade): "
                                       + str(p.get("texto", ""))[:LIMITE_RESUMO])
                if estado_vigencia == "nao_comprovada" and "aviso_vigencia" not in fonte:
                    fonte["aviso_vigencia"] = motivo_vigencia
                    fonte["resumo"] = f"{motivo_vigencia} {fonte['resumo']}"
                if item.numero not in fonte["itens"]:
                    fonte["itens"].append(item.numero)
                fonte["similaridade"] = max(fonte["similaridade"], round(float(ponto.get("score", 0)), 3))
        melhores = selecionar_fontes(list(fontes.values()), MAXIMO_FONTES)
        return sorted(melhores, key=lambda f: f["codigo"])


__all__ = ["RecuperadorLegislacao", "QdrantIndisponivel", "consulta_do_item"]
