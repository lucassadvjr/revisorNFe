"""Gabarito do contador: planilha por item para medir a taxa de acerto do motor.

Uso:
    python tools/gabarito.py gerar --xml-dir notas/ --finalidade revenda --regime-destinatario lucro_real \
        --saida gabarito.csv
    (o contador preenche as colunas "contador_*" e devolve o CSV)
    python tools/gabarito.py avaliar --gabarito gabarito.csv --xml-dir notas/ [--relatorio relatorio.json]

Colunas do contador (deixe em branco o que não quiser avaliar):
    contador_cfop_entrada      ex.: 1.102
    contador_credito_icms      sim, nao ou confirmar
    contador_credito_valor     valor em reais, ex.: 120,50 (só quando há crédito)
    contador_divergencia       sim (o item tem problema a tratar) ou nao
    contador_observacao        texto livre

Cada linha guarda o SHA-256 do XML: se o arquivo mudar, a linha é recusada na avaliação. O CSV
usa ";" e UTF-8 com BOM, para abrir direto no Excel.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from revisor_fiscal.entrada import FINALIDADES, orientar_entrada  # noqa: E402
from revisor_fiscal.models import Regime  # noqa: E402
from revisor_fiscal.parser import ler_nfe  # noqa: E402
from revisor_fiscal.regras import codigo_de  # noqa: E402
from revisor_fiscal.reviewer import revisar  # noqa: E402

COLUNAS_MOTOR = ("arquivo", "sha256_xml", "finalidade", "regime_destinatario", "item", "descricao", "ncm",
                 "cfop_fornecedor", "cst_csosn", "motor_cfop_entrada", "motor_credito_icms", "motor_credito_valor",
                 "motor_pendencias", "motor_credito_texto")
COLUNAS_CONTADOR = ("contador_cfop_entrada", "contador_credito_icms", "contador_credito_valor",
                    "contador_divergencia", "contador_observacao")
CRITERIOS = {"cfop_entrada": ("motor_cfop_entrada", "contador_cfop_entrada"),
             "credito_icms": ("motor_credito_icms", "contador_credito_icms"),
             "credito_valor": ("motor_credito_valor", "contador_credito_valor"),
             "divergencia": ("motor_divergencia", "contador_divergencia")}


def classificar_credito(texto: str) -> tuple[str, str]:
    """(sim | nao | confirmar, valor) a partir do texto de crédito da orientação de entrada."""
    corpo = texto.removeprefix("Confirme o regime da loja. ")
    valor = ""
    if achado := re.search(r"R\$ ([\d.]+,\d{2})", corpo):
        valor = achado[1].replace(".", "").replace(",", ".")
    if corpo.startswith(("Crédito do ICMS destacado", "Crédito do Simples permitido")):
        return "sim", valor
    if "confirme" in corpo.lower() or texto.startswith("Confirme o regime"):
        return "confirmar", ""
    return "nao", ""


def _revisar(xml: bytes, finalidade: str, regime_destinatario: str) -> tuple[object, dict]:
    nota = ler_nfe(BytesIO(xml))
    resultado = revisar(nota, nota.regime_emitente_xml(), Regime(regime_destinatario), demonstracao=False)
    dados = {**asdict(resultado), "uf_emitente": nota.uf_emitente, "finalidade_compra": finalidade,
             "regime_destinatario": regime_destinatario, "finalidade_nfe": nota.finalidade_nfe,
             "emissao": nota.emissao.isoformat()}
    return resultado, orientar_entrada(dados) or {"itens": []}


def _pendencias(resultado, numero: int) -> list[str]:
    prefixo = f"Item {numero}: "
    return sorted({codigo_de(m) or "SEM_CODIGO" for m in [*resultado.erros, *resultado.alertas] if m.startswith(prefixo)})


def gerar(xml_dir: Path, finalidade: str, regime_destinatario: str) -> list[dict[str, str]]:
    """Linhas do gabarito: uma por item de cada XML da pasta, com a sugestão do motor."""
    if finalidade not in FINALIDADES:
        raise ValueError(f"Finalidade inválida: {finalidade}.")
    linhas = []
    for arquivo in sorted(xml_dir.glob("*.xml")):
        xml = arquivo.read_bytes()
        resultado, orientacao = _revisar(xml, finalidade, regime_destinatario)
        if resultado.status != "revisada":
            continue
        entrada = {e["numero"]: e for e in orientacao["itens"]}
        for item in resultado.itens:
            numero = item["numero"]
            credito = entrada.get(numero, {}).get("credito", "")
            classe, valor = classificar_credito(credito)
            linhas.append({
                "arquivo": arquivo.name, "sha256_xml": hashlib.sha256(xml).hexdigest(), "finalidade": finalidade,
                "regime_destinatario": regime_destinatario, "item": str(numero),
                "descricao": item.get("descricao") or "", "ncm": item.get("ncm") or "",
                "cfop_fornecedor": item.get("cfop") or "", "cst_csosn": item.get("cst") or item.get("csosn") or "",
                "motor_cfop_entrada": entrada.get(numero, {}).get("cfop_entrada") or "",
                "motor_credito_icms": classe, "motor_credito_valor": valor,
                "motor_pendencias": " ".join(_pendencias(resultado, numero)), "motor_credito_texto": credito,
                **{coluna: "" for coluna in COLUNAS_CONTADOR}})
    if not linhas:
        raise ValueError(f"Nenhum XML revisável em {xml_dir}.")
    return linhas


def _normalizar(criterio: str, valor: str) -> str:
    texto = (valor or "").strip().lower().replace("ã", "a")
    if criterio == "cfop_entrada":
        digitos = re.sub(r"\D", "", texto)
        return f"{digitos[0]}.{digitos[1:]}" if len(digitos) == 4 else texto
    if criterio == "credito_valor":
        try:
            return f"{Decimal(texto.replace('r$', '').replace('.', '').replace(',', '.').strip()):.2f}" if texto else ""
        except InvalidOperation:
            return texto
    return texto


def avaliar(gabarito: list[dict[str, str]], xml_dir: Path) -> dict:
    """Reexecuta o motor nas notas do gabarito e compara com as colunas preenchidas pelo contador."""
    cache: dict[tuple[str, str, str], tuple[object, dict, str]] = {}
    totais = {c: {"avaliados": 0, "acertos": 0} for c in CRITERIOS}
    discordancias = []
    recusadas = []
    for linha in gabarito:
        chave = (linha["arquivo"], linha["finalidade"], linha["regime_destinatario"])
        if chave not in cache:
            caminho = xml_dir / linha["arquivo"]
            xml = caminho.read_bytes() if caminho.exists() else b""
            hash_atual = hashlib.sha256(xml).hexdigest() if xml else ""
            cache[chave] = (*_revisar(xml, linha["finalidade"], linha["regime_destinatario"]), hash_atual) if xml else (None, {}, "")
        resultado, orientacao, hash_atual = cache[chave]
        if hash_atual != linha["sha256_xml"]:
            recusadas.append(f"{linha['arquivo']} item {linha['item']}: XML ausente ou alterado desde o gabarito.")
            continue
        numero = int(linha["item"])
        entrada = next((e for e in orientacao["itens"] if e["numero"] == numero), {})
        classe, valor = classificar_credito(entrada.get("credito", ""))
        atual = {"motor_cfop_entrada": entrada.get("cfop_entrada") or "", "motor_credito_icms": classe,
                 "motor_credito_valor": valor, "motor_divergencia": "sim" if _pendencias(resultado, numero) else "nao"}
        for criterio, (coluna_motor, coluna_contador) in CRITERIOS.items():
            esperado = _normalizar(criterio, linha.get(coluna_contador, ""))
            if not esperado:
                continue
            obtido = _normalizar(criterio, atual[coluna_motor])
            totais[criterio]["avaliados"] += 1
            if obtido == esperado:
                totais[criterio]["acertos"] += 1
            else:
                discordancias.append({"arquivo": linha["arquivo"], "item": numero, "descricao": linha["descricao"],
                                      "criterio": criterio, "motor": obtido, "contador": esperado,
                                      "observacao": linha.get("contador_observacao", "")})
    for total in totais.values():
        total["taxa"] = round(total["acertos"] / total["avaliados"], 4) if total["avaliados"] else None
    return {"criterios": totais, "discordancias": discordancias, "recusadas": recusadas}


def _ler_csv(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    faltando = set(COLUNAS_MOTOR[:5]) - set(linhas[0] if linhas else ())
    if faltando:
        raise ValueError("Gabarito sem as colunas: " + ", ".join(sorted(faltando)))
    return linhas


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="Gabarito do contador para medir o acerto do motor.")
    sub = cli.add_subparsers(dest="comando", required=True)
    g = sub.add_parser("gerar")
    g.add_argument("--xml-dir", type=Path, required=True)
    g.add_argument("--finalidade", required=True, choices=sorted(FINALIDADES))
    g.add_argument("--regime-destinatario", required=True, choices=[r.value for r in Regime])
    g.add_argument("--saida", type=Path, required=True)
    a = sub.add_parser("avaliar")
    a.add_argument("--gabarito", type=Path, required=True)
    a.add_argument("--xml-dir", type=Path, required=True)
    a.add_argument("--relatorio", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.comando == "gerar":
            if args.saida.exists():
                raise ValueError(f"{args.saida} já existe; escolha outro nome para não sobrescrever o preenchimento.")
            linhas = gerar(args.xml_dir, args.finalidade, args.regime_destinatario)
            with args.saida.open("w", encoding="utf-8-sig", newline="") as arquivo:
                escritor = csv.DictWriter(arquivo, fieldnames=[*COLUNAS_MOTOR, *COLUNAS_CONTADOR], delimiter=";")
                escritor.writeheader()
                escritor.writerows(linhas)
            print(f"{len(linhas)} itens em {args.saida}.")
            return 0
        relatorio = avaliar(_ler_csv(args.gabarito), args.xml_dir)
        texto = json.dumps(relatorio, ensure_ascii=False, indent=2)
        if args.relatorio:
            args.relatorio.write_text(texto, encoding="utf-8")
        print(texto)
        return 0
    except (OSError, ValueError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
