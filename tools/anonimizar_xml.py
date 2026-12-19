"""Anonimiza uma NF-e para uso como fixture de teste, preservando o conteúdo fiscal.

Troca CNPJ, razão social, endereço, IE, e-mail e chave de acesso por dados fictícios válidos (CNPJ e DV conferem),
remove assinatura, certificado, transportadora, veículo, responsável técnico, informações complementares, informações
adicionais do produto e do fisco, autorização de cartão e IM; troca CPF, idEstrangeiro, refNFe, nFat e cNF (A23,
19/12/2026: emitente ou destinatário com CPF ou idEstrangeiro derrubavam a ferramenta). Mantém produtos,
NCM, CEST, CFOP, impostos, valores e datas, que são o que as regras fiscais leem. A mesma entrada gera sempre a mesma saída.

Uso: python tools/anonimizar_xml.py entrada.xml saida.xml
"""
from pathlib import Path
import hashlib
import re
import sys


def _dv_cnpj(base: str) -> str:
    for tamanho in (12, 13):
        pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if tamanho == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        resto = sum(int(d) * p for d, p in zip(base[:tamanho], pesos)) % 11
        base += "0" if resto < 2 else str(11 - resto)
    return base[12:]


def cnpj_ficticio(original: str) -> str:
    """CNPJ válido derivado do original por hash; filial 0001 mantém o formato de matriz."""
    miolo = str(int(hashlib.sha256(original.encode()).hexdigest(), 16))[:8].ljust(8, "0")
    base = miolo + "0001"
    return base + _dv_cnpj(base)


def cpf_ficticio(original: str) -> str:
    """CPF válido derivado do original por hash."""
    base = _numero(original, 9)
    for tamanho in (9, 10):
        resto = sum(int(d) * p for d, p in zip(base, range(tamanho + 1, 1, -1))) % 11
        base += "0" if resto < 2 else str(11 - resto)
    return base


def dv_chave(chave43: str) -> str:
    soma = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(chave43)))
    resto = soma % 11
    return "0" if resto < 2 else str(11 - resto)


def _numero(original: str, digitos: int) -> str:
    return str(int(hashlib.sha256(original.encode()).hexdigest(), 16))[:digitos].rjust(digitos, "1")


