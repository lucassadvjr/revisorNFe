"""Leitura da estrutura relevante da NF-e com ElementTree."""
from datetime import date, datetime
import re
from io import BytesIO
from typing import BinaryIO
from pathlib import Path
from xml.etree import ElementTree as ET

from .fcp import TAGS
from .models import UFS_DESTINO_REVISADAS, Item, Nota, modo_rota_fiscal
from .referencias_declaradas import extrair_referencias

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


def _filho_unico(elemento: ET.Element, nome: str) -> ET.Element | None:
    filhos = elemento.findall(nome)
    if len(filhos) > 1:
        raise XMLInvalido(f"Mais de um elemento {nome} em {elemento.tag}.")
    return filhos[0] if filhos else None


def _protocolo(raiz: ET.Element) -> tuple[str | None, str | None]:
    if raiz.tag != "nfeProc":
        return None, None
    grupo = _filho_unico(raiz, "protNFe")
    info = _filho_unico(grupo, "infProt") if grupo is not None else None
    if info is None:
        return None, None
    status = _filho_unico(info, "cStat")
    chave = _filho_unico(info, "chNFe")
    return ((status.text or "").strip() or None if status is not None else None,
            (chave.text or "").strip() or None if chave is not None else None)


def _totais(inf: ET.Element) -> dict[str, str]:
    total = _filho_unico(inf, "total")
    if total is None:
        return {}
    valores: dict[str, str] = {}
    icms = _filho_unico(total, "ICMSTot")
    if icms is not None:
        vistos: set[str] = set()
        for campo in icms:
            if campo.tag in vistos:
                raise XMLInvalido(f"Mais de um elemento {campo.tag} em ICMSTot.")
            vistos.add(campo.tag)
            # A15: tag presente e vazia fica como "" (inválida), distinta de tag omitida.
            valores[campo.tag] = (campo.text or "").strip()
    for chave, caminho in (
        ("vServ", "ISSQNtot/vServ"), ("IBSCBSTot.vBCIBSCBS", "IBSCBSTot/vBCIBSCBS"),
        ("IBSCBSTot.vIBS", "IBSCBSTot/gIBS/vIBS"), ("IBSCBSTot.vCBS", "IBSCBSTot/gCBS/vCBS"),
        ("vNFTot", "vNFTot"),
    ):
        elemento = total
        for nome in caminho.split("/"):
            elemento = _filho_unico(elemento, nome)
            if elemento is None:
                break
        else:
            if texto := (elemento.text or "").strip():
                valores[chave] = texto
    return valores


def _cobranca(inf: ET.Element) -> dict[str, object]:
    """Fatura, duplicatas e formas de pagamento (MOC, Anexo I, grupos Y e YA), sem interpretar valores."""
    dados: dict[str, object] = {}
    fat = inf.find("cobr/fat")
    if fat is not None:
        dados["fatura"] = {campo: valor for campo in ("nFat", "vOrig", "vDesc", "vLiq")
                           if (valor := _texto(fat, campo)) is not None}
    duplicatas = [{campo: valor for campo in ("nDup", "dVenc", "vDup") if (valor := _texto(dup, campo)) is not None}
                  for dup in inf.findall("cobr/dup")[:120]]
    if duplicatas:
        dados["duplicatas"] = duplicatas
    pagamentos = [{campo: valor for campo in ("indPag", "tPag", "vPag") if (valor := _texto(det, campo)) is not None}
                  for det in inf.findall("pag/detPag")[:100]]
    if pagamentos:
        dados["pagamentos"] = pagamentos
    if (troco := _texto(inf, "pag/vTroco")) is not None:
        dados["troco"] = troco
    return dados


def _obrigatorio(elemento: ET.Element, caminho: str) -> str:
    valor = _texto(elemento, caminho)
    if valor is None:
        raise XMLInvalido(f"Campo obrigatório ausente no XML: {caminho}.")
    return valor


