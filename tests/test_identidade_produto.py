from dataclasses import replace
from pathlib import Path

from revisor_fiscal.historico import Historico, identidade_produto
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe

GTIN = "7891000100103"


def test_gtin_valido_identifica_entre_fornecedores():
    assert identidade_produto({"gtin": GTIN}, {"gtin": GTIN}, False) == "GTIN"


def test_gtin_ausente_ou_zerado_nao_identifica():
    for gtin in ("SEM GTIN", "", "0000000000000", "123"):
        assert identidade_produto({"gtin": gtin}, {"gtin": gtin}, True) is None


def test_codigo_do_fornecedor_so_vale_no_mesmo_cnpj():
    atual, anterior = {"codigo_produto": "ab-1"}, {"codigo_produto": "AB-1"}
    assert identidade_produto(atual, anterior, True) == "código do fornecedor"
    assert identidade_produto(atual, anterior, False) is None


def _casos(tmp_path, anterior_item, anterior_cnpj, atual_item, atual_cnpj):
    base = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
    modelo = base.itens[0]
    antiga = replace(base, cnpj_emitente=anterior_cnpj,
                     itens=(replace(modelo, descricao="carne suína", **anterior_item),))
    nova = replace(base, cnpj_emitente=atual_cnpj,
                   itens=(replace(modelo, descricao="linguiça defumada", **atual_item),))
    banco = Historico(tmp_path / "h.sqlite3")
    emitente, destinatario = Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL
    dados = {"modo_analise": "real", "hash_xml": "anterior", "regime_emitente": emitente,
             "regime_destinatario": destinatario, "cnpj_emitente": anterior_cnpj,
             "itens": [{"numero": modelo.numero, **{k: getattr(antiga.itens[0], k) for k in
                       ("codigo_produto", "gtin", "cst", "csosn", "cest", "cbenef", "aliquota", "reducao")}}]}
    banco.salvar(dados, antiga.emissao.isoformat(), antiga.uf_emitente, nota=antiga)
    return banco.semelhantes(nova, emitente, destinatario, "novo")


def test_mesmo_gtin_aparece_como_mesmo_produto_mesmo_com_descricao_diferente(tmp_path):
    casos = _casos(tmp_path, {"gtin": GTIN, "codigo_produto": "A"}, "11222333000181",
                   {"gtin": GTIN, "codigo_produto": "Z"}, "45997418000153")
    assert casos and casos[0]["mesmo_produto"] == "GTIN"


def test_codigo_igual_em_outro_fornecedor_nao_e_mesmo_produto(tmp_path):
    casos = _casos(tmp_path, {"gtin": "SEM GTIN", "codigo_produto": "X1"}, "11222333000181",
                   {"gtin": "SEM GTIN", "codigo_produto": "X1"}, "45997418000153")
    assert all(c["mesmo_produto"] is None for c in casos)


def test_gtin_exige_digito_verificador_e_rejeita_codigo_interno_de_loja():
    from revisor_fiscal.historico import gtin_valido
    assert gtin_valido("7891000100103") and gtin_valido("07891000100103")
    assert not gtin_valido("7891000100104")      # dígito verificador errado
    assert not gtin_valido("2000001005149")      # faixa 2xx: uso restrito da loja
    assert not gtin_valido("375658") and not gtin_valido("4158")  # códigos internos curtos


def test_gtin_formatado_no_historico_ainda_identifica():
    assert identidade_produto({"gtin": GTIN}, {"gtin": f" {GTIN[:7]}-{GTIN[7:]} "}, False) == "GTIN"


def test_similaridade_com_quadrados_precalculados_e_identica():
    from revisor_fiscal.similaridade import quadrados, similaridade, vetor_descricao
    a, b = vetor_descricao("Carne suína pernil congelado kg"), vetor_descricao("pernil suíno congelado")
    assert similaridade(a, b, quadrados(a), quadrados(b)) == similaridade(a, b) == similaridade(b, a)
    assert similaridade({}, b) == 0.0


def test_indice_de_itens_mantem_o_primeiro_de_cada_numero():
    resultado = {"itens": [{"numero": 1, "ncm": "A"}, {"numero": 2}, {"numero": 1, "ncm": "B"}]}
    assert Historico._indice_itens(resultado)[1]["ncm"] == "A"
