"""Consulta ao recorte de NCM e CEST extraído dos anexos do CONFAZ."""
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RegistroCEST:
    anexo: str
    item: str
    cest: str
    prefixos: tuple[str, ...]


@dataclass(frozen=True)
class CatalogoCEST:
    fonte: str
    consulta: str
    por_cest: dict[str, list[RegistroCEST]]
    por_prefixo: dict[str, list[RegistroCEST]]

    def buscar(self, ncm: str, cest: str | None) -> list[RegistroCEST]:
        """Localiza o CEST informado ou candidatos pelo prefixo NCM."""
        if cest:
            return self.por_cest.get(cest, [])
        return [registro for tamanho in range(4, len(ncm) + 1)
                for registro in self.por_prefixo.get(ncm[:tamanho], [])]

    @classmethod
    def carregar(cls, caminho: Path) -> "CatalogoCEST":
        """Carrega e indexa a extração local do catálogo oficial."""
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        por_cest: dict[str, list[RegistroCEST]] = {}
        por_prefixo: dict[str, list[RegistroCEST]] = {}
        for linha in dados["registros"]:
            registro = RegistroCEST(linha["anexo"], linha["item"], linha["cest"], tuple(linha["prefixos"]))
            por_cest.setdefault(registro.cest, []).append(registro)
            for prefixo in registro.prefixos:
                por_prefixo.setdefault(prefixo, []).append(registro)
        return cls(dados["fonte"], dados["consulta"], por_cest, por_prefixo)
