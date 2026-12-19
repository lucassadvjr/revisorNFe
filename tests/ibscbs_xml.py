"""Monta itens IBS/CBS fictícios a partir da fixture st_pauta_ibscbs.xml (sem dados reais)."""
from io import BytesIO
from pathlib import Path

from revisor_fiscal.parser import ler_nfe

XML = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"
BASE = XML.read_text(encoding="utf-8")
UF = "<pIBSUF>0.10</pIBSUF><vIBSUF>0.03</vIBSUF>"
MUN = "<pIBSMun>0.00</pIBSMun><vIBSMun>0.00</vIBSMun>"
CBS = "<pCBS>0.90</pCBS><vCBS>0.25</vCBS>"


def nota_ibscbs(cst="000", classe="000001", uf=UF, mun=MUN, vibs="0.03", cbs=CBS, emissao=None, interno=None):
    """Nota da fixture com o grupo IBSCBS do primeiro item substituído (vBC 27,41)."""
    grupo = interno if interno is not None else (
        f"<gIBSCBS><vBC>27.41</vBC><gIBSUF>{uf}</gIBSUF><gIBSMun>{mun}</gIBSMun><vIBS>{vibs}</vIBS>"
        f"<gCBS>{cbs}</gCBS></gIBSCBS>")
    bloco = f"<IBSCBS><CST>{cst}</CST><cClassTrib>{classe}</cClassTrib>{grupo}</IBSCBS>"
    ini, fim = BASE.index("<IBSCBS>"), BASE.index("</IBSCBS>") + len("</IBSCBS>")
    texto = BASE[:ini] + bloco + BASE[fim:]
    if emissao:
        inicio = texto.index("<dhEmi>") + len("<dhEmi>")
        texto = texto[:inicio] + emissao + texto[inicio + 10:]
    return ler_nfe(BytesIO(texto.encode()))


def item_ibscbs(**kwargs):
    """Primeiro item da nota montada por ``nota_ibscbs``."""
    return nota_ibscbs(**kwargs).itens[0]
