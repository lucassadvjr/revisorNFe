"""Mensagens do art. 3º, XIV e do SP020390 fora do art. 39 têm código próprio e classe coerente na consolidação.

Antes, caíam em NAO_CLASSIFICADO / "alerta informativo", misturando produto compatível com produto fora do inciso.
"""
import pytest

from revisor_fiscal.regras import classe_de, classificar, consolidar_achados, montar_achados

CASOS = [
    ("Item 1: Produto compatível com o inciso XIV do art. 3º (pão de forma, código 1905.90.10). Confirme.",
     "CESTA_ART3_COMPATIVEL", "alerta informativo"),
    ("Item 2: Produto fora do inciso XIV do art. 3º: a descrição indica frutas, e o inciso exclui.",
     "CESTA_FORA_INCISO_INDICIO", "indício de irregularidade jurídica"),
    ("Item 3: O código 19059090 consta no inciso XIV do art. 3º só para pão tipo bisnaga; a descrição não indica.",
     "CESTA_BISNAGA_CONDICAO", "informação complementar necessária"),
    # Texto real do motor: NCM com pontos (lote de 651 notas, 16/12/2026).
    ("Item 4: O código 1905.90.90 consta no inciso XIV do art. 3º só para pão tipo bisnaga; a descrição não indica bisnaga.",
     "CESTA_BISNAGA_CONDICAO", "informação complementar necessária"),
    ("Item 4: SP020390 declarado, mas o NCM 2009.1 está excluído. A redução não se aplica por esse fundamento.",
     "ART39_FORA_ARTIGO_INDICIO", "indício de irregularidade jurídica"),
    ("Item 5: Produto sem correspondência verificada no recorte local. Conferir.",
     "CESTA_SEM_CORRESPONDENCIA", "enquadramento inconclusivo"),
]


@pytest.mark.parametrize("mensagem,codigo,classe", CASOS)
def test_codigo_e_classe(mensagem, codigo, classe):
    obtido, _ = classificar(mensagem)
    assert obtido == codigo
    assert classe_de(obtido, "alerta") == classe


def test_consolidacao_separa_compativel_de_fora_do_inciso():
    achados = [vars(a) for a in montar_achados([], [m for m, _, _ in CASOS])]
    causas = {c["codigo"]: c for c in consolidar_achados(achados)["causas"]}
    assert "NAO_CLASSIFICADO" not in causas
    assert causas["CESTA_ART3_COMPATIVEL"]["itens"] == [1]
    assert causas["CESTA_FORA_INCISO_INDICIO"]["itens"] == [2]
