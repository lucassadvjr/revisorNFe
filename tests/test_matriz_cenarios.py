"""Matriz de cenários (tools/matriz_cenarios.py) e as correções que ela revelou."""
import sys
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from io import BytesIO
from xml.etree import ElementTree as ET

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from matriz_cenarios import avaliar, cenarios, cenarios_cfop  # noqa: E402

from revisor_fiscal.entrada import orientar_entrada  # noqa: E402
from revisor_fiscal.interestadual import difal_contribuinte, mva_equivalentes  # noqa: E402
from revisor_fiscal.models import Item, Nota, Regime  # noqa: E402
from revisor_fiscal.parser import ler_nfe  # noqa: E402
from revisor_fiscal.regras import codigo_de  # noqa: E402
from revisor_fiscal.reviewer import revisar  # noqa: E402

CENARIOS = list(cenarios())


def test_matriz_tem_todas_as_combinacoes():
    assert len(CENARIOS) == 294
    rotulos = {r for r, _, _ in CENARIOS}
    assert "inter CSOSN 500 ativo finNFe 1" in rotulos and "interna CST 51 revenda finNFe 4" in rotulos


@pytest.mark.parametrize("rotulo,nota,finalidade", CENARIOS, ids=[c[0] for c in CENARIOS])
def test_cenario_sem_lacuna(rotulo, nota, finalidade):
    assert avaliar(rotulo, nota, finalidade) == []


def _entrada(item, finalidade, uf="SP"):
    dados = {"status": "revisada", "uf_emitente": uf, "uf_destinatario": "SP", "finalidade_compra": finalidade,
             "regime_destinatario": "lucro_real", "itens": [item]}
    return orientar_entrada(dados)["itens"][0]


@pytest.mark.parametrize("item,finalidade,trecho", [
    ({"cst": "10", "cfop": "5403", "icms_st": "72.00", "valor_icms": "180.00"}, "ativo", "CIAP"),
    ({"cst": "10", "cfop": "5403", "icms_st": "72.00", "valor_icms": "180.00"}, "revenda", "saída subsequente"),
    ({"cst": "51", "cfop": "5102", "valor_icms": "0.00"}, "revenda", "Dados insuficientes do diferimento"),
    ({"csosn": "900", "cfop": "5102", "valor_icms": "180.00"}, "revenda", "LC 123/2006, art. 23"),
    ({"csosn": "900", "cfop": "5102", "valor_icms": "180.00", "credito_simples": "12.50"}, "revenda", "Crédito do Simples"),
])
def test_credito_corrigido(item, finalidade, trecho):
    base = {"numero": 1, "descricao": "X", "v_prod": "1000.00", "q_com": "1", "u_com": "UN"}
    assert trecho in _entrada({**base, **item}, finalidade)["credito"]


@pytest.mark.parametrize("item,esperado", [
    ({"cst": "40"}, "DIFAL não estimado"),
    ({"cst": "51", "base_icms": "1000.00", "valor_icms": "0.00"}, "DIFAL não estimado"),
    ({"cst": "20", "base_icms": "666.70", "valor_icms": "80.00", "reducao": "33.33"}, "Base reduzida na origem"),
    ({"csosn": "102"}, "alíquota interestadual de 12%"),
])
def test_difal_por_situacao_na_origem(item, esperado):
    assert esperado in difal_contribuinte({"v_prod": "1000.00", "origem": "0", **item})["texto"]
    assert difal_contribuinte({"v_prod": "1000.00", "cst": "00"}) is None


def test_mva_ajustada_reproduz_exemplo_da_sefaz_sp():
    leitura = mva_equivalentes({"mva_st": "42.00", "aliquota": "12.00", "aliquota_st": "18.00"})
    assert leitura["ajustada_se_original"] == "52.39"
    assert mva_equivalentes({"mva_st": "52.39", "aliquota": "12.00", "aliquota_st": "18.00"})["original_se_ajustada"] == "42.00"
    assert "52,39%" in leitura["texto"] or "42%" in leitura["texto"]
    assert mva_equivalentes({"mva_st": "40", "aliquota": "18", "aliquota_st": "18"}) is None


