"""Persistência da chave Gemini com DPAPI do usuário Windows.

A proteção usa ``CryptProtectData``/``CryptUnprotectData`` (crypt32.dll) via ``ctypes``, sem PowerShell:
em máquinas corporativas o PowerShell costuma rodar em modo de linguagem restrita ou ser bloqueado
(AppLocker), o que impedia salvar a chave. Nenhuma dependência nova.
"""
import base64
import ctypes
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def _arquivo(nome: str = "gemini.json") -> Path:
    if os.name != "nt":
        raise OSError("Salvar a chave neste computador requer Windows.")
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "RevisorFiscalSP" / nome


def _gravar(destino: Path, conteudo: str) -> None:
    """Substitui o arquivo atomicamente."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destino.parent, delete=False, mode="w", encoding="utf8") as tmp:
        tmp.write(conteudo)
    try:
        os.replace(tmp.name, destino)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(dados: bytes, *, proteger: bool) -> bytes:
    """Protege ou recupera bytes com a chave do usuário Windows atual."""
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32  # type: ignore[attr-defined]
    buffer = ctypes.create_string_buffer(dados, len(dados))
    entrada = _Blob(len(dados), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    saida = _Blob()
    funcao = crypt32.CryptProtectData if proteger else crypt32.CryptUnprotectData
    # CRYPTPROTECT_UI_FORBIDDEN (0x1): nunca abre diálogo.
    if not funcao(ctypes.byref(entrada), None, None, None, None, 0x1, ctypes.byref(saida)):
        raise OSError("Falha ao acessar a chave protegida do usuário Windows.")
    try:
        return ctypes.string_at(saida.pbData, saida.cbData)
    finally:
        kernel32.LocalFree(saida.pbData)


def salvar(chave: str, modelo: str) -> None:
    """Protege a chave antes de gravar e substitui o arquivo atomicamente.

    Só é chamada depois do consentimento de envio externo dado no painel; o arquivo registra esse
    consentimento para que o painel reabra já com o Gemini configurado.
    """
    destino = _arquivo()
    protegida = base64.b64encode(_dpapi(chave.encode("utf-8"), proteger=True)).decode("ascii")
    conteudo = json.dumps({"versao": 2, "protegida": protegida, "modelo": modelo,
                           "envio_externo_autorizado": True})
    _gravar(destino, conteudo)


def carregar() -> tuple[str, str] | None:
    """Recupera chave e modelo salvos pelo mesmo usuário Windows (None se não houver).

    Arquivos da versão anterior (gravados via PowerShell) usam o mesmo DPAPI em base64 e continuam legíveis.
    """
    if os.name != "nt" or not _arquivo().exists():
        return None
    dados = json.loads(_arquivo().read_text(encoding="utf8"))
    chave = _dpapi(base64.b64decode(dados["protegida"]), proteger=False).decode("utf-8")
    return chave, dados["modelo"]


def salvar_qdrant(url: str, chave: str) -> None:
    """Guarda a URL do Qdrant e a chave **somente leitura**; só a chave é protegida pelo DPAPI."""
    destino = _arquivo("qdrant.json")
    protegida = base64.b64encode(_dpapi(chave.encode("utf-8"), proteger=True)).decode("ascii")
    _gravar(destino, json.dumps({"versao": 1, "url": url, "protegida": protegida}))


def carregar_qdrant() -> tuple[str, str] | None:
    """Recupera (URL, chave de leitura) salvos pelo mesmo usuário Windows (None se não houver)."""
    if os.name != "nt" or not _arquivo("qdrant.json").exists():
        return None
    dados = json.loads(_arquivo("qdrant.json").read_text(encoding="utf8"))
    return dados["url"], _dpapi(base64.b64decode(dados["protegida"]), proteger=False).decode("utf-8")
