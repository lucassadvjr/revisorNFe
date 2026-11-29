"""Triagem documental da cesta básica paulista na edição de setembro de 2026."""
from decimal import Decimal
import re

from .cadastro import Contexto
from .models import Item, Nota, Regime
from .vigencias import aviso_sem_vigencia, vigencia_cobre

ART3 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx"
ART39 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"
RC_ALHO = "https://legislacao.fazenda.sp.gov.br/Paginas/RC6411_2015.aspx"
RC_CEBOLA = "https://legislacao.fazenda.sp.gov.br/Paginas/RC32896_2025.aspx"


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


def conferir_cesta(nota: Nota, item: Item, destinatario: Regime, contexto: Contexto = Contexto()) -> list[str]:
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
        if abs(carga - 7) > Decimal("0.01"):
            mensagens.append(f"Carga nominal de {carga:.2f}% (alíquota {aliquota}% e redução {reducao}%). Diverge dos 7% do art. 3º associado a SP020030. {ART3}")
    elif item.cst not in {"40", "41"}:
        mensagens.append("Conferir pICMS e pRedBC para apurar a carga nominal do item.")
    return mensagens + conferir_art39(nota, item, destinatario, contexto)


def conferir_art39(nota: Nota, item: Item, destinatario: Regime, contexto: Contexto) -> list[str]:
    """Investiga o fundamento alternativo independentemente do código declarado."""
    if contexto.atividade == "atacadista" and item.cbenef and item.cbenef != "SP020390":
        # Outro código declarado exige validação própria, inclusive se desconhecido.
        return []
    if (item.cst in {"40", "41", "60"} or nota.uf_emitente != "SP" or nota.uf_destinatario != "SP" or not nota.emissao
            or not item.cfop.startswith("5") or not re.fullmatch(r"[0-9]{8}", item.ncm)):
        return []
    incisos = {"03":"I", "04":"II", "07":"III", "08":"IV", "11":"VI", "12":"VII",
               "15":"VIII", "16":"IX", "17":"X", "18":"XI", "19":"XII", "20":"XIII", "21":"XIV"}
    inciso = incisos.get(item.ncm[:2])
    if "0902" <= item.ncm[:4] <= "0910":
        inciso = "V"
    elif item.ncm in ("22090000", "22029900"):
        inciso = "XV" if item.ncm == "22090000" else "XVI"
    if not inciso or item.ncm.startswith("20091") or item.ncm in ("04011010", "04012010", "04031000", "04039000", "04032000"):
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
            comparacao = "coincide com" if carga.quantize(Decimal("0.01")) == 12 else "difere de"
            mensagens.append(f"Art. 39: a carga calculada de {carga:.2f}% {comparacao} 12% após redução. "
                             f"Alíquota informada: {item.aliquota}%. A coincidência numérica não comprova o enquadramento.")
        else:
            mensagens.append("Art. 39: dados insuficientes para comparar a carga com 12%.")
    return mensagens
