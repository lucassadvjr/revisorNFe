"""Baixa do Google Drive o pacote privado do easter egg (EmulatorJS, núcleo, ROMs e BIOS do usuário).

Uso privado: o pacote é um único `.zip` numa pasta privada do Drive do próprio usuário, lido com um
token OAuth (refresh token) guardado em variáveis de ambiente. Nada disso vai para o repositório.

Variáveis:
- REVISOR_DRIVE_JOGO_ID: ID do arquivo `.zip` no Drive (o trecho entre /d/ e /view do link).
- REVISOR_DRIVE_CLIENT_ID, REVISOR_DRIVE_CLIENT_SECRET, REVISOR_DRIVE_REFRESH_TOKEN: credencial OAuth com
  escopo drive.readonly.

Limites: sem disco persistente (plano gratuito do Render), o download se repete a cada início do serviço.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from threading import Thread
from urllib.parse import urlencode
from urllib.request import Request, urlopen

URL_TOKEN = "https://oauth2.googleapis.com/token"
URL_ARQUIVO = "https://www.googleapis.com/drive/v3/files/{id}?alt=media"
VARIAVEIS = ("REVISOR_DRIVE_JOGO_ID", "REVISOR_DRIVE_CLIENT_ID", "REVISOR_DRIVE_CLIENT_SECRET",
             "REVISOR_DRIVE_REFRESH_TOKEN")

estado: dict = {"situacao": "inativo", "mensagem": ""}


def configurado(ambiente: dict | None = None) -> bool:
    """Indica se todas as variáveis do Drive foram definidas."""
    ambiente = os.environ if ambiente is None else ambiente
    return all(ambiente.get(nome, "").strip() for nome in VARIAVEIS)


def _token(ambiente: dict, abrir=urlopen) -> str:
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


def baixar(destino: Path, ambiente: dict | None = None, abrir=urlopen) -> None:
    """Baixa o pacote do Drive e extrai em `destino`; atualiza `estado` em cada etapa."""
    ambiente = os.environ if ambiente is None else ambiente
    estado.update(situacao="baixando", mensagem="Baixando os jogos do Google Drive…")
    try:
        token = _token(ambiente, abrir)
        pedido = Request(URL_ARQUIVO.format(id=ambiente["REVISOR_DRIVE_JOGO_ID"].strip()),
                         headers={"Authorization": f"Bearer {token}"})
        destino.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as temporario:
            with abrir(pedido, timeout=300) as resposta:
                shutil.copyfileobj(resposta, temporario, 1 << 20)
        try:
            recusados = extrair_seguro(Path(temporario.name), destino)
        finally:
            os.unlink(temporario.name)
        aviso = f" ({len(recusados)} caminho(s) inseguro(s) ignorado(s))" if recusados else ""
        estado.update(situacao="pronto", mensagem="Jogos baixados do Google Drive" + aviso + ".")
    except Exception as exc:  # o painel segue funcionando; só o easter egg fica indisponível
        estado.update(situacao="erro", mensagem=f"Falha ao baixar do Google Drive: {type(exc).__name__}.")


def iniciar(destino: Path) -> Thread | None:
    """Dispara o download em segundo plano, se o Drive estiver configurado."""
    if not configurado():
        return None
    tarefa = Thread(target=baixar, args=(destino,), daemon=True, name="jogo-drive")
    tarefa.start()
    return tarefa
