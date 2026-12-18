from dataclasses import replace
from pathlib import Path

import json
from datetime import date, timedelta
from hashlib import sha256
from io import BytesIO

import pytest

from revisor_fiscal.atualizar_cest import atualizar
from revisor_fiscal.cest import FONTE_CEST, CatalogoCEST, hash_snapshot
from revisor_fiscal.models import Item, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import NAO_CLASSIFICADO, codigo_de
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.validators import alertas_cest, conferir_enquadramento_cest


@pytest.fixture
def catalogo_cest_historico(tmp_path: Path) -> CatalogoCEST:
    """Exercita o contrato de evidência temporal com registros de teste."""
    dados = {
        "fonte": FONTE_CEST, "consulta": "2026-11-29", "fonte_sha256": "a" * 64,
        "registros_lidos": 1, "registros_fora_extracao": 0,
        "cobertura_legal_inicio": "2026-01-01", "cobertura_legal_fim": "2026-11-29",
        "registros": [{
            "anexo": "XVII", "item": "81.0", "cest": "1708100", "prefixos": ["1604", "16041310"],
            "descricao": "Sardinha em conserva", "vigencia_inicio": "2026-01-01",
            "vigencia_fim": "2026-08-31",
        }],
    }
    dados["snapshot_sha256"] = hash_snapshot(dados)
    caminho = tmp_path / "cest-historico.json"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return CatalogoCEST.carregar(caminho)


def test_cest_obrigatorio_sem_st_declarada(catalogo_cest_historico: CatalogoCEST) -> None:
    """A exigência documental do CEST pode ser sustentada sem determinar ST."""
    item = Item(1, "SARDINHA EM CONSERVA", "16041310", None, "00", None, None, "5102")
    diagnostico = conferir_enquadramento_cest(item, catalogo_cest_historico, date(2026, 6, 1))
    assert diagnostico["estado"] == "obrigatorio_ausente"
    assert diagnostico["esperado"] == "1708100"
    assert diagnostico["indicio_st_xml"] is False
    assert diagnostico["estado_icms_st"] == "inconclusivo"
    [candidato] = diagnostico["candidatos"]
    assert {k: candidato[k] for k in ("referencia", "descricao", "prefixo_ncm", "vigente_na_emissao")} == {
        "referencia": "1708100 (Anexo XVII, item 81.0)", "descricao": "Sardinha em conserva",
        "prefixo_ncm": "16041310", "vigente_na_emissao": True,
    }
    assert candidato["cest"] == "1708100" and candidato["descricoes"] == ["Sardinha em conserva"]
    assert codigo_de(alertas_cest(item, [], [], {}, diagnostico=diagnostico)[0]) == "CEST_OBRIGATORIO_AUSENTE"
    informado = replace(item, cest="1708100")
    assert conferir_enquadramento_cest(informado, catalogo_cest_historico, date(2026, 6, 1))["estado"] == "validado"
    divergente = replace(item, cest="1708000")
    divergencia = conferir_enquadramento_cest(divergente, catalogo_cest_historico, date(2026, 6, 1))
    assert divergencia["estado"] == "divergente"
    assert codigo_de(alertas_cest(divergente, [], [], {}, diagnostico=divergencia)[0]) == "CEST_SEM_CORRESPONDENCIA"


def test_cest_avalia_descricao_vigencia_e_extração(catalogo_cest_historico: CatalogoCEST) -> None:
    """Distingue produto sem enquadramento e lacuna documental."""
    item = Item(1, "Sardinha em conserva", "16041310", None, "00", None, None, "5102")
    emissao = date(2026, 6, 1)
    historico = catalogo_cest_historico
    # Descrição que não corresponde à linha candidata (sardinha): sem indício de linha do anexo.
    assert conferir_enquadramento_cest(replace(item, descricao="Outro peixe"), historico, emissao)["estado"] == "sem_candidato_compativel"
    assert conferir_enquadramento_cest(item, historico, date(2026, 9, 1))["estado"] == "dispensado"
    assert conferir_enquadramento_cest(item, historico, date(2026, 12, 1))["estado"] == "cobertura_insuficiente"
    sem_candidato = replace(item, ncm="03043100", descricao="Filé de tilápia resfriado")
    assert conferir_enquadramento_cest(sem_candidato, historico, emissao)["estado"] == "dispensado"
    parcial = replace(historico, registros_fora_extracao=123)
    assert conferir_enquadramento_cest(sem_candidato, parcial, emissao)["estado"] == "cobertura_insuficiente"
    desconhecido = replace(sem_candidato, cst="60")
    assert conferir_enquadramento_cest(desconhecido, historico, emissao)["estado"] == "cobertura_insuficiente"


