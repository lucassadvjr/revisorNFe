from dataclasses import replace
from datetime import date
from pathlib import Path
import json

import pytest

from main import main
from revisor_fiscal.catalogs import carregar_ncm_cest
from revisor_fiscal.cesta import MAPA_ART39
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import XMLInvalido, ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.validators import (
    alertas_item, validar_cbenef, validar_crt, validar_ncm_cest, validar_regime, validar_st,
)

EXEMPLO = Path(__file__).resolve().parents[1] / "exemplo.xml"
EMISSAO = date(2026, 11, 27)


@pytest.fixture
def item():
    return ler_nfe(EXEMPLO).itens[0]


def test_extracao_xml(item):
    assert item.numero == 1
    assert item.descricao == "Linguiça suína fictícia"
    assert (item.ncm, item.cest, item.cfop) == ("16010000", "1707700", "5102")
    assert (item.cst, item.csosn, item.cbenef) == ("20", None, "SP020030")
    assert item.modalidade_base_st is None


@pytest.mark.parametrize("modalidade", ["0", "4", "5"])
def test_extracao_modalidade_da_base_st(tmp_path, modalidade):
    xml = EXEMPLO.read_text(encoding="utf-8").replace(
        "<ICMS20><orig>0</orig><CST>20</CST></ICMS20>",
        f"<ICMS10><orig>0</orig><CST>10</CST><modBCST>{modalidade}</modBCST>"
        "<vBCST>15.00</vBCST></ICMS10>",
    )
    arquivo = tmp_path / "modalidade-st.xml"
    arquivo.write_text(xml, encoding="utf-8")
    item = ler_nfe(arquivo).itens[0]
    assert (item.modalidade_base_st, item.base_icms_st) == (modalidade, "15.00")


def test_nfe_avulsa_csosn(tmp_path):
    xml = EXEMPLO.read_text(encoding="utf-8")
    xml = xml[xml.index("<NFe>"):xml.index("</nfeProc>")].strip()
    xml = xml.replace("<CST>20</CST>", "<CSOSN>103</CSOSN>").replace("ICMS20", "ICMSSN102")
    arquivo = tmp_path / "avulsa.xml"
    arquivo.write_text(xml, encoding="utf-8")
    assert ler_nfe(arquivo).itens[0].csosn == "103"


@pytest.mark.parametrize("xml", ["<NFe>", "<NFe/>", "<!DOCTYPE NFe><NFe/>"])
def test_xml_invalido(tmp_path, xml):
    arquivo = tmp_path / "invalido.xml"
    arquivo.write_text(xml, encoding="utf-8")
    with pytest.raises(XMLInvalido):
        ler_nfe(arquivo)


def test_ncm_cest(item):
    assert validar_ncm_cest(item) == []
    assert validar_ncm_cest(replace(item, cest="0100100"))
    assert validar_ncm_cest(replace(item, cest="17.077.00"))
    assert validar_ncm_cest(replace(item, ncm="1601"))
    assert validar_ncm_cest(replace(item, ncm="99999999")) == []


def test_catalogo_csv(item, tmp_path):
    arquivo = tmp_path / "pares.csv"
    arquivo.write_text("ncm,cest\n16010000,0100100\n16010000,1707600\n", encoding="utf-8")
    tabela = carregar_ncm_cest(arquivo)
    assert validar_ncm_cest(item, tabela)
    assert not validar_ncm_cest(replace(item, cest="1707600"), tabela)
    arquivo.write_text("ncm,cest\n1601,0100100\n", encoding="utf-8")
    with pytest.raises(ValueError, match="linha 2"):
        carregar_ncm_cest(arquivo)


