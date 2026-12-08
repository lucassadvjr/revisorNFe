"""XMLs mutados não derrubam a revisão: ou o parser recusa com XMLInvalido, ou a revisão termina,
toda mensagem tem código estável e a memória de cálculo e a orientação de entrada são montadas."""
import re
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from revisor_fiscal.cbenef import carregar_edicoes
from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import XMLInvalido, ler_nfe
from revisor_fiscal.regras import NAO_CLASSIFICADO, classificar
from revisor_fiscal.reviewer import revisar

RAIZ = Path(__file__).resolve().parents[1]
FIXTURES = [Path(__file__).parent / "fixtures" / nome for nome in ("predbc_invertido.xml", "st_pauta_ibscbs.xml")]
EDICOES = carregar_edicoes(RAIZ / "cbenef-sp-20260901.json")
TAGS = ("vProd", "vBC", "pICMS", "vICMS", "pRedBC", "qCom", "vUnCom", "qTrib", "uTrib", "vBCST", "pICMSST",
        "vICMSST", "modBCST", "vOutro", "vIPI", "vNF", "orig", "CST", "CFOP", "NCM", "CEST", "cBenef", "indTot",
        "pFCPST", "vFCPST", "pCBS", "vCBS", "pIBSUF", "indFinal", "finNFe", "dhEmi", "CRT", "xPed",
        "pPIS", "vPIS", "pCOFINS", "vCOFINS", "pIPI", "vIPI")
VALORES = ("", "-1.00", "abc", "1e5", "99999999999999.99", "0", "NaN", " 12.00 ", "0.0000001")


def _casos():
    for fixture in FIXTURES:
        texto = fixture.read_text(encoding="utf-8")
        for tag in TAGS:
            if f"<{tag}>" not in texto:
                continue
            yield pytest.param(fixture, tag, None, id=f"{fixture.stem}-{tag}-removido")
            for valor in VALORES:
                yield pytest.param(fixture, tag, valor, id=f"{fixture.stem}-{tag}-{valor!r}")


@pytest.mark.parametrize("fixture,tag,valor", list(_casos()))
def test_xml_mutado_nao_derruba_a_revisao(fixture, tag, valor):
    texto = fixture.read_text(encoding="utf-8")
    padrao = re.compile(rf"<{tag}>[^<]*</{tag}>")
    texto = padrao.sub("" if valor is None else f"<{tag}>{valor}</{tag}>", texto, count=1)
    try:
        nota = ler_nfe(BytesIO(texto.encode("utf-8")))
    except XMLInvalido:
        return
    if not nota.em_escopo:
        return
    try:
        emitente = nota.regime_emitente_xml()
    except ValueError:
        emitente = Regime.LUCRO_REAL
    try:
        resultado = revisar(nota, emitente, Regime.LUCRO_REAL, demonstracao=False, edicoes_cbenef=EDICOES,
                            hoje=date(2026, 11, 30))
    except ValueError as exc:  # recusa explícita e com mensagem, nunca exceção genérica
        assert str(exc)
        return
    mensagens = resultado.erros + resultado.alertas + resultado.avisos_cobertura
    assert [m for m in mensagens if classificar(m)[0] == NAO_CLASSIFICADO] == []
    assert resultado.memoria_calculo is not None
    orientar_entrada({"status": "revisada", "uf_emitente": nota.uf_emitente, "uf_destinatario": "SP",
                      "regime_destinatario": "lucro_real", "finalidade_compra": "revenda", "itens": resultado.itens})
