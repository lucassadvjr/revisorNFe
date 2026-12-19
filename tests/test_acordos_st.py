"""Acordos de ST entre UFs, ação nos alertas, NF complementar e prazo do recolhimento na entrada.

Dados fictícios: o ato "Protocolo ICMS 99/2099" e os prazos são inventados só para exercitar o motor.
"""
from datetime import date
from io import BytesIO

import pytest

from revisor_fiscal import acordos_st, tabela_loja
from revisor_fiscal.complementar_st import conferir_complementar
from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.models import Regime
from revisor_fiscal.orientacao import orientacao_de
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import categoria_de, classe_de, codigo_de
from revisor_fiscal.reviewer import revisar

FONTE = "https://exemplo.invalid/protocolo-ficticio"
TABELA = {"consultado_em": "2026-12-01", "ufs_mapeadas": ["MG", "PR"],
          "acordos": [{"ato": "Protocolo ICMS 99/2099", "ufs": ["MG"], "segmentos": ["21"],
                       "inicio": "2020-01-01", "fim": None, "fonte": FONTE},
                      {"ato": "Protocolo ICMS 98/2099", "ufs": ["PR"], "cest": ["1700100"],
                       "inicio": "2020-01-01", "fim": "2025-12-31", "fonte": FONTE}],
          "prazos": {"entrada_426a": {"dia_mes_seguinte": 9, "base": "emissão", "fonte": FONTE}}}
ORIGINAL = "31261188888888000172550010000076411000000011"


@pytest.fixture
def tabela(monkeypatch):
    monkeypatch.setattr(acordos_st, "carregar", lambda: acordos_st.validar(TABELA))
    return TABELA


def test_classifica_acordo_sem_acordo_e_nao_mapeado():
    dia = date(2026, 11, 20)
    assert acordos_st.classificar("2105700", "MG", dia, TABELA)["estado"] == "acordo"
    assert acordos_st.classificar("17.001.00", "PR", dia, TABELA)["estado"] == "sem_acordo"  # acordo vencido
    assert acordos_st.classificar("1700100", "PR", date(2025, 6, 1), TABELA)["ato"] == "Protocolo ICMS 98/2099"
    assert acordos_st.classificar("2105700", "RJ", dia, TABELA)["estado"] == "nao_mapeado"
    assert acordos_st.classificar(None, "MG", dia, TABELA)["estado"] == "nao_mapeado"


def test_tabela_entregue_sem_acordo_vigente_nao_conclui():
    """PR e MG mapeados (16/12/2026); ato sem lista de CEST (escopo por NCM) não conclui."""
    tabela = acordos_st.carregar()
    assert tabela["ufs_mapeadas"] == ["MG", "PR"]
    resultado = acordos_st.classificar("2105700", "MG", date(2026, 11, 20))
    assert resultado["estado"] == "nao_mapeado" and "31/2009" in resultado["ato"]
    assert acordos_st.vencimento_entrada(date(2026, 11, 20)) is None


@pytest.mark.parametrize("ruim", [
    {"ufs_mapeadas": ["XX"]},
    {"acordos": [{"ato": "P", "ufs": ["MG"], "segmentos": ["2"], "inicio": "2020-01-01", "fonte": FONTE}]},
    {"acordos": [{"ato": "P", "ufs": ["MG"], "segmentos": ["21"], "inicio": "2020-01-01", "fonte": "http://x"}]},
    {"acordos": [{"ato": "P", "ufs": ["MG"], "segmentos": ["21"], "inicio": "01/01/2020", "fonte": FONTE}]},
    {"prazos": {"entrada_426a": {"dia_mes_seguinte": 9, "fonte": None}}},
])
def test_rejeita_tabela_malformada(ruim):
    with pytest.raises(ValueError):
        acordos_st.validar(ruim)


def test_vencimento_no_mes_seguinte_com_virada_de_ano_e_fim_de_mes():
    assert acordos_st.vencimento_entrada(date(2026, 12, 15), TABELA)["data"] == "2027-01-09"
    fim_de_mes = {"prazos": {"entrada_426a": {"dia_mes_seguinte": 31, "fonte": FONTE}}}
    assert acordos_st.vencimento_entrada(date(2027, 1, 10), fim_de_mes)["data"] == "2027-02-28"


