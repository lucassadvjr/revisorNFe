"""A23: identificadores pessoais e da nota não saem para provedores de IA na nuvem; códigos fiscais ficam."""
import importlib.util
import json
from pathlib import Path

import pytest

from revisor_fiscal.llm_analyzer import _redigir_identificadores as r

RAIZ = Path(__file__).resolve().parents[1]
CNPJ = "11222333000181"   # DV válido
CPF = "52998224725"       # DV válido
CHAVE = "35241211222333000181550010000012341000012345"


@pytest.mark.parametrize("texto,segredo", [
    (f"fornecedor {CNPJ}", CNPJ),
    (f"CNPJ nº {CNPJ}", CNPJ),
    ("CNPJ 11.222.333/0001-81", "11.222.333/0001-81"),
    (f"cliente {CPF}", CPF),
    ("CPF 529.982.247-25", "529.982.247-25"),
    (f"NFe{CHAVE}", CHAVE),
    ("Ref. NF-e " + " ".join(CHAVE[i:i + 4] for i in range(0, 44, 4)), CHAVE[:4] + " " + CHAVE[4:8]),
    ("IE 110.042.490.114", "110.042.490.114"),
    ("Inscrição estadual: 110042490114", "110042490114"),
    ("fone (11) 98765-4321", "98765-4321"),
    ("tel 11 3333-4444", "3333-4444"),
    ("CEP 01310-100", "01310-100"),
    ("placa ABC1D23", "ABC1D23"),
    ("PIX 123e4567-e89b-12d3-a456-426614174000", "123e4567-e89b-12d3-a456-426614174000"),
    ("Ag 1234 CC 56789-0", "56789-0"),
    ("contato joao@x.com.br", "joao@x.com.br"),
])
def test_identificador_nao_sai_para_a_nuvem(texto, segredo):
    assert segredo not in r(texto)
    assert "suprimido" in r(texto)


def test_codigos_fiscais_e_valores_ficam():
    texto = ("NCM 22021000 CEST 0300700 CFOP 5405 GTIN 17891234567892 cBenef SP020030 vProd 1234.56 "
             "pICMS 18.00 NCM2203 item 12345678901234")
    assert r(texto) == texto


def test_payload_gemini_nao_leva_cnpj_da_mensagem_de_integridade(monkeypatch):
    from revisor_fiscal import llm_analyzer
    enviados = []

    class Conexao:
        status = 200

        def __init__(self, host, timeout=None):
            pass

        def request(self, metodo, rota, corpo, headers):
            enviados.append(corpo.decode() if isinstance(corpo, bytes) else corpo)

        def getresponse(self):
            return self

        def read(self, limite):
            return json.dumps({"candidates": [{"finishReason": "STOP",
                                               "content": {"parts": [{"text": '{"decisoes": []}'}]}}]}).encode()

        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPSConnection", Conexao)
    usuario = json.dumps({"erros": ["A chave de acesso diverge do XML em CNPJ do emitente: XML 11222333000181, "
                                    "chave 11444777000161."]})
    llm_analyzer.AnalisadorGemini("chave-ficticia").completar("sistema", usuario, {"type": "object"})
    assert enviados and "11222333000181" not in enviados[0] and "11444777000161" not in enviados[0]


def _ferramenta():
    spec = importlib.util.spec_from_file_location("anonimizar_xml", RAIZ / "tools" / "anonimizar_xml.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


XML = """<NFe><infNFe Id="NFe{chave}"><ide><cUF>35</cUF><cNF>00001234</cNF><mod>55</mod><serie>1</serie>
<nNF>1234</nNF><dhEmi>2024-12-10T10:00:00-03:00</dhEmi><tpEmis>1</tpEmis><cDV>5</cDV>
<NFref><refNFe>35241177777777000155550010000000011000000011</refNFe></NFref></ide>
<emit><CPF>{cpf}</CPF><xNome>Joao Produtor Rural</xNome><enderEmit><xLgr>Sitio Boa Vista</xLgr><nro>1</nro>
<xBairro>Zona Rural</xBairro><CEP>13000000</CEP><fone>1999998888</fone></enderEmit><IE>123456789</IE></emit>
<dest><idEstrangeiro>AB123456</idEstrangeiro><xNome>Buyer Inc</xNome><IM>998877</IM></dest>
<det nItem="1"><prod><cProd>1</cProd><xProd>CERVEJA</xProd><NCM>22030000</NCM><CFOP>5405</CFOP></prod>
<infAdProd>Entregar a Joao, CPF 529.982.247-25, fone 19 99999-8888</infAdProd></det>
<transp><veicTransp><placa>ABC1D23</placa><UF>SP</UF></veicTransp></transp>
<cobr><fat><nFat>FAT-998877</nFat></fat></cobr>
<pag><detPag><card><cAut>AUT556677</cAut></card></detPag></pag>
<infAdic><infAdFisco>Fornecedor 88.888.888/0001-72 PIX pix@empresa.com.br</infAdFisco></infAdic>
</infNFe></NFe>"""


def test_anonimizar_xml_aceita_cpf_e_estrangeiro_e_remove_texto_livre():
    saida = _ferramenta().anonimizar(XML.format(chave=CHAVE, cpf=CPF))
    for segredo in (CPF, "Joao", "AB123456", "Buyer Inc", "998877", "529.982.247-25", "ABC1D23", "FAT-998877",
                    "AUT556677", "88.888.888/0001-72", "pix@empresa.com.br", "77777777000155", "Sitio Boa Vista"):
        assert segredo not in saida, segredo
    assert "<NCM>22030000</NCM>" in saida and "<CFOP>5405</CFOP>" in saida
