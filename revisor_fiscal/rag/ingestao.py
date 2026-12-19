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
import math
import os
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

COLECAO_ALIAS = "legislacao"
LIMITE_TEXTO = 4000
FIM_ABERTO = 99_999_999
_UF_CBENEF = "AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO"
_CBENEF = re.compile(r"(?<![A-Z0-9_])(?:" + _UF_CBENEF + r")[0-9]{6}(?![A-Z0-9_])")


def codigos_cbenef_mencionados(texto: str) -> list[str]:
    """Códigos UF+6 dígitos literalmente mencionados, não benefícios aplicáveis."""
    return sorted(set(_CBENEF.findall(texto.upper())))


def normalizar_cbenef_literal(valor: str | None) -> str | None:
    """Aceita somente o formato de código, sem extrair de campos livres."""
    if not isinstance(valor, str):
        return None
    codigo = valor.strip().upper()
    return codigo if _CBENEF.fullmatch(codigo) else None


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
    uf_emitente: str = "*"
    consultado_em: str | None = None
    contexto_busca: str = ""  # Editorial, separado da transcrição legal.

    def payload(self, modelo: str) -> dict:
        """Metadados gravados no ponto; datas também como número de dias para filtro por intervalo."""
        codigos = codigos_cbenef_mencionados(self.texto)
        return {
            **({"codigos_cbenef": codigos} if codigos else {}),
            "codigo": self.codigo, "dispositivo": self.dispositivo, "url": self.url, "texto": self.texto,
            **({"contexto_busca": self.contexto_busca} if self.contexto_busca else {}),
            "inicio": self.inicio, "fim": self.fim, "uf_destinatario": self.uf_destinatario,
            "uf_emitente": self.uf_emitente, "consultado_em": self.consultado_em,
            "consultado_dia": date.fromisoformat(self.consultado_em).toordinal() if self.consultado_em else None,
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
    contexto = trecho.contexto_busca
    if (not isinstance(contexto, str) or len(contexto) > 300
            or (contexto and (not contexto.strip() or not contexto.isprintable()))):
        raise ValueError(f"{trecho.codigo}: contexto_busca inválido (até 300 caracteres em uma linha)")
    url = urlsplit(trecho.url)
    if url.scheme != "https" or not url.hostname:
        raise ValueError(f"{trecho.codigo}: a URL precisa usar HTTPS")
    if not isinstance(trecho.inicio, str):
        raise ValueError(f"{trecho.codigo}: início da vigência obrigatório (data ISO)")
    inicio = date.fromisoformat(trecho.inicio)
    if trecho.fim is not None and date.fromisoformat(trecho.fim) < inicio:
        raise ValueError(f"{trecho.codigo}: vigência invertida")
    ufs = set("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO *".split())
    if trecho.uf_destinatario not in ufs or trecho.uf_emitente not in ufs:
        raise ValueError(f"{trecho.codigo}: UF de origem/destino inválida")
    if trecho.consultado_em is not None and date.fromisoformat(trecho.consultado_em) < inicio:
        raise ValueError(f"{trecho.codigo}: data de consulta anterior ao início")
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
        recorte = meta.get("recortes", {}).get(numero, {})
        dados = {**meta, **recorte}
        for inicio, final in recorte.get("remover_intervalos", []):
            if corpo.count(inicio) != 1 or corpo.count(final) != 1 or corpo.index(inicio) >= corpo.index(final):
                raise ValueError(f"Art. {numero}: marcador de intervalo inválido")
            corpo = corpo[:corpo.index(inicio)] + corpo[corpo.index(final):]
        corte = recorte.get("cortar_antes")
        if corte is not None:
            if corpo.count(corte) != 1:
                raise ValueError(f"Art. {numero}: marcador de corte inválido")
            corpo = corpo.split(corte)[0].rstrip()
        partes = _partes(corpo)
        for parte_n, parte in enumerate(partes, 1):
            sufixo = f"-p{parte_n}" if len(partes) > 1 else ""
            if parte_n > 1:
                parte = f"[{dados['titulo']}, art. {numero}, continuação]\n{parte}"
            trechos.append(Trecho(
                codigo=f"{dados['prefixo']}-art{numero}{sufixo}",
                dispositivo=f"{dados['titulo']}, art. {numero}" + (f" (parte {parte_n})" if sufixo else ""),
                url=dados["url"], texto=parte, inicio=dados["inicio"], fim=dados.get("fim"),
                uf_destinatario=dados.get("uf_destinatario", "SP"), regra=dados.get("regra"),
                uf_emitente=dados.get("uf_emitente", "*"), consultado_em=dados.get("consultado_em"),
                contexto_busca=dados.get("contexto_busca", ""),
            ))
    return trechos


def ler_corpus(pasta: Path) -> list[Trecho]:
    """Lê e valida todo o corpus; recusa códigos duplicados."""
    trechos: list[Trecho] = []
    for arquivo in sorted(pasta.rglob("*.json")):
        if arquivo.name.endswith(".meta.json"):
            continue
        trechos.extend(Trecho(**registro) for registro in json.loads(arquivo.read_text(encoding="utf-8-sig")))
    for arquivo in sorted(pasta.rglob("*.txt")):
        meta_arquivo = arquivo.with_suffix(".meta.json")
        if not meta_arquivo.exists():
            raise ValueError(f"{arquivo.name}: falta {meta_arquivo.name}")
        meta = json.loads(meta_arquivo.read_text(encoding="utf-8-sig"))
        trechos.extend(dividir_por_artigo(arquivo.read_text(encoding="utf-8-sig"), meta))
    return validar_conjunto(trechos)


def validar_conjunto(trechos: list[Trecho]) -> list[Trecho]:
    """Recusa corpus vazio, inválido e códigos duplicados entre todos os arquivos."""
    if not trechos:
        raise ValueError("Corpus vazio.")
    trechos = [validar(t) for t in trechos]
    repetidos = sorted(c for c, n in Counter(t.codigo for t in trechos).items() if n > 1)
    if repetidos:
        raise ValueError(f"códigos duplicados: {', '.join(repetidos[:10])}")
    return trechos


def ler_corpus_pastas(pastas: list[Path]) -> list[Trecho]:
    """Lê uma ou mais árvores de corpus e valida colisões globalmente."""
    return validar_conjunto([t for pasta in pastas for t in ler_corpus(pasta)])


def texto_para_vetor(trecho: Trecho) -> str:
    """Vetor do dispositivo, contexto editorial opcional e texto de fonte intacto."""
    contexto = f"Contexto de busca: {trecho.contexto_busca}\n" if trecho.contexto_busca else ""
    return f"{trecho.dispositivo}\n{contexto}{trecho.texto}"


def _id(trecho: Trecho) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"revisor-fiscal/{trecho.codigo}"))


