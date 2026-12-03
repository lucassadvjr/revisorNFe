"""Consulta ao recorte de NCM e CEST extraído dos anexos do CONFAZ."""
import json
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path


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

    def buscar(self, ncm: str, cest: str | None) -> list[RegistroCEST]:
        """Localiza o CEST informado ou candidatos pelo prefixo NCM."""
        if cest:
            return self.por_cest.get(cest, [])
        return [registro for tamanho in range(4, len(ncm) + 1)
                for registro in self.por_prefixo.get(ncm[:tamanho], [])]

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
