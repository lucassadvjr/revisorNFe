"""Enquadramento jurídico paulista de pescados, separado da conferência de valores."""
from datetime import date
import re
import unicodedata

from .cadastro import Contexto
from .models import Item, Nota, Regime

ART391 = "https://legislacao.fazenda.sp.gov.br/Paginas/art391.aspx"
ART428 = "https://legislacao.fazenda.sp.gov.br/Paginas/art427.aspx"
ART3 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx"
ART39 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"
ART40 = "https://legislacao.fazenda.sp.gov.br/Paginas/an3art040.aspx"
RC30076 = "https://legislacao.fazenda.sp.gov.br/Paginas/RC30076_2024.aspx"
RC33622 = "https://legislacao.fazenda.sp.gov.br/Paginas/RC33622_2026.aspx"

INICIO_RECORTE = date(2018, 12, 1)
TEXTO_ATUAL_ART391 = date(2026, 6, 3)
FIM_BENEFICIOS = date(2026, 12, 31)
CNAES_EXCLUIDOS = frozenset({"1020101", "1020102"})
POSICOES_PEIXE = frozenset({"0302", "0303", "0304"})
CFOPS_VENDA = frozenset({"5101", "5102"})
TRATAMENTOS_REDUCAO = frozenset({"SP020030", "SP020390"})
_PROCESSADO = re.compile(r"\b(?:COZID[OA]S?|ENLATAD[OA]S?|EMPANAD[OA]S?|TEMPERAD[OA]S?|CONSERVA)\b")


def _estado_diferimento(nota: Nota, item: Item, contexto: Contexto, finalidade: str) -> tuple[str, str]:
    if nota.emissao is None or nota.emissao < INICIO_RECORTE:
        return "cobertura_insuficiente", "Conferir a redação histórica dos arts. 391 e 428 na emissão."
    if nota.finalidade_nfe != "1" or nota.tipo_operacao != "1" or item.cfop not in CFOPS_VENDA:
        return "inconclusivo", "Confirmar a natureza da saída. A triagem cobre vendas internas com NF-e normal."
    if nota.destino_operacao not in (None, "1"):
        return "inconclusivo", "Confirmar a rota interna. O idDest diverge das UFs."
    if contexto.cnae in CNAES_EXCLUIDOS:
        return "afastado", f"O CNAE principal informado ({contexto.cnae}) consta da exclusão do art. 391."
    if (nota.ind_final == "1" and finalidade in {"revenda", "industrializacao"}
            or nota.ind_final == "0" and finalidade in {"uso_consumo", "ativo"}):
        return "inconclusivo", "Confirmar a destinação, pois a finalidade informada diverge do indFinal do XML."
    if nota.ind_final == "1" or finalidade in {"uso_consumo", "ativo"}:
        return "afastado", "A destinação a consumidor ou usuário final impede o diferimento nesta saída (art. 428, I)."
    if contexto.atividade == "varejista":
        return "afastado", "A saída do estabelecimento varejista é hipótese de encerramento (art. 391, III)."
    if not contexto.cnae:
        return "inconclusivo", "Confirmar o CNAE principal do estabelecimento emitente na data da emissão."
    if contexto.atividade != "atacadista":
        return "inconclusivo", ("Comprovar a atividade efetiva do emitente e se a operação é saída de produto "
                               "resultante de industrialização (art. 391, IV). O CFOP não comprova esse fato.")
    if finalidade not in {"revenda", "industrializacao"} or nota.ind_final != "0" or nota.ind_ie_destinatario != "1":
        return "inconclusivo", "Confirmar a destinação para revenda ou insumo e a condição de contribuinte do destinatário."
    return "aplicavel", ("Pelos dados informados, a saída interna para revenda ou insumo mantém o diferimento. "
                        "Confirmar o cadastro e que nenhuma hipótese dos arts. 391 e 428 ocorreu.")


def _alternativas(emissao: date | None, contexto: Contexto, diferimento: str) -> list[dict[str, str]]:
    cesta_no_recorte = emissao is not None and date(2023, 1, 16) <= emissao <= FIM_BENEFICIOS
    cesta = "condicional" if cesta_no_recorte else "cobertura_insuficiente"
    texto_cesta = (
        "Avaliar carga de 7% na saída tributada, observadas as condições do art. 3º, VIII."
        if cesta_no_recorte else "Confirmar a redação e a vigência do art. 3º, VIII na emissão."
    )
    art39 = "afastado_se_cesta" if cesta_no_recorte else "cobertura_insuficiente"
    alternativas = [
        {"rotulo": "Cesta básica · Anexo II, art. 3º, VIII", "estado": cesta,
         "motivo": texto_cesta, "fonte": ART3},
        {"rotulo": "Redução · Anexo II, art. 39, I", "estado": art39, "fonte": ART39,
         "motivo": "A carga de 12% não comprova o artigo 39. O § 1º afasta o benefício se houver outro aplicável."},
    ]
    if diferimento == "aplicavel":
        alternativas[0]["motivo"] += " Avaliar no momento próprio do lançamento do imposto diferido."
    if contexto.cnae in CNAES_EXCLUIDOS or not contexto.cnae:
        alternativas.append(
            {"rotulo": "Crédito outorgado · Anexo III, art. 40, § 5º", "estado": "condicional", "fonte": ART40,
             "motivo": ("Conferir CNAE principal, exercício da atividade correspondente, tributação da saída, opção "
                        "do estabelecimento e vigência. Crédito na apuração do emitente.")},
        )
    return alternativas