def _colecao(versao: int) -> str:
    if type(versao) is not int or versao < 1:
        raise ValueError("Versão precisa ser um inteiro positivo.")
    return f"{COLECAO_ALIAS}_v{versao}"


def _validar_vetores(vetores: list[list[float]], total: int) -> int:
    if len(vetores) != total or not vetores or not vetores[0]:
        raise ValueError("Quantidade de vetores retornados incompatível.")
    dimensao = len(vetores[0])
    if any(len(v) != dimensao or not any(v) or any(
            type(x) not in (int, float) or not math.isfinite(x) for x in v) for v in vetores):
        raise ValueError("Dimensão, norma ou valores dos vetores inválidos.")
    return dimensao


def ativar_colecao(trechos: list[Trecho], cliente, modelo: str, versao: int) -> str:
    """Confere exatamente ID/payload e acervo/modelo anteriores antes da troca de alias.

    A coleção candidata deve ter sido preparada antes. Um erro deixa o alias
    intocado. Fontes: https://api.qdrant.tech/api-reference/points/count-points
    e https://qdrant.tech/documentation/concepts/collections/#collection-aliases.
    Não substitui avaliação semântica; só ativar após homologar a recuperação.
    """
    trechos = validar_conjunto(trechos)
    colecao = _colecao(versao)
    esperados = {_id(t): t.payload(modelo) for t in trechos}
    if cliente.contar_pontos(colecao) != len(esperados):
        raise ValueError("Contagem da coleção candidata diverge do corpus.")
    vistos = set()
    for ponto in cliente.percorrer_payloads(colecao):
        pid = str(ponto.get("id"))
        if pid in vistos or pid not in esperados or ponto.get("payload") != esperados[pid]:
            raise ValueError("ID ou metadados da coleção candidata divergem do corpus.")
        vistos.add(pid)
    if vistos != set(esperados):
        raise ValueError("Coleção candidata incompleta.")
    anterior = cliente.aliases().get(COLECAO_ALIAS)
    if anterior == colecao:
        return colecao
    if anterior:
        codigos = {t.codigo for t in trechos}
        antigos = set()
        for ponto in cliente.percorrer_payloads(anterior):
            payload = ponto.get("payload") or {}
            codigo = payload.get("codigo")
            if not isinstance(codigo, str) or not codigo or codigo in antigos:
                raise ValueError("Acervo ativo contém código inválido ou duplicado.")
            if payload.get("modelo_embeddings") != modelo:
                raise ValueError("Modelo diferente do índice ativo; migração explícita necessária.")
            antigos.add(codigo)
        if len(antigos) != cliente.contar_pontos(anterior):
            raise ValueError("Inventário do índice ativo incompleto.")
        if faltantes := antigos - codigos:
            raise ValueError(f"Publicação perderia {len(faltantes)} códigos do índice ativo; reconciliar corpus.")
    if cliente.aliases().get(COLECAO_ALIAS) != anterior:
        raise ValueError("Alias ativo mudou durante validação; repetir conferência.")
    cliente.apontar_alias(COLECAO_ALIAS, colecao)
    return colecao


