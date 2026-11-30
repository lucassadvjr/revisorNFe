"""Reaproveitamento conservador de interpretações com o mesmo contexto de entrada."""
import hashlib
import json
import sqlite3
from contextlib import closing

from .llm_analyzer import INSTRUCOES, PARAMETROS_PARECER, _preparar_contexto
from .regras import REGRAS


def gtin_valido(valor):
    if not valor or not valor.isascii() or not valor.isdigit() or len(valor) not in (8, 12, 13, 14):
        return False
    soma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(valor[:-1])))
    return any(d != "0" for d in valor) and (-soma) % 10 == int(valor[-1])


class MemoriaParecer:
    """Consulta por assinatura indexada e registra a revisão que forneceu o texto."""
    def __init__(self, analisador, caminho, revisao):
        self.analisador = analisador
        self.provedor = analisador.provedor
        self.modelo = analisador.modelo
        self.caminho = caminho
        self.revisao = revisao
        with closing(sqlite3.connect(caminho)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS memoria_parecer (
                assinatura TEXT PRIMARY KEY, revisao INTEGER NOT NULL REFERENCES revisoes(id)
                ON DELETE CASCADE, texto TEXT NOT NULL, fontes TEXT NOT NULL)""")
        self.versao = hashlib.sha256((INSTRUCOES + PARAMETROS_PARECER + repr(REGRAS)).encode()).hexdigest()

    def gerar_contextual(self, dados):
        item, = dados["itens"]
        cnpj = dados.get("cnpj_emitente")
        codigo_produto = item.get("codigo_produto")
        gtins = sorted({item.get(k) for k in ("gtin_comercial", "gtin_tributavel")
                        if gtin_valido(item.get(k))})
        if (not (cnpj and codigo_produto or gtins)
                or dados.get("modo_analise") != "real"):
            return self.analisador.gerar_contextual(dados)
        # Código interno só é único dentro do fornecedor. GTIN permite buscar entre fornecedores.
        identidade = ["fornecedor", cnpj, codigo_produto] if cnpj and codigo_produto else ["gtin", gtins]
        # Caso semelhante e numeração da nota não definem a identidade do fundamento.
        contexto = {**dados, "casos_semelhantes": []}
        item_contexto = {k: v for k, v in item.items()
                         if k not in {"numero", "codigo_produto", "gtin_comercial", "gtin_tributavel"}}
        partes = [self.versao, self.provedor, self.modelo, identidade,
                  dados.get("cnpj_destinatario"), item_contexto,
                  json.loads(_preparar_contexto(contexto))]
        assinatura = hashlib.sha256(json.dumps(partes, sort_keys=True, ensure_ascii=False,
                                               separators=(",", ":")).encode()).hexdigest()
        with closing(sqlite3.connect(self.caminho)) as db:
            registro = db.execute("""SELECT m.revisao,m.texto,m.fontes FROM memoria_parecer m
                JOIN revisoes r ON r.id=m.revisao WHERE assinatura=?""", (assinatura,)).fetchone()
        if registro:
            origem, texto, fontes = registro
            return f"Reutilizado da revisão nº {origem}.\n{texto}", json.loads(fontes)
        texto, fontes = self.analisador.gerar_contextual(contexto)
        if "A IA não apresentou fundamento" not in texto:
            with closing(sqlite3.connect(self.caminho)) as db, db:
                db.execute("INSERT OR IGNORE INTO memoria_parecer VALUES (?,?,?,?)",
                           (assinatura, self.revisao, texto, json.dumps(fontes)))
        return texto, fontes
