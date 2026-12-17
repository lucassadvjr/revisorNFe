"""Art. 3º, XIV, do Anexo II do RICMS/SP (cesta básica, carga de 7%): pão de forma, pão de especiarias e pão tipo bisnaga.

Texto (corpus/ricms-sp/anexo_II.txt): "pão de forma, pão de especiarias, sem adição de frutas e chocolate e nem
recobertos, e pão tipo bisnaga, classificados, respectivamente, nos códigos 1905.90.10, 1905.20.90 e 1905.90.90".
Casos reais: NF-e Bimbo 651937 (11/12/2026), CST 70, pICMS 12, pRedBC 41,67 (carga 7%).
"""
from datetime import date

from revisor_fiscal.cesta import conferir_cesta
from revisor_fiscal.models import Item, Nota, Regime


def _alertas(descricao: str, ncm: str) -> str:
    item = Item(1, descricao, ncm, None, "70", None, "SP020030", "5403", "12", "41.67")
    nota = Nota("55", "SP", "SP", True, date(2026, 12, 11), "3", (item,), "0")
    return " ".join(conferir_cesta(nota, item, Regime.LUCRO_REAL))


def test_pao_de_forma_e_bisnaga_constam_no_inciso_xiv():
    for descricao, ncm in (("Pao de Forma Integral Wickbold 1p 450g SP Bimbo WIC", "19059010"),
                           ("Bisnaguinha Original 1p 300G SP Bimbo SBO", "19059090"),
                           ("Bisnaga Artesano 1p 300g SP Bimbo PUL", "19059090")):
        texto = _alertas(descricao, ncm)
        assert "inciso XIV" not in texto, descricao  # compatível: sem alerta, resta só a conferência da carga
        assert "sem correspondência" not in texto, descricao
        assert "Diverge" not in texto, descricao  # carga de 7% confere


def test_1905_90_90_que_nao_e_bisnaga_fica_fora_do_xiv():
    texto = _alertas("Pao de Hamburguer Tipo Brioche 1p 520g", "19059090")
    assert "só para pão tipo bisnaga" in texto


def test_pao_de_forma_com_frutas_fica_fora_do_xiv():
    """Decisão do usuário (15/12/2026): a ressalva "sem adição de frutas e chocolate e nem recobertos" vale para o pão de forma."""
    for descricao in ("Pao de Forma Maca Canela e Passas 1p 450g", "Pao de Forma Gotas de Chocolate 400g",
                      "Pao de Forma Recoberto com Aveia 400g"):
        texto = _alertas(descricao, "19059010")
        assert "fora do inciso XIV" in texto, descricao
        assert "compatível" not in texto, descricao
