"""Atualiza manualmente o snapshot CEST a partir da publicação oficial do CONFAZ.

Se a página HTML não responder (bloqueio de rede), use tools/importar_cest_pdf.py com o PDF impresso da página."""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.request import urlopen

from .cest import hash_snapshot
from .pesquisa_cest import FONTE, TabelaConfaz


RAIZ = Path(__file__).resolve().parents[1]


def atualizar(destino: Path = RAIZ / "cest-confaz.json") -> dict[str, object]:
    """Baixa a fonte oficial somente quando chamado e substitui o snapshot atomicamente."""
    with urlopen(FONTE, timeout=20) as resposta:
        corpo = resposta.read()
        charset = resposta.headers.get_content_charset() or "utf-8"
    tabela = TabelaConfaz()
    tabela.feed(corpo.decode(charset, errors="replace"))
    tabela.close()
    if not tabela.linhas:
        raise ValueError("A página do CONFAZ não apresentou registros CEST normalizáveis.")

    consultada_em = datetime.now(UTC).isoformat(timespec="seconds")
    anexos_anteriores = {}
    if destino.is_file():
        anterior = json.loads(destino.read_text(encoding="utf-8"))
        anexos_anteriores = {
            (registro["cest"], tuple(registro["prefixos"]), registro["item"].removesuffix(".0")):
                registro.get("anexo", "não identificado")
            for registro in anterior.get("registros", [])
        }
    dados: dict[str, object] = {
        "versao_snapshot": 1,
        "fonte": FONTE,
        "consulta": consultada_em[:10],
        "consultada_em": consultada_em,
        "fonte_sha256": sha256(corpo).hexdigest(),
        "registros_lidos": tabela.registros_lidos,
        "registros_extraidos": len(tabela.linhas),
        "registros_fora_extracao": tabela.registros_fora_extracao,
        "vigencia_por_registro": "não publicada como campo estruturado nesta extração; conferir fonte e data da operação",
        "registros": [
            {"anexo": anexos_anteriores.get((cest, prefixos, item.removesuffix(".0")), "não identificado"),
             "item": item, "cest": cest, "prefixos": list(prefixos), "descricao": descricao,
             "vigencia_inicio": None, "vigencia_fim": None}
            for item, cest, prefixos, descricao in tabela.linhas
        ],
    }
    dados["snapshot_sha256"] = hash_snapshot(dados)
    conteudo = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(destino.suffix + ".tmp")
    try:
        temporario.write_text(conteudo, encoding="utf-8")
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)
    return dados


def main() -> int:
    """Executa a atualização opcional do arquivo local de catálogo."""
    parser = argparse.ArgumentParser(description="Atualiza o snapshot local NCM/CEST do CONFAZ.")
    parser.add_argument("--destino", type=Path, default=RAIZ / "cest-confaz.json")
    args = parser.parse_args()
    try:
        dados = atualizar(args.destino)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "arquivo": str(args.destino),
        "consulta": dados["consulta"],
        "snapshot_sha256": dados["snapshot_sha256"],
        "fonte_sha256": dados["fonte_sha256"],
        "registros_extraidos": dados["registros_extraidos"],
        "registros_fora_extracao": dados["registros_fora_extracao"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
