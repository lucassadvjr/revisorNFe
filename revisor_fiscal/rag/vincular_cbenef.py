"""Liga cada cBenef paulista ao artigo do RICMS/SP indicado na própria Tabela cBenef SP.

A tabela oficial traz, para cada código, o dispositivo ("Artigo 9 do Anexo I do RICMS", "Artigo 313-Z20 do RICMS",
"Artigo 7º, I do RICMS"). O vínculo usa esse texto: o artigo precisa existir no corpus (`corpus/ricms-sp`) para que o
trecho seja levado ao parecer. Dispositivos fora do RICMS (decretos avulsos, linha da tabela) ficam sem vínculo.

Fontes: Tabela cBenef SP (cbenef-sp-*.json, portal.fazenda.sp.gov.br) e corpus/ricms-sp (texto consolidado,
ver corpus/README.md). Pendente: Livro I do RICMS (arts. 1 a 259, ex.: não incidência do art. 7º) fora do corpus.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .ingestao import ler_corpus

_DISPOSITIVO = re.compile(
    r"^Artigos?\s+0*(\d+(?:-[A-Z]{1,2}\d{0,3})?)[º°]?(?:[,\s][^\n]*?)??\s+do\s+(?:Anexo\s+([IVXL]+)\s+do\s+)?RICMS",
    re.IGNORECASE)


_DECRETO = re.compile(
    r"^(?:Artigo\s+0*(\d+)[º°]?(-[A-Z]{1,2})?\s+do\s+)?Decreto\s+(\d{1,2})\.(\d{3})/(\d{2}(?:\d{2})?)$", re.IGNORECASE)


_ACORDO = re.compile(r"^(Convênio|Protocolo)\s+ICMS\s+(\d{1,3})/(\d{4})$", re.IGNORECASE)


def _acordo(texto: str) -> str | None:
    """'Convênio ICMS 36/2016' → Conv-ICMS-36-2016-claprimeira (ato inteiro aponta para a cláusula primeira)."""
    marca = _ACORDO.match(texto)
    if not marca:
        return None
    tipo, numero, ano = marca.groups()
    return f"{'Conv' if tipo.lower().startswith('conv') else 'Prot'}-ICMS-{int(numero)}-{ano}-claprimeira"


def _decreto(texto: str) -> str | None:
    """'Decreto 63.208/18' → Decreto-SP-63208-2018-art1; 'Artigo 1º-A do Decreto 63.208/18' → ...-art1-A."""
    marca = _DECRETO.match(texto)
    if not marca:
        return None
    numero, letra, milhar, resto, ano = marca.groups()
    artigo = f"{numero}{letra or ''}" if numero else None
    ano = int(ano) if len(ano) == 4 else 2000 + int(ano) if int(ano) <= 50 else 1900 + int(ano)
    return f"Decreto-SP-{milhar}{resto}-{ano}-art{(artigo or '1').upper()}"


def artigo_do_dispositivo(dispositivo: str) -> str | None:
    """Converte o dispositivo da tabela no código do trecho (RICMS-SP-AnexoII-art39, RICMS-SP-art313-Z20,
    Decreto-SP-63208-2018-art1). Decreto citado inteiro aponta para o art. 1º."""
    texto = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", dispositivo).strip()
    marca = _DISPOSITIVO.match(texto)
    if not marca:
        return _decreto(texto) or _acordo(texto)
    numero, anexo = marca.group(1).upper(), marca.group(2)
    return f"RICMS-SP-Anexo{anexo.upper()}-art{numero}" if anexo else f"RICMS-SP-art{numero}"


def vincular(codigos: dict[str, dict], trechos) -> tuple[list[dict], list[str]]:
    """Devolve (fontes no formato da base legal, cBenef sem artigo do RICMS no corpus)."""
    por_codigo = {}
    for trecho in trechos:
        base, _, sufixo = trecho.codigo.rpartition("-p")
        if base and sufixo.isdigit():
            if sufixo == "1":
                por_codigo.setdefault(base, trecho)
        else:
            por_codigo.setdefault(trecho.codigo, trecho)
    fontes, sem_vinculo = [], []
    for codigo, dados in sorted(codigos.items()):
        alvo = artigo_do_dispositivo(dados.get("dispositivo", ""))
        trecho = por_codigo.get(alvo) if alvo else None
        if trecho is None:
            sem_vinculo.append(codigo)
            continue
        fontes.append({
            "codigo": f"cbenef-{codigo}", "cbenef": codigo,
            "dispositivo": trecho.dispositivo.removesuffix(" (parte 1)") + f" — cBenef {codigo}",
            "url": trecho.url,
            "resumo": (f"Dispositivo indicado na Tabela cBenef SP para {codigo} ({dados['descricao_abreviada']}): "
                       f"{dados['dispositivo']}. Confira condições e vigência no texto: "
                       + trecho.texto.split("\n", 1)[0])[:700],
            "inicio": "2026-04-06", "fim": None, "uf_emitente": "SP", "uf_destinatario": "*",
        })
    return fontes, sem_vinculo


def main(argv: list[str] | None = None) -> int:
    """CLI: gera base-legal-cbenef-sp.json a partir da tabela cBenef e do corpus."""
    raiz = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Vincula cBenef SP aos artigos do RICMS/SP.")
    parser.add_argument("--cbenef", type=Path, default=raiz / "cbenef-sp-20260901.json")
    parser.add_argument("--corpus", type=Path, nargs="+",
                        default=[raiz / "corpus" / "ricms-sp", raiz / "corpus" / "legislacao-complementar"])
    parser.add_argument("--saida", type=Path, default=raiz / "base-legal-cbenef-sp.json")
    args = parser.parse_args(argv)
    edicao = json.loads(args.cbenef.read_text(encoding="utf-8-sig"))[-1]
    fontes, sem_vinculo = vincular(edicao["codigos"], [t for pasta in args.corpus for t in ler_corpus(pasta)])
    args.saida.write_text(json.dumps(fontes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(fontes)} cBenef vinculados; sem artigo no corpus ({len(sem_vinculo)}): {', '.join(sem_vinculo)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
