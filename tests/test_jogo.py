"""Easter egg privado: KOF '98 pelo EmulatorJS com arquivos do usuário em jogo/."""
import json
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

import painel
from painel import ConfiguracaoIA, PainelHTTP, estado_jogo


@pytest.fixture(autouse=True)
def _emulador_local(monkeypatch):
    """Os testes de pasta usam o emulador local; o modo CDN tem teste próprio."""
    monkeypatch.setenv("REVISOR_EMULADOR_LOCAL", "1")


def test_cdn_por_padrao_dispensa_emulador_no_pacote(tmp_path, monkeypatch):
    monkeypatch.delenv("REVISOR_EMULADOR_LOCAL")
    (tmp_path / "sf2.zip").write_bytes(b"PK")
    estado = estado_jogo(tmp_path)
    assert estado["disponivel"] and estado["dados"] == painel.CDN_EMULADOR and estado["faltando"] == []
    assert "https://cdn.emulatorjs.org" in painel.CSP_JOGO


def _montar(pasta, *, nucleo=True, bios=True, rom=True):
    dados = pasta / "EmulatorJS-main" / "data"
    (dados / "cores").mkdir(parents=True)
    (dados / "loader.js").write_text("// loader")
    if nucleo:
        (dados / "cores" / "fbneo-wasm.data").write_bytes(b"x")
    if bios:
        (pasta / "neogeo.zip").write_bytes(b"PK")
    if rom:
        (pasta / "kof98.zip").write_bytes(b"PK" * 10)


def test_estado_lista_o_que_falta(tmp_path):
    assert estado_jogo(tmp_path)["faltando"][0].startswith("EmulatorJS")
    _montar(tmp_path, nucleo=False, bios=False)
    estado = estado_jogo(tmp_path)
    assert any("FBNeo" in f for f in estado["faltando"]) and estado["jogos"][0]["faltando"] == ["neogeo.zip"]


def test_estado_completo(tmp_path):
    _montar(tmp_path)
    (tmp_path / "EmulatorJS-main.zip").write_bytes(b"PK")
    estado = estado_jogo(tmp_path)
    assert estado["disponivel"] and estado["dados"] == "EmulatorJS-main/data/"
    assert [j["id"] for j in estado["jogos"]] == ["kof98"]