def anonimizar(xml: str) -> str:
    xml = re.sub(r"<Signature\b.*?</Signature>", "", xml, flags=re.S)
    for bloco in ("retirada", "entrega", "autXML", "infRespTec", "transporta", "obsCont"):
        xml = re.sub(rf"<{bloco}\b.*?</{bloco}>", "", xml, flags=re.S)
    xml = re.sub(r"<infCpl>.*?</infCpl>", "<infCpl>INFORMACOES COMPLEMENTARES REMOVIDAS NA ANONIMIZACAO</infCpl>", xml, flags=re.S)
    xml = re.sub(r"<(xPed|nFCI|marca|infAdProd|infAdFisco|cAut|IM)>.*?</\1>", "", xml, flags=re.S)
    for bloco in ("veicTransp", "reboque"):
        xml = re.sub(rf"<{bloco}\b.*?</{bloco}>", "", xml, flags=re.S)
    xml = re.sub(r"<nFat>.*?</nFat>", lambda m: f"<nFat>{_numero(m.group(0), 6)}</nFat>", xml)
    xml = re.sub(r"<cNF>(\d+)</cNF>", lambda m: f"<cNF>{_numero(m.group(1), len(m.group(1)))}</cNF>", xml)

    def ref_ficticia(m: re.Match) -> str:
        c43 = _numero(m.group(1), 43)
        return f"<refNFe>{c43}{dv_chave(c43)}</refNFe>"
    xml = re.sub(r"<refNFe>(\d{44})</refNFe>", ref_ficticia, xml)

    def identificacao(nome: str) -> tuple[str, str, str]:
        """(tag, valor novo, 14 posições para a chave) de emitente ou destinatário."""
        achado = re.search(rf"<{nome}>\s*<(CNPJ|CPF|idEstrangeiro)>([^<]*)</\1>", xml)
        if achado is None:
            return "", "", "0" * 14
        tag, original = achado.groups()
        if tag == "CNPJ":
            novo = cnpj_ficticio(original)
            return tag, novo, novo
        if tag == "CPF":
            novo = cpf_ficticio(original)
            return tag, novo, novo.zfill(14)
        return tag, "ESTRANGEIRO" + _numero(original, 4), "0" * 14
    tag_emit, novo_emit, chave_emit = identificacao("emit")
    tag_dest, novo_dest, _ = identificacao("dest")

    def trocar_bloco(nome: str, tag: str, novo: str, rotulo: str) -> None:
        nonlocal xml
        def refazer(m: re.Match) -> str:
            texto = m.group(0)
            if tag:
                texto = re.sub(rf"<{tag}>[^<]*</{tag}>", f"<{tag}>{novo}</{tag}>", texto, count=1)
            texto = re.sub(r"<xNome>.*?</xNome>", f"<xNome>{rotulo} FICTICIO LTDA</xNome>", texto)
            texto = re.sub(r"<xFant>.*?</xFant>", f"<xFant>{rotulo} FICTICIO</xFant>", texto)
            for campo, valor in (("xLgr", "RUA FICTICIA"), ("nro", "100"), ("xCpl", "SALA 1"), ("xBairro", "CENTRO"),
                                 ("CEP", "01001000"), ("fone", "1100000000")):
                texto = re.sub(rf"<{campo}>.*?</{campo}>", f"<{campo}>{valor}</{campo}>", texto)
            texto = re.sub(r"<email>.*?</email>", "", texto)
            texto = re.sub(r"<IE>(\d+)</IE>", lambda i: f"<IE>{_numero(i.group(1), len(i.group(1)))}</IE>", texto)
            texto = re.sub(r"<IEST>(\d+)</IEST>", lambda i: f"<IEST>{_numero(i.group(1), len(i.group(1)))}</IEST>", texto)
            return texto
        xml = re.sub(rf"<{nome}>.*?</{nome}>", refazer, xml, count=1, flags=re.S)

    trocar_bloco("emit", tag_emit, novo_emit, "EMITENTE")
    trocar_bloco("dest", tag_dest, novo_dest, "DESTINATARIO")
    # Chave de acesso coerente com os campos da nota e DV recalculado.
    campo = lambda nome: re.search(rf"<{nome}>(.*?)</{nome}>", xml).group(1)
    emissao = campo("dhEmi") if "<dhEmi>" in xml else campo("dEmi")
    aamm = emissao[2:4] + emissao[5:7]
    c43 = (campo("cUF") + aamm + chave_emit + campo("mod").zfill(2) + campo("serie").zfill(3) + campo("nNF").zfill(9)
           + campo("tpEmis") + campo("cNF").zfill(8))
    dv = dv_chave(c43)
    chave = c43 + dv
    xml = re.sub(r"<cDV>\d</cDV>", f"<cDV>{dv}</cDV>", xml)
    xml = re.sub(r'(<infNFe\b[^>]*?Id=")NFe\d{44}"', rf'\1NFe{chave}"', xml)
    xml = re.sub(r"<chNFe>\d{44}</chNFe>", f"<chNFe>{chave}</chNFe>", xml)
    xml = re.sub(r"<nProt>\d+</nProt>", "<nProt>100000000000001</nProt>", xml)
    xml = re.sub(r"<digVal>.*?</digVal>", "", xml)
    xml = re.sub(r'(<infProt)\s+Id="[^"]*"', r"\1", xml)
    return re.sub(r"\n\s*\n", "\n", xml)


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    Path(sys.argv[2]).write_text(anonimizar(Path(sys.argv[1]).read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()
