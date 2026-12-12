"""Referências fiscais de nota e item são avaliadas pela data da emissão."""

from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.referencias_declaradas import extrair_referencias, referencias_declaradas


def test_extrai_referencias_sem_reter_texto_livre() -> None:
    """Reconhece formato ordinal do XML e referências aos atos sem dados adicionais."""
    texto = "ART. 3O DO ANEXO II DO RICMS/00 SP. LEI NO 10.925/2004. IPI DECRETO 8.950/2016. Pedido 999424."
    assert set(extrair_referencias(texto)) == {
        "RICMS, art. 3, Anexo II", "Lei 10925/2004", "Decreto 8950/2016",
    }


@pytest.mark.parametrize(("emissao", "estado"), [
    (date(2022, 4, 30), "a_verificar"), (date(2022, 5, 1), "revogada"), (None, "a_verificar"),
])
def test_revogacao_respeita_emissao_e_origem(emissao: date | None, estado: str) -> None:
    """A revogação conhecida opera pela data da nota, inclusive no limite."""
    xml = (Path(__file__).resolve().parents[1] / "exemplo.xml").read_bytes()
    xml = xml.replace(b"</det>", b"<infAdProd>Decreto 8.950/2016</infAdProd></det>", 1)
    nota = replace(ler_nfe(BytesIO(xml)), emissao=emissao,
                   referencias_informacoes=("Lei 10925/2004",))
    dados = referencias_declaradas(nota, nota.itens[0])
    assert [(r["origem"], r["estado"]) for r in dados] == [("infCpl", "a_verificar"), ("infAdProd", estado)]
    assert "planalto.gov.br" in dados[1]["fonte"]