def test_snapshot_real_sem_candidato_atesta_dispensa() -> None:
    """Cobertura histórica atestada (2019 até 16/12/2026): pescado resfriado fora dos anexos dispensa CEST."""
    raiz = Path(__file__).resolve().parents[1]
    catalogo = CatalogoCEST.carregar(raiz / "cest-confaz.json")
    item = Item(1, "Filé de tilápia resfriado", "03043100", None, "00", None, None, "5102")
    diagnostico = conferir_enquadramento_cest(item, catalogo, date(2026, 11, 15))
    assert diagnostico["estado"] == "dispensado" and diagnostico["prova"]["grau"] == "comprovado_norma"
    assert diagnostico["candidatos"] == []
    # Depois da data da consulta o catálogo não atesta: volta a ser lacuna.
    assert conferir_enquadramento_cest(item, catalogo, date(2026, 12, 20))["estado"] == "cobertura_insuficiente"


def test_registro_oficial_e_alertas_cest(monkeypatch):
    def indisponivel(*args, **kwargs):
        raise AssertionError("A revisão não pode acessar a rede.")
    monkeypatch.setattr("revisor_fiscal.atualizar_cest.urlopen", indisponivel)
    raiz = Path(__file__).resolve().parents[1]
    catalogo = CatalogoCEST.carregar(raiz / "cest-confaz.json")
    nota = ler_nfe(raiz / "exemplo.xml")
    nota = replace(nota, itens=(*nota.itens, replace(nota.itens[0], numero=3, ncm="99999999")))
    resultado = revisar(
        nota, Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL,
        demonstracao=False, catalogo_cest=catalogo,
    )
    assert any(r.startswith("1707700 (") and "Anexo XVII, item 77.0" in r for r in resultado.itens[0]["referencias_cest"])
    assert resultado.itens[1]["referencias_cest"]
    assert resultado.itens[2]["referencias_cest"] == []
    # Salsicha sem embalagem: linha geral 17.077.00 (ou 17.077.01, em lata) exigida pela descrição.
    assert any(alerta.startswith("Item 2: ") and codigo_de(alerta) == "CEST_OBRIGATORIO_AUSENTE" for alerta in resultado.alertas)
    assert sum(alerta.startswith("Item 3: ") and codigo_de(alerta) == "CEST_SEM_CORRESPONDENCIA"
               for alerta in resultado.alertas) == 1
    # Catálogo com cobertura histórica atestada (2019 até a consulta): NCM fora dos anexos é conclusão, não lacuna.
    assert any(alerta.startswith("Item 3: ") and "O NCM não consta dos anexos" in alerta for alerta in resultado.alertas)
    assert all(codigo_de(alerta) != NAO_CLASSIFICADO for alerta in resultado.alertas)
    # Vigências completadas pelo Confaz (consulta de 16/12/2026): nenhum registro fica sem vigência individual.
    assert not any("registro(s) sem vigência individual" in aviso for aviso in resultado.avisos_cobertura)
    assert not any(codigo_de(alerta).startswith("CEST_SNAPSHOT") for alerta in resultado.alertas)

    assert resultado.itens[2]["diagnostico_cest"]["estado"] == "divergente"


def test_pesquisa_quando_codigo_desconhecido(monkeypatch):
    from revisor_fiscal.pesquisa_cest import TabelaConfaz
    tabela = TabelaConfaz()
    tabela.feed("<tr><td>77</td><td>17.077.00</td><td>1601.00.00</td><td>Linguiça</td></tr>")
    assert tabela.linhas == [("77", "1707700", ("16010000",), "Linguiça")]
    raiz = Path(__file__).resolve().parents[1]
    nota = ler_nfe(raiz / "exemplo.xml")
    itens = tuple(replace(nota.itens[0], numero=i, cest="9999999") for i in (1, 2))
    resultado = revisar(replace(nota, itens=itens), Regime.LUCRO_REAL, Regime.LUCRO_REAL,
                        demonstracao=False, catalogo_cest=CatalogoCEST.carregar(raiz / "cest-confaz.json"))
    for item in resultado.itens:
        assert "candidatos_cest" not in item
        assert item["referencias_cest"] == []
        assert item["cest"] == "9999999"


