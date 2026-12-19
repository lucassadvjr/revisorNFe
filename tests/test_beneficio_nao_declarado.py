"""Auditoria A07: benefício potencialmente aplicável e não declarado pelo fornecedor (dados fictícios).

Só indício não bloqueante ("confirmar condições"): nunca erro, nunca conformidade, nunca só pelo NCM no art. 3º e
na LC 214 (o art. 39 é por capítulo e o texto diz que a descrição exigida pelo inciso não foi conferida).
"""
from dataclasses import replace
from datetime import date

from revisor_fiscal.beneficio_nao_declarado import alertas_beneficio_nao_declarado
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.regras import bloqueante, codigo_de
from revisor_fiscal.reviewer import revisar

D = date(2026, 12, 10)
ARROZ = Item(1, "ARROZ TIPO 1 5KG", "10063021", None, "00", None, None, "5102", grupo_icms="ICMS00", aliquota="18",
             origem="0")
QUEIJO = replace(ARROZ, numero=2, descricao="QUEIJO MINAS FRESCAL", ncm="04061010")
CLASSE_CHEIA = {"CST": "000", "cClassTrib": "000001"}


def _nota(*itens, **kwargs):
    return Nota("55", "SP", "SP", True, kwargs.pop("emissao", D), kwargs.pop("crt", "3"), itens,
                cnpj_emitente="11222333000181", cnpj_destinatario="11444777000161", **kwargs)


def _alertas(item, **kwargs):
    nota = _nota(item, **kwargs)
    return alertas_beneficio_nao_declarado(nota, nota.itens[0])


def test_arroz_tributado_integralmente_gera_indicio_do_art3_nao_bloqueante():
    alertas = _alertas(ARROZ)
    assert [codigo_de(a) for a in alertas] == ["BENEF_NAO_DECLARADO_POTENCIAL"]
    assert "art. 3º" in alertas[0] and "XXVI" in alertas[0] and "confirmar" in alertas[0].casefold()
    assert not bloqueante(alertas[0])


def test_laticinio_aponta_art39_com_a_condicao_do_emitente():
    alertas = _alertas(QUEIJO)
    assert len(alertas) == 1 and "art. 39" in alertas[0] and "inciso II" in alertas[0]
    assert "fabricante ou atacadista" in alertas[0] and "descrição exigida" in alertas[0]
    nota = _nota(QUEIJO)
    assert alertas_beneficio_nao_declarado(nota, nota.itens[0], excluir_art39=True) == []


def test_lc214_anexo_i_so_com_o_produto_na_descricao():
    alertas = _alertas(replace(ARROZ, ibscbs=CLASSE_CHEIA))
    assert any("LC 214" in a and "item 1" in a and "200003" in a for a in alertas)
    polvilho = replace(ARROZ, descricao="BISC POLVILHO 100G", ncm="19059090", ibscbs=CLASSE_CHEIA)
    assert not any("LC 214" in a for a in _alertas(polvilho))


def test_exclusoes_transferencia_cbenef_simples_carga_reduzida_e_consumidor_final():
    assert _alertas(replace(ARROZ, cfop="5152")) == []
    assert _alertas(replace(ARROZ, cbenef="SP020030")) == []
    assert _alertas(ARROZ, crt="1") == []
    assert _alertas(replace(ARROZ, aliquota="7")) == []
    assert not any("XXVI" in a for a in _alertas(ARROZ, ind_final="1"))
    assert _alertas(replace(ARROZ, cfop="6102")) == []


def test_fora_da_vigencia_carregada_nao_aponta_icms():
    assert not any("art. 3º" in a for a in _alertas(ARROZ, emissao=date(2027, 1, 5)))


def test_revisao_mostra_o_indicio_sem_bloquear_a_conclusao():
    resultado = revisar(_nota(ARROZ), Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 12, 19))
    indicios = [a for a in resultado.alertas if codigo_de(a) == "BENEF_NAO_DECLARADO_POTENCIAL"]
    assert len(indicios) == 1 and not bloqueante(indicios[0])


# --- Autocrítica do Sprint 3: o produto do anexo é o substantivo principal, com plural normalizado ---
def test_lc214_exige_o_substantivo_principal_e_normaliza_plural():
    energetico = replace(ARROZ, descricao="FORMULA ENERGETICA ATLETA", ncm="21069090", ibscbs=CLASSE_CHEIA)
    assert not any("LC 214" in a for a in _alertas(energetico))
    feijao = replace(ARROZ, descricao="FEIJAO CARIOCA 1KG", ncm="07133399", ibscbs=CLASSE_CHEIA)
    assert any("LC 214" in a for a in _alertas(feijao))