def test_dois_jogos_bios_so_para_neo_geo(tmp_path):
    _montar(tmp_path, bios=False)
    (tmp_path / "sf2.zip").write_bytes(b"PK")
    estado = estado_jogo(tmp_path)
    jogos = {j["id"]: j for j in estado["jogos"]}
    assert jogos["kof98"]["faltando"] == ["neogeo.zip"] and jogos["kof98"]["bios"] == "neogeo.zip"
    assert jogos["sf2"]["faltando"] == [] and jogos["sf2"]["bios"] == ""
    assert jogos["sf2"]["titulo"] == "Street Fighter II"
    assert estado["disponivel"] is True  # sf2 já roda sem a BIOS


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    _montar(tmp_path)
    (tmp_path.parent / "segredo.txt").write_text("não pode sair")
    monkeypatch.setattr(painel, "PASTA_JOGO", tmp_path)
    handler = partial(PainelHTTP, historico=None, configuracao=ConfiguracaoIA(), demonstracao=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as srv:
        Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        conexao = HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
        yield conexao
        conexao.close()
        srv.shutdown()


def _get(cliente, rota):
    cliente.request("GET", rota)
    resposta = cliente.getresponse()
    return resposta, resposta.read()


def test_serve_arquivos_e_bloqueia_saida_da_pasta(cliente):
    resposta, corpo = _get(cliente, "/jogo/arquivos/kof98.zip")
    assert resposta.status == 200 and corpo == b"PK" * 10 and resposta.headers["Content-Type"] == "application/zip"
    for rota in ("/jogo/arquivos/../segredo.txt", "/jogo/arquivos/%2e%2e/segredo.txt", "/jogo/arquivos/nada.zip"):
        assert _get(cliente, rota)[0].status == 404, rota


def test_head_so_para_arquivos_do_jogo(cliente):
    cliente.request("HEAD", "/jogo/arquivos/kof98.zip")
    resposta = cliente.getresponse()
    assert resposta.status == 200 and resposta.headers["Content-Length"] == "20" and resposta.read() == b""
    cliente.request("HEAD", "/api/jogo")
    resposta = cliente.getresponse()
    resposta.read()
    assert resposta.status == 405


def test_politica_do_emulador_so_na_pagina_do_jogo(cliente):
    jogo, _ = _get(cliente, "/jogo")
    assert jogo.status == 200 and "'wasm-unsafe-eval'" in jogo.headers["Content-Security-Policy"]
    raiz, _ = _get(cliente, "/")
    assert "wasm-unsafe-eval" not in raiz.headers["Content-Security-Policy"]
    resposta, corpo = _get(cliente, "/api/jogo")
    assert json.loads(corpo)["disponivel"] is True


# --- Download do pacote privado pelo Google Drive -------------------------------------------------
import io
import zipfile

from revisor_fiscal import jogo_drive

AMBIENTE = {nome: "x" for nome in jogo_drive.VARIAVEIS} | {"REVISOR_DRIVE_JOGO_ID": "abc123"}


def _pacote(membros: dict[str, bytes]) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as arquivo:
        for nome, conteudo in membros.items():
            arquivo.writestr(nome, conteudo)
    return memoria.getvalue()


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_configurado_exige_todas_as_variaveis():
    assert jogo_drive.configurado(AMBIENTE)
    assert not jogo_drive.configurado(AMBIENTE | {"REVISOR_DRIVE_REFRESH_TOKEN": " "})


def test_baixa_extrai_e_ignora_caminhos_inseguros(tmp_path):
    pacote = _pacote({"kof98.zip": b"rom", "EmulatorJS-main/data/loader.js": b"//", "../fora.txt": b"x"})
    pedidos = []

    def abrir(pedido, timeout):
        pedidos.append(pedido)
        if pedido.full_url == jogo_drive.URL_TOKEN:
            return _Resposta(b'{"access_token": "tok"}')
        return _Resposta(pacote)

    destino = tmp_path / "jogo"
    jogo_drive.baixar(destino, AMBIENTE, abrir)
    assert (destino / "kof98.zip").read_bytes() == b"rom"
    assert (destino / "EmulatorJS-main" / "data" / "loader.js").is_file()
    assert not (tmp_path / "fora.txt").exists()
    assert jogo_drive.estado["situacao"] == "pronto" and "inseguro" in jogo_drive.estado["mensagem"]
    assert "abc123" in pedidos[1].full_url and pedidos[1].headers["Authorization"] == "Bearer tok"
    jogo_drive.estado.update(situacao="inativo", mensagem="")


def test_falha_no_drive_nao_derruba_e_nao_vaza_detalhes(tmp_path):
    def abrir(pedido, timeout):
        raise OSError("segredo-no-erro")

    jogo_drive.baixar(tmp_path / "jogo", AMBIENTE, abrir)
    assert jogo_drive.estado["situacao"] == "erro" and "segredo" not in jogo_drive.estado["mensagem"]
    jogo_drive.estado.update(situacao="inativo", mensagem="")


def test_conta_servico_assina_jwt_igual_ao_openssl_e_pede_token(tmp_path):
    """Gera uma chave descartável com OpenSSL; nenhuma chave fica no repositório."""
    import base64
    import shutil
    import subprocess

    if not shutil.which("openssl"):
        pytest.skip("OpenSSL indisponível")
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048",
                    "-out", tmp_path / "gerada.pem"], capture_output=True, check=True)
    pem = (tmp_path / "gerada.pem").read_text()
    conta = {"client_email": "jogo@projeto.iam.gserviceaccount.com", "private_key": pem}
    ambiente = {"REVISOR_DRIVE_JOGO_ID": "abc", "REVISOR_DRIVE_CONTA_SERVICO": json.dumps(conta)}
    assert jogo_drive.configurado(ambiente)

    jwt = jogo_drive.jwt_conta_servico(conta, agora=1_800_000_000)
    cabecalho, carga, assinatura = jwt.split(".")
    dados = json.loads(base64.urlsafe_b64decode(carga + "=="))
    assert dados["iss"] == conta["client_email"] and dados["scope"].endswith("drive.readonly")
    (tmp_path / "m").write_bytes(f"{cabecalho}.{carga}".encode())
    (tmp_path / "s").write_bytes(base64.urlsafe_b64decode(assinatura + "=="))
    (tmp_path / "k.pem").write_text(pem)
    pub = subprocess.run(["openssl", "rsa", "-in", tmp_path / "k.pem", "-pubout"], capture_output=True, check=True)
    (tmp_path / "p.pem").write_bytes(pub.stdout)
    verificacao = subprocess.run(["openssl", "dgst", "-sha256", "-verify", tmp_path / "p.pem", "-signature",
                                  tmp_path / "s", tmp_path / "m"], capture_output=True, text=True)
    assert "Verified OK" in verificacao.stdout

    corpos = []

    def abrir(pedido, timeout):
        corpos.append(pedido.data)
        return _Resposta(b'{"access_token": "tok"}')

    assert jogo_drive._token(ambiente, abrir) == "tok"
    assert b"jwt-bearer" in corpos[0]