def _xml(cst="00", cest="2105700", uf="MG", fin="1", ref="", vst=None):
    st = f"<vBCST>100.00</vBCST><pICMSST>18.00</pICMSST><vICMSST>{vst}</vICMSST>" if vst else ""
    grupo = "ICMS10" if vst else f"ICMS{cst}"
    cst = "10" if vst else cst
    return (f'<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><infNFe Id="NFe31261288888888000172550010000000021000000021" '
            f'versao="4.00"><ide><cUF>31</cUF><natOp>Venda</natOp><mod>55</mod><serie>1</serie><nNF>2</nNF>'
            f"<dhEmi>2026-11-20T10:00:00-03:00</dhEmi><tpNF>1</tpNF><idDest>2</idDest><finNFe>{fin}</finNFe>"
            f"<indFinal>0</indFinal>{ref}</ide><emit><CNPJ>88888888000172</CNPJ><xNome>FORNECEDOR</xNome><enderEmit>"
            f"<UF>{uf}</UF></enderEmit><CRT>3</CRT></emit><dest><CNPJ>99999999000191</CNPJ><xNome>LOJA</xNome>"
            f"<enderDest><UF>SP</UF></enderDest><indIEDest>1</indIEDest></dest>"
            f'<det nItem="1"><prod><cProd>1</cProd><cEAN>SEM GTIN</cEAN><xProd>FONE</xProd><NCM>85183000</NCM>'
            f"<CEST>{cest}</CEST><CFOP>6102</CFOP><uCom>UN</uCom><qCom>1.0000</qCom><vUnCom>100.00</vUnCom>"
            f"<vProd>100.00</vProd><cEANTrib>SEM GTIN</cEANTrib><uTrib>UN</uTrib><qTrib>1.0000</qTrib>"
            f"<vUnTrib>100.00</vUnTrib><indTot>1</indTot></prod><imposto><ICMS><{grupo}><orig>0</orig><CST>{cst}</CST>"
            f"<modBC>3</modBC><vBC>100.00</vBC><pICMS>12.00</pICMS><vICMS>12.00</vICMS>{st}</{grupo}></ICMS>"
            f"</imposto></det><total><ICMSTot><vProd>100.00</vProd><vNF>100.00</vNF></ICMSTot></total>"
            f"</infNFe></NFe>").encode()


def _alertas_st(resultado):
    return [a for a in resultado.alertas if "sem ICMS-ST retido" in a]


def test_alerta_com_acordo_pede_nf_complementar_e_vira_indicio(tabela):
    resultado = revisar(ler_nfe(BytesIO(_xml())), Regime.NORMAL, Regime.LUCRO_REAL)
    [alerta] = _alertas_st(resultado)
    assert codigo_de(alerta) == "ST_ENTRADA_RETENCAO_OMITIDA"
    assert "Protocolo ICMS 99/2099" in alerta and "NF complementar" in alerta and "carta de correção" in alerta
    assert classe_de("ST_ENTRADA_RETENCAO_OMITIDA", "alerta") == "indício de irregularidade jurídica"
    assert categoria_de("ST_ENTRADA_RETENCAO_OMITIDA") == "st_entrada"
    assert any("NF complementar" in o for o in orientacao_de("st_entrada", alerta)["opcoes"])
    assert resultado.itens[0]["acordo_st"]["estado"] == "acordo"


def test_alerta_sem_acordo_e_nao_mapeado_mantem_codigo(tabela):
    sem = _alertas_st(revisar(ler_nfe(BytesIO(_xml(cest="1700100", uf="PR"))), Regime.NORMAL, Regime.LUCRO_REAL))
    assert codigo_de(sem[0]) == "ST_ENTRADA_SEM_RETENCAO" and "cabe à loja na entrada" in sem[0]
    fora = _alertas_st(revisar(ler_nfe(BytesIO(_xml(uf="RJ"))), Regime.NORMAL, Regime.LUCRO_REAL))
    assert codigo_de(fora[0]) == "ST_ENTRADA_SEM_RETENCAO" and "não mapeia RJ" in fora[0]


def _original(diferenca=None, estimada=None):
    item = {"numero": 1}
    if diferenca is not None:
        item["conferencia_icms_st"] = {"estado": "divergente", "diferenca": diferenca}
    if estimada is not None:
        item["acordo_st"] = {"estado": "acordo"}
    return {"id_historico": 7, "cnpj_emitente": "88888888000172", "itens": [item],
            "orientacao_entrada": {"itens": [{"numero": 1, "st_entrada": {"ia": estimada} if estimada else None}]}}


def _complementar(vst="10.00"):
    ref = f"<NFref><refNFe>{ORIGINAL}</refNFe></NFref>"
    return ler_nfe(BytesIO(_xml(fin="2", ref=ref, vst=vst)))


@pytest.mark.parametrize("original,vst,estado,codigos", [
    (_original(diferenca="-10.00"), "10.00", "fecha", []),
    (_original(diferenca="-10.00"), "15.00", "divergente", ["COMPLEMENTAR_ST_DIVERGE"]),
    (_original(estimada="10.01"), "10.00", "fecha", []),
    (_original(), "10.00", "sem_diferenca_apurada", ["COMPLEMENTAR_ST_SEM_BASE"]),
    ({**_original(diferenca="-10.00"), "cnpj_emitente": "77777777000100"}, "10.00", "emitente_diferente",
     ["COMPLEMENTAR_EMITENTE"]),
])
def test_complementar_contra_a_revisao_da_original(original, vst, estado, codigos):
    conferencia, alertas = conferir_complementar(_complementar(vst), {ORIGINAL: original})
    assert conferencia["estado"] == estado
    assert [codigo_de(a) for a in alertas] == codigos


