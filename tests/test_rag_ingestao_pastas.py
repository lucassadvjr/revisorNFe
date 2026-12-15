"""CLI de ingestão aceita várias pastas do corpus (RICMS, portarias, protocolos) numa só versão."""
from pathlib import Path

from revisor_fiscal.rag import ingestao

RAIZ = Path(__file__).resolve().parents[1]


def test_validar_soma_as_pastas(capsys):
    pastas = [str(RAIZ / "corpus" / p) for p in ("ricms-sp", "portarias-sp", "protocolos-icms")]
    assert ingestao.main(["--pasta", *pastas, "--versao", "1", "--validar"]) == 0
    total = sum(len(ingestao.ler_corpus(Path(p))) for p in pastas)
    assert f"{total} trechos válidos." in capsys.readouterr().out


def test_codigos_nao_se_repetem_entre_pastas():
    pastas = [RAIZ / "corpus" / p for p in ("ricms-sp", "portarias-sp", "protocolos-icms")]
    codigos = [t.codigo for p in pastas for t in ingestao.ler_corpus(p)]
    assert len(codigos) == len(set(codigos))
