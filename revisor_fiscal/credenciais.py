"""Persistência da chave Gemini com DPAPI do usuário Windows."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile


def _arquivo() -> Path:
    if os.name != "nt":
        raise OSError("Salvar a chave neste computador requer Windows.")
    return Path(os.environ["LOCALAPPDATA"]) / "RevisorFiscalSP" / "gemini.json"


def _dpapi(valor: str, *, proteger: bool) -> str:
    comando = ("[Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Protect("
               "[Text.Encoding]::UTF8.GetBytes($v), $null, 'CurrentUser'))" if proteger else
               "[Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect("
               "[Convert]::FromBase64String($v), $null, 'CurrentUser'))")
    resultado = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "$ErrorActionPreference='Stop'; [void][Reflection.Assembly]::LoadWithPartialName('System.Security'); $v=[Console]::In.ReadToEnd(); " + comando],
        input=valor, capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if resultado.returncode or not resultado.stdout.strip():
        raise OSError("Falha ao acessar a chave protegida do usuário Windows.")
    return resultado.stdout.strip()


def salvar(chave: str, modelo: str) -> None:
    """Protege a chave antes de gravar e substitui o arquivo atomicamente."""
    destino = _arquivo()
    conteudo = json.dumps({"protegida": _dpapi(chave, proteger=True), "modelo": modelo})
    destino.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destino.parent, delete=False, mode="w", encoding="utf8") as tmp:
        tmp.write(conteudo)
    try:
        os.replace(tmp.name, destino)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def carregar() -> tuple[str, str] | None:
    """Recupera chave e modelo salvos pelo mesmo usuário Windows."""
    if os.name != "nt" or not _arquivo().exists():
        return None
    dados = json.loads(_arquivo().read_text(encoding="utf8"))
    return _dpapi(dados["protegida"], proteger=False), dados["modelo"]
