from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.espelho_bluesoft import conferir_com_xml, importar_grade, importar_json, importar_regras, regras_aplicaveis

TEXTO = (Path(__file__).parent / "fixtures" / "bluesoft_figura_ist_cst40.txt").read_text(encoding="utf-8")
HOJE = date(2026, 12, 2)


@pytest.fixture(scope="module")
def regras():
    return importar_regras(TEXTO)


def test_importa_as_onze_regras_com_cst_e_csosn(regras):
    assert len(regras) == 11
    simples = [r for r in regras if r.tributacao == "090 - SN 900 - Outros"]
    assert {(r.cst, r.csosn) for r in simples} == {("90", "900")}
    zero = next(r for r in regras if r.tributacao.startswith("040 - SN 102"))
    assert (zero.cst, zero.csosn) == ("40", "102")
    assert next(r for r in regras if r.tributacao == "040 - Isento").csosn is None


def test_bloco_incompleto_e_recusado():
    with pytest.raises(ValueError, match="esperava 9 linhas"):
        importar_regras("1.102 - Compra no Estado\nSP\nSP\n")
    with pytest.raises(ValueError, match="Nenhuma regra"):
        importar_regras("texto qualquer")


def test_regime_normal_atacado_para_distribuidor_e_isento(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE,
                          regime_fornecedor="normal", ramo_fornecedor="Atacado", ramo_loja="Distribuidor")
    # Duas regras de ramos sobrepostos casam; sem Código no texto legado elas colapsam no mesmo resultado.
    assert {(x.cst, x.csosn) for x in r["regras"]} == {("40", None)}
    assert conferir_com_xml(r, {"cst": "40"})["estado"] == "compativel"
    assert conferir_com_xml(r, {"cst": "00"})["estado"] == "divergente"


def test_texto_legado_sem_status_avisa_que_inativas_podem_entrar(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE,
                          regime_fornecedor="simples", ramo_fornecedor="atacado", ramo_loja="atacado")
    assert {x.csosn for x in r["regras"]} == {"102"}
    assert any("Status/Ativa" in p for p in r["pendencias"])
    assert conferir_com_xml(r, {"csosn": "102"})["estado"] == "compativel"
    assert conferir_com_xml(r, {"csosn": "900"})["estado"] == "divergente"


def test_antes_da_vigencia_nao_ha_regra_posterior(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=date(2025, 12, 31),
                          regime_fornecedor="normal")
    assert r["regras"] == [] and r["descartadas"]["fora da vigência"] > 0 and conferir_com_xml(r, {"cst": "40"})["estado"] == "sem_regra"


def test_criterio_nao_informado_nao_filtra_e_fica_declarado(regras):
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE, regime_fornecedor="normal")
    assert r["criterios_nao_informados"] == ["ramo do fornecedor", "ramo da loja"]
    resultado = conferir_com_xml(r, {"cst": "40"})
    assert resultado["estado"] == "ambiguo" and resultado["pendencias"]


CABECALHO = ["Código", "Tipo de Regra", "CFOP", "UF Origem", "UF Destino", "Ramo de Atividade do Fornecedor",
             "Ramo de Atividade da Loja", "Regime Tributário", "Operação Fiscal", "Tipo de Operação", "Destinação",
             "Fornecedor/Cliente", "ICMS", "Básica", "Vigência Inicial", "Vigência Final", "Status", "Ativa"]


def _grade(*linhas):
    return "\n".join("\t".join(l) for l in (CABECALHO, *linhas))


def _linha(codigo, regime, icms, ativa="Sim", status="APROVADO", inicio="01/01/2026", fim="", destinacao="", fornecedor="",
           ufs="SP", ramos="Distribuidor, Varejo, Atacado", loja="Atacado", cfop="1.102 - Compra no Estado"):
    return [codigo, "Entrada", cfop, ufs, "SP", ramos, loja, regime, "", "", destinacao, fornecedor, icms, "Não",
            inicio, fim, status, ativa]


def test_grade_completa_ignora_inativas_e_nao_aprovadas():
    grade = _grade(
        _linha("13135", "Simples", "040 - SN 102 - Aliq. Zero", ativa="Não"),
        _linha("17755", "Simples", "090 - SN 900 - Outros", ativa="Não", inicio="15/07/2026"),
        _linha("17757", "Simples", "040 - SN 102 - Aliq. Zero"),
        _linha("99", "Simples", "090 - SN 900 - Outros", status="REPROVADO"))
    regras = importar_grade(grade)
    r = regras_aplicaveis(regras, cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE, regime_fornecedor="simples")
    assert [x.codigo for x in r["regras"]] == ["17757"]
    assert r["descartadas"] == {"inativas": 2, "não aprovadas": 1, "fora da vigência": 0}
    assert not any("Status/Ativa" in p for p in r["pendencias"])
    assert conferir_com_xml(r, {"csosn": "102"})["esperado_pelo_erp"][0]["codigo"] == "17757"


def test_regra_com_dois_regimes_ufs_em_lista_e_vigencia_final():
    grade = _grade(
        _linha("767", "Regime Normal, Simples", "040 - Isento", ufs="TO, BA, AL, SP", fim="30/11/2026"),
        _linha("768", "Regime Normal, Simples", "040 - Isento", ufs="TO, BA, AL, SP"))
    r = regras_aplicaveis(importar_grade(grade), cfop="1.102", uf_origem="sp", uf_destino="SP", data=HOJE,
                          regime_fornecedor="simples")
    assert [x.codigo for x in r["regras"]] == ["768"] and r["descartadas"]["fora da vigência"] == 1