def test_snapshot_hash_validade_e_integridade(tmp_path):
    raiz = Path(__file__).resolve().parents[1]
    dados = json.loads((raiz / "cest-confaz.json").read_text(encoding="utf-8"))
    assert dados["snapshot_sha256"] == hash_snapshot(dados)
    caminho = tmp_path / "cest.json"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    assert CatalogoCEST.carregar(caminho, validade_dias=30).idade_dias(date.fromisoformat(dados["consulta"]) + timedelta(days=31)) == 31
    with pytest.raises(ValueError, match="validade"):
        CatalogoCEST.carregar(caminho, validade_dias=0)
    dados["registros"][0]["cest"] = "9999999"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(ValueError, match="Hash"):
        CatalogoCEST.carregar(caminho)


def test_atualizador_captura_hash_e_perdas_de_extracao(tmp_path, monkeypatch):
    class Resposta:
        headers = type("Headers", (), {"get_content_charset": lambda self: "utf-8"})()
        def __init__(self, corpo):
            self.corpo = corpo
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return self.corpo

    corpo = ("<table><tr><td>77</td><td>17.077.00</td><td>1601.00.00</td>"
             "<td>Linguiça</td></tr><tr><td>78</td><td>17.077.x0</td><td>1601-00</td>"
             "<td>Formato não normalizado</td></tr></table>").encode()
    monkeypatch.setattr("revisor_fiscal.atualizar_cest.urlopen", lambda *a, **k: Resposta(corpo))
    destino = tmp_path / "snapshot.json"
    dados = atualizar(destino)
    recarregado = CatalogoCEST.carregar(destino)
    assert dados["fonte_sha256"] == sha256(corpo).hexdigest()
    assert dados["registros_lidos"] == 2
    assert dados["registros_fora_extracao"] == 1
    assert len(recarregado.por_cest["1707700"]) == 1
    assert recarregado.registros_sem_vigencia == 1
    assert recarregado.por_cest["1707700"][0].vigencia_inicio is None


def test_candidatos_agrupados_por_codigo_com_o_declarado_primeiro():
    # Nota real Ambev (12/12/2026): 24 registros de 9 códigos para o NCM 22021000; a lista cortava em 8 registros,
    # repetia 0301000 três vezes e escondia o CEST declarado 0301001.
    from datetime import date
    from pathlib import Path
    from revisor_fiscal.cest import CatalogoCEST, avaliar_enquadramento_cest
    from revisor_fiscal.models import Item
    catalogo = CatalogoCEST.carregar(Path(__file__).resolve().parents[1] / "cest-confaz.json", 3650)
    item = Item(2, "GUARANA CHP ANTARCTICA PET 600ML CX12", "22021000", "0301001", "10", None, None, "5403", "18", None)
    candidatos = avaliar_enquadramento_cest(item, catalogo, date(2026, 12, 11), indicio_st_xml=True)["candidatos"]
    codigos = [c["cest"] for c in candidatos]
    assert codigos[0] == "0301001" and len(codigos) == len(set(codigos))
    assert len(set(codigos)) == 9  # nenhum código cortado
    assert all(c["descricoes"] and len(c["descricoes"]) == len(set(c["descricoes"])) for c in candidatos)


def test_referencias_do_mesmo_codigo_viram_uma_linha():
    from revisor_fiscal.reviewer import _juntar_por_codigo
    assert _juntar_por_codigo(["0301001 (Anexo IV, item 10.1)", "0301001 (Anexo IV, derivado do segmento, item 34)",
                               "0301002 (Anexo IV, item 10.2)"]) == [
        "0301001 (Anexo IV, item 10.1; Anexo IV, derivado do segmento, item 34)", "0301002 (Anexo IV, item 10.2)"]


