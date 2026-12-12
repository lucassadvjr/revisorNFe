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


def test_todo_token_css_usado_esta_definido():
    """Folhas que dependem de tokens de outra branch quebram em silêncio: var() indefinida vira valor inicial."""
    import re
    web = Path(__file__).resolve().parents[1] / "web"
    textos = {p: p.read_text(encoding="utf-8") for p in web.rglob("*.css")}
    definidos = {m for t in textos.values() for m in re.findall(r"(--[a-z0-9-]+)\s*:", t)}
    js = " ".join(p.read_text(encoding="utf-8") for p in web.rglob("*.js"))
    definidos |= set(re.findall(r"setProperty\(\s*[\"'](--[a-z0-9-]+)", js))
    faltando = {f"{p.relative_to(web)}: {v}" for p, t in textos.items()
                for v in re.findall(r"var\((--[a-z0-9-]+)\s*\)", t) if v not in definidos}
    assert not faltando, sorted(faltando)