def gerar_com_reuso(trechos: list[Trecho], cliente, vetorizador) -> tuple[list[list[float]], int]:
    """Reaproveita vetores cosseno do alias ativo se código, texto e modelo coincidirem.

    Não reutiliza vetores sem dimensão conhecida, inválidos ou ambíguos.
    O Qdrant normaliza os vetores de coleções Cosine ao inserir; o cosseno
    preserva a ordenação. Não muda a coleção ativa nem o cache existente.
    """
    anterior = cliente.aliases().get(COLECAO_ALIAS)
    dimensao = getattr(vetorizador, "dimensao", None)
    esperados = {t.codigo: t for t in trechos}
    guardados = {}
    vistos = set()
    if anterior and type(dimensao) is int and dimensao > 0:
        total = 0
        for ponto in cliente.percorrer(anterior):
            total += 1
            payload = ponto.get("payload") or {}
            codigo = payload.get("codigo")
            if not isinstance(codigo, str) or codigo not in esperados:
                continue
            if codigo in vistos:
                guardados.pop(codigo, None)
                continue
            vistos.add(codigo)
            t = esperados[codigo]
            if (payload.get("modelo_embeddings") != vetorizador.modelo
                    or payload.get("dispositivo") != t.dispositivo or payload.get("texto") != t.texto
                    or payload.get("contexto_busca", "") != t.contexto_busca):
                continue
            vetor = ponto.get("vector")
            if not isinstance(vetor, list) or len(vetor) != dimensao:
                continue
            try:
                _validar_vetores([vetor], 1)
            except ValueError:
                continue
            guardados[codigo] = vetor
        if total != cliente.contar_pontos(anterior) or cliente.aliases().get(COLECAO_ALIAS) != anterior:
            raise ValueError("Índice ativo mudou ou inventário incompleto durante o reuso.")
    faltantes = [t for t in trechos if t.codigo not in guardados]
    novos = vetorizador.gerar([texto_para_vetor(t) for t in faltantes], "RETRIEVAL_DOCUMENT") if faltantes else []
    if faltantes:
        _validar_vetores(novos, len(faltantes))
    obtidos = {**guardados, **{t.codigo: v for t, v in zip(faltantes, novos, strict=True)}}
    vetores = [obtidos[t.codigo] for t in trechos]
    tamanho = _validar_vetores(vetores, len(trechos))
    if dimensao is not None and tamanho != dimensao:
        raise ValueError("Dimensão dos vetores incompatível com o modelo escolhido.")
    return vetores, len(guardados)