def test_aviso_do_snapshot_nao_lista_contagem_zero():
    raiz = Path(__file__).resolve().parents[1]
    catalogo = CatalogoCEST.carregar(raiz / "cest-confaz.json")
    resultado = revisar(ler_nfe(raiz / "exemplo.xml"), Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL,
                        demonstracao=False, catalogo_cest=catalogo)
    assert all("0 registro(s)" not in a for a in resultado.avisos_cobertura if a.startswith("Snapshot CEST:"))


# --- Casamento da descrição do produto com a do anexo ------------------------------------------------
from revisor_fiscal.cest import RegistroCEST, casar_descricao  # noqa: E402


def _r(cest, descricao):
    return RegistroCEST("XVII", "1.0", cest, ("0901",), "2019-01-01", None, False, descricao)


CAFE = [_r("1709600", "Café torrado e moído, em embalagens de conteúdo inferior ou igual a 2 kg"),
        _r("1709601", "Café torrado e moído, em embalagens de conteúdo superior a 2 kg"),
        _r("1709602", "Café torrado em grão, em embalagens de conteúdo inferior ou igual a 2 kg")]
BISCOITO = [_r("1705300", "Biscoitos e bolachas derivados de farinha de trigo; (exceto dos tipos “maisena” e “cream cracker”)"),
            _r("1705301", "Biscoitos e bolachas derivados de farinha de trigo dos tipos “maisena”"),
            _r("1705302", "Biscoitos e bolachas derivados de farinha de trigo dos tipos “cream cracker”")]
CERVEJA = [_r("0302100", "Cerveja em garrafa de vidro retornável"), _r("0302103", "Cerveja em lata"),
           _r("0302101", "Cerveja em garrafa de vidro descartável")]
ENERGETICO = [_r("0301300", "Bebidas energéticas em lata"), _r("0301301", "Bebidas energéticas em embalagem PET")]


def test_um_candidato_pela_quantidade():
    assert casar_descricao("CAFE PILAO 500G TRADICIONAL MOIDO", CAFE) == ("unico", ["1709600"])


def test_excecao_do_anexo_afasta_e_tipo_escolhe():
    assert casar_descricao("BISCOITO MARILAN 160G MAIZENA", BISCOITO) == ("unico", ["1705301"])
    assert casar_descricao("BISC RECHEADO TRAKINAS 126G", BISCOITO) == ("unico", ["1705300"])


def test_embalagem_escolhe_e_sem_embalagem_fica_a_familia():
    assert casar_descricao("CERV HEINEKEN LATA 350ML", CERVEJA) == ("unico", ["0302103"])
    estado, codigos = casar_descricao("CERVEJA HEINEKEN 600ML", CERVEJA)
    assert estado == "familia" and set(codigos) == {"0302100", "0302101", "0302103"}


def test_produto_de_outra_familia_nao_casa():
    assert casar_descricao("CREME CASTANHA CAJU C CARAMELO 180G", ENERGETICO) == ("nenhum", [])


def test_linha_que_exige_embalagem_nao_vence_sem_embalagem_no_produto():
    salsicha = [_r("1707700", "Salsicha e linguiça, exceto as descritas nos CEST 17.077.01"), _r("1707701", "Salsicha em lata")]
    estado, codigos = casar_descricao("Salsicha fictícia", salsicha)
    assert "1707700" in codigos and (estado == "unico" or "1707701" in codigos)
    assert casar_descricao("SALSICHA VIENA LATA 180G", salsicha) == ("unico", ["1707701"])


@pytest.fixture(scope="module")
def catalogo_cest_oficial() -> CatalogoCEST:
    """Usa o snapshot versionado para testar famílias e embalagens reais do Convênio."""
    return CatalogoCEST.carregar(Path(__file__).resolve().parents[1] / "cest-confaz.json")