@pytest.mark.parametrize("regime,crt,espera_csosn", [
    (Regime.LUCRO_REAL, "3", False),
    (Regime.LUCRO_PRESUMIDO, "3", False),
    (Regime.SIMPLES_NACIONAL, None, True),
    (Regime.SIMPLES_NACIONAL, "1", True),
    (Regime.SIMPLES_NACIONAL, "2", False),
    (Regime.MEI, "4", True),
])
def test_regime(item, regime, crt, espera_csosn):
    simples = replace(item, cst=None, csosn="400")
    assert not validar_crt(regime, crt)
    assert bool(validar_regime(item, regime, crt)) == espera_csosn
    assert bool(validar_regime(simples, regime, crt)) != espera_csosn
    assert validar_regime(replace(item, csosn="400"), regime, crt)


def test_crt_incompativel():
    assert validar_crt(Regime.MEI, "1")


@pytest.mark.parametrize("cst", ["20", "40", "41", "50", "90"])
def test_cbenef_ausente_vigencia_e_uf(item, cst):
    sem_codigo = replace(item, cst=cst, cbenef=None)
    assert validar_cbenef(sem_codigo, "SP", date(2026, 4, 6))
    assert validar_cbenef(sem_codigo, "SP", date(2026, 4, 5)) == []
    assert validar_cbenef(sem_codigo, "MG", EMISSAO) == []


def test_cbenef_compatibilidade(item):
    assert not validar_cbenef(item, "SP", EMISSAO)
    assert validar_cbenef(replace(item, cst="41"), "SP", EMISSAO)
    assert validar_cbenef(replace(item, cbenef="MG999999"), "SP", EMISSAO)
    assert validar_cbenef(replace(item, cst=None, csosn="400"), "SP", EMISSAO)
    assert validar_cbenef(replace(item, cbenef=None), "SP", EMISSAO, exigir_ausente=False) == []
    marcador = replace(item, cbenef="SEM C BENEF")
    assert not validar_cbenef(marcador, "SP", date(2026, 6, 30))
    assert validar_cbenef(marcador, "SP", date(2026, 7, 1))


@pytest.mark.parametrize("csosn", ["103", "400"])
def test_cbenef_simples_exige_contexto(item, csosn):
    simples = replace(item, cst=None, csosn=csosn, cbenef=None, cest=None)
    assert not validar_cbenef(simples, "SP", EMISSAO)
    assert f"CSOSN {csosn}" in alertas_item(simples, "SP", EMISSAO, {}, {})[0]


def test_cbenef_desconhecido_e_ncm_sem_cobertura(item):
    sem_cobertura = replace(item, ncm="99999999", cbenef="SP999999")
    assert not validar_cbenef(sem_cobertura, "SP", EMISSAO)
    assert len(alertas_item(sem_cobertura, "SP", EMISSAO, {}, {})) == 2


def test_st(item):
    assert validar_st(replace(item, cfop="6403", cest=None))
    assert not validar_st(replace(item, cfop="6403"))
    assert not validar_st(replace(item, cest=None))
    assert validar_st(replace(item, cfop="401"))


def test_ignora_outra_uf(tmp_path):
    xml = EXEMPLO.read_text(encoding="utf-8").replace("<UF>SP</UF></enderDest>", "<UF>RJ</UF></enderDest>")
    arquivo = tmp_path / "fora.xml"
    arquivo.write_text(xml.replace('<det nItem="1">', '<det nItem="invalido">'), encoding="utf-8")
    resultado = revisar(ler_nfe(arquivo), Regime.LUCRO_REAL, Regime.MEI)
    assert resultado.status == "ignorada"
    assert "RJ" in resultado.mensagem
    assert resultado.parecer is None


def test_injecao_do_parecer():
    class Motor:
        def gerar(self, erros, alertas):
            assert len(erros) == 2
            return "Parecer alternativo"

    resultado = revisar(ler_nfe(EXEMPLO), Regime.LUCRO_REAL, Regime.MEI, analisador=Motor())
    assert resultado.parecer == "Parecer alternativo"


