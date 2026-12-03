"""Garantias da interface estática: todo arquivo servido existe e o CSS não aponta para fora do painel."""
import re
from pathlib import Path

import painel

WEB = Path(painel.RAIZ) / "web"


def test_todo_arquivo_servido_existe():
    for rota, (nome, _tipo) in painel.ARQUIVOS.items():
        assert (WEB / nome).is_file(), f"{rota} aponta para web/{nome}, que não existe"


def test_fontes_sao_locais_e_tem_licenca():
    css = (WEB / "estilo.css").read_text(encoding="utf-8")
    urls = re.findall(r"url\(([^)]+)\)", css)
    assert urls, "o CSS deveria declarar as fontes autohospedadas"
    for url in urls:
        url = url.strip("\"'")
        assert url.startswith("/fontes/"), f"recurso externo ou fora de /fontes no CSS: {url}"
        assert url in painel.ARQUIVOS, f"{url} não está registrado em painel.ARQUIVOS"
    assert "SIL OPEN FONT LICENSE" in (WEB / "fontes" / "LICENCAS.txt").read_text(encoding="utf-8")


def test_html_nao_carrega_recurso_externo():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"(?:src|href)=[\"']https?://(?!ajuda\.bluesoft|www\.fazenda\.sp)", html)