@pytest.mark.parametrize(("ncm", "descricao", "esperado"), [
    ("22030000", "CERV FICTICIA LN 330ML", "0302101"),
    ("22030000", "CERV FICTICIA LONG NECK 330ML", "0302101"),
    ("22030000", "CERV FICTICIA LT 350ML", "0302103"),
    ("22030000", "CERV FICTICIA LATA 350ML", "0302103"),
    ("22030000", "CERV FICTICIA PET 1L", "0302105"),
    ("22030000", "CERV FICTICIA GARRAFA ALUMINIO 330ML", "0302102"),
    ("22021000", "REFRIG FICTICIO LT 350ML", "0301002"),
    ("22021000", "REFRIG FICTICIO PET 2L", "0301001"),
    ("09012100", "CAFE FICTICIO CAPSULA 10UN", "1709604"),
    ("09012100", "CAFE FICTICIO CAPSULAS 10UN", "1709604"),
])
def test_embalagens_abreviadas_com_anexo_oficial(
    catalogo_cest_oficial: CatalogoCEST, ncm: str, descricao: str, esperado: str,
) -> None:
    """Abreviações inequívocas devem selecionar a linha correspondente."""
    linhas = [r for r in catalogo_cest_oficial.buscar(ncm, None) if r.vigencia_em(date(2026, 11, 20)) is True]
    assert casar_descricao(descricao, linhas) == ("unico", [esperado])


@pytest.mark.parametrize(("ncm", "descricao"), [
    ("22030000", "CERV FICTICIA 1 LT"),
    ("22030000", "CERV FICTICIA 1L"),
    ("22030000", "CERV FICTICIA LONG 600ML"),
    ("22030000", "CERV FICTICIA GARRAFA 600ML"),
    ("22030000", "CERV FICTICIA LN RETORNAVEL 330ML"),
    ("22030000", "CERV FICTICIA LN PET 330ML"),
    ("22021000", "REFRIG FICTICIO 2 LT"),
    ("22021000", "REFRIG FICTICIO GARRAFA 1L"),
])
def test_embalagem_sem_prova_ou_contraditoria_nao_isola_cest(
    catalogo_cest_oficial: CatalogoCEST, ncm: str, descricao: str,
) -> None:
    """Volume, garrafa genérica e embalagens conflitantes não provam uma linha."""
    linhas = [r for r in catalogo_cest_oficial.buscar(ncm, None) if r.vigencia_em(date(2026, 11, 20)) is True]
    estado, codigos = casar_descricao(descricao, linhas)
    assert estado == "familia"
    assert len(codigos) != 1


def test_descricao_long_neck_promove_apenas_cest_descartavel(
    catalogo_cest_oficial: CatalogoCEST,
) -> None:
    """O cruzamento com o CEST declarado não promove a garrafa retornável por engano."""
    emissao = date(2026, 11, 20)
    item = Item(1, "CERV FICTICIA LN 330ML", "22030000", "0302101", "00", None, None, "5102")
    assert conferir_enquadramento_cest(item, catalogo_cest_oficial, emissao)["prova"]["grau"] == "comprovado_norma"
    retornavel = replace(item, cest="0302100")
    assert conferir_enquadramento_cest(retornavel, catalogo_cest_oficial, emissao)["prova"]["grau"] == "presumido"


def _item_cerveja_cest() -> Item:
    return Item(1, "CERV FICTICIA LN 330ML", "22030000", "0302100", "00", None, None, "5102")


def _alertas_diagnostico_cest(item: Item, catalogo: CatalogoCEST, diagnostico: dict) -> list[str]:
    registros = catalogo.buscar(item.ncm, item.cest)
    correspondencias = [r.rotulo for r in registros if item.ncm.startswith(r.prefixos)]
    return alertas_cest(item, registros, correspondencias, {}, diagnostico=diagnostico)


def test_outra_linha_por_palavras_gera_indicio_sem_substituir_cest(
    catalogo_cest_oficial: CatalogoCEST,
) -> None:
    """Uma embalagem específica sugere outro CEST, mas não prova irregularidade ou ST."""
    item = _item_cerveja_cest()
    d = conferir_enquadramento_cest(item, catalogo_cest_oficial, date(2026, 11, 20))
    assert d["estado"] == "a_verificar"
    assert d["declarado"] == "0302100" and d["candidato_descricao"] == "0302101"
    assert d["esperado"] is None and d["prova"]["grau"] == "presumido"
    assert d["estado_icms_st"] == "inconclusivo"
    [alerta] = _alertas_diagnostico_cest(item, catalogo_cest_oficial, d)
    assert codigo_de("Item 1: " + alerta) == "CEST_DESCRICAO_INDICIO"
    assert "0302100" in alerta and "0302101" in alerta


