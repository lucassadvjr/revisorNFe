"""Gera o snapshot CEST a partir do Convênio ICMS 142/18 impresso em PDF da página oficial do CONFAZ.

Uso: pdftotext CV142_18.pdf cv142.txt   (sem -layout: uma célula da tabela por bloco)
     python tools/importar_cest_pdf.py cv142.txt CV142_18.pdf cest-confaz.json

Alternativa a ``python -m revisor_fiscal.atualizar_cest`` quando a página HTML do CONFAZ não responde. A página
mostra cada item com a redação vigente e, abaixo, as redações anteriores com as anotações de efeitos. O importador
mantém a redação vigente (início = "efeitos a partir de", ou 01/01/2019 para o texto original, cláusula
trigésima quinta, II) e as redações encerradas com o fim dos efeitos; descarta "sem efeitos" e linhas "REVOGADO".
Pendente: a separação de NCM e descrição depende das colunas do pdftotext; confira itens com NCM ausente.
"""
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

INICIO_CONVENIO = "2019-01-01"
ULTIMO_ANEXO_CATALOGO = 26  # o Anexo XXVII lista bens de escala industrial não relevante, não é catálogo CEST
_ROMANO = {"I": 1, "V": 5, "X": 10, "L": 50}
_ANEXO = re.compile(r"^ANEXO\s+([IVXL]+)$")
_ITEM = re.compile(r"^\d{1,3}(?:\.\d{1,2})?$")
_CEST = re.compile(r"^\d\d\.\d{3}\.\d\d$")
_NCM = re.compile(r"^\d{4}(?:\.\d{1,2}){0,2}$")
_ANOTACAO = re.compile(r"^(?!REVOGADO$)(Nova redação|Redação|Revogad|Acrescid|Itens? acrescid|Renumerad|Inclu[íi]d)", re.I)
_CONTINUACAO = re.compile(r"^(\d\d\.\d\d\.\d{2,4}\.?|sem efeitos\.?|efeitos\b.*|\d\d\.\d\d\.\d\d\.? a \d.*)$", re.I)
_RUIDO = re.compile(r"^(https?://|\d+/\d+$|\d\d/\d\d/\d{4}, \d\d:\d\d$|CONVÊNIO ICMS 142/18|ITEM$|CEST$|NCM/SH$|DESCRIÇÃO$)")
_DATA = r"(\d\d)\.(\d\d)\.(\d{2,4})"


def _romano(texto: str) -> int:
    valores = [_ROMANO[c] for c in texto]
    return sum(-v if i + 1 < len(valores) and v < valores[i + 1] else v for i, v in enumerate(valores))


def _iso(dia: str, mes: str, ano: str) -> str:
    return f"{int(ano) + 2000 if len(ano) == 2 else int(ano)}-{mes}-{dia}"


def _efeitos(anotacao: str) -> tuple[str, str | None, str | None]:
    """(tipo, início, fim) da anotação: tipo vigente, encerrada ou descartar."""
    texto = " ".join(anotacao.split())
    if re.search(r"sem efeitos", texto, re.I):
        return "descartar", None, None
    if re.match(r"(Redação anterior|Redação original)", texto, re.I):
        intervalo = re.search(rf"efeitos de {_DATA}\.? (?:a|até) {_DATA}", texto)
        if intervalo:
            g = intervalo.groups()
            return "encerrada", _iso(*g[:3]), _iso(*g[3:])
        ate = re.search(rf"efeitos até {_DATA}", texto)
        return "encerrada", INICIO_CONVENIO, _iso(*ate.groups()) if ate else None
    desde = re.search(rf"efeitos a partir de {_DATA}", texto)
    return "vigente", _iso(*desde.groups()) if desde else None, None


def _itens_da_anotacao(anotacao: str) -> set[str]:
    trecho = re.search(r"\bite(?:m|ns)\s*([\d.,\s e]+)", anotacao)
    return {n.removesuffix(".0") for n in re.findall(r"\d+(?:\.\d+)?", trecho.group(1))} if trecho else set()


def registros(texto: str) -> list[dict]:
    """Registros CEST do texto do Convênio 142 extraído com pdftotext (sem -layout, uma célula por bloco).

    Cada anotação de redação vale para os itens que cita; sem item citado, vale para o próximo registro e para os
    seguintes que repetem itens já listados no anexo (redações antigas). Item novo sem anotação é texto original.
    """
    linhas = [l.strip() for l in texto.split("\n")]
    linhas = [l for l in linhas if l and not _RUIDO.match(l)]
    saida: list[dict] = []
    anexo, efeitos, alvo, vistos = None, None, set(), set()
    i = 0
    while i < len(linhas):
        linha = linhas[i]
        if marca := _ANEXO.match(linha):
            anexo, efeitos, alvo, vistos = marca.group(1), None, set(), set()
            if _romano(anexo) > ULTIMO_ANEXO_CATALOGO:
                break
        elif _ANOTACAO.match(linha):
            anotacao = linha
            while i + 1 < len(linhas) and _CONTINUACAO.match(linhas[i + 1]):
                i += 1
                anotacao += " " + linhas[i]
            efeitos, alvo = _efeitos(anotacao), _itens_da_anotacao(anotacao)
        elif anexo and (ancora := _ancora(linhas, i)):
            item, cest, consumidas, resto = ancora
            i += consumidas
            ncm, descricao = [], []
            pendentes = [resto] if resto else []
            while pendentes or (i < len(linhas) and not (
                    _ANEXO.match(linhas[i]) or _ANOTACAO.match(linhas[i]) or _ancora(linhas, i))):
                texto_linha = pendentes.pop() if pendentes else linhas[i]
                if not pendentes and texto_linha is not resto:
                    i += 1
                partes = texto_linha.split()
                cabeca = []
                while not descricao and partes and _NCM.match(partes[0]):
                    cabeca.append(partes.pop(0))
                ncm += cabeca
                if partes:
                    descricao.append(" ".join(partes))
            if efeitos is not None and not alvo:
                alvo = {item}  # anotação sem item: vale para este e para as repetições que vierem
            aplica = efeitos is not None and (item in alvo or item in vistos)
            tipo, inicio, fim = efeitos if aplica else ("vigente", None, None)
            vistos.add(item)
            texto_desc = " ".join(descricao)
            if tipo != "descartar" and texto_desc.upper() != "REVOGADO":
                saida.append({
                    "anexo": anexo, "item": item if "." in item else f"{item}.0", "cest": cest.replace(".", ""),
                    "prefixos": list(dict.fromkeys(n.replace(".", "") for n in ncm)), "descricao": texto_desc,
                    "vigencia_inicio": inicio or INICIO_CONVENIO, "vigencia_fim": fim if tipo == "encerrada" else None,
                })
            continue
        i += 1
    return saida


