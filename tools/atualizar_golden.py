"""Gera o retrato do motor nas fixtures: códigos por item, coberturas e cargas.

Uso: python tools/atualizar_golden.py [--verificar]. Sem argumento, regrava
tests/golden/fixtures.json; rode somente quando a mudança de comportamento for intencional
e revise o diff. O teste tests/test_golden.py compara com o arquivo versionado.
"""
import json
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from revisor_fiscal.cadastro import Contexto  # noqa: E402
from revisor_fiscal.cbenef import carregar_edicoes  # noqa: E402
from revisor_fiscal.cest import CatalogoCEST  # noqa: E402
from revisor_fiscal.entrada import orientar_entrada  # noqa: E402
from revisor_fiscal.models import Regime  # noqa: E402
from revisor_fiscal.parser import ler_nfe  # noqa: E402
from revisor_fiscal.regras import classificar, separar_item  # noqa: E402
from revisor_fiscal.reviewer import revisar  # noqa: E402

DESTINO = RAIZ / "tests" / "golden" / "fixtures.json"
CONTEXTOS = {"sem": Contexto(), "atacadista": Contexto("4639701", "atacadista"), "varejista": Contexto("4721102", "varejista")}
DESTINATARIOS = (Regime.A_CONFIRMAR, Regime.LUCRO_REAL, Regime.SIMPLES_NACIONAL)


def retrato() -> dict:
    """Resume cada combinação em dados estáveis frente a mudanças de redação."""
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json", 3650)
    edicoes = carregar_edicoes(RAIZ / "cbenef-sp-20260901.json")
    saida = {}
    for caminho in sorted((RAIZ / "tests" / "fixtures").rglob("*.xml")) + [RAIZ / "exemplo.xml"]:
        nota = ler_nfe(caminho)
        if not nota.em_escopo:
            continue
        emitente = nota.regime_emitente_xml() if nota.crt else Regime.LUCRO_REAL
        for nome, contexto in CONTEXTOS.items():
            for destinatario in DESTINATARIOS:
                r = revisar(nota, emitente, destinatario, demonstracao=False, catalogo_cest=catalogo,
                            edicoes_cbenef=edicoes, contexto=contexto, hoje=date(2026, 11, 30))
                achados = sorted(
                    [separar_item(m)[0] or 0, classificar(m)[0], severidade]
                    for severidade, mensagens in (("erro", r.erros), ("alerta", r.alertas), ("cobertura", r.avisos_cobertura))
                    for m in mensagens)
                dados = {"status": r.status, "regime_destinatario": destinatario.value, "finalidade_compra": "revenda",
                         "uf_emitente": nota.uf_emitente, "uf_destinatario": nota.uf_destinatario, "itens": r.itens}
                entrada = orientar_entrada(dados) or {}
                saida[f"{caminho.relative_to(RAIZ).as_posix()}|{nome}|{destinatario.value}"] = {
                    "achados": achados,
                    "art39_compativeis": r.itens_art39_compativeis,
                    "itens": {str(i["numero"]): {"cobertura": i.get("cobertura"), "carga_efetiva": i.get("carga_efetiva_xml"),
                                                  "carga_nominal": i.get("carga_nominal_xml")} for i in r.itens},
                    "cfop_entrada": [e["cfop_entrada"] for e in entrada.get("itens", [])],
                }
    return saida


if __name__ == "__main__":
    atual = retrato()
    if "--verificar" in sys.argv:
        esperado = json.loads(DESTINO.read_text(encoding="utf-8"))
        diferentes = sorted(k for k in esperado.keys() | atual.keys() if esperado.get(k) != atual.get(k))
        print("\n".join(diferentes) or "sem diferenças")
        raise SystemExit(1 if diferentes else 0)
    DESTINO.write_text(json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(atual)} combinações gravadas em {DESTINO.relative_to(RAIZ)}")