def _atributo(elemento: ET.Element, nome: str) -> tuple[str, bool]:
    """Lê um atributo do leiaute; exportações reconstruídas por ERP o trazem como elemento filho."""
    valor = elemento.get(nome)
    filhos = elemento.findall(nome)
    if not filhos:
        return valor or "", False
    if len(filhos) != 1 or len(filhos[0]):
        raise XMLInvalido(f"Campo reconstruído {nome} ambíguo ou inválido.")
    reconstruido = (filhos[0].text or "").strip()
    if valor is not None and valor != reconstruido:
        raise XMLInvalido(f"Valores conflitantes para {nome} no atributo e no elemento.")
    return reconstruido, True


def _item(det: ET.Element) -> Item:
    numero, _ = _atributo(det, "nItem")
    if not numero.isascii() or not numero.isdecimal() or int(numero) < 1:
        raise XMLInvalido(f"nItem inválido: {numero!r}.")
    prod = _filho_unico(det, "prod")
    if prod is None:
        raise XMLInvalido(f"Produto ausente no item {numero}.")
    grupos = det.findall("imposto/ICMS/*")
    if len(grupos) > 1:
        raise XMLInvalido(f"Mais de um grupo de ICMS no item {numero}.")
    grupo = grupos[0] if grupos else ET.Element("ICMS")
    campos_fiscais_produto = {"NCM", "CEST", "cBenef", "CFOP", "vProd", "qCom", "vUnCom",
                              "vFrete", "vSeg", "vOutro", "vDesc", "indTot"}
    for elemento, campos in ((prod, campos_fiscais_produto), (grupo, {filho.tag for filho in grupo})):
        vistos: set[str] = set()
        for filho in elemento:
            campo = filho.tag
            if campo in campos and campo in vistos:
                raise XMLInvalido(f"Mais de um elemento {campo} no item {numero}.")
            vistos.add(campo)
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
        modalidade_base=_texto(grupo, "modBC"),
        icms_substituto=_texto(grupo, "vICMSSubstituto"),
        ind_tot=_texto_declarado(prod, "indTot"),
        codigo_produto=_texto(prod, "cProd"),
        gtin=_texto(prod, "cEAN"),
        gtin_trib=_texto(prod, "cEANTrib"),
        u_com=_texto(prod, "uCom"),
        u_trib=_texto(prod, "uTrib"),
        q_trib=_texto(prod, "qTrib"),
        v_un_trib=_texto(prod, "vUnTrib"),
        v_ipi=_texto_declarado(det, "imposto/IPI/IPITrib/vIPI"),
        ind_deduz_deson=_texto(grupo, "indDeduzDeson"),
        pis=_contribuicao(det, "PIS"),
        cofins=_contribuicao(det, "COFINS"),
        ipi=_ipi(det),
        n_fci=_texto(prod, "nFCI"),
        pedido=_texto(prod, "xPed"),
        item_pedido=_texto(prod, "nItemPed"),
        ibscbs=_ibscbs(det),
        referencias_informacoes=extrair_referencias(_texto(det, "infAdProd")),
    )


def _contribuicao(det: ET.Element, nome: str) -> dict[str, str]:
    """Lê o grupo PIS ou COFINS do item com nomes de campo comuns às duas contribuições."""
    grupos = det.findall(f"imposto/{nome}/*")
    grupo = _grupo_unico(grupos, det, nome)
    if grupo is None:
        return {}
    campos = {"grupo": grupo.tag}
    for origem, destino in (("CST", "CST"), ("vBC", "vBC"), (f"p{nome}", "aliquota"), ("qBCProd", "qBCProd"),
                            ("vAliqProd", "vAliqProd"), (f"v{nome}", "valor")):
        if (valor := grupo.findtext(origem)) is not None and valor.strip():
            campos[destino] = _valor_limitado(valor, 32, det, nome, origem)
    return campos