def test_complementar_sem_referencia_e_sem_original_revisada():
    sem_ref, alertas = conferir_complementar(ler_nfe(BytesIO(_xml(fin="2", vst="10.00"))))
    assert sem_ref["estado"] == "sem_referencia" and codigo_de(alertas[0]) == "COMPLEMENTAR_SEM_REFERENCIA"
    assert conferir_complementar(_complementar())[0]["estado"] == "original_nao_revisada"
    assert conferir_complementar(ler_nfe(BytesIO(_xml()))) == (None, [])


def test_revisao_da_complementar_usa_originais():
    resultado = revisar(_complementar("15.00"), Regime.NORMAL, Regime.LUCRO_REAL,
                        originais={ORIGINAL: _original(diferenca="-10.00")})
    assert resultado.complementar_st["estado"] == "divergente"
    assert any(codigo_de(a) == "COMPLEMENTAR_ST_DIVERGE" for a in resultado.alertas)


def test_orientacao_de_entrada_mostra_vencimento_ou_pendencia(tmp_path, monkeypatch):
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "tabela-fiscal-loja.json")
    tabela_loja.salvar(tabela_loja.ler_csv(
        b"tipo;chave;aliquota_interna;st;iva_st\nCEST;2105700;18;sim;40,00\n", "planilha ficticia"))
    dados = {"status": "revisada", "uf_emitente": "MG", "uf_destinatario": "SP", "finalidade_compra": "revenda",
             "regime_destinatario": "lucro_real", "emissao": "2026-12-15T10:00:00-03:00",
             "itens": [{"numero": 1, "descricao": "FONE", "ncm": "85183000", "cest": "2105700", "cfop": "6102",
                        "cst": "00", "origem": "0", "aliquota": "12.00", "v_prod": "1000.00",
                        "base_icms": "1000.00", "valor_icms": "120.00", "q_com": "1", "u_com": "PC"}]}
    try:
        # Sem prazo especial configurado: RPA recolhe na entrada no território paulista (art. 426-A, § 4º, 1).
        sem_prazo = orientar_entrada(dados)["itens"][0]
        venc = sem_prazo["st_entrada"]["vencimento"]
        assert venc["data"] == "2026-12-15" and "426-A, § 4º, 1" in venc["fonte"]
        assert any("na entrada da mercadoria no território paulista" in d for d in sem_prazo["detalhes"])
        assert all("não configurado" not in d for d in sem_prazo["detalhes"])
        monkeypatch.setattr("revisor_fiscal.entrada.vencimento_entrada",
                            lambda referencia: acordos_st.vencimento_entrada(referencia, TABELA))
        item = orientar_entrada(dados)["itens"][0]
        assert item["st_entrada"]["vencimento"]["data"] == "2027-01-09"
        assert any("09/01/2027" in d for d in item["detalhes"])
    finally:
        tabela_loja.remover()


def test_historico_busca_a_original_pela_chave(tmp_path):
    from revisor_fiscal.historico import Historico
    historico = Historico(tmp_path / "h.sqlite3")
    numero = historico.salvar({"status": "revisada", "itens": [], "alertas": [], "erros": [],
                               "documento": {"chave": ORIGINAL}}, "2026-11-20", "MG")
    assert historico.por_chave(ORIGINAL)["id_historico"] == numero
    assert historico.por_chave("1" * 44) is None and historico.por_chave("abc") is None


def test_cest_excetuado_pelo_protocolo_fica_excluido_com_o_ato():
    """Prot. ICMS 108/2013 (SP–PR, redação do Prot. 10/2026) exclui 17.083.00 a 17.087.02 do acordo."""
    from datetime import date
    from revisor_fiscal.acordos_st import classificar
    excluido = classificar("1708700", "PR", date(2026, 12, 10))
    assert excluido["estado"] == "excluido" and "108/2013" in excluido["ato"]
    assert classificar("1708900", "MG", date(2026, 12, 10))["estado"] == "excluido"
    assert classificar("1700100", "PR", date(2026, 12, 10))["estado"] == "acordo"
    # Levantamento de 16/12/2026: a exceção consta em todas as redações desde 2023.
    assert classificar("1708700", "PR", date(2023, 6, 1))["estado"] == "excluido"


def test_alerta_do_cest_excluido_diz_que_a_loja_recolhe():
    resultado = revisar(ler_nfe(BytesIO(_xml(cest="1708700", uf="PR"))),
                        Regime.NORMAL, Regime.LUCRO_REAL)
    [alerta] = _alertas_st(resultado)
    assert codigo_de(alerta) == "ST_ENTRADA_SEM_RETENCAO"
    assert "excluído" in alerta and "108/2013" in alerta and "426-A" in alerta


def test_cest_excluido_da_st_paulista_nao_gera_alerta_de_retencao(tabela):
    # 17.089.00 (frutas congeladas) saiu da ST em SP em 01/01/2026 (Portaria SRE 64/2025): entrada sem ST é o correto.
    resultado = revisar(ler_nfe(BytesIO(_xml(cest="1708900", uf="MG"))), Regime.NORMAL, Regime.LUCRO_REAL)
    assert _alertas_st(resultado) == []
    assert "SRE 64/2025" in resultado.itens[0]["st_sp"]["ato"]
