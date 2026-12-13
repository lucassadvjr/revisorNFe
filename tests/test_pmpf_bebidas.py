"""Pauta de bebidas frias (Portaria SRE 27/2026) contra a nota real da Ambev de 11/12/2026.

Linhas conferidas em 12/12/2026 no portal da SEFAZ-SP: Anexo I, Tabela 2 AMBEV, itens 2.19, 2.21 e 2.34;
Anexo III, Tabela 1 AMBEV, itens 1.125 e 1.165.
"""
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
NOTA = RAIZ / "tests" / "notas" / "ambev-bebidas-frias-2026-12.xml"


def _revisar(xml: Path) -> dict:
    saida = subprocess.run([sys.executable, str(RAIZ / "main.py"), "--real", "--xml", str(xml)],
                           capture_output=True, text=True, check=True).stdout
    return json.loads(saida)


def test_bases_de_st_da_nota_ambev_conferem_com_a_pauta():
    itens = {i["numero"]: i["conferencia_pmpf"] for i in _revisar(NOTA)["itens"]}
    esperado = {1: ("1.165", "1024.20"), 2: ("2.19", "851.04"), 3: ("2.21", "490.20"),
                4: ("1.125", "546.40"), 5: ("2.34", "655.20")}
    for numero, (linha, base) in esperado.items():
        pmpf = itens[numero]
        assert pmpf["estado"] == "verificado", (numero, pmpf.get("motivo"))
        assert pmpf["linha"] == linha and pmpf["base_referencia"] == base and pmpf["diferenca"] == "0.00"


def test_base_alterada_vira_divergencia(tmp_path):
    xml = NOTA.read_text(encoding="utf-8").replace("<vBCST>851.04</vBCST>", "<vBCST>800.00</vBCST>")
    arquivo = tmp_path / "alterada.xml"
    arquivo.write_text(xml, encoding="utf-8")
    pmpf = _revisar(arquivo)["itens"][1]["conferencia_pmpf"]
    assert pmpf["estado"] == "divergente" and pmpf["diferenca"] == "-51.04"


def test_variante_zero_ou_outra_marca_nao_usa_a_linha(tmp_path):
    xml = NOTA.read_text(encoding="utf-8").replace("GUARANA CHP ANTARCTICA PET 600ML", "GUARANA ANTARCTICA ZERO PET 600ML")
    arquivo = tmp_path / "zero.xml"
    arquivo.write_text(xml, encoding="utf-8")
    pmpf = _revisar(arquivo)["itens"][1]["conferencia_pmpf"]
    assert pmpf["estado"] == "inconclusivo" and "única linha" in pmpf["motivo"]


def test_linha_da_pauta_confirma_o_cest_declarado():
    # A linha da Portaria SRE 27/2026 traz o CEST do produto: evidência oficial do código, não só da base.
    resultado = _revisar(NOTA)
    for item in resultado["itens"]:
        cest = item["diagnostico_cest"]
        assert cest["estado"] == "validado", item["numero"]
        assert "Portaria SRE 27/2026" in cest["resumo"] and item["conferencia_pmpf"]["linha"] in cest["resumo"]
    assert not any(l["campo"] == "diagnostico_cest" for l in resultado["conclusao"]["lacunas"])


def test_cest_divergente_da_linha_nao_e_confirmado(tmp_path):
    xml = NOTA.read_text(encoding="utf-8").replace("<CEST>0301001</CEST>", "<CEST>0301000</CEST>", 1)
    arquivo = tmp_path / "cest.xml"
    arquivo.write_text(xml, encoding="utf-8")
    item = _revisar(arquivo)["itens"][1]
    assert item["diagnostico_cest"]["estado"] != "validado"