def test_regra_por_fornecedor_ou_destinacao_depende_do_criterio():
    grade = _grade(_linha("1", "Regime Normal", "040 - Isento", fornecedor="FORNECEDOR TESTE LTDA"),
                   _linha("2", "Regime Normal", "090 - Outras"))
    regras = importar_grade(grade)
    base = dict(cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE, regime_fornecedor="normal")
    sem = regras_aplicaveis(regras, **base)
    assert [x.codigo for x in sem["regras"]] == ["2"] and [x.codigo for x in sem["dependentes"]] == ["1"]
    com = regras_aplicaveis(regras, **base, fornecedor="Fornecedor Teste Ltda")
    assert [x.codigo for x in com["regras"]] == ["1", "2"]
    outro = regras_aplicaveis(regras, **base, fornecedor="Outro")
    assert [x.codigo for x in outro["regras"]] == ["2"]
    assert conferir_com_xml(regras_aplicaveis([regras[0]], **base), {"cst": "40"})["estado"] == "depende_de_criterio"


def test_grade_sem_cabecalho_ou_com_coluna_faltando_e_recusada():
    with pytest.raises(ValueError, match="tabulação"):
        importar_grade("1.102 - Compra no Estado")
    with pytest.raises(ValueError, match="obrigatórias"):
        importar_grade("Código\tCFOP\n1\t1.102 - X")


def test_formas_de_tributacao_vistas_na_grade_real():
    grade = _grade(
        _linha("1", "Simples", "041 - SN 400 - Não Trib."),
        _linha("2", "Simples", "000 - CSOSN 102 - ICMS 4,00%"),
        _linha("3", "Regime Normal", "090 - Outras"))
    a, b, c = importar_grade(grade)
    assert (a.cst, a.csosn, a.aliquota) == ("41", "400", None)
    assert (b.cst, b.csosn, b.aliquota) == ("0", "102", "4,00")
    assert (c.cst, c.csosn) == ("90", None)


def test_regra_de_venda_nao_entra_na_conferencia_de_entrada():
    linha = _linha("9", "Simples", "000 - CSOSN 102 - ICMS 4,00%")
    linha[1] = "Venda"
    r = regras_aplicaveis(importar_grade(_grade(linha)), cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE,
                          regime_fornecedor="simples")
    assert r["regras"] == [] and r["dependentes"] == []


def _entidade(codigo, icms, *, regimes=("SIMPLES",), ativa=True, pessoas=(), ufs=("SP",), cfop="1.102 - Compra no Estado",
              tipo="Entrada", ramos=("Atacado", "Distribuidor"), loja="Distribuidor", inicio="01/01/2026", **extras):
    return {"regraFiscalKey": codigo, "cfopDescricao": cfop, "tipoRegra": tipo,
            "estadosDeOrigem": [{"id": u, "text": u} for u in ufs], "estadosDeDestino": [{"id": "SP", "text": "SP"}],
            "ramosDeAtividade": [{"text": r} for r in ramos], "ramosDeAtividadeLoja": [{"text": loja}],
            "regimesTributarios": [{"id": r, "text": r.title() if r == "SIMPLES" else "Regime Normal"} for r in regimes],
            "pessoasKeys": list(pessoas), "icms": icms, "aliquotaInterna": extras.get("aliquotaInterna", 0),
            "ivaSt": 0, "baseIcms": 0, "pautaFiscal": 0, "vigenciaInicial": inicio, "basica": False, "ativa": ativa,
            "status": "APROVADO", "chave": '"operacoesFiscais"="","destinacoesFiscais"="","tipoCliente"=""'}


def test_json_interno_usa_ativa_e_excecao_por_fornecedor():
    import json
    dados = [_entidade(1, "040 - SN 102 - Aliq. Zero", ativa=False, inicio="15/07/2026"),
             _entidade(2, "040 - SN 102 - Aliq. Zero"),
             _entidade(3, "000 - CSOSN 102 - ICMS 4,00%", pessoas=(6140,)),
             _entidade(4, "040 - Isento", tipo="Saída", cfop="5.102 - Venda"),
             _entidade(5, "040 - Isento", ufs=("TO", "BA", "SP"), regimes=("NORMAL", "SIMPLES"), aliquotaInterna=12)]
    regras = importar_json(json.dumps(dados))
    assert regras[4].calculo == (("aliquotaInterna", 12),) and regras[4].regimes == {"normal", "simples"}
    base = dict(cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE, regime_fornecedor="simples")
    sem = regras_aplicaveis(regras, **base)
    # Sem informar o fornecedor, a exceção fica de fora e a regra ativa geral decide.
    assert {r.codigo for r in sem["regras"]} == {"2", "5"} and [r.codigo for r in sem["dependentes"]] == ["3"]
    assert sem["descartadas"]["inativas"] == 1
    com = regras_aplicaveis(regras, **base, fornecedor="6140")
    assert {r.codigo for r in com["regras"]} == {"3", "5"}
    # A regra geral de mesmas condições some quando a exceção do fornecedor casa.
    assert "2" not in {r.codigo for r in com["regras"]}


def test_chave_de_fornecedor_compara_por_item_e_nao_por_trecho():
    import json
    regras = importar_json(json.dumps([_entidade(1, "040 - Isento", pessoas=(16140,))]))
    base = dict(cfop="1.102", uf_origem="SP", uf_destino="SP", data=HOJE, regime_fornecedor="simples")
    assert regras_aplicaveis(regras, **base, fornecedor="6140")["regras"] == []
    assert [r.codigo for r in regras_aplicaveis(regras, **base, fornecedor="16140")["regras"]] == ["1"]
