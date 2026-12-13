"""Leitura da estrutura relevante da NF-e com ElementTree."""
from datetime import date, datetime
import re
from io import BytesIO
from typing import BinaryIO
from pathlib import Path
from xml.etree import ElementTree as ET

from .fcp import TAGS
from .models import Item, Nota

NS = "{http://www.portalfiscal.inf.br/nfe}"


class XMLInvalido(ValueError):
    """XML ilegível ou sem a estrutura utilizada na revisão."""


class _SemDTD(ET.TreeBuilder):
    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise XMLInvalido("XML com declaração DOCTYPE.")


def _texto(elemento: ET.Element, caminho: str) -> str | None:
    return (elemento.findtext(caminho) or "").strip() or None


def _texto_declarado(elemento: ET.Element, caminho: str) -> str | None:
    valor = elemento.findtext(caminho)
    return valor.strip() if valor is not None else None


def _obrigatorio(elemento: ET.Element, caminho: str) -> str:
    valor = _texto(elemento, caminho)
    if valor is None:
        raise XMLInvalido(f"Campo obrigatório ausente no XML: {caminho}.")
    return valor


def _atributo(elemento: ET.Element, nome: str) -> tuple[str, bool]:
    """Lê um atributo do leiaute; exportações reconstruídas por ERP o trazem como elemento filho."""
    if (valor := elemento.get(nome)) is not None:
        return valor, False
    filho = elemento.find(nome)
    return ((filho.text or "").strip(), True) if filho is not None and len(filho) == 0 else ("", False)


def _item(det: ET.Element) -> Item:
    numero, _ = _atributo(det, "nItem")
    if not numero.isascii() or not numero.isdecimal() or int(numero) < 1:
        raise XMLInvalido(f"nItem inválido: {numero!r}.")
    prod = det.find("prod")
    if prod is None:
        raise XMLInvalido(f"Produto ausente no item {numero}.")
    grupos = det.findall("imposto/ICMS/*")
    if len(grupos) > 1:
        raise XMLInvalido(f"Mais de um grupo de ICMS no item {numero}.")
    grupo = grupos[0] if grupos else ET.Element("ICMS")
    return Item(
        int(numero), _obrigatorio(prod, "xProd"), _obrigatorio(prod, "NCM"),
        _texto(prod, "CEST"), _texto(grupo, "CST"), _texto(grupo, "CSOSN"),
        _texto(prod, "cBenef"), _obrigatorio(prod, "CFOP"),
        _texto(grupo, "pICMS"), _texto(grupo, "pRedBC"), _texto(grupo, "vBC"), _texto(grupo, "vICMS"),
        grupo.tag if grupos else None, _texto(grupo, "vCredICMSSN"), _texto(grupo, "pCredSN"),
        _texto(grupo, "vICMSST"), _texto(grupo, "vICMSSTRet"),
        _texto(grupo, "orig"),
        _texto(prod, "vProd"), _texto_declarado(prod, "vFrete"), _texto_declarado(prod, "vSeg"),
        _texto_declarado(prod, "vOutro"), _texto_declarado(prod, "vDesc"), _texto(prod, "qCom"), _texto(prod, "vUnCom"),
        _texto(grupo, "vICMSDeson"), _texto(grupo, "motDesICMS"),
        _texto(grupo, "vBCST"), _texto_declarado(grupo, "pMVAST"), _texto_declarado(grupo, "pRedBCST"), _texto(grupo, "pICMSST"),
        _texto(grupo, "vBCSTRet"), _texto(grupo, "pST"),
        {tag: (grupo.findtext(tag) or "").strip() for tag in TAGS if grupo.find(tag) is not None},
        {tag: (grupo.findtext(tag) or "").strip() if grupo.find(tag) is not None else None
         for tag in ("vICMSOp", "pDif", "vICMSDif", "vICMS")}
        if _texto(grupo, "CST") == "51" else {},
        modalidade_base_st=_texto(grupo, "modBCST"),
        ind_tot=_texto_declarado(prod, "indTot"),
        codigo_produto=_texto(prod, "cProd"),
        gtin=_texto(prod, "cEAN"),
        gtin_trib=_texto(prod, "cEANTrib"),
        u_com=_texto(prod, "uCom"),
        u_trib=_texto(prod, "uTrib"),
        q_trib=_texto(prod, "qTrib"),
        v_ipi=_texto_declarado(det, "imposto/IPI/IPITrib/vIPI"),
        ind_deduz_deson=_texto(grupo, "indDeduzDeson"),
        pis=_contribuicao(det, "PIS"),
        cofins=_contribuicao(det, "COFINS"),
        ipi=_ipi(det),
        n_fci=_texto(prod, "nFCI"),
        pedido=_texto(prod, "xPed"),
        item_pedido=_texto(prod, "nItemPed"),
        ibscbs=_ibscbs(det),
    )


