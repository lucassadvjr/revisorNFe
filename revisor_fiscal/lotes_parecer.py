"""Particionamento e retomada do parecer com o contexto de cada grupo."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from collections import deque
from collections.abc import Callable, Iterator
import hashlib
import re

from .memoria_parecer import MemoriaParecer
from .tolerancias import premissa_tolerancias
from .llm_analyzer import INSTRUCOES, PARAMETROS_PARECER, AnalisadorContextual, ParecerInconsistente, ParecerIndisponivel, _preparar_contexto


def grupos(dados: dict, limite: int = 3) -> Iterator[dict]:
    """Divide contextos grandes preservando fontes, casos e mensagens dos itens."""
    itens = dados["itens"]
    if len(itens) <= limite:
        try:
            _preparar_contexto(dados)
        except ParecerIndisponivel:
            if len(itens) <= 1:
                raise
        else:
            yield dados
            return
    meio = len(itens) // 2
    for parte in (itens[:meio], itens[meio:]):
        numeros = {i["numero"] for i in parte}
        grupo = {**dados, "itens": parte}
        for campo in ("erros", "alertas"):
            grupo[campo] = [m for m in dados.get(campo, [])
                            if not (p := re.match(r"Item (\d+): ", m)) or int(p[1]) in numeros]
        grupo["fontes_legais"] = [{**f, "itens": sorted(numeros.intersection(f["itens"]))}
                                  for f in dados.get("fontes_legais", []) if numeros.intersection(f.get("itens", []))]
        grupo["casos_semelhantes"] = [c for c in dados.get("casos_semelhantes", []) if c["item"] in numeros]
        yield from grupos(grupo, limite)


def gerar_por_grupos(dados: dict, analisador: AnalisadorContextual, salvar: Callable[[], None], *, concorrencia: int = 2) -> tuple[str, list[str]]:
    """Reutiliza grupos concluídos com o mesmo contexto, provedor e modelo."""
    ordem = {}
    pendentes = deque()
    posicoes = {item['numero']: i for i, item in enumerate(dados['itens'])}
    subdivididos = dados.setdefault('grupos_subdivididos', [])
    concluidos = []
    falhas = []
    parciais = dados.setdefault("pareceres_parciais", {})
    dados["progresso_parecer"] = {
        "provedor": analisador.provedor, "modelo": analisador.modelo,
        "total": len(dados["itens"]), "itens_concluidos": concluidos, "grupos_com_falha": falhas,
    }
    def agendar(grupo: dict) -> None:
        assinatura = "\n".join(("v2", INSTRUCOES, analisador.provedor, analisador.modelo, _preparar_contexto(grupo)))
        chave = hashlib.sha256(assinatura.encode()).hexdigest()
        numeros = [i["numero"] for i in grupo["itens"]]
        if chave in subdivididos and len(numeros) > 1:
            for individual in grupos(grupo, limite=1):
                agendar(individual)
            return
        ordem[chave] = posicoes[numeros[0]] if numeros else 0
        if chave in parciais:
            concluidos.extend(numeros)
        else:
            pendentes.append((chave, numeros, grupo))

    for grupo in (grupos(dados, limite=1) if isinstance(analisador, MemoriaParecer) else grupos(dados)):
        agendar(grupo)
    ativos = {}
    falha = None
    with ThreadPoolExecutor(max_workers=concorrencia) as executor:
        while True:
            while pendentes and falha is None and len(ativos) < concorrencia:
                chave, numeros, grupo = pendentes.popleft()
                tarefa = executor.submit(analisador.gerar_contextual, grupo)
                ativos[tarefa] = (chave, numeros, grupo)
            if not ativos:
                break
            prontos, _ = wait(ativos, return_when=FIRST_COMPLETED)
            for tarefa in prontos:
                chave, numeros, grupo = ativos.pop(tarefa)
                try:
                    parciais[chave] = tarefa.result()
                except ParecerIndisponivel as exc:
                    if isinstance(exc, ParecerInconsistente) and len(numeros) > 1:
                        subdivididos.append(chave)
                        del ordem[chave]
                        for individual in grupos(grupo, limite=1):
                            agendar(individual)
                        salvar()
                        continue
                    falhas.append({"itens": numeros, "motivo": str(exc)})
                    if falha is None:
                        falha = exc
                    salvar()
                else:
                    concluidos.extend(numeros)
                    concluidos.sort()
                    salvar()
    if falha is not None:
        raise falha
    chaves = sorted(ordem, key=ordem.__getitem__)
    textos = [parciais[chave][0] for chave in chaves]
    referencias = [fonte for chave in chaves for fonte in parciais[chave][1]]
    premissa = premissa_tolerancias(dados)
    conteudo = f"{PARAMETROS_PARECER.rstrip()}\n\n{premissa}\n"
    dados["parametros_parecer"] = {
        "sha256": hashlib.sha256(conteudo.encode("utf-8")).hexdigest(),
        "conteudo": conteudo,
        "premissa_tolerancias": premissa,
    }
    dados.pop("grupos_subdivididos", None)
    dados.pop("pareceres_parciais", None)
    return "\n\n".join(textos), list(dict.fromkeys(referencias))