@pytest.mark.parametrize(("linha_semantica", "gera_indicio"), [
    ("0302101", True),
    ("0302100", False),
    ("0302103", False),
    (None, True),
])
def test_semantica_so_veta_indicio_de_outra_linha(
    catalogo_cest_oficial: CatalogoCEST, linha_semantica: str | None, gera_indicio: bool,
) -> None:
    """O sinal semântico consistente permite o alerta; outro código o veta."""
    from revisor_fiscal.semantica import Semantica, chave_texto

    item = _item_cerveja_cest()
    emissao = date(2026, 11, 20)
    linhas = [r for r in catalogo_cest_oficial.buscar(item.ncm, None) if r.vigencia_em(emissao) is True]
    vetores = {chave_texto(r.descricao): [1.0, 0.0] if linha_semantica in (r.cest, None) else [0.0, 1.0]
               for r in linhas}
    semantica = Semantica("teste", vetores, {item.descricao: [1.0, 0.05]})
    d = conferir_enquadramento_cest(item, catalogo_cest_oficial, emissao, semantica=semantica)
    assert d["prova"]["grau"] == "presumido"
    alertas = _alertas_diagnostico_cest(item, catalogo_cest_oficial, d)
    assert ("CEST_DESCRICAO_INDICIO" in [codigo_de(a) for a in alertas]) is gera_indicio
    assert (d.get("candidato_descricao") == "0302101") is gera_indicio


@pytest.mark.parametrize(("descricao", "declarado", "codigo_existente"), [
    ("CERV FICTICIA LN 330ML", "0302101", None),
    ("CERV FICTICIA GARRAFA 600ML", "0302100", None),
    ("CERV FICTICIA LN RETORNAVEL 330ML", "0302100", None),
    ("MERCADORIA FICTICIA", "0302100", None),
    ("CERV FICTICIA LN 330ML", "9999999", "CEST_SEM_CORRESPONDENCIA"),
    ("CERV FICTICIA LN 330ML", None, "CEST_OBRIGATORIO_AUSENTE"),
    ("Cerveja em garrafa de vidro descartável", "0302100", "CEST_SEM_CORRESPONDENCIA"),
])
def test_indicio_nao_duplica_checagens_nem_resolve_familias(
    catalogo_cest_oficial: CatalogoCEST, descricao: str, declarado: str | None, codigo_existente: str | None,
) -> None:
    """Preserva os fluxos anteriores: candidato igual, ambiguidade, omissão e divergência literal."""
    item = replace(_item_cerveja_cest(), descricao=descricao, cest=declarado)
    d = conferir_enquadramento_cest(item, catalogo_cest_oficial, date(2026, 11, 20))
    assert d.get("candidato_descricao") is None
    alertas = _alertas_diagnostico_cest(item, catalogo_cest_oficial, d)
    assert [codigo_de(a) for a in alertas] == ([codigo_existente] if codigo_existente else [])
    if descricao == "Cerveja em garrafa de vidro descartável":
        assert d["prova"]["grau"] == "refutado"


@pytest.mark.parametrize(("alteracoes", "emissao"), [
    ({}, date(2026, 12, 20)),
    ({"fonte_sha256": None}, date(2026, 11, 20)),
    ({"registros_fora_extracao": 1}, date(2026, 11, 20)),
])
def test_indicio_exige_cobertura_historica_atestada(
    catalogo_cest_oficial: CatalogoCEST, alteracoes: dict, emissao: date,
) -> None:
    """Vigência, procedência e cobertura são pré-condições, mesmo com descrição persuasiva."""
    catalogo = replace(catalogo_cest_oficial, **alteracoes)
    item = _item_cerveja_cest()
    d = conferir_enquadramento_cest(item, catalogo, emissao)
    assert d.get("candidato_descricao") is None
    assert not _alertas_diagnostico_cest(item, catalogo, d)


