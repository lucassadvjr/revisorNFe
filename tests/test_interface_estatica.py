"""Garantias da interface estática: todo arquivo servido existe e o CSS não aponta para fora do painel."""
import re
from pathlib import Path

import painel

WEB = Path(painel.RAIZ) / "web"


def test_todo_arquivo_servido_existe():
    for rota, (nome, _tipo) in painel.ARQUIVOS.items():
        assert (WEB / nome).is_file(), f"{rota} aponta para web/{nome}, que não existe"


def test_html_nao_carrega_recurso_externo():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert not re.search(r'''\bsrc\s*=\s*["']https?://''', html, re.IGNORECASE)
    assert not re.search(r'''<link\b[^>]*\bhref\s*=\s*["']https?://''', html, re.IGNORECASE)
