"""Ingestão do corpus de legislação no Qdrant.

Entrada: uma pasta com arquivos ``.json`` (lista de trechos prontos) e/ou pares ``.txt`` + ``.meta.json``
(texto integral dividido por artigo). Formato descrito em docs/rag-qdrant.md.

Fonte e limites: a divisão reconhece linhas iniciadas por ``Artigo N`` ou ``Art. N`` (padrão da legislação
paulista e federal). Parágrafos e incisos ficam dentro do artigo; artigos maiores que ``LIMITE_TEXTO`` são
cortados em partes numeradas. Trabalho pendente: divisão de anexos em tabela (Anexo I/II do RICMS/SP),
que hoje deve vir já em ``.json``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

COLECAO_ALIAS = "legislacao"
LIMITE_TEXTO = 4000
FIM_ABERTO = 99_999_999
_ARTIGO = re.compile(r"^\s*(?:Artigo|Art\.)\s+(\d+(?:-[A-Z]{1,2}\d{0,3})?)[º°o.]?", re.MULTILINE)


@dataclass(frozen=True)
class Trecho:
    codigo: str
    dispositivo: str
    url: str
    texto: str
    inicio: str
    fim: str | None
    uf_destinatario: str
    ncm: list[str] = field(default_factory=list)
    cest: list[str] = field(default_factory=list)
    regra: str | None = None

    def payload(self, modelo: str) -> dict:
        """Metadados gravados no ponto; datas também como número de dias para filtro por intervalo."""
        return {
            "codigo": self.codigo, "dispositivo": self.dispositivo, "url": self.url, "texto": self.texto,
            "inicio": self.inicio, "fim": self.fim, "uf_destinatario": self.uf_destinatario,
            "ncm": self.ncm, "cest": self.cest, "regra": self.regra, "modelo_embeddings": modelo,
            "inicio_dia": date.fromisoformat(self.inicio).toordinal(),
            "fim_dia": date.fromisoformat(self.fim).toordinal() if self.fim else FIM_ABERTO,
        }


def validar(trecho: Trecho) -> Trecho:
    """Aplica as mesmas exigências da base legal exata (HTTPS, datas ISO, UF, regra conhecida)."""
    from ..regras import REGRAS
    for campo in (trecho.codigo, trecho.dispositivo, trecho.texto):
        if not isinstance(campo, str) or not campo.strip():
            raise ValueError(f"{trecho.codigo or '?'}: código, dispositivo e texto são obrigatórios")
    url = urlsplit(trecho.url)
    if url.scheme != "https" or not url.hostname:
        raise ValueError(f"{trecho.codigo}: a URL precisa usar HTTPS")
    inicio = date.fromisoformat(trecho.inicio)
    if trecho.fim is not None and date.fromisoformat(trecho.fim) < inicio:
        raise ValueError(f"{trecho.codigo}: vigência invertida")
    if not re.fullmatch(r"[A-Z]{2}|\*", trecho.uf_destinatario):
        raise ValueError(f"{trecho.codigo}: UF de destino inválida")
    if trecho.regra is not None and trecho.regra not in REGRAS:
        raise ValueError(f"{trecho.codigo}: regra desconhecida")
    return trecho


def _partes(corpo: str) -> list[str]:
    """Corta um artigo longo em partes de até ``LIMITE_TEXTO`` caracteres, sempre em fim de linha."""
    partes, atual = [], ""
    for linha in corpo.split("\n"):
        while len(linha) > LIMITE_TEXTO:  # linha única gigante (tabela achatada): corte duro
            if atual:
                partes.append(atual)
                atual = ""
            partes.append(linha[:LIMITE_TEXTO])
            linha = linha[LIMITE_TEXTO:]
        if atual and len(atual) + 1 + len(linha) > LIMITE_TEXTO:
            partes.append(atual)
            atual = linha
        else:
            atual = f"{atual}\n{linha}" if atual else linha
    if atual:
        partes.append(atual)
    return partes


def dividir_por_artigo(texto: str, meta: dict) -> list[Trecho]:
    """Divide um texto legal integral em um trecho por artigo, usando os metadados do ``.meta.json``."""
    marcas = list(_ARTIGO.finditer(texto))
    trechos: list[Trecho] = []
    for indice, marca in enumerate(marcas):
        fim = marcas[indice + 1].start() if indice + 1 < len(marcas) else len(texto)
        corpo = re.sub(r"[ \t]+", " ", texto[marca.start():fim]).strip()
        numero = marca.group(1)
        partes = _partes(corpo)
        for parte_n, parte in enumerate(partes, 1):
            sufixo = f"-p{parte_n}" if len(partes) > 1 else ""
            if parte_n > 1:
                parte = f"[{meta['titulo']}, art. {numero}, continuação]\n{parte}"
            trechos.append(Trecho(
                codigo=f"{meta['prefixo']}-art{numero}{sufixo}",
                dispositivo=f"{meta['titulo']}, art. {numero}" + (f" (parte {parte_n})" if sufixo else ""),
                url=meta["url"], texto=parte, inicio=meta["inicio"], fim=meta.get("fim"),
                uf_destinatario=meta.get("uf_destinatario", "SP"), regra=meta.get("regra"),
            ))
    return trechos


def ler_corpus(pasta: Path) -> list[Trecho]:
    """Lê e valida todo o corpus; recusa códigos duplicados."""
    trechos: list[Trecho] = []
    for arquivo in sorted(pasta.glob("*.json")):
        if arquivo.name.endswith(".meta.json"):
            continue
        trechos.extend(Trecho(**registro) for registro in json.loads(arquivo.read_text(encoding="utf-8-sig")))
    for arquivo in sorted(pasta.glob("*.txt")):
        meta_arquivo = arquivo.with_suffix(".meta.json")
        if not meta_arquivo.exists():
            raise ValueError(f"{arquivo.name}: falta {meta_arquivo.name}")
        meta = json.loads(meta_arquivo.read_text(encoding="utf-8-sig"))
        trechos.extend(dividir_por_artigo(arquivo.read_text(encoding="utf-8-sig"), meta))
    trechos = [validar(t) for t in trechos]
    codigos = [t.codigo for t in trechos]
    if len(set(codigos)) != len(codigos):
        repetidos = sorted({c for c in codigos if codigos.count(c) > 1})
        raise ValueError(f"códigos duplicados: {', '.join(repetidos[:10])}")
    return trechos


def texto_para_vetor(trecho: Trecho) -> str:
    """Texto vetorizado: dispositivo + conteúdo (o dispositivo ajuda consultas por número de artigo)."""
    return f"{trecho.dispositivo}\n{trecho.texto}"


def ingerir(trechos: list[Trecho], cliente, vetorizador, versao: int) -> str:
    """Grava os trechos numa coleção nova ``legislacao_vN`` e aponta o alias para ela."""
    colecao = f"{COLECAO_ALIAS}_v{versao}"
    vetores = vetorizador.gerar([texto_para_vetor(t) for t in trechos], "RETRIEVAL_DOCUMENT")
    cliente.criar_colecao(colecao, len(vetores[0]))
    cliente.gravar(colecao, [{
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"revisor-fiscal/{t.codigo}")),
        "vector": vetor, "payload": t.payload(vetorizador.modelo),
    } for t, vetor in zip(trechos, vetores)])
    cliente.apontar_alias(COLECAO_ALIAS, colecao)
    return colecao


def main(argv: list[str] | None = None) -> int:
    """CLI: lê o corpus, gera os vetores com o Gemini e publica a nova versão no Qdrant."""
    from ..embeddings import EmbeddingsGemini
    from .qdrant import ClienteQdrant
    parser = argparse.ArgumentParser(description="Ingestão da legislação no Qdrant.")
    parser.add_argument("--pasta", type=Path, nargs="+", required=True, help="uma ou mais pastas do corpus")
    parser.add_argument("--versao", type=int, required=True)
    parser.add_argument("--motor", choices=("gemini", "nvidia"), default="gemini",
                        help="embeddings do índice; as consultas do painel precisam do mesmo (RAG_EMBEDDINGS=nvidia)")
    parser.add_argument("--lote", type=int, default=50, help="textos por chamada de embeddings (chave gratuita: 20)")
    parser.add_argument("--cache-vetores", type=Path, help="arquivo JSONL que guarda os vetores para retomar após a cota diária")
    parser.add_argument("--validar", action="store_true", help="só valida o corpus, sem enviar nada")
    args = parser.parse_args(argv)
    trechos = [t for pasta in args.pasta for t in ler_corpus(pasta)]
    print(f"{len(trechos)} trechos válidos.")
    if args.validar:
        return 0
    chave_motor = "NVIDIA_API_KEY" if args.motor == "nvidia" else "GEMINI_API_KEY"
    faltando = [v for v in ("QDRANT_URL", "QDRANT_CHAVE_ESCRITA", chave_motor) if not os.environ.get(v)]
    if faltando:
        parser.error("defina as variáveis de ambiente: " + ", ".join(faltando))
    cliente = ClienteQdrant(os.environ["QDRANT_URL"], os.environ["QDRANT_CHAVE_ESCRITA"], timeout=60)
    if args.motor == "nvidia":
        from ..embeddings import EmbeddingsNvidia
        vetorizador = EmbeddingsNvidia(os.environ["NVIDIA_API_KEY"], lote=args.lote)
    else:
        vetorizador = EmbeddingsGemini(os.environ["GEMINI_API_KEY"], lote=args.lote)
    if args.cache_vetores:
        from .vetores_em_disco import VetorizadorComCache
        vetorizador = VetorizadorComCache(vetorizador, args.cache_vetores, lote=args.lote)
    colecao = ingerir(trechos, cliente, vetorizador, args.versao)
    print(f"Coleção {colecao} publicada; alias '{COLECAO_ALIAS}' aponta para ela.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
