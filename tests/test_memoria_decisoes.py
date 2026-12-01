import pytest

from revisor_fiscal.historico import Historico
from revisor_fiscal.regras import REGRAS, Regra


def _resultado(alerta):
    return {
        "cnpj_emitente": "12345678000195",
        "modo_analise": "real",
        "itens": [{"numero": 1, "ncm": "07108000", "cfop": "5102", "cst": "20",
                   "csosn": None, "cbenef": "SP020390"}],
        "alertas": [alerta],
    }


def test_memoria_propõe_decisao_com_origem_sem_aplicar_sozinha(tmp_path):
    historico = Historico(tmp_path / "historico.sqlite3")
    original = "Item 1: cBenef ausente para CST 20."
    id_original = historico.salvar(_resultado(original), "2026-11-01", "SP")
    historico.conferir(id_original, [original], True, "correto", "Documento confirmou a aplicação.")

    atual = "Item 1: cBenef ausente para CST 20 na emissão atual."
    id_atual = historico.salvar(_resultado(atual), "2026-11-15", "SP")
    recuperada = historico.obter(id_atual)

    assert recuperada.get("alertas_confirmados", []) == []
    sugestao, = recuperada["sugestoes_memoria"]
    assert sugestao["alerta"] == atual
    assert sugestao["decisao"] == "correto"
    assert sugestao["resposta"] == "Documento confirmou a aplicação."
    assert sugestao["origem"]["revisao"] == id_original
    assert sugestao["origem"]["item"] == 1
    assert sugestao["criada_em"]


def test_memoria_nao_propõe_se_a_versao_da_regra_mudar(tmp_path, monkeypatch):
    historico = Historico(tmp_path / "historico.sqlite3")
    alerta = "Item 1: cBenef ausente para CST 20."
    origem = historico.salvar(_resultado(alerta), "2026-11-01", "SP")
    historico.conferir(origem, [alerta], True, "divergente")
    atual = historico.salvar(_resultado(alerta), "2026-11-15", "SP")

    regra_antiga = REGRAS["CBENEF"]
    monkeypatch.setitem(REGRAS, "CBENEF", Regra(
        regra_antiga.id, regra_antiga.descricao + " alterada", regra_antiga.fonte,
        regra_antiga.vigencia, regra_antiga.limites, regra_antiga.pendente))

    assert historico.obter(atual).get("sugestoes_memoria", []) == []


def test_memoria_nao_cria_sugestao_sem_cnpj_valido(tmp_path):
    historico = Historico(tmp_path / "historico.sqlite3")
    alerta = "Item 1: cBenef ausente para CST 20."
    dados = _resultado(alerta)
    dados["cnpj_emitente"] = "123"
    origem = historico.salvar(dados, "2026-11-01", "SP")
    historico.conferir(origem, [alerta], True, "correto")

    atual = historico.salvar(_resultado(alerta), "2026-11-15", "SP")

    assert historico.obter(atual).get("sugestoes_memoria", []) == []


@pytest.mark.parametrize(("campo", "valor"), [
    ("cnpj_emitente", "11444777000161"),
    ("ncm", "07108001"),
    ("cfop", "6102"),
    ("cst", "00"),
    ("csosn", "102"),
    ("cbenef", "SP010360"),
    ("cest", "1700100"),
    ("aliquota", "12.00"),
    ("reducao", "38.89"),
    ("origem", "1"),
    ("regime_destinatario", "simples_nacional"),
    ("tabela_cbenef", {"versao": "outra"}),
])
def test_memoria_exige_combinacao_fiscal_exata(tmp_path, campo, valor):
    historico = Historico(tmp_path / "historico.sqlite3")
    alerta = "Item 1: cBenef ausente para CST 20."
    origem = historico.salvar(_resultado(alerta), "2026-11-01", "SP")
    historico.conferir(origem, [alerta], True, "correto")
    atual = _resultado(alerta)
    if campo in {"cnpj_emitente", "regime_destinatario", "tabela_cbenef"}:
        atual[campo] = valor
    else:
        atual["itens"][0][campo] = valor
    revisao = historico.salvar(atual, "2026-11-15", "SP")

    assert historico.obter(revisao).get("sugestoes_memoria", []) == []


def test_memoria_vale_para_o_mesmo_produto_com_outra_quantidade(tmp_path):
    historico = Historico(tmp_path / "historico.sqlite3")
    alerta = "Item 1: Hipótese SP020390, art. 39, inciso IV (carga de 12%)."

    def resultado(quantidade, valor):
        dados = _resultado(alerta)
        dados["itens"][0] |= {"q_com": quantidade, "v_prod": valor, "base_icms": valor, "descricao": f"FIGO {quantidade}"}
        return dados

    origem = historico.salvar(resultado("1", "100.00"), "2026-11-01", "SP")
    historico.conferir(origem, [alerta], True, "correto", "Ficha confere com o inciso.")
    atual = historico.salvar(resultado("50", "5000.00"), "2026-11-15", "SP")
    sugestao, = historico.obter(atual)["sugestoes_memoria"]
    assert sugestao["decisao"] == "correto"


def test_divergencia_aritmetica_nao_vira_sugestao_em_outra_nota(tmp_path):
    historico = Historico(tmp_path / "historico.sqlite3")
    alerta = "Item 1: vBC R$ 1.00 difere da base integral reduzida R$ 2.00 (diferença R$ -1.00, tolerância R$ 0.01)."
    origem = historico.salvar(_resultado(alerta), "2026-11-01", "SP")
    historico.conferir(origem, [alerta], True, "correto", "")
    atual = historico.salvar(_resultado(alerta), "2026-11-15", "SP")
    assert historico.obter(atual).get("sugestoes_memoria", []) == []


def test_lista_recente_mostra_nf_emitente_e_pendencias(tmp_path):
    historico = Historico(tmp_path / "historico.sqlite3")
    alerta = "Item 1: cBenef ausente para CST 20."
    dados = _resultado(alerta) | {"documento": {"numero": "8973"}, "operacao": {"emitente": "FORNECEDOR"},
                                   "erros": ["Item 1: x"]}
    identificador = historico.salvar(dados, "2026-11-01", "SP")
    registro, = historico.recentes()
    assert (registro["numero"], registro["emitente"], registro["erros"], registro["pendentes"]) == ("8973", "FORNECEDOR", 1, 1)
    historico.conferir(identificador, [alerta], True, "correto")
    assert historico.recentes()[0]["pendentes"] == 0