def test_revisao_gera_achado_estavel_de_indicio_por_descricao(
    catalogo_cest_oficial: CatalogoCEST,
) -> None:
    """O caminho completo do motor registra o indício como alerta, não como erro."""
    from revisor_fiscal.regras import classe_de

    nota = ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")
    item = replace(nota.itens[0], descricao="CERV FICTICIA LN 330ML", ncm="22030000", cest="0302100",
                   cfop="5102", cst="00", icms_st=None, icms_st_retido=None)
    nota = replace(nota, itens=(item,), emissao=date(2026, 11, 20))
    resultado = revisar(nota, Regime.LUCRO_REAL, Regime.LUCRO_REAL, demonstracao=False,
                        catalogo_cest=catalogo_cest_oficial)
    [achado] = [a for a in resultado.achados if a["codigo"] == "CEST_DESCRICAO_INDICIO"]
    assert achado["item"] == item.numero and achado["regra"] == "NCM_CEST"
    assert achado["severidade"] == "alerta"
    assert achado["mensagem"].startswith(f"Item {item.numero}: ")
    assert achado["fonte"] == FONTE_CEST
    assert classe_de(achado["codigo"], achado["severidade"]) == "indício de irregularidade jurídica"
    assert resultado.itens[0]["cest"] == "0302100"
    assert resultado.itens[0]["diagnostico_cest"]["esperado"] is None


@pytest.mark.parametrize(("ncm", "descricao"), [
    ("18063220", "CHOCOLATE FICTICIO 40% CACAU 80G"),
    ("18069000", "BARRA DE PROTEINA CACAU 45G"),
    ("18069000", "BARRA 25G"),
    ("18069000", "BARRA CHOCOLATE 40% CACAU 80G"),
    ("18069000", "CACAU FICTICIO 100G"),
    ("19049000", "CEREAL MATINAL 300G"),
    ("19049000", "BARRA PROTEICA 45G"),
    ("19049000", "BARRA DE CHOCOLATE 80G"),
    ("22029900", "BEBIDA LATA 350ML"),
    ("22029900", "CREME COM CACAU 180G"),
    ("22029900", "BEBIDA DE CACAU 200ML"),
])
def test_termo_generico_nao_prova_familia_cest(
    catalogo_cest_oficial: CatalogoCEST, ncm: str, descricao: str,
) -> None:
    """Ingrediente, embalagem ou parte de um nome composto não decide o CEST."""
    linhas = [r for r in catalogo_cest_oficial.buscar(ncm, None) if r.vigencia_em(date(2026, 11, 20)) is True]
    assert casar_descricao(descricao, linhas) == ("familia", [])


@pytest.mark.parametrize(("ncm", "descricao", "esperado"), [
    ("18069000", "CHOC FICTICIO 40% CACAU 80G", "1700400"),
    ("18069000", "BARRA DE CEREAIS COM CACAU 25G", "1704300"),
    ("18063220", "BARRA CEREAL CACAU 25G", "1704300"),
    ("19049000", "BARRA DE CEREAIS 20G", "1704200"),
    ("18069000", "OVO DE PASCOA CHOCOLATE 250G", "1700501"),
    ("18069000", "CAIXA BOMBOM CACAU 250G", "1700700"),
    ("22029900", "BEBIDA ENERGETICA LATA 250ML", "0301300"),
    ("22029900", "NECTAR UVA 200ML", "1711200"),
])
def test_identidade_especifica_preserva_casamento(
    catalogo_cest_oficial: CatalogoCEST, ncm: str, descricao: str, esperado: str,
) -> None:
    """O veto não retira casamentos com sinais específicos e explícitos."""
    linhas = [r for r in catalogo_cest_oficial.buscar(ncm, None) if r.vigencia_em(date(2026, 11, 20)) is True]
    assert casar_descricao(descricao, linhas) == ("unico", [esperado])


@pytest.mark.parametrize("declarado", ["1704300", "1700301", None])
def test_chocolate_generico_nao_passa_prova_nem_sugere_barra_de_cereais(
    catalogo_cest_oficial: CatalogoCEST, declarado: str | None,
) -> None:
    """O veto vale para promoção de prova, alerta de divergência e CEST omisso."""
    item = Item(1, "CHOCOLATE FICTICIO 40% CACAU 80G", "18063220", declarado, "00", None, None, "5102")
    d = conferir_enquadramento_cest(item, catalogo_cest_oficial, date(2026, 11, 20))
    assert d["estado"] == "cobertura_insuficiente"
    assert d["prova"]["grau"] == ("presumido" if declarado else "hipotese")
    assert d["esperado"] is None and d.get("candidato_descricao") is None
    codigos = [codigo_de(a) for a in _alertas_diagnostico_cest(item, catalogo_cest_oficial, d)]
    assert "CEST_DESCRICAO_INDICIO" not in codigos
    assert "CEST_OBRIGATORIO_AUSENTE" not in codigos
