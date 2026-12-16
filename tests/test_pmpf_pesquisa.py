"""Pesquisa da linha de pauta pela IA quando o recorte local não tem a linha do item."""
import copy
import json

from revisor_fiscal import pmpf_pesquisa

PORTARIA = "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-27-de-2026.aspx"
ITEM = {"numero": 7, "descricao": "SKOL PILSEN LATA 350ML CX C/12", "ncm": "22030000", "cest": "0302103",
        "q_trib": "120.0000", "u_trib": "un", "base_icms_st": "540.00", "v_prod": "300.00", "v_outro": "5.00",
        "conferencia_pmpf": {"estado": "inconclusivo", "fora_recorte": "sim", "emissao": "2026-12-11",
                             "motivo": "Marca, embalagem, descrição e CEST precisam identificar uma única linha do recorte."}}


def _resposta(**mudancas):
    linha = {"ato": "Portaria SRE 27/2026", "url": PORTARIA, "anexo": "Anexo III, Tabela 1 (AMBEV)", "linha": "1.140",
             "cest": "03.021.03", "descricao": "SKOL", "embalagem": "LATA", "volume_min_ml": 311, "volume_max_ml": 360,
             "preco": "4.50", "unidade": "unidade", "vigencia_inicio": "2026-07-01", "vigencia_fim": "2026-12-31",
             "alteracoes": [], **mudancas}
    return "Encontrei a linha.\n```json\n" + json.dumps(linha) + "\n```"


def _buscar(texto, fontes=({"uri": PORTARIA},)):
    perguntas = []

    def buscar(pergunta):
        perguntas.append(pergunta)
        return texto, list(fontes)
    return buscar, perguntas


def test_ia_nao_recebe_base_nem_quantidade_da_nota():
    buscar, perguntas = _buscar(_resposta())
    pmpf_pesquisa.pesquisar_item(copy.deepcopy(ITEM), "SP", "SP", buscar, resolver=str)
    assert "540" not in perguntas[0] and "120" not in perguntas[0] and "300.00" not in perguntas[0]
    assert "SKOL PILSEN" in perguntas[0] and "03.021.03" in perguntas[0] and "350" in perguntas[0]


