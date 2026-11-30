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
        for linha in dados["registros"]:
            registro = RegistroCEST(
                linha["anexo"], linha["item"], linha["cest"], tuple(linha["prefixos"]),
                linha.get("vigencia_inicio"), linha.get("vigencia_fim"),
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