def ingerir(trechos: list[Trecho], cliente, vetorizador, versao: int, *, publicar: bool = False, reutilizar_ativos: bool = False) -> str:
    """Prepara coleção nova; só troca o alias se solicitado e após conferência integral."""
    trechos = validar_conjunto(trechos)
    colecao = _colecao(versao)
    if colecao in cliente.listar_colecoes():
        raise ValueError(f"Coleção {colecao} já existe; escolha outra versão.")
    if reutilizar_ativos:
        vetores, reusados = gerar_com_reuso(trechos, cliente, vetorizador)
        print(f"Vetores reaproveitados do alias: {reusados}; textos restantes: {len(trechos) - reusados}.")
    else:
        vetores = vetorizador.gerar([texto_para_vetor(t) for t in trechos], "RETRIEVAL_DOCUMENT")
    dimensao = _validar_vetores(vetores, len(trechos))
    cliente.criar_colecao(colecao, dimensao)
    cliente.gravar(colecao, [{"id": _id(t), "vector": vetor, "payload": t.payload(vetorizador.modelo)}
                            for t, vetor in zip(trechos, vetores, strict=True)])
    if cliente.contar_pontos(colecao) != len(trechos):
        raise ValueError("Contagem da coleção preparada diverge do corpus.")
    if publicar:
        ativar_colecao(trechos, cliente, vetorizador.modelo, versao)
    return colecao


def main(argv: list[str] | None = None) -> int:
    """CLI: valida, prepara ou ativa uma coleção de legislação no Qdrant."""
    from ..embeddings import EmbeddingsGemini
    from .qdrant import ClienteQdrant
    parser = argparse.ArgumentParser(description="Ingestão da legislação no Qdrant.")
    parser.add_argument("--pasta", type=Path, nargs="+", required=True, help="uma ou mais pastas do corpus")
    parser.add_argument("--versao", type=int, required=True)
    parser.add_argument("--motor", choices=("gemini", "nvidia"), default="gemini",
                        help="embeddings do índice; as consultas do painel precisam do mesmo (RAG_EMBEDDINGS=nvidia)")
    parser.add_argument("--lote", type=int, default=50, help="textos por chamada de embeddings (chave gratuita: 20)")
    parser.add_argument("--reutilizar-ativos", action="store_true", help="reaproveita vetores idênticos da coleção ativa")
    parser.add_argument("--cache-vetores", type=Path, help="arquivo JSONL que guarda os vetores para retomar após a cota diária")
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument("--validar", action="store_true", help="só valida o corpus, sem enviar nada")
    modos.add_argument("--ativar", action="store_true", help="confere coleção preparada e troca o alias, sem refazer embeddings")
    args = parser.parse_args(argv)
    trechos = ler_corpus_pastas(args.pasta)
    print(f"{len(trechos)} trechos válidos.")
    if args.validar:
        return 0
    chave_motor = "NVIDIA_API_KEY" if args.motor == "nvidia" else "GEMINI_API_KEY"
    necessarias = ["QDRANT_URL", "QDRANT_CHAVE_ESCRITA"]
    if not args.ativar:
        necessarias.append(chave_motor)
    faltando = [v for v in necessarias if not os.environ.get(v)]
    if faltando:
        parser.error("defina as variáveis de ambiente: " + ", ".join(faltando))
    cliente = ClienteQdrant(os.environ["QDRANT_URL"], os.environ["QDRANT_CHAVE_ESCRITA"], timeout=60)
    if args.ativar:
        from ..embeddings import MODELO_EMBEDDINGS_NVIDIA, MODELO_EMBEDDINGS_GEMINI
        modelo = MODELO_EMBEDDINGS_NVIDIA if args.motor == "nvidia" else MODELO_EMBEDDINGS_GEMINI
        colecao = ativar_colecao(trechos, cliente, modelo, args.versao)
        print(f"Coleção {colecao} conferida; alias '{COLECAO_ALIAS}' atualizado.")
        return 0
    if args.motor == "nvidia":
        from ..embeddings import EmbeddingsNvidia
        vetorizador = EmbeddingsNvidia(os.environ["NVIDIA_API_KEY"], lote=args.lote)
    else:
        vetorizador = EmbeddingsGemini(os.environ["GEMINI_API_KEY"], lote=args.lote)
    if args.cache_vetores:
        from .vetores_em_disco import VetorizadorComCache
        vetorizador = VetorizadorComCache(vetorizador, args.cache_vetores, lote=args.lote)
    colecao = ingerir(trechos, cliente, vetorizador, args.versao, reutilizar_ativos=args.reutilizar_ativos)
    print(f"Coleção {colecao} preparada; alias '{COLECAO_ALIAS}' inalterado. Avalie antes de usar --ativar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
