"""Baixa do Google Drive o pacote privado do easter egg (EmulatorJS, núcleo, ROMs e BIOS do usuário).

Uso privado: o pacote é um único `.zip` numa pasta privada do Drive do próprio usuário, lido com um
token OAuth (refresh token) guardado em variáveis de ambiente. Nada disso vai para o repositório.

Variáveis:
- REVISOR_DRIVE_JOGO_ID: ID do arquivo `.zip` no Drive (o trecho entre /d/ e /view do link).
- Credencial, uma das duas:
  * REVISOR_DRIVE_CONTA_SERVICO: JSON da chave de uma conta de serviço do Google Cloud (recomendado). O arquivo
    no Drive é compartilhado só com o e-mail dessa conta; não exige tela de consentimento nem publicação.
  * REVISOR_DRIVE_CLIENT_ID, REVISOR_DRIVE_CLIENT_SECRET, REVISOR_DRIVE_REFRESH_TOKEN: OAuth com escopo
    drive.readonly (exige app publicado; em modo de teste o token expira em 7 dias).

Limites: sem disco persistente (plano gratuito do Render), o download se repete a cada início do serviço.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

URL_TOKEN = "https://oauth2.googleapis.com/token"
URL_ARQUIVO = "https://www.googleapis.com/drive/v3/files/{id}?alt=media&supportsAllDrives=true"
VARIAVEIS = ("REVISOR_DRIVE_JOGO_ID", "REVISOR_DRIVE_CLIENT_ID", "REVISOR_DRIVE_CLIENT_SECRET",
             "REVISOR_DRIVE_REFRESH_TOKEN")
VARIAVEIS_OAUTH = VARIAVEIS[1:]
ESCOPO = "https://www.googleapis.com/auth/drive.readonly"

estado: dict = {"situacao": "inativo", "mensagem": ""}


def configurado(ambiente: dict | None = None) -> bool:
    """Indica se todas as variáveis do Drive foram definidas."""
    ambiente = os.environ if ambiente is None else ambiente
    if not ambiente.get("REVISOR_DRIVE_JOGO_ID", "").strip():
        return False
    return bool(ambiente.get("REVISOR_DRIVE_CONTA_SERVICO", "").strip()) or all(
        ambiente.get(nome, "").strip() for nome in VARIAVEIS_OAUTH)


# --- RSA PKCS#1 v1.5 + SHA-256 só com a biblioteca padrão (para o JWT da conta de serviço) --------
def _der(dados: bytes, pos: int) -> tuple[int, int, int]:
    """Lê um cabeçalho DER: (tag, início do conteúdo, fim do conteúdo)."""
    tag, tamanho = dados[pos], dados[pos + 1]
    pos += 2
    if tamanho & 0x80:
        n = tamanho & 0x7F
        tamanho, pos = int.from_bytes(dados[pos:pos + n], "big"), pos + n
    return tag, pos, pos + tamanho


def _inteiros(dados: bytes, pos: int, fim: int) -> list[int]:
    valores = []
    while pos < fim:
        tag, ini, pos = _der(dados, pos)
        valores.append(int.from_bytes(dados[ini:pos], "big") if tag == 0x02 else -1)
    return valores


def chave_rsa(pem: str) -> tuple[int, int]:
    """(n, d) de uma chave privada PEM PKCS#8 ou PKCS#1, como a gerada pelo Google Cloud."""
    corpo = "".join(l for l in pem.strip().splitlines() if not l.startswith("-----"))
    der = base64.b64decode(corpo)
    _, ini, fim = _der(der, 0)
    if "BEGIN PRIVATE KEY" in pem:  # PKCS#8: SEQUENCE { versão, algoritmo, OCTET STRING { PKCS#1 } }
        _, _, pos = _der(der, ini)
        _, _, pos = _der(der, pos)
        _, ini_oct, _ = _der(der, pos)
        _, ini, fim = _der(der, ini_oct)
    valores = _inteiros(der, ini, fim)
    return valores[1], valores[3]


