"""Benefício potencialmente aplicável e não declarado pelo fornecedor (auditoria A07).

Procura, sem depender do cBenef/cClassTrib declarado, reduções que o produto pode ter e que a nota não aplicou:
- RICMS/SP, Anexo II, art. 3º (cesta básica, carga de 7%): NCM e descrição pela tabela da Sefaz (``cesta.inciso_art3``);
- RICMS/SP, Anexo II, art. 39 (carga de 12% na saída de fabricante ou atacadista): capítulo do NCM (``mapa-art39.json``);
- LC 214/2025, art. 125 e Anexo I (alíquota zero, cClassTrib 200003): NCM do anexo sem condição pendente e o produto
  nomeado na descrição.

Resultado é sempre indício não bloqueante ("confirmar condições"): nunca erro e nunca conformidade.
Pendente: termos de descrição por inciso do art. 39 (validar com o contador); arroz para consumidor final
(Anexo I, art. 168); hortifrutigranjeiros isentos (Anexo I, art. 36), sem tabela estruturada; gravidade do indício.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from .cesta import ART3, MAPA_ART39, carga_operacao, classificar_inciso_art39, inciso_art3
from .ibscbs import _merito_anexo_lc214, reducao_oficial
from .models import Item, Nota
from .vigencias import vigencia_cobre

ART39 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"
PREFIXO = "Benefício potencialmente aplicável não declarado — confirmar condições: "
_CFOP_VENDA = {"101", "102", "103", "104", "105", "106", "401", "402", "403", "405"}
_CRT_SIMPLES = {"1", "2", "4"}
_CARGA_ART3, _CARGA_ART39 = Decimal("7"), Decimal("12")
_PALAVRAS_GENERICAS = {"TIPO", "PARA", "COMUMENTE", "DENOMINADO", "PRODUTO", "OUTRO", "OUTRA", "EXCETO", "BAIXO",
                       "TEOR", "PESSOA", "FORMULA", "PREPARACAO", "MISTURA"}


def _raiz(palavra: str) -> str:
    """Singular aproximado: FEIJOES→FEIJAO, PAES→PAO, QUEIJOS→QUEIJO."""
    if palavra.endswith(("OES", "AES")):
        return palavra[:-3] + "AO"
    return palavra[:-1] if len(palavra) > 4 and palavra.endswith("S") else palavra


def _palavras(texto: str) -> list[str]:
    limpo = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper()
    return [r for r in (_raiz(p) for p in re.findall(r"[A-Z]{4,}", limpo)) if r not in _PALAVRAS_GENERICAS]


def _produto_nomeado(descricao_anexo: str, descricao_item: str) -> bool:
    """O item nomeia o produto do anexo? Exige o substantivo principal (primeira palavra distintiva do trecho
    inicial da descrição legal, antes de NCM e qualificações)."""
    cabeca = re.split(r",| das? | dos? | classificad| em conformidade", descricao_anexo, maxsplit=1)[0]
    principais = _palavras(cabeca)
    return bool(principais) and principais[0] in set(_palavras(descricao_item))


def _icms(nota: Nota, item: Item, excluir_art39: bool) -> list[str]:
    operacao = carga_operacao(item)
    if operacao is None or nota.emissao is None:
        return []
    carga = operacao[0]
    achado = inciso_art3(item.ncm, item.descricao) if vigencia_cobre("cesta_art3", nota.emissao) else None
    if achado and not (achado[0] == "XXVI" and nota.ind_final == "1") and carga > _CARGA_ART3:
        return [f"{PREFIXO}RICMS/SP, Anexo II, art. 3º, inciso {achado[0]} (cesta básica, carga de 7%; cBenef "
                f"SP020030); a nota aplica carga de {carga:g}%. Confirme o produto e a ressalva do inciso. {ART3}"]
    if excluir_art39 or nota.ind_final == "1" or not vigencia_cobre("art39", nota.emissao):
        return []
    inciso = classificar_inciso_art39(item.ncm)
    if inciso and carga > _CARGA_ART39:
        descricao = MAPA_ART39["incisos"][inciso].get("descricao", "")
        return [f"{PREFIXO}RICMS/SP, Anexo II, art. 39, inciso {inciso} ({descricao}; carga de 12%; cBenef SP020390), "
                f"pelo capítulo do NCM; a nota aplica carga de {carga:g}%. Depende de o emitente ser fabricante ou "
                f"atacadista e da descrição exigida pelo inciso, não conferida. {ART39}"]
    return []


def _ibscbs(nota: Nota, item: Item) -> list[str]:
    campos = item.ibscbs or {}
    if campos.get("cClassTrib") != "000001" or reducao_oficial("200003", "200", nota.emissao) is None:
        return []
    divergencia, pendencia, linha, _ = _merito_anexo_lc214(item.ncm, "200003", item.descricao)
    if divergencia or pendencia or not linha or not _produto_nomeado(linha["descricao"], item.descricao):
        return []
    return [f"{PREFIXO}LC 214/2025, art. 125, Anexo I, item {linha['item']} (alíquota zero do IBS e da CBS, cClassTrib "
            f"200003); a nota usa cClassTrib 000001 (tributação integral). Confirme o produto com o fornecedor."]


def alertas_beneficio_nao_declarado(nota: Nota, item: Item, excluir_art39: bool = False,
                                    excluir_icms: bool = False) -> list[str]:
    """Indícios de benefício que o fornecedor não aplicou (venda interna SP, regime normal, sem cBenef).

    ``excluir_art39`` evita repetir o art. 39 quando a triagem do perfil atacadista já o apontou;
    ``excluir_icms`` deixa o ICMS a cargo de uma conferência específica (pescado com alternativas).
    """
    cfop = item.cfop or ""
    if (nota.uf_emitente != "SP" or nota.uf_destinatario != "SP" or not cfop.startswith("5")
            or cfop[1:] not in _CFOP_VENDA or nota.crt in _CRT_SIMPLES or (item.cbenef or "").strip()):
        return []
    icms = _icms(nota, item, excluir_art39) if item.cst in {"00", "20"} and not excluir_icms else []
    return icms + _ibscbs(nota, item)
