"""Alíquotas internas diferenciadas de SP (RICMS/SP, arts. 53 a 55-A) citadas por NCM: aviso, não cálculo."""
from revisor_fiscal import aliquotas_sp

TEXTO = """Art. 52. As alíquotas do imposto, salvo exceções previstas nesta seção, são:
I - 18% nas operações internas
Art. 54. Aplica-se a alíquota de 12% (doze por cento) nas operações internas com os produtos adiante indicados:
III - farinha de trigo, classificada no código 1901.20.9900 da NBM/SH;
IX - painéis de madeira, classificados nos códigos 4410.19.00, 4411.11.00 da NBM/SH;
X - (Revogado pelo Decreto 1/2020) produto classificado no código 9999.99.99;
Art. 55. Aplica-se a alíquota de 25% (vinte e cinco por cento) nas operações internas:
I - perfumes, classificados na posição 3303 da NBM/SH;
Art. 55-A. Aplica-se a alíquota de 30% (trinta por cento) nas operações internas com fumo, classificados no capítulo 24 da NCM.
Art. 56. Outro assunto 2203.00.00.
"""


def test_extrai_ncm_com_artigo_inciso_e_aliquota():
    linhas = aliquotas_sp.extrair(TEXTO)
    por_prefixo = {l["prefixo"]: l for l in linhas}
    assert por_prefixo["44101900"]["aliquota"] == "12" and por_prefixo["44101900"]["artigo"] == "54"
    assert por_prefixo["44101900"]["inciso"] == "IX"
    assert por_prefixo["190120"]["aliquota"] == "12"          # código NBM de 10 dígitos: só a subposição
    assert por_prefixo["3303"]["aliquota"] == "25"
    assert por_prefixo["24"]["aliquota"] == "30" and por_prefixo["24"]["artigo"] == "55-A"


def test_ignora_inciso_revogado_e_artigo_fora_da_faixa():
    prefixos = {l["prefixo"] for l in aliquotas_sp.extrair(TEXTO)}
    assert "99999999" not in prefixos and "22030000" not in prefixos


def test_sugestoes_por_prefixo_do_ncm():
    tabela = aliquotas_sp.extrair(TEXTO)
    assert [s["aliquota"] for s in aliquotas_sp.sugestoes("33030010", tabela)] == ["25"]
    assert [s["artigo"] for s in aliquotas_sp.sugestoes("24022000", tabela)] == ["55-A"]
    assert aliquotas_sp.sugestoes("85171231", tabela) == []
    assert aliquotas_sp.sugestoes("", tabela) == []


def test_tabela_gerada_do_corpus_tem_os_quatro_niveis():
    tabela = aliquotas_sp.carregar()
    assert {l["aliquota"] for l in tabela} >= {"7", "12", "25", "30"}
    assert all(l["fonte"].startswith("https://") for l in tabela)


def test_aviso_cita_artigo_e_pede_conferencia():
    [aviso] = aliquotas_sp.avisos("33030010", aliquotas_sp.extrair(TEXTO))
    assert "25%" in aviso and "art. 55" in aviso and "18%" in aviso and "confira" in aviso.lower()


def test_difal_sem_tabela_da_loja_avisa_alíquota_diferenciada(tmp_path, monkeypatch):
    from revisor_fiscal import tabela_loja
    from revisor_fiscal.entrada import orientar_entrada
    from tests.test_tabela_loja import _dados
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "ausente.json")
    item = orientar_entrada(_dados("uso_consumo", cest=None, ncm="33049910"))["itens"][0]
    assert item["difal"] is not None
    assert any("alíquota interna de 25%" in d for d in item["detalhes"])
    comum = orientar_entrada(_dados("uso_consumo", cest=None, ncm="85171231"))["itens"][0]
    assert not any("alíquota interna de" in d and "presumidos" in d for d in comum["detalhes"])


def test_carga_reduzida_por_aliquota_sem_fundamento_mapeado():
    """C10 da matriz de cruzamentos: CST 00/10 com pICMS abaixo de 18% precisa de alíquota interna ou benefício."""
    from revisor_fiscal.aliquotas_sp import conferir_aliquota_interna
    from revisor_fiscal.models import Item
    tabela = ({"prefixo": "1902", "aliquota": "12", "artigo": "54", "inciso": "II"},)
    item = Item(numero=1, descricao="TORRESMO", ncm="02101200", cest=None, cst="00", csosn=None, cbenef=None,
                cfop="5102", grupo_icms="ICMS00", aliquota="4.50", base_icms="100.00", valor_icms="4.50")
    assert any("4.50" in m for m in conferir_aliquota_interna(item, "SP", "SP", tabela))
    assert conferir_aliquota_interna(item.__class__(**{**item.__dict__, "ncm": "19021900", "aliquota": "12.00"}),
                                     "SP", "SP", tabela) == []          # alíquota interna do art. 54
    assert conferir_aliquota_interna(item, "SP", "MG", tabela) == []   # interestadual: outra regra
    assert conferir_aliquota_interna(item.__class__(**{**item.__dict__, "cbenef": "SP000001"}), "SP", "SP", tabela) == []
