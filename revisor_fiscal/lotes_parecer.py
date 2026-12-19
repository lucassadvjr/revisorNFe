"""Particionamento e retomada do parecer com o contexto de cada grupo."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from collections import deque
from collections.abc import Callable, Iterator
import hashlib
import re

from . import pmpf_pesquisa, parametros, tabela_loja, pesquisa_web
from .parametros_analista import premissa as premissa_analista
from .llm_analyzer import (
    INSTRUCOES, PARAMETROS_PARECER, AnalisadorContextual, ParecerInconsistente, ParecerIndisponivel,
    _preparar_contexto, gerar_com_origem,
)
from .chave_fiscal import chave_fiscal
from .fundamentos_deterministicos import contexto_interpretativo, gerar_fundamentos
from .memoria_parecer import MemoriaParecer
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
    # A22: itens de mesma chave fiscal ficam no mesmo grupo (a divisão por posição misturava perfis).
    chaves = [chave_fiscal(i) for i in itens]
    primeira = {c: chaves.index(c) for c in chaves}
    itens = [itens[k] for k in sorted(range(len(itens)), key=lambda k: (primeira[chaves[k]], k))]
    chaves = [chaves[k] for k in sorted(range(len(chaves)), key=lambda k: (primeira[chaves[k]], k))]
    # Corta na fronteira de chave mais próxima do meio; com uma chave só, pela posição.
    fronteiras = [k for k in range(1, len(itens)) if chaves[k] != chaves[k - 1]]
    meio = min(fronteiras, key=lambda k: (abs(k - len(itens) / 2), k)) if fronteiras else len(itens) // 2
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


def parametros_do_parecer(dados: dict, config: dict | None = None) -> dict:
    """Premissas aplicadas ao parecer e a identificação SHA-256 do conjunto.

    O texto inclui os parâmetros fixos do projeto, as tolerâncias desta revisão e os parâmetros do
    revisor (instruções, pesquisa na web, domínios e, se houver, a tabela fiscal da loja): a mesma nota
    revisada com margens ou parâmetros diferentes gera identificações diferentes.
    """
    conteudo = PARAMETROS_PARECER.rstrip() + "\n\n## Tolerâncias desta revisão\n" + premissa_tolerancias(dados) + "\n"
    if dados.get("parametros_analista"):
        conteudo += "\n## Parâmetros do analista nesta revisão\n" + premissa_analista(dados["parametros_analista"]) + "\n"
    registro = _registro_parametros(config if config is not None else config_atual())
    assinatura = hashlib.sha256((conteudo + "\n" + registro["sha256"]).encode("utf-8")).hexdigest()
    return {**registro, "sha256": assinatura, "conteudo": conteudo, "tolerancias": tolerancias_da_revisao(dados).valores()}


def _gerar_por_grupos_ia(dados: dict, analisador: AnalisadorContextual, salvar: Callable[[], None], *, concorrencia: int = 2) -> tuple[str, list[str]]:
    """Reutiliza grupos concluídos com o mesmo contexto, provedor e modelo."""
    ordem = {}
    itens_por_grupo = {}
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
        itens_por_grupo[chave] = numeros
        if chave in parciais:
            concluidos.extend(numeros)
        else:
            pendentes.append((chave, numeros, grupo))

    # Com a memória entre revisões, cada item vira um grupo: a assinatura identifica um produto.
    for grupo in (grupos(dados, limite=1) if isinstance(analisador, MemoriaParecer) else grupos(dados)):
        agendar(grupo)
    ativos = {}
    falha = None
    with ThreadPoolExecutor(max_workers=concorrencia) as executor:
        while True:
            while pendentes and falha is None and len(ativos) < concorrencia:
                chave, numeros, grupo = pendentes.popleft()
                tarefa = executor.submit(gerar_com_origem, analisador, grupo)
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
    dados["respostas_ia_parecer"] = [
        {"itens": itens_por_grupo[chave], **(parciais[chave][2] if len(parciais[chave]) > 2 else
         {"provedor": None, "modelo": None, "via_reserva": None})}
        for chave in chaves
    ]
    dados["parametros_parecer"] = parametros_do_parecer(dados, config_atual())
    dados.pop("grupos_subdivididos", None)
    dados.pop("pareceres_parciais", None)
    return "\n\n".join(textos), list(dict.fromkeys(referencias))


def campos_origem_parecer(dados: dict) -> dict[str, str]:
    """Resume a autoria do parecer sem atribuir uma resposta legada ao provedor configurado."""
    if not dados.get("parecer_usa_ia"):
        return {"origem_parecer": "motor", "modelo_parecer": "regras determinísticas"}
    origens = {(r["provedor"], r["modelo"]) for r in dados.get("respostas_ia_parecer", [])}
    if len(origens) > 1:
        return {"origem_parecer": "misto", "modelo_parecer": "múltiplas origens"}
    provedor, modelo = next(iter(origens), (None, None))
    return {"origem_parecer": provedor or "nao_registrada", "modelo_parecer": modelo or "modelo não registrado"}


def config_atual() -> dict:
    """Parâmetros do revisor vigentes no momento do registro."""
    return parametros.carregar()


def _registro_parametros(config: dict) -> dict:
    """Premissas do parecer: PARAMETROS_PARECER.md + parâmetros do revisor, com SHA-256 conjunto."""
    revisor = {chave: config.get(chave) for chave in ("instrucoes", "pesquisa_web", "dominios_oficiais")}
    tabela = tabela_loja.resumo(tabela_loja.carregar())
    # A tabela da loja só entra na assinatura quando existe: pareceres sem tabela mantêm o mesmo SHA-256.
    extra = f"\ntabela_loja:{tabela['sha256']}" if tabela else ""
    assinatura = hashlib.sha256((PARAMETROS_PARECER + "\n" + parametros.assinatura(config) + extra).encode("utf-8")).hexdigest()
    registro = {"sha256": assinatura, "conteudo": PARAMETROS_PARECER,
                "sha256_documento": hashlib.sha256(PARAMETROS_PARECER.encode("utf-8")).hexdigest(),
                "parametros_revisor": revisor, "sha256_parametros_revisor": parametros.assinatura(config)}
    if tabela:
        registro["tabela_loja"] = {k: tabela[k] for k in ("fonte", "sha256", "importado_em", "linhas")}
    return registro


def gerar_por_grupos(dados: dict, analisador: AnalisadorContextual | None, salvar: Callable[[], None], *, concorrencia: int = 2) -> tuple[str, list[str]]:
    """Combina fundamentos mecânicos locais com análise IA apenas interpretativa."""
    config = parametros.carregar()
    dados.pop("respostas_ia_parecer", None)
    if config["instrucoes"]:
        dados["instrucoes_revisor"] = config["instrucoes"]
    else:
        dados.pop("instrucoes_revisor", None)
    buscar = getattr(analisador, "pesquisar", None)
    if config["pesquisa_web"] and callable(buscar):
        # Linha de pauta de bebidas que o recorte local não tem: a IA pesquisa a portaria vigente.
        pmpf_pesquisa.aplicar(dados, buscar, resolver=pesquisa_web.url_final)
    if config["pesquisa_web"] and callable(buscar) and "pesquisa_web" not in dados:
        provedor_busca = getattr(buscar, "__self__", None)
        provedor = getattr(provedor_busca, "provedor", None)
        modelo = getattr(provedor_busca, "modelo", None)
        identidade = (provedor, modelo) if isinstance(provedor, str) and isinstance(modelo, str) else None
        pesquisa_web.pesquisar(dados, buscar, identidade_cache=identidade)  # retomada usa o registro em dados
    if "pesquisa_web" in dados:
        dados["estado_pesquisa_fiscal"] = ("pesquisa registrada" if dados["pesquisa_web"].get("perguntas")
                                         else "sem perguntas elegíveis")
    elif config["pesquisa_web"]:
        dados["estado_pesquisa_fiscal"] = "provedor sem pesquisa web"
    else:
        dados["estado_pesquisa_fiscal"] = "pesquisa web desativada"
    fundamento = gerar_fundamentos(dados)
    contexto = contexto_interpretativo(dados)
    dados["parecer_deterministico"] = fundamento
    contexto["parecer_deterministico"] = fundamento
    dados["parecer_usa_ia"] = bool(contexto.get("itens"))

    def salvar_contexto(*, persistir: bool = True) -> None:
        for chave in ("grupos_subdivididos", "pareceres_parciais", "progresso_parecer",
                      "parametros_parecer", "respostas_ia_parecer"):
            if chave in contexto:
                dados[chave] = contexto[chave]
            else:
                dados.pop(chave, None)
        if persistir:
            salvar()

    if not contexto.get("itens"):
        dados["parametros_parecer"] = parametros_do_parecer(dados, config)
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
