import json
from pathlib import Path

from main import main


ROOT = Path(__file__).resolve().parents[1]
GABARITO = ROOT / "tests" / "gabaritos" / "gabarito-exemplo.json"


def test_gabarito_exemplo_valida_codigos_e_coberturas(capsys):
    gabarito = json.loads(GABARITO.read_text(encoding="utf-8"))
    assert len(gabarito["criterios"]) > 3
    assert all("codigo" in criterio for criterio in gabarito["criterios"] if criterio["campo"] in ("erro", "alerta"))

    codigo = main(["--xml", str(ROOT / "exemplo.xml"), "--real", "--gabarito", str(GABARITO)])
    resultado = json.loads(capsys.readouterr().out)

    assert codigo == 0
    assert resultado["homologacao"]["total"] == len(gabarito["criterios"])
    assert resultado["homologacao"]["divergencias"] == 0