def test_cli(capsys):
    assert main([
        "--xml", str(EXEMPLO), "--regime-emitente", "lucro_presumido",
        "--regime-destinatario", "simples_nacional",
    ]) == 0
    resultado = json.loads(capsys.readouterr().out)
    assert resultado["status"] == "revisada"
    assert len(resultado["itens"]) == 2
    assert len(resultado["erros"]) == 2
    assert "Parecer simulado" in resultado["parecer"]
    assert resultado["catalogo_ncm_cest"]["modo"] == "amostra_demonstrativa"
    assert [a["mensagem"] for a in resultado["achados"] if a["severidade"] == "erro"] == resultado["erros"]
    assert [a["mensagem"] for a in resultado["achados"] if a["severidade"] == "alerta"] == resultado["alertas"]
    assert all(a["codigo"] == codigo_de(a["mensagem"]) for a in resultado["achados"])
    assert all({"regra", "item", "fonte", "vigencia"} <= a.keys() for a in resultado["achados"])

def test_modo_real_detecta_cfop_malformado():
    nota = ler_nfe(EXEMPLO)
    nota = replace(nota, itens=(replace(nota.itens[0], cfop="5X02"),))
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False)
    assert resultado.erros.count("Item 1: CFOP deve conter quatro dígitos.") == 1

@pytest.mark.parametrize("grupo,codigo", [
    ("ICMSSN101","101"), ("ICMSSN102","102"), ("ICMSSN102","103"), ("ICMSSN102","300"),
    ("ICMSSN102","400"), ("ICMSSN201","201"), ("ICMSSN202","202"), ("ICMSSN202","203"),
    ("ICMSSN500","500"), ("ICMSSN900","900"), ("ICMS40","41"), ("ICMS40","50"), ("ICMS51","51")])
def test_codigo_grupo_xml(item, grupo, codigo):
    from revisor_fiscal.validators import validar_grupo_icms
    simples = grupo.startswith("ICMSSN")
    declarado = replace(item, grupo_icms=grupo, cst=None if simples else codigo, csosn=codigo if simples else None)
    assert not validar_grupo_icms(declarado)
    assert validar_grupo_icms(replace(declarado, cst="99", csosn="999"))


def test_xml_simples_multiplos_grupos():
    from io import BytesIO
    xml = EXEMPLO.read_text(encoding="utf8").replace("<CRT>3</CRT>", "<CRT>1</CRT>")
    xml = xml.replace("ICMS20", "ICMSSN101").replace("<CST>20</CST>", "<CSOSN>101</CSOSN><pCredSN>2</pCredSN><vCredICMSSN>3.00</vCredICMSSN>")
    xml = xml.replace("ICMS40", "ICMSSN500").replace("<CST>40</CST>", "<CSOSN>500</CSOSN><vICMSSTRet>4.20</vICMSSTRet>")
    nota = ler_nfe(BytesIO(xml.encode()))
    r = revisar(nota, Regime.SIMPLES_NACIONAL, Regime.NORMAL, demonstracao=False)
    assert [i["cobertura"]["Grupo e código ICMS"] for i in r.itens] == ["verificado", "verificado"]
    assert r.itens[0]["credito_simples"] == "3.00"
    assert r.itens[1]["icms_st_retido"] == "4.20"
    assert not validar_regime(replace(nota.itens[0], cst="61", csosn=None), Regime.SIMPLES_NACIONAL, "1")

def test_cli_real_usa_crt_catalogos_e_motor(capsys):
    assert main(["--xml", str(EXEMPLO), "--real"]) == 0
    dados = json.loads(capsys.readouterr().out)
    assert dados["modo_analise"] == "real"
    assert dados["regime_emitente"] == "regime_normal"
    assert dados["regime_destinatario"] == "a_confirmar"
    assert dados["tabela_cbenef"] and dados["tabela_cest"]
    assert dados["mapa_art39"]["versao"] == 1
    assert dados["mapa_art39"]["pendente"] == MAPA_ART39["pendente"]
    assert dados["catalogo_ncm_cest"] == {"modo": "sem_catalogo_de_pares", "registros": 0}
    assert "cobertura" in dados["itens"][0]
    assert dados["parecer"] is None


