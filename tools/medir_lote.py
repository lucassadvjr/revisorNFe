"""Mede um lote de NF-e e trava regressões da taxa de itens sem conclusão.

Uso:
    python tools/medir_lote.py LOTE_DIR [--regime-destinatario LUCRO_REAL] [--salvar base.json] [--base base.json]

Revisa cada XML como `main.py --real` e resume: taxas de comprovados, presumidos, não avaliados e sem
conclusão (revisor_fiscal/prova.py), tipos de conclusão por nota e os códigos bloqueantes mais frequentes.
Com --base, sai com código 1 se "sem conclusão" subir mais que a tolerância (0,5 ponto percentual).
Os XMLs reais não entram no repositório: guarde o lote e a linha de base fora dele.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from revisor_fiscal.cbenef import carregar_edicoes  # noqa: E402
from revisor_fiscal.cest import CatalogoCEST  # noqa: E402
from revisor_fiscal.conclusao import concluir  # noqa: E402
from revisor_fiscal.models import Regime  # noqa: E402
from revisor_fiscal.parser import ler_nfe  # noqa: E402
from revisor_fiscal.reviewer import revisar  # noqa: E402

TOLERANCIA_PP = 0.5
CAMPOS = ("comprovados", "presumidos", "nao_avaliados", "sem_conclusao")


def medir(lote: Path, regime_destinatario: Regime = Regime.LUCRO_REAL) -> dict:
    """Revisa os XMLs do diretório e devolve as métricas agregadas do lote."""
    edicoes = carregar_edicoes(RAIZ / "cbenef-sp-20260901.json")
    cest = CatalogoCEST.carregar(RAIZ / "cest-confaz.json", 3650)
    somas = collections.Counter()
    tipos = collections.Counter()
    bloqueantes = collections.Counter()
    notas = falhas = 0
    for xml in sorted(Path(lote).glob("*.xml")):
        try:
            nota = ler_nfe(xml)
            emitente = nota.regime_emitente_xml() if nota.em_escopo else Regime.A_CONFIRMAR
            resultado = revisar(nota, emitente, regime_destinatario, edicoes_cbenef=edicoes if nota.em_escopo else (),
                                demonstracao=False, catalogo_cest=cest if nota.em_escopo else None)
            saida = resultado.para_saida(nota, demonstracao=False)
        except (ValueError, OSError):
            falhas += 1
            continue
        notas += 1
        if "itens" not in saida:
            tipos["fora-escopo"] += 1
            continue
        tipos[concluir(saida)["tipo"]] += 1
        somas.update({k: v for k, v in (saida.get("provas_resumo") or {}).items() if k in (*CAMPOS, "total")})
        bloqueantes.update(a["codigo"] for a in saida.get("achados", [])
                           if a.get("bloqueante", True) and a.get("severidade") in ("alerta", "erro"))
    total = somas["total"]
    return {"notas": notas, "falhas_leitura": falhas, "itens": total,
            "taxas": {k: round(100 * somas[k] / total, 1) if total else 0.0 for k in CAMPOS},
            "conclusoes": dict(tipos), "bloqueantes": dict(bloqueantes.most_common(15))}


def comparar(base: dict, atual: dict, tolerancia: float = TOLERANCIA_PP) -> list[str]:
    """Lista as regressões de "sem conclusão" acima da tolerância (vazia quando não há)."""
    antes, depois = base["taxas"]["sem_conclusao"], atual["taxas"]["sem_conclusao"]
    if depois - antes > tolerancia:
        return [f"Sem conclusão subiu de {antes}% para {depois}% (tolerância {tolerancia} p.p.)."]
    return []


def main(argv: list[str] | None = None) -> int:
    """Linha de comando: mede, salva a linha de base e compara."""
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("lote", type=Path)
    cli.add_argument("--regime-destinatario", default="LUCRO_REAL", choices=[r.name for r in Regime])
    cli.add_argument("--salvar", type=Path)
    cli.add_argument("--base", type=Path)
    args = cli.parse_args(argv)
    atual = medir(args.lote, Regime[args.regime_destinatario])
    print(json.dumps(atual, ensure_ascii=False, indent=2))
    if args.salvar:
        args.salvar.write_text(json.dumps(atual, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.base:
        regressoes = comparar(json.loads(args.base.read_text(encoding="utf-8")), atual)
        for r in regressoes:
            print(r, file=sys.stderr)
        return 1 if regressoes else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