def _grupo_unico(grupos: list[ET.Element], det: ET.Element, nome: str) -> ET.Element | None:
    if len(grupos) > 1:
        numero, _ = _atributo(det, "nItem")
        raise XMLInvalido(f"Mais de um grupo de {nome} no item {numero}.")
    return grupos[0] if grupos else None


def _valor_limitado(valor: str, limite: int, det: ET.Element, tributo: str, campo: str) -> str:
    texto = valor.strip()
    if len(texto) > limite:
        numero, _ = _atributo(det, "nItem")
        raise XMLInvalido(f"{tributo}/{campo} no item {numero} excede o limite de leitura de {limite} caracteres.")
    return texto


def _ipi(det: ET.Element) -> dict[str, str]:
    """Lê o grupo IPI do item (IPITrib ou IPINT) e o código de enquadramento."""
    raiz = _grupo_unico(det.findall("imposto/IPI"), det, "IPI")
    if raiz is None:
        return {}
    grupo = _grupo_unico([g for g in raiz if g.tag in ("IPITrib", "IPINT")], det, "IPI")
    campos = {"grupo": grupo.tag if grupo is not None else ""}
    if (enquadramento := raiz.findtext("cEnq")) and enquadramento.strip():
        campos["cEnq"] = _valor_limitado(enquadramento, 8, det, "IPI", "cEnq")
    for tag in ("CST", "vBC", "pIPI", "qUnid", "vUnid", "vIPI"):
        if grupo is not None and (valor := grupo.findtext(tag)) is not None and valor.strip():
            campos[tag] = _valor_limitado(valor, 32, det, "IPI", tag)
    return campos


CAMPOS_IBSCBS = ("CST", "cClassTrib", "vBC", "pIBSUF", "vIBSUF", "pIBSMun", "vIBSMun", "vIBS", "pCBS", "vCBS")


def _ibscbs(det: ET.Element) -> dict[str, str]:
    """Extrai os campos principais do grupo IBSCBS, em qualquer nível de aninhamento."""
    grupo = _grupo_unico(det.findall("imposto/IBSCBS"), det, "IBSCBS")
    if grupo is None:
        return {}
    campos = {}
    for elemento in grupo.iter():
        texto = (elemento.text or "").strip()
        if elemento.tag in CAMPOS_IBSCBS and texto and elemento.tag not in campos:
            campos[elemento.tag] = _valor_limitado(texto, 64, det, "IBSCBS", elemento.tag)
    # gRed: redução de alíquota por esfera; a alíquota efetiva é a que gera o valor destacado.
    for esfera, sufixo in (("gIBSUF", "IBSUF"), ("gIBSMun", "IBSMun"), ("gCBS", "CBS")):
        for campo in ("pRedAliq", "pAliqEfet"):
            if (valor := grupo.findtext(f".//{esfera}/gRed/{campo}")) and valor.strip():
                campos[f"{campo}{sufixo}"] = _valor_limitado(valor, 64, det, "IBSCBS", f"{esfera}/gRed/{campo}")
        # A13: diferimento (gDif) e devolução de tributo (gDevTrib) da esfera (NT 2025.002, grupo UB).
        for subgrupo, campo in (("gDif", "pDif"), ("gDif", "vDif"), ("gDevTrib", "vDevTrib")):
            if (valor := grupo.findtext(f".//{esfera}/{subgrupo}/{campo}")) and valor.strip():
                campos[f"{campo}{sufixo}"] = _valor_limitado(valor, 64, det, "IBSCBS", f"{esfera}/{subgrupo}/{campo}")
    # A06: presença do grupo monofásico (o CST 620 exige gIBSCBSMono no lugar de gIBSCBS).
    if grupo.find("gIBSCBSMono") is not None:
        campos["gIBSCBSMono"] = "1"
    return campos


_E_COMERCIAL_SOLTO = re.compile(rb"&(?!(?:amp|lt|gt|quot|apos|#[0-9]+|#x[0-9a-fA-F]+);)")