def _contribuicao(det: ET.Element, nome: str) -> dict[str, str]:
    """Lê o grupo PIS ou COFINS do item com nomes de campo comuns às duas contribuições."""
    grupo = next(iter(det.findall(f"imposto/{nome}/*")), None)
    if grupo is None:
        return {}
    campos = {"grupo": grupo.tag}
    for origem, destino in (("CST", "CST"), ("vBC", "vBC"), (f"p{nome}", "aliquota"), ("qBCProd", "qBCProd"),
                            ("vAliqProd", "vAliqProd"), (f"v{nome}", "valor")):
        if (valor := grupo.findtext(origem)) is not None and valor.strip():
            campos[destino] = valor.strip()[:32]
    return campos


def _ipi(det: ET.Element) -> dict[str, str]:
    """Lê o grupo IPI do item (IPITrib ou IPINT) e o código de enquadramento."""
    raiz = det.find("imposto/IPI")
    if raiz is None:
        return {}
    grupo = next((g for g in raiz if g.tag in ("IPITrib", "IPINT")), None)
    campos = {"grupo": grupo.tag if grupo is not None else ""}
    if (enquadramento := raiz.findtext("cEnq")) and enquadramento.strip():
        campos["cEnq"] = enquadramento.strip()[:8]
    for tag in ("CST", "vBC", "pIPI", "qUnid", "vUnid", "vIPI"):
        if grupo is not None and (valor := grupo.findtext(tag)) is not None and valor.strip():
            campos[tag] = valor.strip()[:32]
    return campos


CAMPOS_IBSCBS = ("CST", "cClassTrib", "vBC", "pIBSUF", "vIBSUF", "pIBSMun", "vIBSMun", "vIBS", "pCBS", "vCBS")


def _ibscbs(det: ET.Element) -> dict[str, str]:
    """Extrai os campos principais do grupo IBSCBS, em qualquer nível de aninhamento."""
    grupo = det.find("imposto/IBSCBS")
    if grupo is None:
        return {}
    campos = {}
    for elemento in grupo.iter():
        texto = (elemento.text or "").strip()
        if elemento.tag in CAMPOS_IBSCBS and texto and elemento.tag not in campos:
            campos[elemento.tag] = texto[:64]
    # gRed: redução de alíquota por esfera; a alíquota efetiva é a que gera o valor destacado.
    for esfera, sufixo in (("gIBSUF", "IBSUF"), ("gIBSMun", "IBSMun"), ("gCBS", "CBS")):
        for campo in ("pRedAliq", "pAliqEfet"):
            if (valor := grupo.findtext(f".//{esfera}/gRed/{campo}")) and valor.strip():
                campos[f"{campo}{sufixo}"] = valor.strip()[:64]
    return campos


_E_COMERCIAL_SOLTO = re.compile(rb"&(?!(?:amp|lt|gt|quot|apos|#[0-9]+|#x[0-9a-fA-F]+);)")


def _analisar(conteudo: bytes | Path | BinaryIO) -> ET.Element:
    return ET.parse(conteudo, parser=ET.XMLParser(target=_SemDTD())).getroot()


_AVISO_RECONSTRUIDO = (
    "XML reconstruído por sistema (atributos do leiaute gravados como elementos, como nItem e Id). Os valores foram lidos "
    "normalmente, mas o arquivo não é o XML assinado autorizado pela SEFAZ: confirme a autorização pela chave de acesso "
    "e use o XML original do fornecedor como documento fiscal.")


