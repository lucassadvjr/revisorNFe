"""Eventos operacionais do painel em JSON, com metadados fiscais mínimos."""
from datetime import datetime, timezone
import json
import re
import sys

from .regras import REGRAS


def _gravar(evento: str, dados: dict, *, revisao_id: int | None = None, **campos: object) -> None:
    chave = dados.get("hash_xml")
    modo = dados.get("modo_analise")
    identificador = revisao_id if revisao_id is not None else dados.get("id_historico")
    registro = {
        "versao_evento": 1,
        "data_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "evento": evento,
        "revisao_id": identificador if type(identificador) is int else None,
        "xml_hash": chave if isinstance(chave, str) and re.fullmatch(r"[0-9a-f]{64}", chave) else None,
        "modo_analise": modo if modo in ("real", "conferencia_documental", "fora_escopo", "demonstracao") else None,
        **campos,
    }
    try:
        sys.stderr.write(json.dumps(registro, ensure_ascii=True, separators=(",", ":")) + "\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        # A indisponibilidade do terminal não pode interromper a revisão.
        pass


def registrar_revisao(dados: dict, persistencia: str, *, hash_xml: str | None = None,
                     revisao_id: int | None = None) -> None:
    """Registra regras, contagens e situação do histórico ao concluir uma revisão."""
    metadados = {
        "id_historico": dados.get("id_historico"),
        "hash_xml": hash_xml if hash_xml is not None else dados.get("hash_xml"),
        "modo_analise": dados.get("modo_analise"),
    }
    regras = {
        achado["regra"] for achado in dados.get("achados", [])
        if isinstance(achado, dict) and isinstance(achado.get("regra"), str) and achado["regra"] in REGRAS
    }
    _gravar("revisao_processada", metadados, revisao_id=revisao_id, status=dados["status"], historico=persistencia,
            regras=sorted(regras), itens=len(dados.get("itens", [])), erros=len(dados.get("erros", [])),
            alertas=len(dados.get("alertas", [])), motor_segundos=dados.get("tempos_segundos", {}).get("motor"))


def registrar_parecer(dados: dict, estado: str, duracao: float | None, *, canal: str, revisao_id: int | None = None,
                      tentativa: int | None = None, categoria_falha: str | None = None) -> None:
    """Correlaciona o parecer à revisão e registra os provedores das respostas aceitas."""
    origens = []
    for resposta in dados.get("respostas_ia_parecer", []):
        provedor, modelo = resposta.get("provedor"), resposta.get("modelo")
        reserva = resposta.get("via_reserva")
        origem = {
            "provedor": provedor if provedor in ("gemini", "freellm", "eazydata", "openrouter", "ollama") else None,
            "modelo": modelo if isinstance(modelo, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", modelo) else None,
            "via_reserva": reserva if type(reserva) is bool else None,
            "reutilizada": type(resposta.get("revisao_reutilizada")) is int,
        }
        if origem not in origens:
            origens.append(origem)
    _gravar("parecer_processado", dados, revisao_id=revisao_id,
            estado=estado, canal=canal, duracao_segundos=round(duracao, 3) if duracao is not None else None, tentativa=tentativa,
            categoria_falha=categoria_falha, origens=origens)