def assinar_rs256(mensagem: bytes, n: int, d: int) -> bytes:
    """Assinatura RSASSA-PKCS1-v1_5 com SHA-256."""
    k = (n.bit_length() + 7) // 8
    prefixo = bytes.fromhex("3031300d060960864801650304020105000420")
    t = prefixo + hashlib.sha256(mensagem).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return pow(int.from_bytes(em, "big"), d, n).to_bytes(k, "big")


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def jwt_conta_servico(conta: dict, agora: int | None = None) -> str:
    """JWT assinado para trocar por um access token (fluxo de conta de serviço)."""
    agora = int(time.time()) if agora is None else agora
    cabecalho = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    carga = _b64(json.dumps({"iss": conta["client_email"], "scope": ESCOPO,
                              "aud": conta.get("token_uri", URL_TOKEN), "iat": agora,
                              "exp": agora + 3600}).encode())
    n, d = chave_rsa(conta["private_key"])
    assinatura = assinar_rs256(f"{cabecalho}.{carga}".encode(), n, d)
    return f"{cabecalho}.{carga}.{_b64(assinatura)}"


def _token(ambiente: dict, abrir=urlopen) -> str:
    if conta := ambiente.get("REVISOR_DRIVE_CONTA_SERVICO", "").strip():
        corpo = urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                           "assertion": jwt_conta_servico(json.loads(conta))}).encode()
        with abrir(Request(URL_TOKEN, data=corpo, method="POST"), timeout=30) as resposta:
            return json.load(resposta)["access_token"]
    corpo = urlencode({"client_id": ambiente["REVISOR_DRIVE_CLIENT_ID"],
                       "client_secret": ambiente["REVISOR_DRIVE_CLIENT_SECRET"],
                       "refresh_token": ambiente["REVISOR_DRIVE_REFRESH_TOKEN"],
                       "grant_type": "refresh_token"}).encode()
    with abrir(Request(URL_TOKEN, data=corpo, method="POST"), timeout=30) as resposta:
        return json.load(resposta)["access_token"]


def extrair_seguro(pacote: Path, destino: Path) -> list[str]:
    """Extrai o zip sem permitir caminhos absolutos ou `..`; retorna os nomes recusados."""
    recusados = []
    raiz = destino.resolve()
    with zipfile.ZipFile(pacote) as arquivo:
        for membro in arquivo.infolist():
            partes = PurePosixPath(membro.filename.replace("\\", "/")).parts
            alvo = (raiz.joinpath(*partes)).resolve() if partes else raiz
            if membro.filename.startswith(("/", "\\")) or ".." in partes or not alvo.is_relative_to(raiz):
                recusados.append(membro.filename)
                continue
            if membro.is_dir():
                alvo.mkdir(parents=True, exist_ok=True)
                continue
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with arquivo.open(membro) as origem, alvo.open("wb") as saida:
                shutil.copyfileobj(origem, saida)
    return recusados


def id_arquivo(valor: str) -> str:
    """Aceita o ID puro ou o link de compartilhamento do Drive (/file/d/ID/... ou ?id=ID)."""
    valor = valor.strip().strip("'\"")
    achado = re.search(r"/d/([\w-]{10,})", valor) or re.search(r"[?&]id=([\w-]{10,})", valor)
    return achado[1] if achado else valor


def extrair_emulador(destino: Path) -> list[str]:
    """Se o EmulatorJS veio compactado (EmulatorJS*.zip) e não há data/loader.js extraído, extrai."""
    if any(destino.glob("*/data/loader.js")) or (destino / "data" / "loader.js").is_file():
        return []
    for pacote in sorted(destino.glob("[Ee]mulator[Jj][Ss]*.zip")):
        recusados = extrair_seguro(pacote, destino)
        if any(destino.glob("*/data/loader.js")) or (destino / "data" / "loader.js").is_file():
            return recusados
    return []


def _subir_pasta_unica(destino: Path) -> None:
    """Se o zip trouxe tudo dentro de uma única pasta (ex.: jogo/), move o conteúdo para a raiz."""
    itens = [i for i in destino.iterdir() if not i.name.startswith(".")]
    if len(itens) != 1 or not itens[0].is_dir() or (itens[0] / "data" / "loader.js").is_file():
        return
    unica = itens[0]
    for filho in list(unica.iterdir()):
        shutil.move(str(filho), destino / filho.name)
    unica.rmdir()


