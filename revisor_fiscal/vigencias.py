"""Janelas de cobertura das regras, mantidas em dado versionado (vigencias.json)."""
import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

CAMINHO_PADRAO = Path(__file__).resolve().parent.parent / "vigencias.json"


@dataclass(frozen=True)
class Vigencia:
    """Intervalo inclusivo de aplicação de uma regra no recorte local."""
    regra: str
    inicio: date
    fim: date | None
    fonte: str
    pendente: str = ""

    def cobre(self, emissao: date) -> bool:
        """Verifica o intervalo, com limites inclusivos e fim aberto quando None."""
        return self.inicio <= emissao and (self.fim is None or emissao <= self.fim)


def carregar_vigencias(caminho: Path = CAMINHO_PADRAO) -> dict[str, Vigencia]:
    """Lê e valida o arquivo de vigências."""
    try:
        regras = json.loads(caminho.read_text(encoding="utf-8-sig"))["regras"]
        vigencias = {}
        for nome, dados in regras.items():
            inicio = date.fromisoformat(dados["inicio"])
            fim = date.fromisoformat(dados["fim"]) if dados.get("fim") is not None else None
            if fim is not None and fim < inicio:
                raise ValueError(f"intervalo invertido em {nome}")
            if not isinstance(dados["fonte"], str) or not dados["fonte"].startswith("https://"):
                raise ValueError(f"fonte HTTPS obrigatória em {nome}")
            vigencias[nome] = Vigencia(nome, inicio, fim, dados["fonte"], dados.get("pendente", ""))
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError(f"Arquivo de vigências inválido: {exc}.") from exc
    return vigencias


@lru_cache(maxsize=1)
def _padrao() -> dict[str, Vigencia]:
    return carregar_vigencias()


def vigencia_cobre(regra: str, emissao: date, vigencias: dict[str, Vigencia] | None = None) -> bool:
    """Informa se a emissão cai na janela carregada. Regra desconhecida não cobre."""
    tabela = _padrao() if vigencias is None else vigencias
    return regra in tabela and tabela[regra].cobre(emissao)


def aviso_sem_vigencia(regra: str, emissao: date, vigencias: dict[str, Vigencia] | None = None) -> str:
    """Texto do alerta emitido quando nenhuma janela cobre a emissão."""
    tabela = _padrao() if vigencias is None else vigencias
    detalhe = tabela[regra].pendente if regra in tabela else ""
    return (f"Sem vigência carregada para a emissão {emissao:%d/%m/%Y} ({regra}). "
            f"A regra não foi avaliada. Confira o dispositivo vigente e atualize vigencias.json. {detalhe}").strip()


def avisos_janelas(hoje: date, vigencias: dict[str, Vigencia] | None = None) -> list[str]:
    """Avisa sobre janelas locais próximas do fim ou sem cobertura no dia da revisão.

    Janelas com a mesma situação e a mesma data final viram um único aviso, para não repetir
    o mesmo recado por regra.
    """
    tabela = _padrao() if vigencias is None else vigencias
    grupos: dict[tuple[str, date, int], list[str]] = {}
    for nome, janela in sorted(tabela.items()):
        if janela.fim is None:
            continue
        dias = (janela.fim - hoje).days
        if dias < 0:
            grupos.setdefault(("vencida", janela.fim, 0), []).append(nome)
        elif dias < 60 and janela.cobre(hoje):
            grupos.setdefault(("a vencer", janela.fim, dias), []).append(nome)
    avisos = []
    for (situacao, fim, dias), nomes in grupos.items():
        lista = ", ".join(nomes)
        if situacao == "vencida":
            avisos.append(f"Janela local vencida ({lista}): terminou em {fim:%d/%m/%Y}. "
                          "Conferir a edição oficial e validar com contador.")
        else:
            avisos.append(f"Janela local a vencer ({lista}): termina em {fim:%d/%m/%Y} "
                          f"({dias} dia(s)). Conferir a próxima edição oficial.")
    return avisos
