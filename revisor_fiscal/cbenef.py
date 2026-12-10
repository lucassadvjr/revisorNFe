"""Importação local de edições da tabela paulista de cBenef."""
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .catalogs import Beneficio


@dataclass(frozen=True)
class Edicao:
    versao: str
    inicio: date
    fim: date | None
    fonte: str
    codigos: dict[str, Beneficio]

    def cobre(self, emissao: date) -> bool:
        """Verifica o intervalo de aplicação, com limites inclusivos."""
        return self.inicio <= emissao and (self.fim is None or emissao <= self.fim)


def carregar_edicoes(caminho: Path) -> tuple[Edicao, ...]:
    """Lê edições normalizadas e rejeita intervalos sobrepostos."""
    try:
        registros = json.loads(caminho.read_text(encoding="utf-8-sig"))
        if not isinstance(registros, list) or not registros:
            raise ValueError("informe uma lista de edições")
        edicoes = []
        for registro in registros:
            inicio = date.fromisoformat(registro["inicio"])
            fim = date.fromisoformat(registro["fim"]) if registro.get("fim") is not None else None
            versao, fonte = registro["versao"], registro["fonte"]
            if fim is not None and fim < inicio:
                raise ValueError("intervalo invertido")
            if not all(isinstance(texto, str) and texto.strip() for texto in (versao, fonte)):
                raise ValueError("versão e fonte são obrigatórias")
            codigos = {}
            for codigo, dados in registro["codigos"].items():
                csts = dados["csts"]
                simples = dados["simples"]
                dispositivo = dados["dispositivo"]
                descricao = dados.get("descricao_abreviada", "")
                if (not re.fullmatch(r"SP[0-9]{6}", codigo)
                        or not isinstance(csts, list)
                        or not all(isinstance(cst, str) and re.fullmatch(r"[0-9]{2}", cst) for cst in csts)
                        or not isinstance(simples, bool)
                        or not isinstance(dispositivo, str) or not dispositivo.strip()
                        or not isinstance(descricao, str)):
                    raise ValueError(f"linha inválida para {codigo}")
                codigos[codigo] = Beneficio(frozenset(csts), simples, dispositivo, descricao.strip())
            if not codigos:
                raise ValueError("edição sem códigos")
            edicoes.append(Edicao(versao, inicio, fim, fonte, codigos))
        edicoes.sort(key=lambda edicao: edicao.inicio)
        for anterior, seguinte in zip(edicoes, edicoes[1:]):
            if anterior.fim is None or anterior.fim >= seguinte.inicio:
                raise ValueError("intervalos sobrepostos")
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Catálogo cBenef inválido: {exc}.") from exc
    return tuple(edicoes)
