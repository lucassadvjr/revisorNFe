"""Nota grande (1.000 itens): revisão, gravação e busca de casos semelhantes em tempo de uso."""
import re
import time
from dataclasses import asdict
from datetime import date
from io import BytesIO
from pathlib import Path

from revisor_fiscal.historico import Historico
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

FIXTURE = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"
LIMITE_SEGUNDOS = 15  # folgado para máquinas lentas; medido em ~1 s


def test_nota_com_mil_itens(tmp_path):
    texto = FIXTURE.read_text(encoding="utf-8")
    dets = re.findall(r'<det nItem="\d+">.*?</det>', texto, re.S)
    muitos = "".join(re.sub(r'nItem="\d+"', f'nItem="{n}"', dets[n % 2]) for n in range(1, 1001))
    nota = ler_nfe(BytesIO(texto.replace(dets[0] + "\n" + dets[1], muitos).encode()))
    inicio = time.perf_counter()
    historico = Historico(tmp_path / "h.sqlite3")
    for hash_xml in ("a", "b"):
        resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
        dados = asdict(resultado) | {"cnpj_emitente": nota.cnpj_emitente, "modo_analise": "real", "hash_xml": hash_xml}
        identificador = historico.salvar(dados, "2026-11-28", "SP", nota=nota)
    casos = historico.semelhantes(nota, Regime.NORMAL, Regime.LUCRO_REAL, "c", modo_analise="real")
    historico.obter(identificador)
    assert len(resultado.itens) == 1000 and len(casos) == 3000
    assert time.perf_counter() - inicio < LIMITE_SEGUNDOS