_ITEM_CEST = re.compile(r"^(\d{1,3}(?:\.\d{1,2})?)\s+(\d\d\.\d{3}\.\d\d)(?:\s+(.*))?$")


def _comeca_com_ncm(texto: str | None) -> bool:
    return bool(texto) and bool(_NCM.match(texto.split()[0]))


def _item_do_cest(cest: str) -> str:
    """17.087.01 → 87.1; 01.010.00 → 10 (o item do anexo acompanha o código na tabela do CONFAZ)."""
    _, meio, fim = cest.split(".")
    return f"{int(meio)}" if int(fim) == 0 else f"{int(meio)}.{int(fim)}"


def _ancora(linhas: list[str], i: int) -> tuple[str, str, int, str] | None:
    """(item, CEST, linhas consumidas, resto da linha) quando um registro começa em ``i``.

    O CEST sozinho só abre registro se a linha seguinte começar por NCM: assim um CEST citado na quebra de uma
    descrição ("... CEST 17.005.00 e / 17.008.00") não vira registro.
    """
    seguinte = linhas[i + 1] if i + 1 < len(linhas) else None
    if _ITEM.match(linhas[i]) and seguinte and _CEST.match(seguinte):
        return linhas[i].removesuffix(".0"), seguinte, 2, ""
    if marca := _ITEM_CEST.match(linhas[i]):
        item, cest, resto = marca.groups()
        if _comeca_com_ncm(resto) or (not resto and _comeca_com_ncm(seguinte)):
            return item.removesuffix(".0"), cest, 1, resto or ""
    if _CEST.match(linhas[i]) and _comeca_com_ncm(seguinte):
        return _item_do_cest(linhas[i]), linhas[i], 1, ""
    cest, _, resto = linhas[i].partition(" ")
    if _CEST.match(cest) and _comeca_com_ncm(resto):
        return _item_do_cest(cest), cest, 1, resto
    return None


def mesclar(novos: list[dict], anteriores: list[dict]) -> tuple[list[dict], int]:
    """Novos registros + os do snapshot anterior cujo CEST o PDF não deixou ler (páginas com células fora de ordem)."""
    lidos = {r["cest"] for r in novos}
    mantidos = [{**r, "vigencia_inicio": r.get("vigencia_inicio"), "vigencia_fim": r.get("vigencia_fim")}
                for r in anteriores if r["cest"] not in lidos]
    return novos + mantidos, len(mantidos)


def main(texto: str, pdf: str, destino: str) -> None:
    """Grava o snapshot no formato de cest-confaz.json, com hash do PDF de origem."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from revisor_fiscal.cest import hash_snapshot
    from revisor_fiscal.pesquisa_cest import FONTE

    lidos = [r for r in registros(Path(texto).read_text(encoding="utf-8")) if r["prefixos"]]
    anterior = json.loads(Path(destino).read_text(encoding="utf-8")) if Path(destino).is_file() else {"registros": []}
    lista, mantidos = mesclar(lidos, anterior["registros"])
    dados = {
        "versao_snapshot": 1, "fonte": FONTE,
        "fonte_formato": "PDF da página oficial impresso em 16/12/2026 (a página HTML não respondeu a esta rede)",
        "consulta": datetime.now(UTC).date().isoformat(),
        "consultada_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "fonte_sha256": sha256(Path(pdf).read_bytes()).hexdigest(),
        "registros_lidos": len(lista), "registros_extraidos": len(lidos), "registros_fora_extracao": 0,
        "registros_mantidos_do_snapshot_anterior": mantidos,
        "vigencia_por_registro": "início e fim dos efeitos lidos nas anotações de redação do CONFAZ; "
                                 "texto original desde 01/01/2019 (cláusula trigésima quinta, II)",
        "registros": lista,
    }
    dados["snapshot_sha256"] = hash_snapshot(dados)
    Path(destino).write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(lidos)} lidos do PDF + {mantidos} mantidos do snapshot anterior; "
          f"com vigência: {sum(r['vigencia_inicio'] is not None for r in lista)}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