def test_revisao_interestadual_com_st_e_diferimento():
    item = Item(1, "PRODUTO", "21069090", "1700100", "10", None, None, "6403", "12.00", None, "1000.00", "120.00",
                origem="0", v_prod="1000.00", q_com="1", u_com="UN", grupo_icms="ICMS10", base_icms_st="1523.90",
                mva_st="52.39", aliquota_st="18.00", icms_st="154.30", modalidade_base_st="4")
    nota = Nota("55", "MG", "SP", True, date(2026, 11, 20), "3", (item,), ind_final="0")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert resultado.itens[0]["conferencia_mva_interestadual"]["original_se_ajustada"] == "42.00"
    passos = [p["titulo"] for p in resultado.memoria_calculo["itens"][0]["passos"]]
    assert "MVA em operação interestadual" in passos
    diferido = replace(item, cst="51", grupo_icms="ICMS51", cfop="6102", icms_st=None, base_icms_st=None, mva_st=None,
                       aliquota_st=None, cest=None, valor_icms="0.00")
    resultado = revisar(replace(nota, itens=(diferido,)), Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False,
                        hoje=date(2026, 11, 30))
    assert "DIFERIMENTO_INTERESTADUAL" in {codigo_de(a) for a in resultado.alertas}


ESPECIAIS = list(cenarios_cfop())


@pytest.mark.parametrize("rotulo,nota,finalidade,esperado", ESPECIAIS, ids=[c[0] for c in ESPECIAIS])
def test_cfop_especial(rotulo, nota, finalidade, esperado):
    assert avaliar(rotulo, nota, finalidade) == []


def test_transferencia_e_nao_contribuinte():
    base = {"numero": 1, "descricao": "X", "v_prod": "1000.00", "q_com": "1", "u_com": "UN", "cst": "41"}
    entrada = _entrada({**base, "cfop": "5152"}, "revenda")
    assert entrada["cfop_entrada"] == "1.152" and "LC 204/2023" in entrada["motivo"]
    item = Item(1, "PRODUTO", "21069090", None, "00", None, None, "6108", "18.00", None, "1000.00", "180.00",
                origem="0", v_prod="1000.00", q_com="1", u_com="UN", grupo_icms="ICMS00")
    nota = Nota("55", "MG", "SP", True, date(2026, 11, 20), "3", (item,), ind_final="1", ind_ie_destinatario="9")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert "NAO_CONTRIBUINTE" in {codigo_de(a) for a in resultado.alertas}

# A matriz anterior parte de objetos prontos. Esta passa os mesmos grupos
# de ICMS pelo leitor de XML e confere o recorte de destino do motor.
CAMPOS_XML_ICMS = {
    "origem": "orig", "cst": "CST", "csosn": "CSOSN", "base_icms": "vBC",
    "aliquota": "pICMS", "valor_icms": "vICMS", "reducao": "pRedBC",
    "base_icms_st": "vBCST", "aliquota_st": "pICMSST", "icms_st": "vICMSST",
    "mva_st": "pMVAST", "modalidade_base_st": "modBCST",
    "base_st_retido": "vBCSTRet", "icms_st_retido": "vICMSSTRet",
    "aliquota_st_retido": "pST", "percentual_credito": "pCredSN",
    "credito_simples": "vCredICMSSN",
}


def _xml_da_matriz(nota):
    inf = ET.Element("infNFe", versao="4.00")
    ide = ET.SubElement(inf, "ide")
    campos_ide = {
        "mod": nota.modelo, "dhEmi": f"{nota.emissao.isoformat()}T12:00:00-03:00",
        "finNFe": nota.finalidade_nfe, "indFinal": nota.ind_final, "tpNF": "1",
        "idDest": "1" if nota.uf_emitente == nota.uf_destinatario else "2",
    }
    for tag, valor in campos_ide.items():
        ET.SubElement(ide, tag).text = valor
    emit = ET.SubElement(inf, "emit")
    ET.SubElement(ET.SubElement(emit, "enderEmit"), "UF").text = nota.uf_emitente
    ET.SubElement(emit, "CRT").text = nota.crt
    dest = ET.SubElement(inf, "dest")
    ET.SubElement(dest, "CNPJ").text = "11222333000181"
    ET.SubElement(ET.SubElement(dest, "enderDest"), "UF").text = nota.uf_destinatario

    for item in nota.itens:
        det = ET.SubElement(inf, "det", nItem=str(item.numero))
        prod = ET.SubElement(det, "prod")
        for tag, valor in {
            "xProd": item.descricao, "NCM": item.ncm, "CEST": item.cest,
            "cBenef": item.cbenef, "CFOP": item.cfop, "vProd": item.v_prod,
            "qCom": item.q_com, "vUnCom": item.v_un_com, "uCom": item.u_com,
        }.items():
            if valor is not None:
                ET.SubElement(prod, tag).text = valor
        icms = ET.SubElement(ET.SubElement(det, "imposto"), "ICMS")
        grupo = ET.SubElement(icms, item.grupo_icms)
        for campo, tag in CAMPOS_XML_ICMS.items():
            if (valor := getattr(item, campo)) is not None:
                ET.SubElement(grupo, tag).text = valor

    nfe = ET.Element("NFe", xmlns="http://www.portalfiscal.inf.br/nfe")
    nfe.append(inf)
    return BytesIO(ET.tostring(nfe, encoding="utf-8"))


