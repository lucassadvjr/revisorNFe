"""Alertas que informam sem travar a conclusão do item (indícios e falhas formais sem efeito na destinatária)."""
from revisor_fiscal.conclusao import concluir
from revisor_fiscal.prova import resumo_provas
from revisor_fiscal.regras import bloqueante, classificar, montar_achados

INDICIO_CEST = ("Item 1: CEST 1711200: indício de divergência pela descrição. As palavras sugerem o CEST "
                "0300800 para o NCM informado. Confirme a ficha do produto.")
IPI_SENTIDO = "Item 2: IPI: CST do IPI 01 é de entrada, mas a nota é de saída do fornecedor (CFOP 5101)."
IPI_GRUPO = "Item 3: IPI: CST do IPI 50 pede o grupo IPITrib, mas o XML traz IPINT."


def test_sentido_do_cst_ipi_tem_codigo_proprio():
    assert classificar(IPI_SENTIDO)[0] == "IPI_CST_SENTIDO"
    assert classificar(IPI_GRUPO)[0] == "IPI_CST"


def test_indicio_e_sentido_ipi_nao_bloqueiam():
    assert not bloqueante(INDICIO_CEST)
    assert not bloqueante(IPI_SENTIDO)
    assert bloqueante(IPI_GRUPO)


def test_achado_marca_bloqueante():
    achados = {a.codigo: a for a in montar_achados([], [INDICIO_CEST, IPI_GRUPO])}
    assert achados["CEST_DESCRICAO_INDICIO"].bloqueante is False
    assert achados["IPI_CST"].bloqueante is True


def test_conclusao_ignora_nao_bloqueantes():
    resultado = {"status": "revisada", "alertas": [INDICIO_CEST, IPI_SENTIDO], "itens": []}
    conclusao = concluir(resultado)
    assert conclusao["tipo"] == "sem-divergencias"
    assert len(conclusao["indicios"]) == 2


def test_resumo_nao_conta_item_so_com_indicio_como_sem_conclusao():
    itens = [{"numero": 1, "provas": [{"grau": "comprovado_nota"}]}]
    assert resumo_provas(itens, set())["comprovados"] == 1
