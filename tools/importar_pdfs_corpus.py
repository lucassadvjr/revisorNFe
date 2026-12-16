"""Converte PDFs de legislação (texto via ``pdftotext``) em trechos ``.json`` do corpus do RAG.

Uso: python tools/importar_pdfs_corpus.py <pasta_com_txt> corpus/legislacao-complementar
Divide por artigo, cláusula (convênios) ou tabela (Anexo VI); ignora artigos citados entre aspas (alterações de
outras normas), mantém só a última redação de cada dispositivo repetido e corta os anexos de tabelas das portarias (preços e IVA ficam nos JSON de dados).
Pendente: as URLs das portarias e decisões da Sefaz seguem o padrão do portal; confira cada uma.
"""
import json
import unicodedata
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from revisor_fiscal.rag.ingestao import Trecho, _partes, validar  # noqa: E402

SEFAZ = "https://legislacao.fazenda.sp.gov.br/Paginas/"
ALESP = "https://www.al.sp.gov.br/repositorio/legislacao/decreto/"
PLANALTO = "https://www.planalto.gov.br/ccivil_03/"
ART = r"^(?:Art\.|Artigo)\s*(\d+)[º°o]?\s?(-[A-Z]{1,2}\b)?"
# arquivo: (prefixo, título, url, início, fim, UF, divisão, corte em "ANEXO")
DOCS = {
    "LC 214-2025 — IBS-CBS": ("LC-214-2025", "Lei Complementar 214/2025 (IBS, CBS e Imposto Seletivo)", PLANALTO + "leis/lcp/lcp214.htm", "2025-01-16", None, "*", ART, False),
    "LC 224-2025": ("LC-224-2025", "Lei Complementar 224/2025 (redução de benefícios federais)", PLANALTO + "leis/lcp/lcp224.htm", "2025-12-26", None, "*", ART, False),
    "Legislação de PIS-COFINS": ("Lei-10147-2000", "Lei 10.147/2000 (PIS/COFINS monofásico: farmacêuticos, perfumaria e higiene)", PLANALTO + "leis/l10147.htm", "2000-12-21", None, "*", ART, False),
    "Convênio ICMS 142-2018": ("Conv-ICMS-142-2018", "Convênio ICMS 142/2018 (normas gerais da ST)", "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18", "2019-01-01", None, "*", r"^Cláusula\s+([a-zçéá]+(?:\s+(?:primeira|segunda|terceira|quarta|quinta|sexta|sétima|oitava|nona))?(?:-[A-Z])?)", True),
    "RICMS - Anexo VI": ("RICMS-SP-AnexoVI", "RICMS/SP, Anexo VI (ST interestadual: acordos)", "https://www.legisweb.com.br/legislacao/?id=166962", "2009-12-01", None, "SP", r"^TABELA\s+([IVXL]+)\b", False),
    "Decreto 46.082-2001": ("Decreto-SP-46082-2001", "Decreto SP 46.082/2001 (diferimento: insumos da indústria naval)", ALESP + "2001/decreto-46082-06.09.2001.html", "2001-09-07", None, "SP", ART, False),
    "Decreto 51597 de 2007": ("Decreto-SP-51597-2007", "Decreto SP 51.597/2007 (regime especial: fornecimento de alimentação)", ALESP + "2007/decreto-51597-23.02.2007.html", "2007-02-24", None, "SP", ART, False),
    "Decisão Normativa SRE 1 de 2022": ("DN-SRE-1-2022", "Decisão Normativa SRE 1/2022 (pão de alho)", SEFAZ + "DN-SRE-01-2022.aspx", "2022-09-30", None, "SP", None, False),
    "Portaria CAT 28 de 2020": ("Portaria-CAT-28-2020", "Portaria CAT 28/2020 (estoque na exclusão ou inclusão na ST)", SEFAZ + "Portaria-CAT-28-de-2020.aspx", "2020-03-20", None, "SP", ART, False),
    "Portaria CAT 68 de 2019": ("Portaria-CAT-68-2019", "Portaria CAT 68/2019 (mercadorias sujeitas à ST em SP)", SEFAZ + "Portaria-CAT-68-de-2019.aspx", "2020-01-01", None, "SP", ART, True),
    "Portaria SRE 12 de 2026": ("Portaria-SRE-12-2026", "Portaria SRE 12/2026 (IVA-ST: produtos alimentícios)", SEFAZ + "Portaria-SRE-12-de-2026.aspx", "2026-05-01", "2027-03-31", "SP", ART, True),
    "Portaria SRE 27 de 2026": ("Portaria-SRE-27-2026", "Portaria SRE 27/2026 (base da ST: bebidas; preços do Cap. I até 31/12/2026, art. 2º segue vigente)", SEFAZ + "Portaria-SRE-27-de-2026.aspx", "2026-07-01", None, "SP", ART, True),
    "Portaria SRE 32 de 2026": ("Portaria-SRE-32-2026", "Portaria SRE 32/2026 (IVA-ST: eletrônicos)", SEFAZ + "Portaria-SRE-32-de-2026.aspx", "2026-08-01", "2027-03-31", "SP", ART, True),
    "Portaria SRE 9 de 2026": ("Portaria-SRE-9-2026", "Portaria SRE 9/2026 (exclusões da ST)", SEFAZ + "Portaria-SRE-9-de-2026.aspx", "2026-07-01", None, "SP", ART, False),
    "Portaria SRE 19 de 2026": ("Portaria-SRE-19-2026", "Portaria SRE 19/2026 (exclusões da ST)", SEFAZ + "Portaria-SRE-19-de-2026.aspx", "2026-08-01", None, "SP", ART, False),
    "Portaria SRE 20 de 2026": ("Portaria-SRE-20-2026", "Portaria SRE 20/2026 (exclusões da ST)", SEFAZ + "Portaria-SRE-20-de-2026.aspx", "2026-08-01", None, "SP", ART, False),
    "Portaria SRE 34 de 2026": ("Portaria-SRE-34-2026", "Portaria SRE 34/2026 (exclusões da ST)", SEFAZ + "Portaria-SRE-34-de-2026.aspx", "2026-10-01", None, "SP", ART, False),
    "Portaria SRE 54 de 2026": ("Portaria-SRE-54-2026", "Portaria SRE 54/2026 (exclusões da ST a partir de 01/04/2027)", SEFAZ + "Portaria-SRE-54-de-2026.aspx", "2027-04-01", None, "SP", ART, False),
    # Coleta G2/G12 (16/12/2026): PIS/COFINS e protocolos de ST SP–PR, SP–MG.
    "Protocolo ICMS 35-2018": ("Prot-ICMS-35-2018", "Protocolo ICMS 35/2018 (MG e SP: ST da sucata de metais ferrosos para indústria)", "https://www.confaz.fazenda.gov.br/legislacao/protocolos/2018/PT035_18", "2018-09-01", None, "*", r"^Cláusula\s+([a-zçéá]+(?:\s+(?:primeira|segunda|terceira|quarta|quinta|sexta|sétima|oitava|nona))?(?:-[A-Z])?)", False),
    "Protocolo ICMS 108-2013": ("Prot-ICMS-108-2013", "Protocolo ICMS 108/2013 (PR e SP: ST de produtos alimentícios do Anexo XVII; redação do Prot. ICMS 10/2026)", "https://www.confaz.fazenda.gov.br/legislacao/protocolos/2013/PT108_13", "2026-03-01", None, "SP", r"^Cláusula\s+([a-zçéá]+(?:\s+(?:primeira|segunda|terceira|quarta|quinta|sexta|sétima|oitava|nona))?(?:-[A-Z])?)", False),
    "Protocolo ICMS 28-2009": ("Prot-ICMS-28-2009", "Protocolo ICMS 28/2009 (MG e SP: ST de produtos alimentícios do Anexo XVII; redação do Prot. ICMS 8/2026)", "https://www.confaz.fazenda.gov.br/legislacao/protocolos/2009/PT028_09", "2026-03-01", None, "SP", r"^Cláusula\s+([a-zçéá]+(?:\s+(?:primeira|segunda|terceira|quarta|quinta|sexta|sétima|oitava|nona))?(?:-[A-Z])?)", False),
    "Lei 13097-2015": ("Lei-13097-2015", "Lei 13.097/2015 (PIS/COFINS e IPI das bebidas frias, arts. 14 a 36, entre outros temas)", PLANALTO + "_ato2015-2018/2015/lei/l13097.htm", "2015-05-01", None, "*", ART, False),
    "Decreto 8442-2015": ("Decreto-8442-2015", "Decreto 8.442/2015 (regulamenta PIS/COFINS e IPI das bebidas frias)", PLANALTO + "_ato2015-2018/2015/decreto/d8442.htm", "2015-05-01", None, "*", ART, False),
    "Lei 10925-2004": ("Lei-10925-2004", "Lei 10.925/2004 (PIS/COFINS: alíquota zero de insumos e alimentos, art. 1º)", PLANALTO + "_ato2004-2006/2004/lei/l10.925.htm", "2004-07-26", None, "*", ART, False),
    "Lei 10865-2004": ("Lei-10865-2004", "Lei 10.865/2004 (PIS/COFINS-Importação; alíquota zero do art. 28)", PLANALTO + "_ato2004-2006/2004/lei/l10.865.htm", "2004-05-01", None, "*", ART, False),
    "IN RFB 2121-2022": ("IN-RFB-2121-2022", "IN RFB 2.121/2022 (consolidação PIS/COFINS; conferir início dos efeitos)", "https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=127905", "2022-12-20", None, "*", ART, False),
    # G11 (cBenef sem vínculo): textos da Sefaz, que trazem a redação vigente ANTES das anteriores.
    "Decreto 51608 de 2007": ("Decreto-SP-51608-2007", "Decreto SP 51.608/2007 (diferimento: máquinas e implementos agrícolas)", SEFAZ + "dec51608.aspx", "2007-02-01", None, "SP", ART, False),
    "Decreto 51624 de 2007": ("Decreto-SP-51624-2007", "Decreto SP 51.624/2007 (informática: regime especial e redução, arts. 1º e 1º-A até 31/12/2026)", SEFAZ + "dec51624.aspx", "2007-02-01", "2026-12-31", "SP", ART, False),
    "Decreto 53051 de 2008": ("Decreto-SP-53051-2008", "Decreto SP 53.051/2008 (ProVeículo)", SEFAZ + "dec53051.aspx", "2008-06-04", None, "SP", ART, False),
    "Decreto 54904 de 2009": ("Decreto-SP-54904-2009", "Decreto SP 54.904/2009 (Pro-Informática)", SEFAZ + "dec54904.aspx", "2009-10-14", None, "SP", ART, False),
    "Decreto 55901 de 2010": ("Decreto-SP-55901-2010", "Decreto SP 55.901/2010 (Pro-Trens)", SEFAZ + "dec55901.aspx", "2010-06-09", None, "SP", ART, False),
    "Decreto 58977 de 2013": ("Decreto-SP-58977-2013", "Decreto SP 58.977/2013 (diferimento: etanol para transporte dutoviário)", SEFAZ + "dec58977.aspx", "2013-03-19", None, "SP", ART, False),
    "Decreto 59302 de 2013": ("Decreto-SP-59302-2013", "Decreto SP 59.302/2013 (etanol: transporte e armazenagem no sistema dutoviário)", SEFAZ + "dec59302.aspx", "2013-06-20", None, "SP", ART, False),
    "Decreto 62647 de 2017": ("Decreto-SP-62647-2017", "Decreto SP 62.647/2017 (varejo de carnes: apuração sobre a receita bruta, arts. 1º e 2º-A até 31/12/2026)", SEFAZ + "dec62647.aspx", "2017-06-28", "2026-12-31", "SP", ART, False),
    "Decreto 63208 de 2018": ("Decreto-SP-63208-2018", "Decreto SP 63.208/2018 (petróleo e gás: isenção, redução e REPETRO; vigora até 31/12/2026, art. 9º-A)", SEFAZ + "dec63208.aspx", "2018-02-09", "2026-12-31", "SP", ART, False),
    "RICMS - Anexo VIII - Artigo 1º ao 5º": ("RICMS-SP-AnexoVIII", "RICMS/SP, Anexo VIII (operações por intermédio de Bolsa)", SEFAZ + "l6an8.aspx", "2000-12-01", None, "SP", ART, False),
    "RICMS - Anexo XIX - Artigo 7º ao 10": ("RICMS-SP-AnexoXIX", "RICMS/SP, Anexo XIX (operações da CONAB; coleta só dos arts. 7º a 10)", SEFAZ + "l6an19art07.aspx", "2010-01-01", None, "SP", ART, False),
    "Convênio ICMS 36-2016": ("Conv-ICMS-36-2016", "Convênio ICMS 36/2016 (diferimento interestadual: MS, MG, SP e outros; SC excluído)", "https://www.confaz.fazenda.gov.br/legislacao/convenios/2016/CV036_16", "2016-06-01", None, "*", r"^Cláusula\s+([a-zçéá]+)", False),
}
# Documentos em que vale a PRIMEIRA redação repetida (Sefaz e Confaz põem a vigente antes); nos demais vale a última.
PRIMEIRA_REDACAO = {
    "Decreto 51608 de 2007", "Decreto 51624 de 2007", "Decreto 53051 de 2008", "Decreto 54904 de 2009", "Decreto 55901 de 2010",
    "Decreto 58977 de 2013", "Decreto 59302 de 2013", "Decreto 62647 de 2017", "Decreto 63208 de 2018",
    "RICMS - Anexo VIII - Artigo 1º ao 5º", "RICMS - Anexo XIX - Artigo 7º ao 10", "Convênio ICMS 36-2016",
    "Protocolo ICMS 35-2018", "Protocolo ICMS 108-2013", "Protocolo ICMS 28-2009"}
