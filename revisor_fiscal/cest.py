"""Consulta ao recorte de NCM e CEST extraído dos anexos do CONFAZ."""
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path

from .models import Item

FONTE_CEST = "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18"


def _data_iso(valor: str | None) -> date | None:
    try:
        return date.fromisoformat(valor) if valor else None
    except (TypeError, ValueError):
        return None


def _descricao(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto.casefold())
    sem_acentos = "".join(c for c in normalizado if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", sem_acentos))


def hash_snapshot(dados: dict) -> str:
    """Calcula o hash determinístico do snapshot sem incluir o próprio hash."""
    conteudo = {chave: valor for chave, valor in dados.items() if chave != "snapshot_sha256"}
    serializado = json.dumps(conteudo, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(serializado.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RegistroCEST:
    anexo: str
    item: str
    cest: str
    prefixos: tuple[str, ...]
    vigencia_inicio: str | None = None
    vigencia_fim: str | None = None
    anexo_derivado: bool = False  # anexo inferido pelo segmento do CEST; o snapshot não o trazia
    descricao: str = ""  # descrição do item no anexo, como extraída do Convênio

    @property
    def rotulo(self) -> str:
        """Texto usado nas referências: anexo (marcado quando derivado) e item."""
        anexo = f"Anexo {self.anexo}" + (", derivado do segmento" if self.anexo_derivado else "")
        return f"{self.cest} ({anexo}, item {self.item})"

    def vigencia_em(self, emissao: date | None) -> bool | None:
        """Avalia a vigência documentada. Retorna None se faltar evidência temporal."""
        inicio = _data_iso(self.vigencia_inicio)
        fim = _data_iso(self.vigencia_fim)
        if emissao is None or inicio is None or (self.vigencia_fim is not None and fim is None):
            return None
        if fim is not None and inicio > fim:
            return None
        return inicio <= emissao and (fim is None or emissao <= fim)


ANEXO_NAO_IDENTIFICADO = "não identificado"


def anexos_por_segmento(registros: list[dict]) -> dict[str, str]:
    """Mapeia o segmento do CEST (dois primeiros dígitos) ao anexo, só quando a relação é unívoca.

    No Convênio ICMS 142/18 cada segmento pertence a um único anexo. A extração do CONFAZ perdeu o
    anexo de parte dos registros; o segmento permite recuperá-lo sem inventar dado. Se o snapshot
    trouxer dois anexos para o mesmo segmento, o segmento fica fora do mapa (sem derivação).
    """
    vistos: dict[str, set[str]] = {}
    for linha in registros:
        anexo = linha.get("anexo")
        if anexo and anexo != ANEXO_NAO_IDENTIFICADO and len(str(linha.get("cest", ""))) == 7:
            vistos.setdefault(str(linha["cest"])[:2], set()).add(anexo)
    return {segmento: next(iter(anexos)) for segmento, anexos in vistos.items() if len(anexos) == 1}


@dataclass(frozen=True)
class CatalogoCEST:
    fonte: str
    consulta: str
    por_cest: dict[str, list[RegistroCEST]]
    por_prefixo: dict[str, list[RegistroCEST]]
    snapshot_sha256: str
    fonte_sha256: str | None
    registros_lidos: int | None
    registros_fora_extracao: int | None
    registros_sem_vigencia: int
    vigencia_por_registro: str
    validade_dias: int
    cobertura_legal_inicio: str | None = None
    cobertura_legal_fim: str | None = None

    def buscar(self, ncm: str, cest: str | None) -> list[RegistroCEST]:
        """Localiza o CEST informado ou candidatos pelo prefixo NCM."""
        if cest:
            return self.por_cest.get(cest, [])
        return list(dict.fromkeys(registro for tamanho in range(4, len(ncm) + 1)
                                  for registro in self.por_prefixo.get(ncm[:tamanho], [])))

    def cobre_emissao(self, emissao: date | None) -> bool:
        """Exige cobertura histórica atestada e extração contabilizada sem perdas."""
        inicio = _data_iso(self.cobertura_legal_inicio)
        fim = _data_iso(self.cobertura_legal_fim)
        consulta = _data_iso(self.consulta[:10])
        return bool(
            emissao and inicio and fim and consulta and inicio <= emissao <= fim <= consulta
            and self.origem_auditavel()
            and self.registros_fora_extracao == 0 and self.registros_sem_vigencia == 0
            and self.registros_lidos == sum(map(len, self.por_cest.values()))
        )

    def origem_auditavel(self) -> bool:
        """Indica se o snapshot declara fonte oficial e hash do conteúdo original."""
        return self.fonte == FONTE_CEST and bool(re.fullmatch(r"[a-f0-9]{64}", self.fonte_sha256 or ""))

    @classmethod
    def carregar(cls, caminho: Path, validade_dias: int = 90) -> "CatalogoCEST":
        """Carrega e indexa a extração local do catálogo oficial."""
        if type(validade_dias) is not int or not 1 <= validade_dias <= 3650:
            raise ValueError("A validade do snapshot CEST deve ficar entre 1 e 3650 dias.")
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        hash_calculado = hash_snapshot(dados)
        if dados.get("snapshot_sha256") != hash_calculado:
            raise ValueError("Hash do snapshot CEST inválido. Atualize com python -m revisor_fiscal.atualizar_cest.")
        por_cest: dict[str, list[RegistroCEST]] = {}
        por_prefixo: dict[str, list[RegistroCEST]] = {}
        segmentos = anexos_por_segmento(dados["registros"])
        for linha in dados["registros"]:
            anexo = linha["anexo"]
            derivado = anexo == ANEXO_NAO_IDENTIFICADO and str(linha["cest"])[:2] in segmentos
            if derivado:
                anexo = segmentos[str(linha["cest"])[:2]]
            registro = RegistroCEST(
                anexo, linha["item"], linha["cest"], tuple(linha["prefixos"]),
                linha.get("vigencia_inicio"), linha.get("vigencia_fim"), derivado, linha.get("descricao", ""),
            )
            por_cest.setdefault(registro.cest, []).append(registro)
            for prefixo in registro.prefixos:
                por_prefixo.setdefault(prefixo, []).append(registro)
        return cls(
            dados["fonte"], dados["consulta"], por_cest, por_prefixo,
            hash_calculado, dados.get("fonte_sha256"), dados.get("registros_lidos"),
            dados.get("registros_fora_extracao"),
            sum(registro.vigencia_inicio is None and registro.vigencia_fim is None
                for grupo in por_cest.values() for registro in grupo),
            dados.get("vigencia_por_registro", "não informada"),
            validade_dias,
            dados.get("cobertura_legal_inicio"), dados.get("cobertura_legal_fim"),
        )

    def idade_dias(self, hoje: date | None = None) -> int | None:
        """Retorna a idade do snapshot; datas ausentes ou inválidas ficam inconclusivas."""
        try:
            consultada = date.fromisoformat(self.consulta[:10])
        except (TypeError, ValueError):
            try:
                consultada = datetime.strptime(self.consulta, "%d/%m/%Y").date()
            except (TypeError, ValueError):
                return None
        return ((hoje or date.today()) - consultada).days


def avaliar_enquadramento_cest(
    item: Item, catalogo: CatalogoCEST | None, emissao: date | None, *, indicio_st_xml: bool,
) -> dict[str, object]:
    """Distingue inclusão nos anexos nacionais de incidência estadual de ICMS-ST.

    Fonte: Convênio ICMS 142/18, cláusulas sétima e vigésima, I. A comparação
    federal exige NCM e descrição. Limites: igualdade textual é um recorte
    conservador, sinônimos e exceções precisam de conferência documental.
    A incidência estadual da ST depende de regras próprias por operação.
    """
    registros = []
    if catalogo and re.fullmatch(r"[0-9]{8}", item.ncm):
        registros = [(r, r.vigencia_em(emissao)) for r in catalogo.buscar(item.ncm, None)]
    descricao = _descricao(item.descricao)
    consulta = _data_iso(catalogo.consulta[:10]) if catalogo else None
    fonte_adequada = bool(catalogo and catalogo.origem_auditavel() and emissao and consulta and emissao <= consulta)
    compativeis = [
        r for r, vigente in registros
        if vigente is True and not r.anexo_derivado and r.anexo != ANEXO_NAO_IDENTIFICADO
        and fonte_adequada and descricao and descricao == _descricao(r.descricao)
    ]
    codigos = {r.cest for r in compativeis}
    esperado = next(iter(codigos)) if len(codigos) == 1 else None
    if esperado is not None:
        if item.cest == esperado:
            estado, resumo = "validado", f"CEST {esperado} localizado em linha vigente com NCM e descrição coincidentes."
        elif not item.cest:
            estado, resumo = "obrigatorio_ausente", f"CEST {esperado} exigido pela linha vigente do anexo."
        else:
            estado, resumo = "divergente", f"XML informa CEST {item.cest}, mas a linha vigente indica {esperado}."
    elif (catalogo and re.fullmatch(r"[0-9]{8}", item.ncm) and catalogo.cobre_emissao(emissao)
          and not any(vigente is not False for _, vigente in registros) and not indicio_st_xml):
        estado = "divergente" if item.cest else "dispensado"
        resumo = "O NCM não consta dos anexos no intervalo histórico integralmente coberto pelo catálogo."
    else:
        estado = "cobertura_insuficiente"
        resumo = ("Confirme a descrição legal e a vigência dos registros candidatos."
                  if registros else "A extração local não sustenta concluir sobre a obrigatoriedade do CEST.")
    return {
        "estado": estado, "resumo": resumo, "declarado": item.cest, "esperado": esperado,
        "fonte": FONTE_CEST, "dispositivo": "Cláusulas 7ª e 20ª, I, do Convênio ICMS 142/18",
        "snapshot_sha256": catalogo.snapshot_sha256 if catalogo else None,
        "indicio_st_xml": indicio_st_xml, "estado_icms_st": "inconclusivo",
        "candidatos": _agrupar_candidatos(registros, item),
    }


def _agrupar_candidatos(registros: list, item: Item) -> list[dict[str, object]]:
    """Um candidato por código CEST, com o declarado primeiro e todas as descrições das edições do anexo.

    Mantém `referencia` e `descricao` (primeira) para compatibilidade com quem lê o formato anterior.
    """
    grupos: dict[str, dict[str, object]] = {}
    for r, vigente in registros:
        grupo = grupos.setdefault(r.cest, {"cest": r.cest, "referencias": [], "descricoes": [], "prefixo_ncm": "",
                                           "vigente_na_emissao": None})
        if r.rotulo not in grupo["referencias"]:
            grupo["referencias"].append(r.rotulo)
        if r.descricao not in grupo["descricoes"]:
            grupo["descricoes"].append(r.descricao)
        prefixo = max((p for p in r.prefixos if item.ncm.startswith(p)), key=len)
        grupo["prefixo_ncm"] = max(grupo["prefixo_ncm"], prefixo, key=len)
        if vigente is True or (vigente is False and grupo["vigente_na_emissao"] is None):
            grupo["vigente_na_emissao"] = vigente
    ordenados = sorted(grupos.values(), key=lambda g: (g["cest"] != item.cest, g["cest"]))
    return [{**g, "referencia": " · ".join(g["referencias"]), "descricao": g["descricoes"][0]} for g in ordenados]