def baixar(destino: Path, ambiente: dict | None = None, abrir=urlopen) -> None:
    """Baixa o pacote do Drive e extrai em `destino`; atualiza `estado` em cada etapa."""
    ambiente = os.environ if ambiente is None else ambiente
    estado.update(situacao="baixando", mensagem="Baixando os jogos do Google Drive…")
    etapa = "autenticação"
    try:
        token = _token(ambiente, abrir)
        etapa = "download do arquivo"
        pedido = Request(URL_ARQUIVO.format(id=id_arquivo(ambiente["REVISOR_DRIVE_JOGO_ID"])),
                         headers={"Authorization": f"Bearer {token}"})
        destino.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as temporario:
            with abrir(pedido, timeout=300) as resposta:
                shutil.copyfileobj(resposta, temporario, 1 << 20)
        try:
            with open(temporario.name, "rb") as cabeca:
                assinatura = cabeca.read(4)
            if assinatura.startswith(b"Rar!"):
                estado.update(situacao="erro", mensagem="O arquivo no Drive é .rar; envie um .zip "
                              "(selecione o conteúdo da pasta jogo e use Compactar para arquivo ZIP).")
                return
            recusados = extrair_seguro(Path(temporario.name), destino)
            _subir_pasta_unica(destino)
            recusados += extrair_emulador(destino)
        finally:
            os.unlink(temporario.name)
        aviso = f" ({len(recusados)} caminho(s) inseguro(s) ignorado(s))" if recusados else ""
        estado.update(situacao="pronto", mensagem="Jogos baixados do Google Drive" + aviso + ".")
    except HTTPError as exc:
        estado.update(situacao="erro", mensagem=f"Falha ao baixar do Google Drive ({etapa}): HTTP {exc.code}"
                      f"{_motivo(exc)}. {DICAS.get((etapa, exc.code), '')}{_identidade(ambiente)}".strip())
    except Exception as exc:  # o painel segue funcionando; só o easter egg fica indisponível
        estado.update(situacao="erro", mensagem=f"Falha ao baixar do Google Drive ({etapa}): {type(exc).__name__}.")


DICAS = {
    ("autenticação", 400): "Confira o JSON da conta de serviço (colado inteiro?) ou o refresh token.",
    ("autenticação", 401): "Credencial recusada: gere uma nova chave da conta de serviço.",
    ("download do arquivo", 403): "Ative a Google Drive API no projeto da conta de serviço.",
    ("download do arquivo", 404): "Compartilhe o jogo.zip com o e-mail da conta de serviço e confira o ID.",
}


def _identidade(ambiente: dict) -> str:
    """E-mail da conta de serviço e ID pedido (não são segredos), para conferir o compartilhamento."""
    try:
        email = json.loads(ambiente.get("REVISOR_DRIVE_CONTA_SERVICO", "") or "{}").get("client_email", "")
    except ValueError:
        email = ""
    partes = [f"conta: {email}"] if email else []
    partes.append(f"ID pedido: {id_arquivo(ambiente.get('REVISOR_DRIVE_JOGO_ID', ''))!r}")
    return " (" + "; ".join(partes) + ")"


def _motivo(exc: HTTPError) -> str:
    """Código de erro do Google (ex.: invalid_grant, notFound), sem repassar o corpo inteiro."""
    try:
        corpo = json.loads(exc.read().decode("utf-8", "replace"))
    except Exception:
        return ""
    erro = corpo.get("error")
    if isinstance(erro, dict):
        motivos = [e.get("reason", "") for e in erro.get("errors", []) if isinstance(e, dict)]
        codigo = next((m for m in motivos if m), erro.get("status", ""))
    else:
        codigo = erro or ""
    codigo = str(codigo)
    return f" ({codigo})" if codigo.replace("_", "").isalnum() and len(codigo) < 60 else ""


def iniciar(destino: Path) -> Thread | None:
    """Dispara o download em segundo plano, se o Drive estiver configurado."""
    if not configurado():
        return None
    tarefa = Thread(target=baixar, args=(destino,), daemon=True, name="jogo-drive")
    tarefa.start()
    return tarefa
