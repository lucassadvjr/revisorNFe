"""tools/gabarito.py: planilha do contador e taxa de acerto do motor."""
import csv
import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from gabarito import avaliar, classificar_credito, gerar, main  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def pasta(tmp_path):
    destino = tmp_path / "notas"
    destino.mkdir()
    for nome in ("predbc_invertido.xml", "st_pauta_ibscbs.xml"):
        shutil.copy(FIXTURES / nome, destino / nome)
    return destino


@pytest.mark.parametrize("texto,esperado", [
    ("Crédito do ICMS destacado: R$ 1.120,50 (carga efetiva 12,00%).", ("sim", "1120.50")),
    ("Confirme o regime da loja. Crédito do ICMS destacado: R$ 18,11.", ("confirmar", "")),
    ("Crédito do Simples permitido: R$ 12,50 (1,25%).", ("sim", "12.50")),
    ("Sem crédito: mercadoria com ICMS-ST; a saída subsequente não tem débito próprio.", ("nao", "")),
    ("Ativo imobilizado com ICMS-ST: ...; confirme com o contador.", ("confirmar", "")),
    ("", ("nao", "")),
])
def test_classifica_credito(texto, esperado):
    assert classificar_credito(texto) == esperado


def test_gera_uma_linha_por_item_com_sugestao_do_motor(pasta):
    linhas = gerar(pasta, "revenda", "lucro_real")
    assert {l["arquivo"] for l in linhas} == {"predbc_invertido.xml", "st_pauta_ibscbs.xml"}
    primeira = next(l for l in linhas if l["arquivo"] == "predbc_invertido.xml")
    assert primeira["motor_cfop_entrada"] == "1.102" and primeira["motor_credito_icms"] == "sim"
    assert "PREDBC_INVERTIDO" in primeira["motor_pendencias"] and len(primeira["sha256_xml"]) == 64
    assert all(l["contador_cfop_entrada"] == "" for l in linhas)
    with pytest.raises(ValueError, match="Finalidade"):
        gerar(pasta, "x", "lucro_real")


def test_avalia_taxa_de_acerto_e_discordancias(pasta):
    linhas = gerar(pasta, "revenda", "lucro_real")
    for indice, linha in enumerate(linhas):
        linha["contador_cfop_entrada"] = linha["motor_cfop_entrada"].replace(".", "") if indice else "1.403"
        linha["contador_credito_icms"] = linha["motor_credito_icms"]
        linha["contador_divergencia"] = "sim" if linha["motor_pendencias"] else "não"
    linhas[0]["contador_observacao"] = "alho com ST na loja"
    relatorio = avaliar(linhas, pasta)
    cfop = relatorio["criterios"]["cfop_entrada"]
    assert cfop["avaliados"] == len(linhas) and cfop["acertos"] == len(linhas) - 1
    assert relatorio["criterios"]["credito_icms"]["taxa"] == 1.0
    assert relatorio["criterios"]["divergencia"]["taxa"] == 1.0
    assert relatorio["criterios"]["credito_valor"]["avaliados"] == 0 and relatorio["criterios"]["credito_valor"]["taxa"] is None
    assert relatorio["discordancias"] == [{"arquivo": linhas[0]["arquivo"], "item": int(linhas[0]["item"]),
                                           "descricao": linhas[0]["descricao"], "criterio": "cfop_entrada",
                                           "motor": "1.102", "contador": "1.403", "observacao": "alho com ST na loja"}]


def test_xml_alterado_e_recusado(pasta):
    linhas = gerar(pasta, "revenda", "lucro_real")
    alvo = pasta / linhas[0]["arquivo"]
    alvo.write_text(alvo.read_text(encoding="utf-8").replace("</infNFe>", "<!-- x --></infNFe>"), encoding="utf-8")
    relatorio = avaliar([{**l, "contador_cfop_entrada": "1.102"} for l in linhas], pasta)
    assert relatorio["recusadas"] and all("alterado" in r for r in relatorio["recusadas"])


def test_linha_de_comando_gera_e_avalia(pasta, tmp_path, capsys):
    saida = tmp_path / "gabarito.csv"
    assert main(["gerar", "--xml-dir", str(pasta), "--finalidade", "revenda", "--regime-destinatario", "lucro_real",
                 "--saida", str(saida)]) == 0
    assert main(["gerar", "--xml-dir", str(pasta), "--finalidade", "revenda", "--regime-destinatario", "lucro_real",
                 "--saida", str(saida)]) == 2  # não sobrescreve o preenchimento
    linhas = list(csv.DictReader(saida.open(encoding="utf-8-sig"), delimiter=";"))
    for linha in linhas:
        linha["contador_credito_icms"] = linha["motor_credito_icms"]
    with saida.open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=list(linhas[0]), delimiter=";")
        escritor.writeheader()
        escritor.writerows(linhas)
    capsys.readouterr()
    relatorio = tmp_path / "relatorio.json"
    assert main(["avaliar", "--gabarito", str(saida), "--xml-dir", str(pasta), "--relatorio", str(relatorio)]) == 0
    assert json.loads(relatorio.read_text(encoding="utf-8"))["criterios"]["credito_icms"]["taxa"] == 1.0
