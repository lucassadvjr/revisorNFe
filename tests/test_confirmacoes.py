"""Fila de confirmação por produto (revisor_fiscal/confirmacoes.py) e cruzamento de sinais do CEST."""
from dataclasses import replace
from datetime import date
from pathlib import Path

from revisor_fiscal.cest import CatalogoCEST
from revisor_fiscal.confirmacoes import aplicar, chave_produto, fila
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.semantica import Semantica, chave_texto
from revisor_fiscal.validators import conferir_enquadramento_cest

RAIZ = Path(__file__).resolve().parents[1]
PRESUMIDO = {"tema": "cest", "grau": "presumido", "base": "palavras"}


def test_chave_prefere_gtin_valido_e_cai_no_codigo_do_fornecedor():
    assert chave_produto("7891000100103", "123", "A1") == "gtin:7891000100103"
    assert chave_produto("2000001005149", "123", "A1") == "cprod:123:A1"   # GTIN de uso restrito
    assert chave_produto("", "", "") is None


def test_confirmacao_do_contador_promove_e_rejeicao_refuta():
    confirmado = aplicar([PRESUMIDO], {"cest": {"decisao": "confirmado", "por": "contador", "em": "2026-12-17"}})
    assert confirmado[0]["grau"] == "comprovado_norma" and "contador" in confirmado[0]["base"]
    rejeitado = aplicar([PRESUMIDO], {"cest": {"decisao": "rejeitado", "por": "contador", "em": "2026-12-17"}})
    assert rejeitado[0]["grau"] == "refutado"
    assert aplicar([PRESUMIDO], {}) == [PRESUMIDO]


def test_fila_agrupa_o_mesmo_produto_e_ordena_por_ocorrencias():
    entradas = [{"chave": "gtin:1", "descricao": "A", "provas": [PRESUMIDO]},
                {"chave": "gtin:1", "descricao": "A", "provas": [PRESUMIDO]},
                {"chave": "gtin:2", "descricao": "B", "provas": [PRESUMIDO]},
                {"chave": "gtin:3", "descricao": "C", "provas": [{**PRESUMIDO, "grau": "comprovado_norma"}]},
                {"chave": None, "descricao": "D", "provas": [PRESUMIDO]}]
    resultado = fila(entradas)
    assert [(f["chave"], f["ocorrencias"]) for f in resultado] == [("gtin:1", 2), ("gtin:2", 1)]


def test_cest_declarado_comprovado_quando_ncm_palavras_e_semantica_concordam():
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json")
    emissao = date(2026, 11, 20)
    item = replace(ler_nfe(RAIZ / "exemplo.xml").itens[0], ncm="19022000", cest="1704802", cfop="5102", cst="00",
                   descricao="MASSA RAVIOLI TOMATE E MUSSARELA 250G", icms_st=None, icms_st_retido=None)
    # Casamento interno: NCM, palavras da descrição e CEST declarado pelo fornecedor apontam a mesma linha.
    sem_sinal = conferir_enquadramento_cest(item, catalogo, emissao)
    assert sem_sinal["prova"]["grau"] == "comprovado_norma"
    assert "declarado pelo fornecedor" in sem_sinal["prova"]["base"]
    linhas = [r for r in catalogo.buscar("19022000", None) if r.vigencia_em(emissao) is True]
    vetores = {chave_texto(r.descricao): ([1.0, 0.0] if r.cest == "1704802" else [0.0, 1.0]) for r in linhas}
    semantica = Semantica("m", vetores, {item.descricao: [1.0, 0.05]})
    cruzado = conferir_enquadramento_cest(item, catalogo, emissao, semantica=semantica)
    assert cruzado["prova"]["grau"] == "comprovado_norma"
    assert "concordam" in cruzado["prova"]["base"]


def test_revisao_aplica_a_decisao_do_contador_ao_produto():
    from revisor_fiscal.models import Regime
    from revisor_fiscal.reviewer import revisar
    nota = ler_nfe(RAIZ / "exemplo.xml")
    item = nota.itens[0]
    chave = chave_produto(item.gtin, nota.cnpj_emitente, item.codigo_produto)
    base = revisar(nota, Regime.LUCRO_REAL, Regime.LUCRO_REAL)
    temas = [p["tema"] for p in base.itens[0]["provas"] if p["grau"] in ("presumido", "hipotese")]
    assert base.itens[0]["chave_produto"] == chave
    if not temas:
        return
    decisoes = {chave: {temas[0]: {"decisao": "rejeitado", "por": "contador", "em": "2026-12-17"}}}
    r = revisar(nota, Regime.LUCRO_REAL, Regime.LUCRO_REAL, confirmacoes=decisoes)
    assert any(p["grau"] == "refutado" for p in r.itens[0]["provas"])
    assert any("rejeitado pelo contador" in a["mensagem"] and a["item"] == 1 for a in r.achados)


def test_semantica_divergente_veta_o_casamento_interno():
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json")
    emissao = date(2026, 11, 20)
    item = replace(ler_nfe(RAIZ / "exemplo.xml").itens[0], ncm="19022000", cest="1704802", cfop="5102", cst="00",
                   descricao="MASSA RAVIOLI TOMATE E MUSSARELA 250G", icms_st=None, icms_st_retido=None)
    linhas = [r for r in catalogo.buscar("19022000", None) if r.vigencia_em(emissao) is True]
    vetores = {chave_texto(r.descricao): ([1.0, 0.0] if r.cest == "1704802" else [0.0, 1.0]) for r in linhas}
    contra = Semantica("m", vetores, {item.descricao: [0.05, 1.0]})
    assert conferir_enquadramento_cest(item, catalogo, emissao, semantica=contra)["prova"]["grau"] == "presumido"


def test_palavras_sem_linha_unica_continuam_presumidas():
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json")
    item = replace(ler_nfe(RAIZ / "exemplo.xml").itens[0], ncm="22030000", cest="0302100", cfop="5102", cst="00",
                   descricao="CERV BLUE MOON LN 355ML CX 24", icms_st=None, icms_st_retido=None)
    assert conferir_enquadramento_cest(item, catalogo, date(2026, 11, 20))["prova"]["grau"] == "presumido"


def test_faixa_com_numero_por_extenso_descarta_linha_de_garrafao():
    # "capacidade igual ou superior a 20 (vinte) litros" não cabe numa garrafa de 1,5 L.
    from revisor_fiscal.cest import _cabe, _faixas, _quantidade
    faixa = _faixas("Água mineral em embalagens retornáveis com capacidade igual ou superior a 20 (vinte) litros")
    assert faixa and not _cabe(_quantidade("AGUA CRYSTAL 1,5L S/ GAS CX 6"), faixa)


def test_faixa_com_unidade_compartilhada_le_os_dois_limites():
    from revisor_fiscal.cest import _cabe, _faixas, _quantidade
    faixa = _faixas("Água mineral em embalagens retornáveis com capacidade igual ou superior a 10 (dez) e "
                    "inferior a 20 (vinte) litros")
    assert (">=", "volume", 10000.0) in faixa and ("<", "volume", 20000.0) in faixa
    assert not _cabe(_quantidade("AGUA CRYSTAL 500ML C/ GAS CX 12"), faixa)