def _analisar(conteudo: bytes | Path | BinaryIO) -> ET.Element:
    return ET.parse(conteudo, parser=ET.XMLParser(target=_SemDTD())).getroot()


_AVISO_RECONSTRUIDO = (
    "XML reconstruído por sistema (atributos do leiaute gravados como elementos, como nItem e Id). Os valores foram lidos "
    "normalmente, mas o arquivo não é o XML assinado autorizado pela SEFAZ: confirme a autorização pela chave de acesso "
    "e use o XML original do fornecedor como documento fiscal.")


def _somente_tags(bruto: bytes) -> tuple[bytes, bool]:
    """Mantém só o trecho entre o primeiro '<' e o último '>', preservando a marca de ordem de bytes (BOM)."""
    bom = b"\xef\xbb\xbf" if bruto.startswith(b"\xef\xbb\xbf") else b""
    corpo = bruto[len(bom):]
    inicio, fim = corpo.find(b"<"), corpo.rfind(b">")
    if inicio < 0 or fim < inicio:
        return bruto, False
    recorte = corpo[inicio:fim + 1]
    return bom + recorte, bool(corpo[:inicio].strip() or corpo[fim + 1:].strip())


def ler_nfe(caminho: Path | BinaryIO) -> Nota:
    """Lê uma NFe avulsa ou nfeProc a partir de um caminho ou fluxo binário.

    Texto fora das tags (antes do primeiro '<' ou depois do último '>') é ignorado e registrado em ``avisos_leitura``.
    Fora isso, um único defeito é tolerado: "&" sem escape no texto (ex.: "HARVEY & SONS"), comum em XML copiado de sistemas
    de fornecedores. Ele é corrigido só na leitura e registrado em ``avisos_leitura``; qualquer outro erro rejeita o XML.
    """
    avisos: tuple[str, ...] = ()
    try:
        bruto = caminho.read_bytes() if isinstance(caminho, Path) else caminho.read() if hasattr(caminho, "read") else Path(caminho).read_bytes()
        bruto, recortado = _somente_tags(bruto)
        if recortado:
            avisos = ("Texto fora das tags do XML (por exemplo, o aviso do navegador ao copiar a página) foi ignorado "
                      "na leitura. Só o conteúdo entre o primeiro '<' e o último '>' foi considerado.",)
        try:
            raiz = _analisar(BytesIO(bruto))
        except ET.ParseError:
            reparado, quantidade = _E_COMERCIAL_SOLTO.subn(b"&amp;", bruto)
            if not quantidade:
                raise
            raiz = _analisar(BytesIO(reparado))
            avisos += (f"O XML recebido tem {quantidade} \"&\" sem escape e foi corrigido só para esta leitura. "
                      "A assinatura digital do arquivo original não confere com o texto corrigido: confirme a autorização "
                      "pela chave de acesso e peça o arquivo original ao fornecedor se necessário.",)
    except (OSError, ET.ParseError, LookupError, UnicodeError) as exc:  # LookupError: encoding desconhecido
        raise XMLInvalido(f"Falha na leitura do XML: {exc}") from exc

    for elemento in raiz.iter():
        elemento.tag = elemento.tag.removeprefix(NS)

    notas = [raiz] if raiz.tag == "NFe" else raiz.findall("NFe") if raiz.tag == "nfeProc" else []
    if len(notas) != 1:
        raise XMLInvalido("Esperada uma única NFe em NFe ou nfeProc.")
    grupos_inf = notas[0].findall("infNFe")
    if not grupos_inf:
        raise XMLInvalido("Grupo infNFe ausente.")
    if len(grupos_inf) != 1:
        raise XMLInvalido("Mais de um grupo infNFe na mesma NF-e.")
    inf = grupos_inf[0]
    identificador, id_reconstruido = _atributo(inf, "Id")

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
    loja_empresa = _texto(inf, "emit/CNPJ") is not None if propria else cnpj
    if modelo == "55" and (uf_origem if propria else uf_destino) in UFS_DESTINO_REVISADAS and loja_empresa:
        uf_origem = _obrigatorio(inf, "emit/enderEmit/UF").upper()
    uf_loja, uf_fornecedor = (uf_origem, uf_destino) if propria else (uf_destino, uf_origem)
    if modelo == "55" and loja_empresa and modo_rota_fiscal(uf_fornecedor, uf_loja) != "fora_escopo":
        emissao = _data(inf)
        detalhes = inf.findall("det")
        itens = tuple(_item(det) for det in detalhes)
        id_reconstruido = id_reconstruido or any(det.find("nItem") is not None for det in detalhes)
        if not itens or len({item.numero for item in itens}) != len(itens):
            raise XMLInvalido("A NF-e precisa de itens com numeração única.")
    if id_reconstruido:
        avisos += _AVISO_RECONSTRUIDO,
    status_protocolo, chave_protocolo = _protocolo(raiz)
    totais = _totais(inf)
    return Nota(modelo, uf_origem, uf_destino, cnpj, emissao, crt, itens, _texto(inf, "ide/indFinal"), _texto(inf, "ide/finNFe"),
                _texto(inf, "ide/nNF"), _texto(inf, "ide/serie"), identificador.removeprefix("NFe") or None,
                _texto(inf, "emit/CNPJ"), _texto(inf, "emit/xNome"), _texto(inf, "dest/CNPJ"),
                _texto(inf, "ide/cUF"), status_protocolo, totais,
                chave_protocolo=chave_protocolo,
                tipo_operacao=_texto(inf, "ide/tpNF"), natureza_operacao=_texto(inf, "ide/natOp"),
                destino_operacao=_texto(inf, "ide/idDest"), ind_ie_destinatario=_texto(inf, "dest/indIEDest"),
                informacoes_complementares=(_texto(inf, "infAdic/infCpl") or "")[:5000] or None,
                informacoes_fisco=(_texto(inf, "infAdic/infAdFisco") or "")[:2000] or None,
                observacoes_campos=_observacoes(inf),
                referencias_fisco=extrair_referencias(_texto(inf, "infAdic/infAdFisco")),
                referencias_informacoes=extrair_referencias(_texto(inf, "infAdic/infCpl")),
                nome_destinatario=_texto(inf, "dest/xNome"), ie_st_emitente=_texto(inf, "emit/IEST"),
                avisos_leitura=avisos,
                cobranca=_cobranca(inf),
                cpf_destinatario=_texto(inf, "dest/CPF"), ie_destinatario=_texto(inf, "dest/IE"),
                referencias_produtor=tuple(
                    {c.tag: (c.text or "").strip() for c in ref if (c.text or "").strip()}
                    for ref in inf.findall("ide/NFref/refNFP"))[:50],
                referencias=tuple(dict.fromkeys(
                    texto.strip() for ref in inf.findall("ide/NFref/refNFe")
                    if (texto := ref.text or "").strip().isdecimal() and len(texto.strip()) == 44))[:50])


def _observacoes(inf: ET.Element) -> tuple[dict[str, str], ...]:
    """obsCont e obsFisco (MOC Z04 e Z07): até 10 de cada, xCampo como atributo e xTexto até 60 caracteres."""
    registros = []
    for grupo in ("obsCont", "obsFisco"):
        for obs in inf.findall(f"infAdic/{grupo}")[:10]:
            texto = (obs.findtext("xTexto") or "").strip()[:60]
            if texto:
                registros.append({"grupo": grupo, "campo": (obs.get("xCampo") or "").strip()[:20], "texto": texto})
    return tuple(registros)

def _data(inf: ET.Element) -> date:
    valor = _texto(inf, "ide/dhEmi") or _obrigatorio(inf, "ide/dEmi")
    try:
        return datetime.fromisoformat(valor).date()
    except ValueError as exc:
        raise XMLInvalido(f"Data de emissão inválida: {valor!r}.") from exc
