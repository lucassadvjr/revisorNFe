"""Confere e registra a procedência dos catálogos legislativos locais (auditoria A28).

Uso:
  python tools/fontes.py verificar [--emissao AAAA-MM-DD] [--hoje AAAA-MM-DD]
  python tools/fontes.py registrar ARQUIVO [--consultado-em AAAA-MM-DD] [--url URL]

``verificar`` lista os avisos (hash divergente, consulta vencida, vigência, fonte não oficial) e sai com código 1 se
houver hash divergente ou arquivo ausente. ``registrar`` recalcula o SHA-256 depois de atualizar um catálogo e guarda
o hash anterior.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from revisor_fiscal.fontes import (CAMINHO_MANIFESTO, carregar_manifesto, catalogos_nao_listados,  # noqa: E402
                                   registrar, verificar_fontes)


def main(argv: list[str] | None = None) -> int:
    """Executa o subcomando e devolve o código de saída."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="comando", required=True)
    ver = sub.add_parser("verificar")
    ver.add_argument("--emissao", type=date.fromisoformat)
    ver.add_argument("--hoje", type=date.fromisoformat, default=date.today())
    reg = sub.add_parser("registrar")
    reg.add_argument("arquivo")
    reg.add_argument("--consultado-em")
    reg.add_argument("--url")
    args = parser.parse_args(argv)
    raiz = CAMINHO_MANIFESTO.parent
    manifesto = carregar_manifesto()
    if args.comando == "registrar":
        novo = registrar(manifesto, raiz, args.arquivo, consultado_em=args.consultado_em, url=args.url)
        CAMINHO_MANIFESTO.write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{args.arquivo}: registrado.")
        return 0
    avisos = verificar_fontes(manifesto, raiz, args.emissao, args.hoje)
    avisos += [f"{nome}: catálogo sem entrada no manifesto." for nome in catalogos_nao_listados(manifesto, raiz)]
    print("\n".join(avisos) or "Todas as fontes em dia.")
    graves = [a for a in avisos if "hash divergente" in a or "ausente" in a or "sem entrada" in a]
    return 1 if graves else 0


if __name__ == "__main__":
    raise SystemExit(main())