def test_preco_independente_que_fecha_a_base_confirma():
    item = copy.deepcopy(ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", *[_buscar(_resposta())[0]], resolver=str)
    pmpf = item["conferencia_pmpf"]
    assert pmpf["estado"] == "verificado" and pmpf["origem"] == "pesquisa_ia"
    assert pmpf["base_referencia"] == "540.00" and pmpf["linha"] == "1.140" and pmpf["fonte"] == PORTARIA
    assert "fora_recorte" not in pmpf


def test_preco_que_nao_fecha_fica_para_conferencia_com_o_valor_achado():
    item = copy.deepcopy(ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", _buscar(_resposta(preco="4.80"))[0], resolver=str)
    pmpf = item["conferencia_pmpf"]
    assert pmpf["estado"] == "inconclusivo" and pmpf["pesquisa"]["base_pesquisada"] == "576.00"
    assert "confira" in pmpf["motivo"].lower()


def test_travas_de_seguranca():
    casos = {
        "sem fonte oficial na busca": (_resposta(), ({"uri": "https://blog.exemplo.com/pauta"},)),
        "cest diferente": (_resposta(cest="03.021.00"), ({"uri": PORTARIA},)),
        "embalagem diferente": (_resposta(embalagem="PET"), ({"uri": PORTARIA},)),
        "volume fora da faixa": (_resposta(volume_min_ml=361, volume_max_ml=660), ({"uri": PORTARIA},)),
        "vigência não cobre a emissão": (_resposta(vigencia_fim="2026-11-30"), ({"uri": PORTARIA},)),
        "texto sem JSON": ("Não achei.", ({"uri": PORTARIA},)),
        "url do JSON fora da SEFAZ": (_resposta(url="https://blog.exemplo.com"), ({"uri": PORTARIA},)),
    }
    for nome, (texto, fontes) in casos.items():
        item = copy.deepcopy(ITEM)
        pmpf_pesquisa.pesquisar_item(item, "SP", "SP", _buscar(texto, fontes)[0], resolver=str)
        assert item["conferencia_pmpf"]["estado"] == "inconclusivo", nome
        assert item["conferencia_pmpf"]["pesquisa"]["motivo"], nome


def test_alteracao_posterior_que_revoga_a_linha_vence():
    revogacao = [{"ato": "Portaria SRE 45/2026", "url": "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-45-de-2026.aspx",
                  "efeito": "revoga", "desde": "2026-07-01"}]
    item = copy.deepcopy(ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", _buscar(_resposta(alteracoes=revogacao))[0], resolver=str)
    pmpf = item["conferencia_pmpf"]
    assert pmpf["estado"] == "inconclusivo" and "Portaria SRE 45/2026" in pmpf["motivo"]


def test_so_pesquisa_item_sem_linha_local_de_bebida_em_sp():
    chamadas = []
    buscar = lambda p: chamadas.append(p) or ("", [])
    verificado = dict(ITEM, conferencia_pmpf={"estado": "verificado"})
    outro_ncm = dict(ITEM, ncm="19053100")
    for item in (verificado, outro_ncm):
        pmpf_pesquisa.pesquisar_item(item, "SP", "SP", buscar, resolver=str)
    pmpf_pesquisa.pesquisar_item(copy.deepcopy(ITEM), "MG", "SP", buscar, resolver=str)
    assert chamadas == []


def test_falha_da_busca_nao_derruba():
    def cai(_):
        raise ValueError("Gemini fora do ar")
    item = copy.deepcopy(ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", cai, resolver=str)
    assert item["conferencia_pmpf"]["estado"] == "inconclusivo" and "fora do ar" in item["conferencia_pmpf"]["pesquisa"]["motivo"]


def test_nota_real_com_marca_fora_do_recorte_fecha_pela_pesquisa(tmp_path):
    import subprocess, sys
    from pathlib import Path
    from revisor_fiscal.conclusao import concluir
    raiz = Path(__file__).resolve().parents[1]
    xml = (raiz / "tests/notas/ambev-bebidas-frias-2026-12.xml").read_text(encoding="utf-8")
    arquivo = tmp_path / "skol.xml"
    arquivo.write_text(xml.replace("ORIGINAL LATA 350ML CX CARTAO C/12 NPAL", "CERVEJA SINTETICA LATA 350ML CX CARTAO C/12 NPAL"), encoding="utf-8")
    dados = json.loads(subprocess.run([sys.executable, str(raiz / "main.py"), "--real", "--xml", str(arquivo)],
                                      capture_output=True, text=True, check=True).stdout)
    assert dados["itens"][0]["conferencia_pmpf"]["estado"] == "inconclusivo"  # marca fictícia, sem linha na tabela
    buscar, perguntas = _buscar(_resposta(descricao="CERVEJA SINTETICA", preco="5.69", linha="1.150"))
    resumo = pmpf_pesquisa.aplicar(dados, buscar, resolver=str)
    assert resumo == {"pesquisados": 1, "confirmados": 1} and len(perguntas) == 1
    item = dados["itens"][0]
    assert item["conferencia_pmpf"]["estado"] == "verificado" and item["diagnostico_cest"]["estado"] == "validado"
    assert not concluir(dados)["lacunas"]
    pmpf_pesquisa.aplicar(dados, buscar, resolver=str)
    assert len(perguntas) == 1  # retomada não pesquisa de novo


def test_recusa_mostra_as_urls_completas():
    item = copy.deepcopy(ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", _buscar(_resposta(), ({"uri": "https://blog.exemplo.com/pauta"},))[0], resolver=str)
    motivo = item["conferencia_pmpf"]["pesquisa"]["motivo"]
    assert "https://legislacao.fazenda.sp.gov.br/" in motivo and "https://blog.exemplo.com/pauta" in motivo
    item = copy.deepcopy(ITEM)
    pmpf_pesquisa.pesquisar_item(item, "SP", "SP", _buscar(_resposta(url="https://blog.exemplo.com/x"))[0], resolver=str)
    assert "https://blog.exemplo.com/x" in item["conferencia_pmpf"]["pesquisa"]["motivo"]
