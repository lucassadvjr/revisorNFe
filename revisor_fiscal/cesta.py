"""Triagem documental da cesta básica paulista na edição de setembro de 2026."""
from decimal import Decimal
import json
import re
from pathlib import Path
from typing import Any

from .cadastro import Contexto
from .models import Item, Nota, Regime
from .tolerancias import PADRAO, Tolerancias
from .vigencias import aviso_sem_vigencia, vigencia_cobre

ART3 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx"
ART39 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"
RC_ALHO = "https://legislacao.fazenda.sp.gov.br/Paginas/RC6411_2015.aspx"
RC_CEBOLA = "https://legislacao.fazenda.sp.gov.br/Paginas/RC32896_2025.aspx"
CAMINHO_MAPA_ART39 = Path(__file__).resolve().parents[1] / "mapa-art39.json"


def _carregar_mapa_art39() -> dict[str, Any]:
    """Carrega o mapa de triagem versionado sem criar novos enquadramentos."""
    dados = json.loads(CAMINHO_MAPA_ART39.read_text(encoding="utf-8"))
    if (dados.get("versao") != 1 or not str(dados.get("fonte", "")).startswith("https://")
            or set(dados.get("incisos", {})) != set(("I", "II", "III", "IV", "V", "VI", "VII", "VIII",
                                                        "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI"))):
        raise ValueError("Mapa do art. 39 ausente ou inválido.")
    return dados


MAPA_ART39: dict[str, Any] = _carregar_mapa_art39()


def classificar_inciso_art39(ncm: str) -> str | None:
    """Aplica literalmente o mapa de capítulos legado e suas exclusões declaradas."""
    if not re.fullmatch(r"[0-9]{8}", ncm):
        return None
    for exclusao in MAPA_ART39.get("exclusoes_gerais", []):
        if exclusao.get("ncm") == ncm or ncm.startswith(exclusao.get("prefixo_ncm", "!")):
            return None
    for inciso, regra in MAPA_ART39["incisos"].items():
        if ncm in regra.get("ncm_exatos", ()):
            return inciso
        if any(ncm.startswith(prefixo) for prefixo in regra.get("prefixos_ncm", ())):
            if any(ncm == excluido for excluido in regra.get("exclusoes_ncm", ())):
                return None
            if any(ncm.startswith(prefixo) for prefixo in regra.get("exclusoes_prefixo_ncm", ())):
                return None
            return inciso
        posicao = ncm[:4]
        if any(intervalo["inicio"] <= posicao <= intervalo["fim"]
               for intervalo in regra.get("posicoes_ncm", ())):
            return inciso
    return None


def carga_xml(item: Item) -> Decimal | None:
    """Calcula a carga sobre a base integral, usando os percentuais do XML.

    No CST 00 o leiaute não tem pRedBC (MOC N02), então a redução ausente vale 0.
    Nos demais CST com redução (20, 70), a ausência de pRedBC deixa a carga inconclusiva.
    """
    if item.cst in {"40", "41"}:
        return None
    reducao = "0" if item.cst == "00" and item.reducao is None else item.reducao
    valores = (item.aliquota, reducao)
    if not all(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,4})?", v or "") for v in valores):
        return None
    aliquota, reducao = map(Decimal, valores)
    return aliquota * (1 - reducao / 100) if max(aliquota, reducao) <= 100 else None