_LIXO = re.compile(r"^(\d{2}/\d{2}/\d{4}, \d{2}:\d{2}.*|https?://\S+|\d+/\d+|Ficha informativa|A)$")


def limpar(texto: str) -> str:
    """Tira cabeçalho e rodapé de navegador, caracteres invisíveis e linhas vazias repetidas."""
    texto = texto.replace("\u200b", "").replace("\f", "\n")
    linhas = [l.rstrip() for l in texto.split("\n") if not _LIXO.match(l.strip())]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()


def trechos(nome: str, texto: str) -> list[Trecho]:
    """Divide o texto limpo conforme a configuração do documento; códigos repetidos ganham sufixo."""
    prefixo, titulo, url, inicio, fim, uf, divisao, cortar = DOCS[nome]
    rotulo = "cláusula" if divisao and "Cláusula" in divisao else "tabela" if divisao and "TABELA" in divisao else "art."
    if divisao is None:
        blocos = [("integral", texto)]
    else:
        marcas = list(re.finditer(divisao, texto, re.MULTILINE))
        if cortar and marcas:
            anexo = re.search(r"^\s*ANEXO\b", texto[marcas[0].start():], re.MULTILINE)
            if anexo:
                texto = texto[:marcas[0].start() + anexo.start()]
                marcas = list(re.finditer(divisao, texto, re.MULTILINE))
        blocos = [("".join(g for g in m.groups() if g), texto[m.start():marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)])
                  for i, m in enumerate(marcas)]
    if rotulo != "tabela":  # Planalto e Alesp repetem o dispositivo com as redações antigas: vale a última.
        ultima = {}
        for i, (numero, _) in enumerate(blocos):
            if nome not in PRIMEIRA_REDACAO or numero not in ultima:
                ultima[numero] = i
        blocos = [b for i, b in enumerate(blocos) if ultima[b[0]] == i]
    vistos: dict[str, int] = {}
    saida = []
    for numero, corpo in blocos:
        corpo = re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", " | ", corpo) if rotulo == "tabela" else corpo).strip()
        vistos[numero] = vistos.get(numero, 0) + 1
        repeticao = "parte" if rotulo == "tabela" else "r"
        base = numero if vistos[numero] == 1 else f"{numero}-{repeticao}{vistos[numero]}"
        base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode().replace(" ", "-")
        partes = _partes(corpo)
        for n, parte in enumerate(partes, 1):
            sufixo = f"-p{n}" if len(partes) > 1 else ""
            if n > 1:
                parte = f"[{titulo}, {rotulo} {numero}, continuação]\n{parte}"
            dispositivo = titulo if numero == "integral" else f"{titulo}, {rotulo} {numero}"
            saida.append(validar(Trecho(
                codigo=f"{prefixo}-{'art' if rotulo == 'art.' else 'cla' if rotulo == 'cláusula' else 'tab'}{base}{sufixo}",
                dispositivo=dispositivo + (f" (parte {n})" if sufixo else ""), url=url, texto=parte,
                inicio=inicio, fim=fim, uf_destinatario=uf)))
    return saida


def main(origem: str, destino: str) -> None:
    """Gera um ``.json`` de trechos por documento configurado."""
    pasta = Path(destino)
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, conf in DOCS.items():
        lista = trechos(nome, limpar((Path(origem) / f"{nome}.txt").read_text(encoding="utf-8")))
        (pasta / f"{conf[0].lower()}.json").write_text(
            json.dumps([vars(t) for t in lista], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{len(lista):5} trechos  {conf[0]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
