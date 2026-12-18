"""Conferência documental do PMPF unitário goiano, sem determinar incidência.

IN 001/2019-SIF, art. 1º, §§ 1º a 4º; IN 128/2026-SIF, art. 1º e
Anexo I (efeitos em 01/11/2026); RCTE Anexo VIII, art. 40, § 1º, I.
Recorte de quatro linhas com GTIN unitário e identidade textual exata.
Em conflito de descrição e GTIN, a IN dá primazia à descrição: aqui o
validador se abstém em vez de tentar resolver o conflito. Packs, outras
modalidades, preços especiais e demais linhas da pauta ficam pendentes.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

from .gtin import gtin_valido
from .models import Item, Nota
from .prova import prova

ARQUIVO = Path(__file__).resolve().parents[1] / "pmpf-go.json"
FONTE_BASE = "https://appasp.economia.go.gov.br/legislacao/arquivos/superintendencia/sif/in/IN_001_2019.htm"
_CENTAVO = Decimal("0.01")
_MOEDA = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,2})?")
_QUANTIDADE = re.compile(r"[0-9]{1,11}(?:\.[0-9]{1,4})?")


@dataclass(frozen=True)
class ReferenciaPmpfGO:
    """Preço por unidade e janela documentada de um GTIN."""

    pcms: str
    gtin: str
    descricao: str
    cest: str
    ncm: tuple[str, ...]
    preco: Decimal
    ato: str
    dispositivo: str
    fonte: str
    inicio: date
    fim: date | None
    consultado_em: date


def _data(valor: object) -> date:
    if not isinstance(valor, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", valor):
        raise ValueError("Data inválida")
    return date.fromisoformat(valor)


def _linha(dados: dict) -> ReferenciaPmpfGO:
    gtin, cest, ncm, preco = (dados[k] for k in ("gtin", "cest", "ncm", "preco"))
    if not isinstance(gtin, str) or not re.fullmatch(r"[0-9]{13}", gtin) or not gtin_valido(gtin):
        raise ValueError("GTIN inválido")
    if not isinstance(cest, str) or not re.fullmatch(r"[0-9]{7}", cest):
        raise ValueError("CEST inválido")
    if (not isinstance(ncm, list) or not ncm
            or any(not isinstance(n, str) or not re.fullmatch(r"[0-9]{8}", n) for n in ncm)
            or len(set(ncm)) != len(ncm)):
        raise ValueError("NCM inválido")
    if not isinstance(preco, str) or not _MOEDA.fullmatch(preco) or Decimal(preco) <= 0:
        raise ValueError("Preço inválido")
    if any(not isinstance(dados[k], str) or not dados[k].strip()
           for k in ("pcms", "descricao", "ato", "dispositivo", "fonte")):
        raise ValueError("Metadados ausentes")
    url = urlsplit(dados["fonte"])
    if url.scheme != "https" or url.netloc != "appasp.economia.go.gov.br":
        raise ValueError("Fonte GO oficial não reconhecida")
    inicio, consulta = _data(dados["inicio"]), _data(dados["consultado_em"])
    fim = None if dados["fim"] is None else _data(dados["fim"])
    if inicio > consulta or (fim is not None and fim < inicio):
        raise ValueError("Janela inválida")
    return ReferenciaPmpfGO(dados["pcms"], gtin, dados["descricao"], cest, tuple(ncm),
                            Decimal(preco), dados["ato"], dados["dispositivo"], dados["fonte"],
                            inicio, fim, consulta)


@lru_cache(maxsize=8)
def _carregar(caminho: Path) -> tuple[ReferenciaPmpfGO, ...]:
    try:
        itens = json.loads(caminho.read_text(encoding="utf-8"))["itens"]
        if not isinstance(itens, list) or not itens or any(not isinstance(i, dict) for i in itens):
            return ()
        linhas = tuple(_linha(i) for i in itens)
        if any(a.gtin == b.gtin and max(a.inicio, b.inicio) <= min(a.fim or date.max, b.fim or date.max)
               for i, a in enumerate(linhas) for b in linhas[i + 1:]):
            return ()
        return linhas
    except (OSError, UnicodeError, ValueError, KeyError, TypeError):
        return ()


def carregar_catalogo_pmpf_go(caminho: Path | None = None) -> tuple[ReferenciaPmpfGO, ...]:
    """Retorna linhas imutáveis; catálogo ausente, inválido ou ambíguo falha fechado."""
    return _carregar(ARQUIVO if caminho is None else caminho)


def _texto(valor: str) -> str:
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", valor.casefold())
                            if not unicodedata.combining(c)).split())


def conferir_pmpf_go(nota: Nota, item: Item) -> dict[str, object] | None:
    """Compara vBCST e PMPF unitário apenas no recorte interno documentado."""
    if ((nota.uf_emitente, nota.uf_destinatario) != ("GO", "GO")
            or nota.modelo != "55" or nota.emissao is None
            or nota.crt != "3" or nota.finalidade_nfe != "1" or nota.tipo_operacao != "1"
            or nota.destino_operacao != "1" or nota.ind_final != "0"
            or not nota.destinatario_empresa or nota.ind_ie_destinatario != "1"
            or (item.cst, item.grupo_icms) != ("10", "ICMS10")
            or item.cfop not in {"5401", "5403"} or item.origem != "0"
            or item.csosn is not None or item.cbenef or item.reducao is not None
            or item.v_icms_deson is not None or item.mot_des_icms is not None or item.diferimento
            or item.modalidade_base_st != "5" or item.mva_st is not None
            or item.reducao_st is not None):
        return None
    if (not item.gtin or item.gtin != item.gtin_trib
            or (item.u_com, item.u_trib) != ("UN", "UN")):
        return None
    observacoes = _texto(" ".join(filter(None, (nota.informacoes_complementares, nota.informacoes_fisco))))
    if re.search(r"\b(?:tare|regime especial|franqui\w*|preco sugerido|preco tabelado)\b", observacoes):
        return None
    candidatas = [linha for linha in carregar_catalogo_pmpf_go()
                  if linha.gtin == item.gtin and linha.cest == item.cest and item.ncm in linha.ncm
                  and linha.inicio <= nota.emissao <= linha.consultado_em
                  and (linha.fim is None or nota.emissao <= linha.fim)
                  and _texto(linha.descricao) == _texto(item.descricao)]
    if len(candidatas) != 1:
        return None
    ref = candidatas[0]
    if (any(not _QUANTIDADE.fullmatch(q or "") for q in (item.q_com, item.q_trib))
            or any(not _MOEDA.fullmatch(v or "") for v in (item.v_prod, item.base_icms_st))
            or any(v is not None and (not _MOEDA.fullmatch(v) or Decimal(v) != 0)
                   for v in (item.v_desc, item.v_frete, item.v_seg, item.v_outro, item.v_ipi))):
        return None
    quantidade = Decimal(item.q_com)
    if quantidade <= 0 or quantidade != quantidade.to_integral_value() or quantidade != Decimal(item.q_trib):
        return None
    base = (quantidade * ref.preco).quantize(_CENTAVO, rounding=ROUND_HALF_UP)
    if not 0 < Decimal(item.v_prod) <= base:
        return None
    diferenca = Decimal(item.base_icms_st) - base
    limite = ("Recorte de PMPF da unidade; não estima packs nem resolve conflito entre GTIN e descrição. "
              "Confirmar incidência, regime especial e eventual outra base aplicável.")
    return {
        "estado": "verificado" if abs(diferenca) <= _CENTAVO else "divergente",
        "pcms": ref.pcms, "gtin": ref.gtin, "preco": f"{ref.preco:.2f}",
        "unidades": str(int(quantidade)), "base_calculada": f"{base:.2f}",
        "base_xml": item.base_icms_st, "diferenca_base": f"{diferenca:.2f}",
        "tolerancia": str(_CENTAVO), "fonte": ref.fonte, "fonte_base": FONTE_BASE,
        "ato": ref.ato, "dispositivo": ref.dispositivo,
        "dispositivo_base": "IN 001/2019-SIF, art. 1º, §§ 1º a 4º",
        "inicio": ref.inicio.isoformat(), "fim": ref.fim.isoformat() if ref.fim else None,
        "consultado_em": ref.consultado_em.isoformat(),
        "limite": limite, "prova": prova("presumido", limite),
    }


def alertas_pmpf_go(conferencia: dict[str, object]) -> list[str]:
    """Emite indício de divergência, sem concluir infração fiscal."""
    if conferencia["estado"] == "divergente":
        return [f"PMPF de GO: vBCST diverge: XML R$ {conferencia['base_xml']}, "
                f"referência R$ {conferencia['base_calculada']}. Confirme modalidade, embalagem e regime especial."]
    return []
