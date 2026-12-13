"""Catálogo local e busca exata de referências legais por item."""
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from .banco import conectar

from .models import Nota
from .regras import REGRAS


@dataclass(frozen=True)
class FonteLegal:
    codigo: str
    dispositivo: str
    url: str
    resumo: str
    inicio: str
    fim: str | None
    uf_emitente: str  # sigla da UF ou "*" para norma nacional
    ncm: str | None = None
    cfop: str | None = None
    cbenef: str | None = None  # vincula a fonte aos itens que declaram este código
    geral: bool = False  # fundamentação geral (base, alíquota, crédito, ST): não enquadra produto
    uf_destinatario: str | None = None  # UF cuja legislação se aplica; ausente mantém o escopo legado de SP
    regra: str | None = None  # identificador de regra à qual a fonte foi vinculada


class BaseLegal:
    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho
        with closing(conectar(caminho)) as banco, banco:
            banco.execute("""
                CREATE TABLE IF NOT EXISTS fontes_legais (
                    codigo TEXT PRIMARY KEY, dispositivo TEXT NOT NULL,
                    url TEXT NOT NULL, resumo TEXT NOT NULL,
                    inicio TEXT NOT NULL, fim TEXT, uf_emitente TEXT NOT NULL,
                    uf_destinatario TEXT NOT NULL DEFAULT 'SP', ncm TEXT, cfop TEXT
                )
            """)
            colunas = {linha[1] for linha in banco.execute("PRAGMA table_info(fontes_legais)")}
            if "uf_destinatario" not in colunas:
                banco.execute("ALTER TABLE fontes_legais ADD COLUMN uf_destinatario TEXT")
                banco.execute("""
                    UPDATE fontes_legais SET uf_destinatario = 'SP'
                """)
            if "cbenef" not in colunas:
                banco.execute("ALTER TABLE fontes_legais ADD COLUMN cbenef TEXT")
            if "geral" not in colunas:
                banco.execute("ALTER TABLE fontes_legais ADD COLUMN geral INTEGER NOT NULL DEFAULT 0")

            if "regra" not in colunas:
                banco.execute("ALTER TABLE fontes_legais ADD COLUMN regra TEXT")

    def importar(self, arquivo: Path) -> None:
        """Importa um lote curado sem duplicar registros com o mesmo código."""
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
            if not isinstance(dados, list):
                raise ValueError("esperada uma lista de fontes")
            fontes = [FonteLegal(**registro) for registro in dados]
            for fonte in fontes:
                for campo in (fonte.codigo, fonte.dispositivo, fonte.resumo, fonte.uf_emitente):
                    if not isinstance(campo, str) or not campo.strip():
                        raise ValueError("código, dispositivo, resumo e UF são obrigatórios")
                if not isinstance(fonte.url, str):
                    raise ValueError("URL inválida")
                uf_destinatario = fonte.uf_destinatario
                if uf_destinatario is None:
                    uf_destinatario = "SP"
                if not isinstance(uf_destinatario, str) or not re.fullmatch(r"[A-Z]{2}|\*", uf_destinatario):
                    raise ValueError("UF de destino inválida")
                url = urlsplit(fonte.url)
                if url.scheme != "https" or not url.hostname or url.username is not None:
                    raise ValueError("a URL da fonte precisa usar HTTPS")
                inicio = date.fromisoformat(fonte.inicio)
                fim = date.fromisoformat(fonte.fim) if fonte.fim is not None else None
                if fim is not None and fim < inicio:
                    raise ValueError("intervalo de aplicação invertido")
                if inicio.isoformat() != fonte.inicio or (fim and fim.isoformat() != fonte.fim):
                    raise ValueError("use datas no formato AAAA-MM-DD")
                for codigo, tamanho in ((fonte.ncm, 8), (fonte.cfop, 4)):
                    if codigo is not None and (not isinstance(codigo, str) or
                            len(codigo) != tamanho or not codigo.isascii() or not codigo.isdecimal()):
                        raise ValueError("NCM ou CFOP inválido")
                if fonte.regra is not None and (not isinstance(fonte.regra, str) or fonte.regra not in REGRAS):
                    raise ValueError("regra da fonte desconhecida")
                if not isinstance(fonte.geral, bool):
                    raise ValueError("geral deve ser verdadeiro ou falso")
                if fonte.cbenef is not None and (not isinstance(fonte.cbenef, str)
                                                 or not re.fullmatch(r"SP[0-9]{6}", fonte.cbenef)):
                    raise ValueError("cBenef inválido")
            if len({fonte.codigo for fonte in fontes}) != len(fontes):
                raise ValueError("códigos duplicados no lote")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Base legal inválida: {exc}") from exc
        with closing(conectar(self.caminho)) as banco, banco:
            banco.executemany("""
                INSERT INTO fontes_legais (codigo, dispositivo, url, resumo, inicio, fim, uf_emitente,
                                           uf_destinatario, ncm, cfop, cbenef, geral, regra)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(codigo) DO UPDATE SET
                    dispositivo=excluded.dispositivo, url=excluded.url, resumo=excluded.resumo,
                    inicio=excluded.inicio, fim=excluded.fim, uf_emitente=excluded.uf_emitente,
                    uf_destinatario=excluded.uf_destinatario, ncm=excluded.ncm, cfop=excluded.cfop,
                    cbenef=excluded.cbenef, geral=excluded.geral, regra=excluded.regra
            """, [
                (f.codigo, f.dispositivo, f.url, f.resumo, f.inicio, f.fim, f.uf_emitente,
                 f.uf_destinatario or "SP",
                 f.ncm, f.cfop, f.cbenef, int(f.geral), f.regra)
                for f in fontes
            ])

    def buscar(self, nota: Nota) -> list[dict[str, object]]:
        """Recupera referências candidatas por data, emitente, destinatário, NCM e CFOP."""
        if not nota.em_escopo or nota.emissao is None:
            return []
        emissao = nota.emissao.isoformat()
        with closing(conectar(self.caminho)) as banco:
            banco.row_factory = sqlite3.Row
            fontes = banco.execute("""
                SELECT * FROM fontes_legais
                WHERE (uf_emitente = ? OR uf_emitente = '*')
                  AND (uf_destinatario = ? OR uf_destinatario = '*')
                  AND inicio <= ? AND (fim IS NULL OR fim >= ?)
                ORDER BY codigo
            """, (nota.uf_emitente, nota.uf_destinatario, emissao, emissao)).fetchall()

        referencias = []
        for fonte in fontes:
            itens = [
                item.numero for item in nota.itens
                if (fonte["ncm"] is None or fonte["ncm"] == item.ncm)
                and (fonte["cfop"] is None or fonte["cfop"] == item.cfop)
                and (fonte["cbenef"] is None or fonte["cbenef"] == item.cbenef)
            ]
            if itens:
                referencias.append({**dict(fonte), "geral": bool(fonte["geral"]), "itens": itens})
        return referencias