def conferir_icms_pescado(
    nota: Nota, item: Item, contexto: Contexto, finalidade_compra: str, regime_emitente: Regime,
) -> dict[str, object] | None:
    """Compara a declaração com o art. 391 e lista hipóteses legais independentes dos alertas."""
    if (nota.uf_emitente, nota.uf_destinatario) != ("SP", "SP"):
        return None
    if not re.fullmatch(r"(?:030[1-8]|1604|1605)[0-9]{4}", item.ncm):
        return None

    descricao = unicodedata.normalize("NFKD", item.descricao).encode("ascii", "ignore").decode().upper()
    posicao = item.ncm[:4]
    fontes = [{"rotulo": "RICMS/SP · art. 391", "url": ART391}, {"rotulo": "RICMS/SP · art. 428", "url": ART428}]
    if nota.emissao and nota.emissao >= date(2024, 8, 21):
        fontes.append({"rotulo": "RC 30076/2024 · produtor rural e filé de tilápia", "url": RC30076})
    if nota.emissao and nota.emissao >= date(2026, 11, 16):
        fontes.append({"rotulo": "RC 33622/2026 · pescado, redução e crédito outorgado", "url": RC33622})
    inicio = (
        TEXTO_ATUAL_ART391 if nota.emissao and nota.emissao >= TEXTO_ATUAL_ART391 else INICIO_RECORTE
    )
    evidencia: dict[str, object] = {
        "fonte": ART391,
        "vigencia": inicio.isoformat(),
        "fontes": fontes,
        "declarado": {"cst": item.cst, "csosn": item.csosn, "cbenef": item.cbenef, "valor_icms": item.valor_icms},
        "limites": ("Triagem das posições 0302, 0303 e 0304 e vendas internas SP–SP. Respostas a consultas "
                   "têm contexto próprio. Comprovar atividade e cadastro na emissão, composição, cadeia, "
                   "isenções e regimes especiais. A aritmética do XML é verificada em separado."),
    }
    if posicao in {"0301", "0306", "0307"}:
        estado, motivo = "afastado", "Peixe vivo, crustáceo ou molusco declarado, fora da descrição do art. 391."
    elif posicao not in POSICOES_PEIXE or _PROCESSADO.search(descricao):
        estado, motivo = "cobertura_insuficiente", "Conferir espécie, composição e preparação pela ficha técnica."
    else:
        estado, motivo = _estado_diferimento(nota, item, contexto, finalidade_compra)
    evidencia["diferimento"] = {"estado": estado, "motivo": motivo}
    evidencia["alternativas"] = (
        _alternativas(nota.emissao, contexto, estado) if posicao in POSICOES_PEIXE and not _PROCESSADO.search(descricao) else []
    )

    if estado == "afastado" and item.cst == "51":
        situacao = "divergente"
        resumo = motivo + " O XML declara CST 51. Solicitar o fundamento do diferimento declarado."
    elif estado == "aplicavel" and item.cbenef in TRATAMENTOS_REDUCAO:
        situacao = "divergente"
        resumo = (motivo + f" O XML declara a redução {item.cbenef}. Confirmar a hipótese legal "
                  "e solicitar correção se a operação estiver no art. 391.")
    elif estado == "aplicavel" and item.cst != "51" and regime_emitente not in {Regime.SIMPLES_NACIONAL, Regime.MEI}:
        situacao = "divergente"
        resumo = f"{motivo} O CST declarado ({item.cst or 'ausente'}) não representa o diferimento esperado."
    elif estado == "aplicavel" and item.cst == "51":
        situacao, resumo = "confere", motivo
    elif estado == "afastado" and item.cbenef == "SP020390" and evidencia["alternativas"] and (
        nota.emissao is not None and date(2023, 1, 16) <= nota.emissao <= FIM_BENEFICIOS
    ):
        situacao = "inconclusivo"
        resumo = (motivo + " O XML declara o art. 39. Confrontar a prioridade do art. 3º, VIII "
                  "se atendidas as condições da cesta básica, ainda que a conta esteja correta.")
    else:
        situacao, resumo = ("inconclusivo" if estado in {"aplicavel", "afastado"} else estado), motivo
        if estado == "afastado":
            resumo += " Confirmar o fundamento da tributação declarada antes de validar o enquadramento."
        elif estado == "aplicavel":
            resumo += " Conferir a representação fiscal para o regime do emitente."
    evidencia.update(estado=situacao, resumo=resumo)
    return evidencia


def alertas_icms_pescado(diagnostico: dict[str, object]) -> list[str]:
    """Emite pendência jurídica com código estável pelo registro comum de regras."""
    if diagnostico["estado"] == "confere":
        return []
    return [f"ICMS do pescado · enquadramento jurídico: {diagnostico['resumo']} {ART391}"]
