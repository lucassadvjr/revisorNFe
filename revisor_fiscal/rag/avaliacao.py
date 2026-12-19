"""Avaliação da busca do RAG de legislação (definição em .claude/evals/rag-legislacao.md).

Conjunto ``cbenef``: a pergunta é a descrição oficial de cada cBenef e a resposta esperada é o artigo que a própria
Tabela cBenef SP indica, quando esse artigo está no corpus. O grader é determinístico: acerto quando o trecho
esperado (ou uma de suas partes ``-pN``) aparece entre os k primeiros. Métricas: pass@1, pass@k e MRR@k.

Limite conhecido: a descrição do cBenef costuma repetir o título do artigo, então o conjunto mede um teto; a busca a
partir da descrição de um item de NF-e é mais difícil e ainda não tem conjunto próprio (pendente: perguntas
anotadas com o contador).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import unicodedata
from collections.abc import Callable, Sequence
from datetime import date, datetime, timezone
from pathlib import Path

from ..embeddings import cosseno_denso
from .ingestao import COLECAO_ALIAS, ler_corpus, texto_para_vetor, codigos_cbenef_mencionados
from .vincular_cbenef import artigo_do_dispositivo

Buscador = Callable[[list[str]], list[list[str]]]
_PALAVRAS_VAZIAS = frozenset("a o e as os de da do das dos em na no nas nos para por com ou que ao aos se um uma".split())


def conjunto_cbenef(codigos: dict[str, dict], trechos) -> list[dict]:
    """Perguntas (descrição do cBenef) com o artigo esperado, só quando ele está no corpus."""
    disponiveis = {t.codigo.rsplit("-p", 1)[0] if re.search(r"-p\d+$", t.codigo) else t.codigo for t in trechos}
    perguntas = []
    for codigo, dados in sorted(codigos.items()):
        esperado = artigo_do_dispositivo(dados.get("dispositivo", ""))
        if esperado in disponiveis:
            perguntas.append({"id": codigo, "pergunta": dados["descricao_abreviada"], "esperado": esperado,
                              "origem": "cbenef"})
    return perguntas


def _acertou(obtido: str, esperado: str) -> bool:
    return obtido == esperado or re.fullmatch(re.escape(esperado) + r"-p\d+", obtido) is not None


def avaliar(perguntas: Sequence[dict], buscar: Buscador, k: int = 5) -> dict:
    """Aplica o grader a todas as perguntas e devolve métricas e falhas."""
    if not perguntas:
        raise ValueError("Conjunto de avaliação vazio.")
    resultados = buscar([p["pergunta"] for p in perguntas])
    if len(resultados) != len(perguntas):
        raise ValueError("Número de resultados diferente do conjunto de avaliação.")
    no_topo = nos_k = 0
    reciproco = 0.0
    falhas = []
    for pergunta, obtidos in zip(perguntas, resultados):
        obtidos = list(obtidos)[:k]
        posicao = next((i for i, o in enumerate(obtidos, 1) if _acertou(o, pergunta["esperado"])), None)
        if posicao is None:
            falhas.append({**pergunta, "obtidos": obtidos})
            continue
        nos_k += 1
        no_topo += posicao == 1
        reciproco += 1 / posicao
    total = len(perguntas)
    return {"total": total, "pass@1": no_topo / total, f"pass@{k}": nos_k / total, f"mrr@{k}": reciproco / total,
            "falhas": falhas}


class VetorizadorLexical:
    """Linha de base sem rede: saco de palavras (sem acento e sem palavras vazias) com hashing e norma 1."""

    modelo = "lexical-hash"

    def __init__(self, dimensao: int = 2048) -> None:
        self.dimensao = dimensao

    def gerar(self, textos: Sequence[str], tarefa: str = "") -> list[list[float]]:
        """Vetores determinísticos, um por texto."""
        vetores = []
        for texto in textos:
            texto = unicodedata.normalize("NFKD", texto.casefold())
            texto = "".join(c for c in texto if not unicodedata.combining(c))
            vetor = [0.0] * self.dimensao
            for termo in re.findall(r"[a-z0-9]+", texto):
                if termo not in _PALAVRAS_VAZIAS and len(termo) > 1:
                    indice = int.from_bytes(hashlib.blake2b(termo.encode(), digest_size=8).digest(), "big")
                    vetor[indice % self.dimensao] += 1.0
            norma = math.sqrt(sum(x * x for x in vetor))
            vetores.append([x / norma for x in vetor] if norma else vetor)
        return vetores


def buscador_local(trechos, vetorizador, limite: int = 10) -> Buscador:
    """Busca por força bruta sobre o corpus vetorizado na hora (não precisa de Qdrant)."""
    trechos = list(trechos)
    vetores = vetorizador.gerar([texto_para_vetor(t) for t in trechos], "RETRIEVAL_DOCUMENT")

    def buscar(perguntas: list[str]) -> list[list[str]]:
        respostas = []
        for consulta in vetorizador.gerar(perguntas, "RETRIEVAL_QUERY"):
            ordem = sorted(range(len(trechos)), key=lambda i: -cosseno_denso(consulta, vetores[i]))
            respostas.append([trechos[i].codigo for i in ordem[:limite]])
        return respostas
    return buscar


_PADRAO = object()


def buscador_qdrant(cliente, vetorizador, colecao: str = COLECAO_ALIAS, limite: int = 10,
                    minimo: float | None | object = _PADRAO) -> Buscador:
    """Busca no índice publicado, restrita ao modelo de embeddings usado na ingestão.

    Por padrão aplica a mesma nota mínima do recuperador em produção; ``minimo=None`` desliga o corte.
    """
    if minimo is _PADRAO:
        from .recuperador import nota_minima
        minimo = nota_minima(vetorizador.modelo)
    def buscar(perguntas: list[str]) -> list[list[str]]:
        filtro = {"must": [{"key": "modelo_embeddings", "match": {"value": vetorizador.modelo}}]}
        consultas = [{"query": v, "filter": filtro, "limit": limite}
                     for v in vetorizador.gerar(perguntas, "RETRIEVAL_QUERY")]
        if minimo is not None:
            for consulta in consultas:
                consulta["score_threshold"] = minimo
        return [[(p.get("payload") or {}).get("codigo", "") for p in pontos]
                for pontos in cliente.buscar_lote(colecao, consultas)]
    return buscar


def _filtro_pergunta(pergunta: dict, modelo: str) -> dict:
    from .recuperador import filtro_da_rota
    return filtro_da_rota(pergunta["origem"], pergunta["destino"], date.fromisoformat(pergunta["emissao"]), modelo)


def _cbenef_pergunta(pergunta: dict) -> str | None:
    codigos = codigos_cbenef_mencionados(pergunta["pergunta"])
    return codigos[0] if len(codigos) == 1 else None


def buscar_contextual_local(perguntas: Sequence[dict], trechos, vetorizador, limite: int = 5) -> list[list[str]]:
    """Linha de base com os mesmos filtros de rota e período da produção, sem corte de score."""
    from .cache import _atende
    from .recuperador import mesclar_origem, mesclar_codigo_literal
    trechos = list(trechos)
    vetores = vetorizador.gerar([texto_para_vetor(t) for t in trechos], "RETRIEVAL_DOCUMENT")
    if len(vetores) != len(trechos):
        raise ValueError("Quantidade de vetores de documentos incorreta.")
    payloads = [t.payload(vetorizador.modelo) for t in trechos]
    consultas = vetorizador.gerar([p["pergunta"] for p in perguntas], "RETRIEVAL_QUERY")
    if len(consultas) != len(perguntas):
        raise ValueError("Quantidade de vetores de perguntas incorreta.")
    respostas = []
    for pergunta, consulta in zip(perguntas, consultas, strict=True):
        filtro = _filtro_pergunta(pergunta, vetorizador.modelo)
        elegiveis = (i for i, p in enumerate(payloads) if _atende(p, filtro))
        ordem = sorted(elegiveis, key=lambda i: -cosseno_denso(consulta, vetores[i]))
        geral = [{"payload": payloads[i]} for i in ordem[:limite]]
        if pergunta["origem"] == "GO":
            escopo = [{"payload": payloads[i]} for i in ordem if trechos[i].uf_emitente == "GO"][:limite]
            geral = mesclar_origem(geral, escopo, limite)
        if codigo := _cbenef_pergunta(pergunta):
            literais = [{"payload": payloads[i]} for i in ordem
                        if codigo in payloads[i].get("codigos_cbenef", [])][:1]
            geral = mesclar_codigo_literal(geral, literais, codigo, limite)
        respostas.append([p["payload"]["codigo"] for p in geral])
    return respostas


def buscar_contextual_qdrant(perguntas: Sequence[dict], cliente, vetorizador,
                              colecao: str = COLECAO_ALIAS, limite: int = 5) -> list[list[str]]:
    """Avalia coleção candidata sem alterar alias, com filtro e corte reais."""
    from .recuperador import buscar_com_reserva_origem, nota_minima
    vetores = vetorizador.gerar([p["pergunta"] for p in perguntas], "RETRIEVAL_QUERY")
    if len(vetores) != len(perguntas):
        raise ValueError("Quantidade de vetores de perguntas incorreta.")
    consultas = [{"query": v, "filter": _filtro_pergunta(p, vetorizador.modelo),
                  "limit": limite, "score_threshold": nota_minima(vetorizador.modelo)}
                 for p, v in zip(perguntas, vetores, strict=True)]
    return [[(p.get("payload") or {}).get("codigo", "") for p in pontos]
            for pontos in buscar_com_reserva_origem(cliente, colecao, consultas, [p["origem"] for p in perguntas],
                                                     [_cbenef_pergunta(p) for p in perguntas])]


def calibrar(certos: Sequence[float], errados: Sequence[float], recall: float = 0.95) -> dict:
    """Maior nota mínima que mantém ``recall`` dos trechos certos; informa quanto ruído ainda passa."""
    if not certos or not errados:
        raise ValueError("Calibração precisa de notas de trechos certos e errados.")
    ordem = sorted(certos, reverse=True)
    corte = ordem[max(1, math.ceil(recall * len(ordem) - 1e-9)) - 1]
    return {"corte": corte, "recall": sum(c >= corte for c in certos) / len(certos),
            "ruido_mantido": sum(e >= corte for e in errados) / len(errados),
            "certos": len(certos), "errados": len(errados)}


def notas_qdrant(perguntas, cliente, vetorizador, colecao: str = COLECAO_ALIAS, limite: int = 10):
    """Notas de similaridade do trecho esperado e dos demais no top ``limite`` (sem corte), para ``calibrar``."""
    filtro = {"must": [{"key": "modelo_embeddings", "match": {"value": vetorizador.modelo}}]}
    vetores = vetorizador.gerar([p["pergunta"] for p in perguntas], "RETRIEVAL_QUERY")
    respostas = cliente.buscar_lote(colecao, [{"query": v, "filter": filtro, "limit": limite} for v in vetores])
    certos, errados = [], []
    for pergunta, pontos in zip(perguntas, respostas):
        for ponto in pontos:
            codigo = (ponto.get("payload") or {}).get("codigo", "")
            (certos if _acertou(codigo, pergunta["esperado"]) else errados).append(float(ponto.get("score", 0)))
    return certos, errados


def main(argv: list[str] | None = None) -> int:
    """CLI: roda a avaliação, imprime o resumo, grava o histórico e falha abaixo do mínimo de pass@k."""
    raiz = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Avaliação da busca do RAG de legislação.")
    parser.add_argument("--corpus", type=Path, default=raiz / "corpus" / "ricms-sp")
    parser.add_argument("--cbenef", type=Path, default=raiz / "cbenef-sp-20260901.json")
    parser.add_argument("--motor", choices=("lexical", "gemini", "nvidia"), default="lexical")
    parser.add_argument("--via", choices=("local", "qdrant"), default="local")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--minimo", type=float, default=0.0, help="pass@k mínimo; abaixo dele o comando sai com 1")
    parser.add_argument("--perguntas", type=Path, help="JSON de perguntas com origem, destino, emissão e esperado")
    parser.add_argument("--colecao", default=COLECAO_ALIAS, help="alias ou coleção candidata para avaliar")
    parser.add_argument("--calibrar", type=float, metavar="RECALL",
                        help="com --via qdrant: sugere a nota mínima que mantém essa fração dos trechos certos")
    parser.add_argument("--log", type=Path, default=raiz / ".claude" / "evals" / "rag-legislacao.log")
    args = parser.parse_args(argv)

    trechos = ler_corpus(args.corpus)
    if args.perguntas:
        if args.calibrar:
            parser.error("--calibrar não implementado para perguntas contextuais")
        perguntas = json.loads(args.perguntas.read_text(encoding="utf-8"))
        from .cache import _atende
        for p in perguntas:
            filtro = _filtro_pergunta(p, "verificacao")
            if not any(_acertou(t.codigo, p["esperado"]) and _atende(t.payload("verificacao"), filtro) for t in trechos):
                parser.error(f"Pergunta {p['id']} sem referência elegível no corpus")
    else:
        codigos = json.loads(args.cbenef.read_text(encoding="utf-8-sig"))[-1]["codigos"]
        perguntas = conjunto_cbenef(codigos, trechos)
    if args.motor == "nvidia":
        from ..embeddings import EmbeddingsNvidia
        if not os.environ.get("NVIDIA_API_KEY"):
            parser.error("defina NVIDIA_API_KEY para o motor nvidia")
        vetorizador = EmbeddingsNvidia(os.environ["NVIDIA_API_KEY"])
    elif args.motor == "gemini":
        from ..embeddings import EmbeddingsGemini
        if not os.environ.get("GEMINI_API_KEY"):
            parser.error("defina GEMINI_API_KEY para o motor gemini")
        vetorizador = EmbeddingsGemini(os.environ["GEMINI_API_KEY"])
    else:
        vetorizador = VetorizadorLexical()
    if args.via == "qdrant":
        from .qdrant import ClienteQdrant
        if not (os.environ.get("QDRANT_URL") and os.environ.get("QDRANT_CHAVE_LEITURA")):
            parser.error("defina QDRANT_URL e QDRANT_CHAVE_LEITURA para --via qdrant")
        cliente = ClienteQdrant(os.environ["QDRANT_URL"], os.environ["QDRANT_CHAVE_LEITURA"], 30)
        if args.perguntas:
            buscar = lambda _: buscar_contextual_qdrant(perguntas, cliente, vetorizador, args.colecao, args.k)
        else:
            buscar = buscador_qdrant(cliente, vetorizador, args.colecao, limite=max(10, args.k))
    elif args.perguntas:
        buscar = lambda _: buscar_contextual_local(perguntas, trechos, vetorizador, args.k)
    else:
        buscar = buscador_local(trechos, vetorizador, limite=max(10, args.k))

    if args.calibrar:
        if args.via != "qdrant":
            parser.error("--calibrar exige --via qdrant")
        sugestao = calibrar(*notas_qdrant(perguntas, cliente, vetorizador, args.colecao), recall=args.calibrar)
        print(json.dumps({"modelo": vetorizador.modelo, **sugestao}, ensure_ascii=False))
        return 0
    relatorio = avaliar(perguntas, buscar, args.k)
    chave = f"pass@{args.k}"
    registro = {"data": datetime.now(timezone.utc).isoformat(timespec="seconds"), "motor": args.motor,
                "via": args.via, "modelo": vetorizador.modelo, "corpus": str(args.corpus.name),
                "trechos": len(trechos), "colecao": args.colecao if args.via == "qdrant" else None,
                "conjunto": args.perguntas.name if args.perguntas else "cbenef",
                **{c: v for c, v in relatorio.items() if c != "falhas"}}
    args.log.parent.mkdir(parents=True, exist_ok=True)
    with args.log.open("a", encoding="utf-8") as saida:
        saida.write(json.dumps(registro, ensure_ascii=False) + "\n")
    print(f"{relatorio['total']} perguntas | pass@1 {relatorio['pass@1']:.1%} | {chave} {relatorio[chave]:.1%} | "
          f"MRR@{args.k} {relatorio[f'mrr@{args.k}']:.3f} ({args.motor}, {args.via})")
    for falha in relatorio["falhas"][:10]:
        print(f"  falhou {falha['id']}: {falha['pergunta'][:60]!r} → esperado {falha['esperado']}, "
              f"veio {falha['obtidos'][:3]}")
    if relatorio[chave] < args.minimo:
        print(f"{chave} abaixo do mínimo {args.minimo:.0%}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
