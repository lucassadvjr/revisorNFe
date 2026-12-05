"""Particionamento e retomada do parecer com o contexto de cada grupo."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from collections import deque
from collections.abc import Callable, Iterator
import hashlib
import re

from .parametros_analista import premissa as premissa_analista
from .llm_analyzer import INSTRUCOES, PARAMETROS_PARECER, AnalisadorContextual, ParecerInconsistente, ParecerIndisponivel, _preparar_contexto
from .fundamentos_deterministicos import contexto_interpretativo, gerar_fundamentos
from .tolerancias import premissa_tolerancias, tolerancias_da_revisao


def _reunir_fundamentos(*textos: str) -> str:
    """Reúne os blocos do motor e da IA por número de item."""
    gerais: dict[str, None] = {}
    por_item: dict[int, dict[str, None]] = {}
    numero = None
    linhas: list[str] = []

    def guardar() -> None:
        bloco = "\n".join(linhas).strip()
        if bloco:
            destino = gerais if numero is None else por_item.setdefault(numero, {})
            destino[bloco] = None
        linhas.clear()

    for texto in textos:
        for linha in texto.splitlines():
            cabecalho = re.match(r"^Item (\d+) · [^·]+ · ", linha)
            if cabecalho or linha.startswith(("Nota · ", "Modelo de reserva (", "Reutilizado da revisão")):
                guardar()
                numero = int(cabecalho[1]) if cabecalho else None
            linhas.append(linha)
        guardar()
        numero = None
    return "\n\n".join([*gerais, *(bloco for n in sorted(por_item) for bloco in por_item[n])])


def grupos(dados: dict, limite: int = 2) -> Iterator[dict]:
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


def parametros_do_parecer(dados: dict) -> dict:
    """Premissas aplicadas ao parecer e a identificação SHA-256 do conjunto.

    O texto inclui os parâmetros fixos do projeto e as tolerâncias usadas nesta revisão, de modo que
    a mesma nota revisada com margens diferentes gere identificações diferentes.
    """
    conteudo = PARAMETROS_PARECER.rstrip() + "\n\n## Tolerâncias desta revisão\n" + premissa_tolerancias(dados) + "\n"
    if dados.get("parametros_analista"):
        conteudo += "\n## Parâmetros do analista nesta revisão\n" + premissa_analista(dados["parametros_analista"]) + "\n"
    return {"sha256": hashlib.sha256(conteudo.encode("utf-8")).hexdigest(), "conteudo": conteudo,
            "tolerancias": tolerancias_da_revisao(dados).valores()}


def _gerar_por_grupos_ia(dados: dict, analisador: AnalisadorContextual, salvar: Callable[[], None], *, concorrencia: int = 2) -> tuple[str, list[str]]:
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
        "total": len(dados["itens"]), "itens_interpretativos": [i["numero"] for i in dados["itens"]],
        "itens_concluidos": concluidos, "grupos_com_falha": falhas,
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

    for grupo in grupos(dados):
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
    dados["parametros_parecer"] = parametros_do_parecer(dados)
    dados.pop("grupos_subdivididos", None)
    dados.pop("pareceres_parciais", None)
    return "\n\n".join(textos), list(dict.fromkeys(referencias))


def gerar_por_grupos(dados: dict, analisador: AnalisadorContextual | None, salvar: Callable[[], None], *, concorrencia: int = 2) -> tuple[str, list[str]]:
    """Combina fundamentos mecânicos locais com análise IA apenas interpretativa."""
    fundamento = gerar_fundamentos(dados)
    contexto = contexto_interpretativo(dados)
    dados["parecer_deterministico"] = fundamento
    contexto["parecer_deterministico"] = fundamento
    dados["parecer_usa_ia"] = bool(contexto.get("itens"))

    def salvar_contexto(*, persistir: bool = True) -> None:
        for chave in ("grupos_subdivididos", "pareceres_parciais", "progresso_parecer", "parametros_parecer"):
            if chave in contexto:
                dados[chave] = contexto[chave]
            else:
                dados.pop(chave, None)
        if persistir:
            salvar()

    if not contexto.get("itens"):
        dados["parametros_parecer"] = parametros_do_parecer(dados)
        salvar()
        return fundamento or "Não há cobertura determinística ou pendência interpretativa para fundamentar.", []

    if analisador is None:
        raise ParecerIndisponivel("Configure um provedor de IA para concluir os apontamentos interpretativos.")

    try:
        interpretativo, referencias = _gerar_por_grupos_ia(
            contexto, analisador, salvar_contexto, concorrencia=concorrencia)
    except ParecerIndisponivel:
        salvar_contexto()
        raise
    salvar_contexto(persistir=False)
    combinar = _reunir_fundamentos(fundamento, interpretativo)
    return combinar, referencias