def test_erro_http_informa_etapa_codigo_e_dica(tmp_path):
    from urllib.error import HTTPError

    def abrir(pedido, timeout):
        if pedido.full_url == jogo_drive.URL_TOKEN:
            return _Resposta(b'{"access_token": "tok"}')
        corpo = io.BytesIO(b'{"error": {"errors": [{"reason": "notFound"}], "code": 404}}')
        raise HTTPError(pedido.full_url, 404, "Not Found", {}, corpo)

    jogo_drive.baixar(tmp_path / "jogo", AMBIENTE, abrir)
    mensagem = jogo_drive.estado["mensagem"]
    assert "download do arquivo" in mensagem and "HTTP 404 (notFound)" in mensagem and "Compartilhe" in mensagem
    jogo_drive.estado.update(situacao="inativo", mensagem="")


def _abrir_com(pacote):
    def abrir(pedido, timeout):
        if pedido.full_url == jogo_drive.URL_TOKEN:
            return _Resposta(b'{"access_token": "tok"}')
        return _Resposta(pacote)
    return abrir


def test_zip_com_pasta_por_fora_e_aceito(tmp_path):
    pacote = _pacote({"jogo/kof98.zip": b"rom", "jogo/sf2.zip": b"rom", "jogo/EmulatorJS-main/data/loader.js": b"//"})
    destino = tmp_path / "jogo"
    jogo_drive.baixar(destino, AMBIENTE, _abrir_com(pacote))
    assert (destino / "kof98.zip").is_file() and (destino / "EmulatorJS-main" / "data" / "loader.js").is_file()
    assert [j["id"] for j in estado_jogo(destino)["jogos"]] == ["kof98", "sf2"]
    jogo_drive.estado.update(situacao="inativo", mensagem="")


def test_rar_recebe_mensagem_clara(tmp_path):
    jogo_drive.baixar(tmp_path / "jogo", AMBIENTE, _abrir_com(b"Rar!\x1a\x07\x01\x00resto"))
    assert jogo_drive.estado["situacao"] == "erro" and ".rar" in jogo_drive.estado["mensagem"]
    jogo_drive.estado.update(situacao="inativo", mensagem="")


@pytest.mark.parametrize("valor", [
    "18zyc0_QEYVENK160Drf96c0LB8zj4Cme",
    " https://drive.google.com/file/d/18zyc0_QEYVENK160Drf96c0LB8zj4Cme/view?usp=sharing ",
    "https://drive.google.com/open?id=18zyc0_QEYVENK160Drf96c0LB8zj4Cme",
    "'18zyc0_QEYVENK160Drf96c0LB8zj4Cme'",
])
def test_id_aceita_link_de_compartilhamento(valor):
    assert jogo_drive.id_arquivo(valor) == "18zyc0_QEYVENK160Drf96c0LB8zj4Cme"


def test_emulatorjs_compactado_dentro_do_pacote_e_extraido(tmp_path):
    emulador = _pacote({"EmulatorJS-main/data/loader.js": b"//", "EmulatorJS-main/data/cores/README.md": b""})
    pacote = _pacote({"EmulatorJS-main.zip": emulador, "sf2.zip": b"rom"})
    destino = tmp_path / "jogo"
    jogo_drive.baixar(destino, AMBIENTE, _abrir_com(pacote))
    estado = estado_jogo(destino)
    assert estado["dados"] == "EmulatorJS-main/data/" and any("FBNeo" in f for f in estado["faltando"])
    jogo_drive.estado.update(situacao="inativo", mensagem="")
