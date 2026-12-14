"""Liga cada cBenef paulista ao artigo dos Anexos I e II do RICMS/SP pelo título, sem similaridade.

A Tabela cBenef SP descreve cada código como "Isenção · BANCO DE ALIMENTOS"; o artigo correspondente do Anexo I
abre com "Artigo 90 (BANCO DE ALIMENTOS)". O vínculo só é gravado quando o título normalizado (sem acentos,
pontuação e caixa) é idêntico **e** o número do artigo é o dos dígitos 5 a 7 do código (SP020390 → art. 39),
padrão observado em toda a tabela; os demais códigos ficam de fora e são listados para conferência manual.
Prefixos: SP01 → Anexo I (isenções), SP02 → Anexo II (reduções de base de cálculo).

Fontes: Tabela cBenef SP (cbenef-sp-*.json, portal.fazenda.sp.gov.br) e corpus/ricms-sp (texto consolidado,
ver corpus/README.md). Pendente: diferimento, suspensão e não incidência (SP05, SP07) dependem do corpo do RICMS,
que ainda não está no corpus.
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

from .ingestao import ler_corpus

ANEXO_POR_PREFIXO = {"01": "AnexoI", "02": "AnexoII"}
_TITULO = re.compile(r"\s*Art(?:igo|\.)\s*(\d+)\S*\s*\(([^)]+)\)")


def normalizar(texto: str) -> str:
    """Caixa alta, sem acentos e sem pontuação, com espaços simples."""
    texto = unicodedata.normalize("NFKD", texto.upper())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", texto)).strip()


def vincular(codigos: dict[str, dict], trechos) -> tuple[list[dict], list[str]]:
    """Devolve (fontes no formato da base legal, cBenef sem artigo correspondente)."""
    artigos = {}
    for trecho in trechos:
        sufixo = trecho.codigo.rsplit("-", 1)[-1]
        if sufixo.startswith("p") and sufixo != "p1":
            continue
        marca = _TITULO.match(trecho.texto)
        if marca:
            chave = (trecho.codigo.split("-")[2], int(marca.group(1)), normalizar(marca.group(2)))
            artigos.setdefault(chave, trecho)
    fontes, sem_vinculo = [], []
    for codigo, dados in sorted(codigos.items()):
        anexo = ANEXO_POR_PREFIXO.get(codigo[2:4])
        if anexo is None:
            continue
        titulo = dados["descricao_abreviada"].split(" · ", 1)[-1]
        trecho = artigos.get((anexo, int(codigo[4:7]), normalizar(titulo)))
        if trecho is None:
            sem_vinculo.append(codigo)
            continue
        fontes.append({
            "codigo": f"cbenef-{codigo}", "cbenef": codigo,
            "dispositivo": trecho.dispositivo.removesuffix(" (parte 1)") + f" — cBenef {codigo}",
            "url": trecho.url,
            "resumo": (f"Artigo correspondente ao cBenef {codigo} ({dados['descricao_abreviada']}) pelo título. "
                       "Confira condições e vigência no texto: " + trecho.texto.split("\n", 1)[0])[:700],
            "inicio": "2026-04-06", "fim": None, "uf_emitente": "SP", "uf_destinatario": "*",
        })
    return fontes, sem_vinculo


def main(argv: list[str] | None = None) -> int:
    """CLI: gera base-legal-cbenef-sp.json a partir da tabela cBenef e do corpus."""
    raiz = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Vincula cBenef SP aos artigos dos Anexos I e II.")
    parser.add_argument("--cbenef", type=Path, default=raiz / "cbenef-sp-20260901.json")
    parser.add_argument("--corpus", type=Path, default=raiz / "corpus" / "ricms-sp")
    parser.add_argument("--saida", type=Path, default=raiz / "base-legal-cbenef-sp.json")
    args = parser.parse_args(argv)
    edicao = json.loads(args.cbenef.read_text(encoding="utf-8-sig"))[-1]
    fontes, sem_vinculo = vincular(edicao["codigos"], ler_corpus(args.corpus))
    args.saida.write_text(json.dumps(fontes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(fontes)} cBenef vinculados; sem artigo: {', '.join(sem_vinculo)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