def test_cli_real_aceita_catalogo_ncm_cest_explicito(tmp_path, capsys):
    csv = tmp_path / "ncm-cest.csv"
    csv.write_text("ncm,cest\n16010000,1707700\n", encoding="utf-8")
    assert main(["--xml", str(EXEMPLO), "--real", "--ncm-cest-csv", str(csv)]) == 0
    dados = json.loads(capsys.readouterr().out)
    assert dados["catalogo_ncm_cest"] == {"modo": "catalogo_explicito", "registros": 1}


def test_amostra_ncm_cest_nao_interfere_na_revisao_real():
    nota = ler_nfe(EXEMPLO)
    nota = replace(nota, itens=(replace(nota.itens[0], ncm="99999999"),))
    real = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False)
    demonstracao = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=True)
    assert real.catalogo_ncm_cest["modo"] == "sem_catalogo_de_pares"
    assert not any("NCM 99999999 sem cobertura" in alerta for alerta in real.alertas)
    assert any("NCM 99999999 sem cobertura" in alerta for alerta in demonstracao.alertas)


def test_cli_real_aceita_contexto_do_fornecedor(capsys):
    import json as _json
    from pathlib import Path as _P
    from main import main as _main
    xml = _P(__file__).parent / "fixtures" / "predbc_invertido.xml"
    assert _main(["--xml", str(xml), "--real", "--regime-destinatario", "lucro_real",
                  "--atividade", "varejista", "--cnae", "4721102"]) == 0
    saida = _json.loads(capsys.readouterr().out)
    assert "Atividade efetiva declarada: varejista." in saida["alertas"]


def test_revisao_parcial_de_notas_com_destino_mg(tmp_path):
    xml = EXEMPLO.read_text(encoding="utf-8").replace(
        "<UF>SP</UF></enderDest>", "<UF>MG</UF></enderDest>"
    )
    arquivo = tmp_path / "destino-mg.xml"
    for origem in ("MG", "SP"):
        arquivo.write_text(
            xml.replace("<UF>SP</UF></enderEmit>", f"<UF>{origem}</UF></enderEmit>"),
            encoding="utf-8",
        )
        nota = ler_nfe(arquivo)
        assert nota.em_escopo and nota.uf_emitente == origem
        resultado = revisar(nota, nota.regime_emitente_xml(), Regime.LUCRO_REAL)
        assert resultado.status == "revisada"
        assert resultado.itens[0]["conferencia_icms"]
        assert resultado.tabela_cbenef is None
        assert any("MG:" in aviso for aviso in resultado.avisos_cobertura)


@pytest.mark.parametrize("grafia", ["SEM CBENEF", "SEM C BENEF", "sem cbenef", " SEM  CBENEF "])
def test_sem_cbenef_em_qualquer_grafia_vedado_a_partir_de_julho_2026(item, grafia):
    """A tabela paulista desativou o preenchimento sem cBenef em 01/07/2026."""
    from revisor_fiscal.regras import codigo_de
    marcador = replace(item, cbenef=grafia)
    assert validar_cbenef(marcador, "SP", date(2026, 6, 30)) == []
    erros = validar_cbenef(marcador, "SP", date(2026, 7, 1))
    assert len(erros) == 1 and "01/07/2026" in erros[0] and "Formato" not in erros[0]
    assert codigo_de(erros[0]) == "CBENEF_SEM_BENEF_VEDADO"
    incompativel = validar_cbenef(replace(marcador, cst="00"), "SP", date(2026, 6, 30))
    assert codigo_de(incompativel[0]) == "CBENEF_SEM_BENEF_INCOMPATIVEL"