def ler_nfe(caminho: Path | BinaryIO) -> Nota:
    """Lê uma NFe avulsa ou nfeProc a partir de um caminho ou fluxo binário.

    Um único defeito é tolerado: "&" sem escape no texto (ex.: "HARVEY & SONS"), comum em XML copiado de sistemas
    de fornecedores. Ele é corrigido só na leitura e registrado em ``avisos_leitura``; qualquer outro erro rejeita o XML.
    """
    avisos: tuple[str, ...] = ()
    try:
        bruto = caminho.read_bytes() if isinstance(caminho, Path) else caminho.read() if hasattr(caminho, "read") else Path(caminho).read_bytes()
        try:
            raiz = _analisar(BytesIO(bruto))
        except ET.ParseError:
            reparado, quantidade = _E_COMERCIAL_SOLTO.subn(b"&amp;", bruto)
            if not quantidade:
                raise
            raiz = _analisar(BytesIO(reparado))
            avisos = (f"O XML recebido tem {quantidade} \"&\" sem escape e foi corrigido só para esta leitura. "
                      "A assinatura digital do arquivo original não confere com o texto corrigido: confirme a autorização "
                      "pela chave de acesso e peça o arquivo original ao fornecedor se necessário.",)
    except (OSError, ET.ParseError, LookupError, UnicodeError) as exc:  # LookupError: encoding desconhecido
        raise XMLInvalido(f"Falha na leitura do XML: {exc}") from exc

    for elemento in raiz.iter():
        elemento.tag = elemento.tag.removeprefix(NS)

    notas = [raiz] if raiz.tag == "NFe" else raiz.findall("NFe") if raiz.tag == "nfeProc" else []
    if len(notas) != 1:
        raise XMLInvalido("Esperada uma única NFe em NFe ou nfeProc.")
    inf = notas[0].find("infNFe")
    if inf is None:
        raise XMLInvalido("Grupo infNFe ausente.")

    modelo = _obrigatorio(inf, "ide/mod")
    uf_destino = (_texto(inf, "dest/enderDest/UF") or "").upper()
    if modelo == "55" and not uf_destino:
        raise XMLInvalido("UF do destinatário ausente; não é possível determinar o escopo.")
    cnpj = _texto(inf, "dest/CNPJ") is not None
    crt = _texto(inf, "emit/CRT")
    uf_origem = (_texto(inf, "emit/enderEmit/UF") or "").upper()
    itens = ()
    emissao = None
    propria = _texto(inf, "ide/tpNF") == "0"  # nota de entrada emitida pela loja: ela é a emitente
    uf_loja, loja_empresa = (uf_origem, _texto(inf, "emit/CNPJ") is not None) if propria else (uf_destino, cnpj)
    if modelo == "55" and uf_loja == "SP" and loja_empresa:
        emissao = _data(inf)
        uf_origem = _obrigatorio(inf, "emit/enderEmit/UF").upper()
        itens = tuple(_item(det) for det in inf.findall("det"))
        if any(_atributo(det, "nItem")[1] for det in inf.findall("det")):
            avisos += _AVISO_RECONSTRUIDO,
        if not itens or len({item.numero for item in itens}) != len(itens):
            raise XMLInvalido("A NF-e precisa de itens com numeração única.")
    protocolo = raiz.find("protNFe/infProt") if raiz.tag == "nfeProc" else None
    totais = {c.tag: (c.text or "").strip() for c in inf.findall("total/ICMSTot/*") if (c.text or "").strip()}
    if servicos := _texto(inf, "total/ISSQNtot/vServ"):
        totais["vServ"] = servicos
    for campo, caminho in (("vBCIBSCBS", "vBCIBSCBS"), ("vIBS", "gIBS/vIBS"), ("vCBS", "gCBS/vCBS")):
        if valor := _texto(inf, f"total/IBSCBSTot/{caminho}"):
            totais[f"IBSCBSTot.{campo}"] = valor
    if valor := _texto(inf, "total/vNFTot"):
        totais["vNFTot"] = valor
    return Nota(modelo, uf_origem, uf_destino, cnpj, emissao, crt, itens, _texto(inf, "ide/indFinal"), _texto(inf, "ide/finNFe"),
                _texto(inf, "ide/nNF"), _texto(inf, "ide/serie"), _atributo(inf, "Id")[0].removeprefix("NFe") or None,
                _texto(inf, "emit/CNPJ"), _texto(inf, "emit/xNome"), _texto(inf, "dest/CNPJ"),
                _texto(inf, "ide/cUF"), _texto(protocolo, "cStat") if protocolo is not None else None, totais,
                chave_protocolo=_texto(protocolo, "chNFe") if protocolo is not None else None,
                tipo_operacao=_texto(inf, "ide/tpNF"), natureza_operacao=_texto(inf, "ide/natOp"),
                destino_operacao=_texto(inf, "ide/idDest"), ind_ie_destinatario=_texto(inf, "dest/indIEDest"),
                informacoes_complementares=(_texto(inf, "infAdic/infCpl") or "")[:2000] or None,
                nome_destinatario=_texto(inf, "dest/xNome"), ie_st_emitente=_texto(inf, "emit/IEST"),
                avisos_leitura=avisos,
                cpf_destinatario=_texto(inf, "dest/CPF"), ie_destinatario=_texto(inf, "dest/IE"),
                referencias_produtor=tuple(
                    {c.tag: (c.text or "").strip() for c in ref if (c.text or "").strip()}
                    for ref in inf.findall("ide/NFref/refNFP"))[:50],
                referencias=tuple(dict.fromkeys(
                    texto.strip() for ref in inf.findall("ide/NFref/refNFe")
                    if (texto := ref.text or "").strip().isdecimal() and len(texto.strip()) == 44))[:50])


def _data(inf: ET.Element) -> date:
    valor = _texto(inf, "ide/dhEmi") or _obrigatorio(inf, "ide/dEmi")
    try:
        return datetime.fromisoformat(valor).date()
    except ValueError as exc:
        raise XMLInvalido(f"Data de emissão inválida: {valor!r}.") from exc