def conferir_cesta(nota: Nota, item: Item, destinatario: Regime, contexto: Contexto = Contexto(),
                   *, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Confronta a declaração com um recorte datado e sinaliza lacunas."""
    if item.cbenef != "SP020030" or nota.uf_emitente != "SP" or nota.uf_destinatario != "SP":
        return []
    if not nota.emissao:
        return ["Revisar a vigência do rol da cesta básica para a emissão."]
    if not vigencia_cobre("cesta_art3", nota.emissao):
        return [aviso_sem_vigencia("cesta_art3", nota.emissao)]
    if not item.cfop.startswith("5"):
        return ["Confirmar a natureza da operação antes de aplicar a cesta básica."]
    palavras = item.descricao.upper().split()
    if item.ncm == "07122000" and "CEBOLA" in palavras:
        mensagens = [f"Cebola não consta como tal no rol do art. 3º. Revisar SP020030. {ART3}",
                     f"Conferir secagem e ingredientes na ficha técnica. A RC 32896/2025 examina cebola seca mecanicamente e a isenção do Anexo I. {RC_CEBOLA}"]
    elif item.ncm == "07032090" and "ALHO" in palavras:
        mensagens = [f"Alho consta no inciso VI. Conferir ingredientes do produto picado: conservantes ou temperos podem afastar o enquadramento. {ART3} {RC_ALHO}"]
    else:
        # TODO: ampliar o catálogo com os demais incisos do artigo 3º.
        mensagens = [f"Produto sem correspondência verificada no recorte local. Conferir descrição, classificação e inciso do art. 3º antes de aceitar SP020030. {ART3}"]
    carga = carga_xml(item)
    if carga is not None:
        aliquota, reducao = item.aliquota, item.reducao
        if abs(carga - 7) > tolerancias.carga_pontos_pct:
            mensagens.append(f"Carga nominal de {carga:.2f}% (alíquota {aliquota}% e redução {reducao}%). Diverge dos 7% do art. 3º associado a SP020030. {ART3}")
    elif item.cst not in {"40", "41"}:
        mensagens.append("Conferir pICMS e pRedBC para apurar a carga nominal do item.")
    return mensagens + conferir_art39(nota, item, destinatario, contexto, tolerancias=tolerancias)


def conferir_art39(nota: Nota, item: Item, destinatario: Regime, contexto: Contexto,
                   *, tolerancias: Tolerancias = PADRAO) -> list[str]:
    """Investiga o fundamento alternativo independentemente do código declarado."""
    if contexto.atividade == "atacadista" and item.cbenef and item.cbenef != "SP020390":
        # Outro código declarado exige validação própria, inclusive se desconhecido.
        return []
    if (item.cst in {"40", "41", "60"} or nota.uf_emitente != "SP" or nota.uf_destinatario != "SP" or not nota.emissao
            or not item.cfop.startswith("5") or not re.fullmatch(r"[0-9]{8}", item.ncm)):
        return []
    inciso = classificar_inciso_art39(item.ncm)
    if not inciso:
        return []
    if not vigencia_cobre("art39", nota.emissao):
        # Fora da janela carregada, o item não pode desaparecer da triagem sem aviso.
        return [aviso_sem_vigencia("art39", nota.emissao)]
    mensagens = []
    mensagens.extend(contexto.avaliar())
    if nota.ind_final == "1" or destinatario in (Regime.SIMPLES_NACIONAL, Regime.MEI):
        mensagens.append(f"Art. 39 exclui consumidor final e destinatário do Simples. Há impedimento nos dados informados. {ART39}")
    elif contexto.atividade in ("varejista", "outra"):
        mensagens.append(f"Art. 39: impedimento pela atividade efetiva declarada. Conferir a atividade da saída. {ART39}")
    else:
        mensagens.append(f"Hipótese SP020390, art. 39, inciso {inciso} (carga de 12%). Confirmar a descrição exigida pelo inciso e a ausência de outro benefício aplicável ao produto (§ 1º). Conferir as demais condições e exclusões dos §§ 1º, 4º e 5º. indFinal={nota.ind_final or 'ausente'}. {ART39}")
        if destinatario == Regime.A_CONFIRMAR:
            mensagens.append(f"Art. 39: análise pendente. Verifique se o destinatário era optante do Simples na emissão antes de concluir sobre o benefício. {ART39}")
        carga = carga_xml(item)
        if carga is not None:
            # Preserve a comparação legada em duas casas para o limite padrão.
            if tolerancias.carga_pontos_pct == PADRAO.carga_pontos_pct:
                coincide = carga.quantize(Decimal("0.01")) == 12
            else:
                coincide = abs(carga - 12) <= tolerancias.carga_pontos_pct
            comparacao = "coincide com" if coincide else "difere de"
            mensagens.append(f"Art. 39: a carga calculada de {carga:.2f}% {comparacao} 12% após redução. "
                             f"Alíquota informada: {item.aliquota}%. A coincidência numérica não comprova o enquadramento.")
        else:
            mensagens.append("Art. 39: dados insuficientes para comparar a carga com 12%.")
    return mensagens
