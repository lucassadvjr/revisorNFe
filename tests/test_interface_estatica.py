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


def test_tabela_code128_do_danfe_e_consistente():
    """Cada padrão do Code 128 soma 11 módulos (a parada soma 13) e nenhum se repete.
    O código de barras da chave foi conferido, fora do repositório, contra o reportlab (304 chaves)."""
    js = (WEB / "js" / "danfe.js").read_text(encoding="utf-8")
    tabela = re.search(r"PADROES_CODE128 = \[(.*?)\];", js, re.S).group(1)
    padroes = re.findall(r'"(\d+)"', tabela)
    assert len(padroes) == 107 and len(set(padroes)) == 107
    assert all(sum(map(int, p)) == 11 for p in padroes[:106])
    assert sum(map(int, padroes[106])) == 13
    assert padroes[103:106] == ["211412", "211214", "211232"], "inícios A, B e C"


def test_danfe_nao_usa_innerhtml():
    """Dado do XML só entra no documento por textContent."""
    for nome in ("danfe.js", "efeitos.js"):
        codigo = (WEB / "js" / nome).read_text(encoding="utf-8")
        assert not re.search(r"\.(?:inner|outer)HTML\s*=|insertAdjacentHTML|document\.write", codigo)


def test_scripts_sao_modulos_es_com_um_unico_ponto_de_entrada():
    """Sem escopo global compartilhado: index.html carrega só main.js, e main.js inicia cada módulo."""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert re.findall(r"<script\b[^>]*>", html) == ['<script type="module" src="/js/main.js">']
    main = (WEB / "js" / "main.js").read_text(encoding="utf-8")
    modulos = {p.stem for p in (WEB / "js").glob("*.js")} - {"main"}
    for nome in modulos:
        assert f'from "./{nome}.js"' in main, nome
        codigo = (WEB / "js" / f"{nome}.js").read_text(encoding="utf-8")
        assert "export function iniciar()" in codigo, nome