@pytest.mark.parametrize("destino", ["SP", "MG"])
@pytest.mark.parametrize("rotulo,original,finalidade", CENARIOS, ids=[c[0] for c in CENARIOS])
def test_matriz_passando_pelo_xml(rotulo, original, finalidade, destino):
    interna = original.uf_emitente == original.uf_destinatario
    origem = destino if interna else ("MG" if destino == "SP" else "SP")
    nota = ler_nfe(_xml_da_matriz(replace(original, uf_emitente=origem, uf_destinatario=destino)))
    assert (nota.uf_emitente, nota.uf_destinatario, nota.finalidade_nfe) == (
        origem, destino, original.finalidade_nfe,
    )
    item = nota.itens[0]
    esperado = original.itens[0]
    for campo in (*CAMPOS_XML_ICMS, "ncm", "cest", "cfop", "cbenef"):
        assert getattr(item, campo) == getattr(esperado, campo), campo
    resultado = revisar(nota, nota.regime_emitente_xml(), Regime.LUCRO_REAL)
    assert resultado.status == "revisada"
    assert resultado.itens[0]["cobertura"]["CFOP × operação"] == "verificado"
    orientacao = orientar_entrada({
        **asdict(resultado), "uf_emitente": origem, "finalidade_compra": finalidade,
        "finalidade_nfe": nota.finalidade_nfe,
    })
    if destino == "MG":
        assert any(aviso.startswith("MG:") for aviso in resultado.avisos_cobertura)
        assert resultado.tabela_cbenef is None
        assert orientacao is None
    else:
        assert orientacao is not None

@pytest.mark.parametrize("origem,destino", [("SP", "SP"), ("MG", "SP"), ("SP", "MG"), ("MG", "MG")])
@pytest.mark.parametrize("crt", ["1", "3"])
@pytest.mark.parametrize("fin_nfe", ["1", "4"])
def test_cfop_de_outra_geografia_gera_erro_no_item(origem, destino, crt, fin_nfe):
    _, base, _ = next(cenario for cenario in CENARIOS if cenario[1].crt == crt)
    prefixo_incorreto = "6" if origem == destino else "5"
    cfop = prefixo_incorreto + ("202" if fin_nfe == "4" else "102")
    item = replace(base.itens[0], cfop=cfop)
    nota = ler_nfe(_xml_da_matriz(replace(
        base, uf_emitente=origem, uf_destinatario=destino, finalidade_nfe=fin_nfe, itens=(item,),
    )))
    resultado = revisar(nota, nota.regime_emitente_xml(), Regime.LUCRO_REAL)
    assert resultado.status == "revisada"
    assert resultado.itens[0]["cobertura"]["CFOP × operação"] == "divergente"
    assert any(erro.startswith(f"Item 1: CFOP {cfop}") for erro in resultado.erros)

@pytest.mark.parametrize("cest", [None, "1700100"])
@pytest.mark.parametrize("st_na_tabela", [None, False, True])
@pytest.mark.parametrize("tributacao", ["proprio", "st_destacada", "st_anterior", "simples_st_anterior"])
def test_cest_e_st_na_entrada_por_evidencia(monkeypatch, cest, st_na_tabela, tributacao):
    campos = {
        "proprio": {"cst": "00", "cfop": "6102"},
        "st_destacada": {"cst": "10", "cfop": "6403", "icms_st": "100"},
        "st_anterior": {"cst": "60", "cfop": "6102", "icms_st_retido": "100"},
        "simples_st_anterior": {"csosn": "500", "cfop": "6102", "icms_st_retido": "100"},
    }[tributacao]
    linha = None if st_na_tabela is None else {
        "tipo": "NCM", "chave": "21069090", "st": st_na_tabela,
        "referencia": "Tabela de teste", "aliquota_interna": "18", "iva_st": "42",
    }
    monkeypatch.setattr("revisor_fiscal.entrada.consultar", lambda *_: linha)
    item = {
        "numero": 1, "ncm": "21069090", "cest": cest, "v_prod": "1000.00",
        "aliquota": "12.00", "valor_icms": "120.00", **campos,
    }
    resultado = _entrada(item, "revenda", uf="MG")
    recolhimento_orientado = tributacao == "proprio" and st_na_tabela is True
    alerta_enquadramento = tributacao == "proprio" and st_na_tabela is None and cest is not None
    assert (resultado["st_entrada"] is not None) == recolhimento_orientado
    assert any("Enquadramento em ST a confirmar" in texto for texto in resultado["detalhes"]) == alerta_enquadramento
    if not recolhimento_orientado:
        assert all("GARE" not in texto for texto in resultado["detalhes"])
