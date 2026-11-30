"""Persistência do resultado e dos dados de contexto da revisão."""
import json
import re
import sqlite3
import struct
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import Nota, Regime
from .embeddings import cosseno_denso
from .regras import codigo_de
from .similaridade import similaridade, vetor_descricao
from .reuso import (impressao_fiscal, impressao_produto, resumo_item, versao_dados,
                    versao_regras)


def _consulta_fts(texto: str) -> str:
    """Prepara termos escapados para busca FTS5 sem aceitar operadores do usuário."""
    termos = re.findall(r"[^\W_]+", texto, flags=re.UNICODE)
    termos_unicos = list(dict.fromkeys(termos))
    return " AND ".join('"' + termo.replace('"', '""') + '"' for termo in termos_unicos)


class Historico:
    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho
        with closing(sqlite3.connect(caminho)) as banco, banco:
            banco.execute("""
                CREATE TABLE IF NOT EXISTS revisoes (
                    id INTEGER PRIMARY KEY,
                    criada_em TEXT NOT NULL,
                    emissao TEXT NOT NULL,
                    uf_emitente TEXT NOT NULL,
                    resultado TEXT NOT NULL
                )
            """)
            banco.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY)")
            banco.execute("""CREATE TABLE IF NOT EXISTS preferencias (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL,
                valor_anterior TEXT,
                alterada_em TEXT NOT NULL
            )""")
            colunas_revisao = {
                "regime_emitente": "TEXT", "regime_destinatario": "TEXT",
                "modo_analise": "TEXT", "hash_xml": "TEXT", "chave_acesso": "TEXT",
                "cnpj_emitente": "TEXT",
            }
            existentes = {r[1] for r in banco.execute("PRAGMA table_info(revisoes)")}
            for nome, tipo in colunas_revisao.items():
                if nome not in existentes:
                    banco.execute(f"ALTER TABLE revisoes ADD COLUMN {nome} {tipo}")
            banco.execute("""
                CREATE TABLE IF NOT EXISTS vetores_itens (
                    revisao_id INTEGER NOT NULL,
                    numero INTEGER NOT NULL,
                    ncm TEXT NOT NULL,
                    cfop TEXT NOT NULL,
                    vetor TEXT NOT NULL,
                    PRIMARY KEY (revisao_id, numero)
                )
            """)
            banco.execute("CREATE TABLE IF NOT EXISTS conferencias (revisao INTEGER, alerta TEXT, PRIMARY KEY(revisao, alerta))")
            if "decisao" not in {r[1] for r in banco.execute("PRAGMA table_info(conferencias)")} :
                banco.execute("ALTER TABLE conferencias ADD COLUMN decisao TEXT DEFAULT 'anterior'")
            if "resposta" not in {r[1] for r in banco.execute("PRAGMA table_info(conferencias)")}:
                banco.execute("ALTER TABLE conferencias ADD COLUMN resposta TEXT")
            # Código estável do achado (regras.py). Migração aditiva: registros antigos são
            # preenchidos pelo texto, que continua sendo a chave primária.
            if "codigo" not in {r[1] for r in banco.execute("PRAGMA table_info(conferencias)")}:
                banco.execute("ALTER TABLE conferencias ADD COLUMN codigo TEXT")
            banco.executemany("UPDATE conferencias SET codigo=? WHERE revisao=? AND alerta=?",
                              [(codigo_de(alerta), revisao, alerta) for revisao, alerta in
                               banco.execute("SELECT revisao, alerta FROM conferencias WHERE codigo IS NULL").fetchall()])
            banco.execute("CREATE INDEX IF NOT EXISTS idx_vetores_fiscais ON vetores_itens (ncm, cfop)")
            banco.execute("""
                CREATE TABLE IF NOT EXISTS embeddings_itens (
                    revisao_id INTEGER NOT NULL,
                    numero INTEGER NOT NULL,
                    modelo TEXT NOT NULL,
                    vetor TEXT NOT NULL,
                    PRIMARY KEY (revisao_id, numero, modelo)
                )
            """)
            banco.execute("""
                CREATE TABLE IF NOT EXISTS itens_analisados (
                    revisao_id INTEGER NOT NULL REFERENCES revisoes(id) ON DELETE CASCADE,
                    numero INTEGER NOT NULL,
                    impressao_produto TEXT,
                    impressao_fiscal TEXT NOT NULL,
                    ncm TEXT NOT NULL,
                    cest TEXT,
                    cfop TEXT NOT NULL,
                    origem TEXT,
                    cst TEXT,
                    csosn TEXT,
                    cbenef TEXT,
                    aliquota TEXT,
                    reducao TEXT,
                    descricao TEXT NOT NULL,
                    resumo TEXT NOT NULL,
                    versao_regras TEXT NOT NULL,
                    versao_dados TEXT NOT NULL,
                    PRIMARY KEY (revisao_id, numero)
                )
            """)
            banco.execute("CREATE INDEX IF NOT EXISTS idx_revisoes_contexto ON revisoes (uf_emitente, regime_emitente, regime_destinatario, modo_analise, id)")
            banco.execute("CREATE INDEX IF NOT EXISTS idx_itens_produto ON itens_analisados (impressao_produto, revisao_id)")
            banco.execute("CREATE INDEX IF NOT EXISTS idx_itens_fiscal ON itens_analisados (impressao_fiscal, revisao_id)")
            banco.execute("CREATE INDEX IF NOT EXISTS idx_itens_candidatos ON itens_analisados (ncm, cfop, revisao_id)")
            self._migrar_indices(banco)
            banco.execute("""CREATE TABLE IF NOT EXISTS embeddings_itens_f32 (
                revisao_id INTEGER NOT NULL, numero INTEGER NOT NULL, modelo TEXT NOT NULL,
                dimensao INTEGER NOT NULL, vetor BLOB NOT NULL,
                PRIMARY KEY (revisao_id, numero, modelo))""")
            banco.execute("CREATE INDEX IF NOT EXISTS idx_embeddings_f32_modelo ON embeddings_itens_f32 (modelo, revisao_id, numero)")
            self._migrar_embeddings_f32(banco)
            self.fts_disponivel = self._preparar_fts(banco)

    @staticmethod
    def _migrar_embeddings_f32(banco: sqlite3.Connection) -> None:
        """Convert legacy JSON embeddings into float32 BLOB storage once."""
        versao = "embeddings_float32_v1"
        if banco.execute("SELECT 1 FROM schema_migrations WHERE version=?", (versao,)).fetchone():
            return
        linhas = banco.execute("""SELECT e.revisao_id, e.numero, e.modelo, e.vetor
            FROM embeddings_itens e LEFT JOIN embeddings_itens_f32 f
              ON f.revisao_id=e.revisao_id AND f.numero=e.numero AND f.modelo=e.modelo
            WHERE f.revisao_id IS NULL""").fetchall()
        for revisao, numero, modelo, bruto in linhas:
            try:
                vetor = json.loads(bruto)
                if not isinstance(vetor, list) or not vetor or any(type(v) not in (int, float) for v in vetor):
                    continue
                dados = struct.pack(f"<{len(vetor)}f", *vetor)
            except (TypeError, ValueError, struct.error, json.JSONDecodeError):
                continue
            banco.execute("INSERT OR IGNORE INTO embeddings_itens_f32 VALUES (?,?,?,?,?)",
                          (revisao, numero, modelo, len(vetor), dados))
        banco.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)", (versao,))

    @staticmethod
    def _preparar_fts(banco: sqlite3.Connection) -> bool:
        """Cria FTS5 e sincroniza os itens existentes; retorna False se indisponível."""
        existente = banco.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='itens_analisados_fts'").fetchone()
        try:
            banco.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS itens_analisados_fts USING fts5(
                revisao_id UNINDEXED, numero UNINDEXED, descricao,
                tokenize='unicode61 remove_diacritics 2')""")
            if not existente:
                banco.execute("""INSERT INTO itens_analisados_fts(rowid, revisao_id, numero, descricao)
                    SELECT rowid, revisao_id, numero, descricao FROM itens_analisados""")
            banco.executescript("""
                CREATE TRIGGER IF NOT EXISTS itens_fts_insert AFTER INSERT ON itens_analisados BEGIN
                    INSERT INTO itens_analisados_fts(rowid, revisao_id, numero, descricao)
                    VALUES (new.rowid, new.revisao_id, new.numero, new.descricao);
                END;
                CREATE TRIGGER IF NOT EXISTS itens_fts_delete AFTER DELETE ON itens_analisados BEGIN
                    DELETE FROM itens_analisados_fts WHERE rowid=old.rowid;
                END;
                CREATE TRIGGER IF NOT EXISTS itens_fts_update AFTER UPDATE ON itens_analisados BEGIN
                    DELETE FROM itens_analisados_fts WHERE rowid=old.rowid;
                    INSERT INTO itens_analisados_fts(rowid, revisao_id, numero, descricao)
                    VALUES (new.rowid, new.revisao_id, new.numero, new.descricao);
                END;
            """)
            return True
        except sqlite3.OperationalError:
            return False

    @staticmethod
    def _migrar_indices(banco: sqlite3.Connection) -> None:
        """Backfills aditivos para campos de revisão e itens históricos."""
        versao = "reuso_indices_v1"
        if banco.execute("SELECT 1 FROM schema_migrations WHERE version=?", (versao,)).fetchone():
            return
        banco.execute("""UPDATE revisoes SET
            regime_emitente=coalesce(regime_emitente, CASE WHEN json_valid(resultado) THEN json_extract(resultado, '$.regime_emitente') END),
            regime_destinatario=coalesce(regime_destinatario, CASE WHEN json_valid(resultado) THEN json_extract(resultado, '$.regime_destinatario') END),
            modo_analise=coalesce(modo_analise, CASE WHEN json_valid(resultado) THEN json_extract(resultado, '$.modo_analise') END),
            hash_xml=coalesce(hash_xml, CASE WHEN json_valid(resultado) THEN json_extract(resultado, '$.hash_xml') END),
            chave_acesso=coalesce(chave_acesso, CASE WHEN json_valid(resultado) THEN json_extract(resultado, '$.documento.chave') END),
            cnpj_emitente=coalesce(cnpj_emitente, CASE WHEN json_valid(resultado) THEN json_extract(resultado, '$.cnpj_emitente') END)
        WHERE regime_emitente IS NULL OR regime_destinatario IS NULL OR modo_analise IS NULL
           OR hash_xml IS NULL OR chave_acesso IS NULL OR cnpj_emitente IS NULL""")
        linhas = banco.execute("""SELECT r.id, r.emissao, r.uf_emitente, r.resultado
            FROM revisoes r WHERE json_valid(r.resultado)
            AND EXISTS (SELECT 1 FROM json_each(r.resultado, '$.itens'))
            AND NOT EXISTS (SELECT 1 FROM itens_analisados i WHERE i.revisao_id=r.id)""").fetchall()
        for revisao, emissao, uf, bruto in linhas:
            try:
                dados = json.loads(bruto)
            except (TypeError, json.JSONDecodeError):
                continue
            Historico._indexar_itens(banco, revisao, dados, emissao, uf)
        banco.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)", (versao,))

    @staticmethod
    def _indexar_itens(banco: sqlite3.Connection, revisao: int, dados: dict,
                       emissao_db: str, uf_db: str) -> None:
        """Gera impressões e resumos persistentes para os itens de uma revisão."""
        regra_hash = versao_regras()
        dados_hash = versao_dados(dados)
        cnpj = dados.get("cnpj_emitente")
        emissao = dados.get("emissao") or emissao_db
        uf_emitente = dados.get("uf_emitente") or uf_db
        uf_destinatario = dados.get("uf_destinatario")
        emitente = str(dados.get("regime_emitente") or "")
        destinatario = str(dados.get("regime_destinatario") or "")
        modo = dados.get("modo_analise")
        for item in dados.get("itens", []):
            numero = item.get("numero")
            if type(numero) is not int:
                continue
            fiscal = impressao_fiscal(
                item, emissao=emissao, uf_emitente=uf_emitente,
                uf_destinatario=uf_destinatario, regime_emitente=emitente,
                regime_destinatario=destinatario, modo_analise=modo,
                versao_regras_hash=regra_hash, versao_dados_hash=dados_hash,
            )
            banco.execute("""INSERT OR REPLACE INTO itens_analisados
                (revisao_id, numero, impressao_produto, impressao_fiscal, ncm, cest, cfop,
                 origem, cst, csosn, cbenef, aliquota, reducao, descricao, resumo,
                 versao_regras, versao_dados)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                    revisao, numero, impressao_produto(item, cnpj), fiscal,
                    item.get("ncm") or "", item.get("cest"), item.get("cfop") or "",
                    item.get("origem"), item.get("cst"), item.get("csosn"), item.get("cbenef"),
                    item.get("aliquota"), item.get("reducao"), item.get("descricao") or "",
                    resumo_item(dados, numero, item), regra_hash, dados_hash,
                ))

    def salvar(
        self, resultado: dict[str, object], emissao: str, uf_emitente: str,
        *, nota: Nota | None = None,
        modelo_embeddings: str | None = None, embeddings: dict[int, list[float]] | None = None,
    ) -> int:
        """Grava uma revisão completa em uma transação."""
        criada_em = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            dados_indice = dict(resultado)
            dados_indice.setdefault("emissao", emissao)
            dados_indice.setdefault("uf_emitente", uf_emitente)
            if nota:
                dados_indice.setdefault("uf_destinatario", nota.uf_destinatario)
                dados_indice.setdefault("cnpj_emitente", nota.cnpj_emitente)
                if not dados_indice.get("itens"):
                    dados_indice["itens"] = [asdict(item) for item in nota.itens]
            documento = resultado.get("documento") or {}
            cursor = banco.execute(
                """INSERT INTO revisoes
                (criada_em, emissao, uf_emitente, resultado, regime_emitente, regime_destinatario,
                 modo_analise, hash_xml, chave_acesso, cnpj_emitente)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (criada_em, emissao, uf_emitente, json.dumps(resultado, ensure_ascii=False),
                 str(resultado.get("regime_emitente") or "") or None,
                 str(resultado.get("regime_destinatario") or "") or None,
                 resultado.get("modo_analise"), resultado.get("hash_xml"),
                 documento.get("chave") or (nota.chave if nota else None),
                 resultado.get("cnpj_emitente") or (nota.cnpj_emitente if nota else None)),
            )
            revisao_id = int(cursor.lastrowid)
            self._indexar_itens(banco, revisao_id, dados_indice, emissao, uf_emitente)
            if nota:
                banco.executemany("INSERT INTO vetores_itens VALUES (?, ?, ?, ?, ?)", [
                    (revisao_id, item.numero, item.ncm, item.cfop, json.dumps(vetor_descricao(item.descricao)))
                    for item in nota.itens
                ])
            if modelo_embeddings and embeddings:
                banco.executemany("INSERT INTO embeddings_itens_f32 VALUES (?,?,?,?,?)", [
                    (revisao_id, numero, modelo_embeddings, len(vetor),
                     struct.pack(f"<{len(vetor)}f", *vetor))
                    for numero, vetor in embeddings.items() if vetor
                ])
            return revisao_id

    def semelhantes(
        self, nota: Nota, emitente: Regime, destinatario: Regime, hash_xml: str,
        *, modo_analise: str = "real", modelo_embeddings: str | None = None,
        embeddings: dict[int, list[float]] | None = None,
        contexto_resultado: dict[str, object] | None = None,
    ) -> list[dict[str, object]]:
        """Recupera até três itens anteriores por item, com contexto fiscal compatível e descrição semelhante."""
        achados = []
        with closing(sqlite3.connect(self.caminho)) as banco:
            for item in nota.itens:
                n_achados_item = 0
                item_atual = {nome: getattr(item, nome) for nome in (
                    "codigo_produto", "gtin_comercial", "gtin_tributavel", "ncm", "cest",
                    "cfop", "origem", "cst", "csosn", "cbenef", "aliquota", "reducao",
                )}
                produto_atual = impressao_produto(item_atual, nota.cnpj_emitente)
                atuais = set()
                if produto_atual and contexto_resultado is not None:
                    versao_regra_atual = versao_regras()
                    versao_dado_atual = versao_dados(contexto_resultado or {})
                    fiscal_atual = impressao_fiscal(
                        item_atual, emissao=nota.emissao.isoformat() if nota.emissao else None,
                        uf_emitente=nota.uf_emitente, uf_destinatario=nota.uf_destinatario,
                        regime_emitente=str(emitente), regime_destinatario=str(destinatario),
                        modo_analise=modo_analise, versao_regras_hash=versao_regra_atual,
                        versao_dados_hash=versao_dado_atual,
                    )
                    correspondencias = banco.execute("""
                        SELECT i.revisao_id, i.numero, i.impressao_fiscal, i.ncm, i.cest,
                               i.origem, i.cst, i.csosn, i.cbenef, i.aliquota, i.reducao,
                               r.emissao
                        FROM itens_analisados i JOIN revisoes r ON r.id=i.revisao_id
                        WHERE i.impressao_produto=? AND coalesce(r.hash_xml, '')<>?
                        ORDER BY i.revisao_id DESC, i.numero LIMIT 20
                    """, (produto_atual, hash_xml)).fetchall()
                    for (rid, numero, fiscal_salvo, ncm, cest, origem, cst, csosn,
                         cbenef, aliquota, reducao, emissao) in correspondencias:
                        prefixo = f"Item {numero}: "
                        decisoes = banco.execute(
                            "SELECT alerta, decisao, codigo, resposta FROM conferencias WHERE revisao=? AND alerta LIKE ? ORDER BY alerta",
                            (rid, prefixo + "%"),
                        ).fetchall()
                        diferencas = {
                            campo: {"atual": getattr(item, campo), "anterior": valor}
                            for campo, valor in (("cst", cst), ("csosn", csosn), ("cest", cest),
                                                 ("cbenef", cbenef), ("aliquota", aliquota),
                                                 ("reducao", reducao), ("origem", origem))
                            if getattr(item, campo) != valor
                        }
                        fiscal_igual = fiscal_salvo == fiscal_atual
                        tem_decisao = any(decisao in ("correto", "divergente")
                                          for _, decisao, _, _ in decisoes)
                        pode_sugerir = fiscal_igual and tem_decisao and modo_analise == "real"
                        atuais.add((rid, numero))
                        achados.append({
                            "item": item.numero, "revisao_id": rid, "item_historico": numero,
                            "diferencas_xml": diferencas, "emissao": emissao,
                            "similaridade": 1.0 if fiscal_igual else 0.0,
                            "metodo": "impressao", "ncm_historico": ncm,
                            "correspondencia": "impressão fiscal igual" if fiscal_igual else "mesmo produto; contexto fiscal diferente",
                            "tipo_reaproveitamento": (
                                "sugerir decisão para confirmação" if pode_sugerir else
                                "mesma impressão; análise demonstrativa não reaproveitável" if fiscal_igual and modo_analise != "real" else
                                "mesmo contexto fiscal; sem decisão anterior" if fiscal_igual else
                                "mostrar diferenças; não sugerir decisão"
                            ),
                            "decisao_pendente_de_confirmacao": pode_sugerir,
                            "conferencias": [
                                {"alerta": alerta[len(prefixo):], "decisao": decisao,
                                 "codigo": codigo or codigo_de(alerta),
                                 **({"resposta": resposta} if resposta is not None else {})}
                                for alerta, decisao, codigo, resposta in decisoes
                                if decisao in ("correto", "divergente")
                            ],
                        })
                        n_achados_item += 1
                        if n_achados_item == 3:
                            break
                vetor = vetor_descricao(item.descricao)
                subposicao = item.ncm[:6] if len(item.ncm) == 8 and item.ncm.isascii() and item.ncm.isdigit() else None
                minimo, maximo = (subposicao + "00", subposicao + "99") if subposicao else (item.ncm, item.ncm)
                semantico = embeddings.get(item.numero) if embeddings else None
                consulta_fts = _consulta_fts(item.descricao) if self.fts_disponivel and not semantico else ""
                sql_candidatos = """
                    SELECT i.revisao_id, i.numero, v.vetor, r.emissao, f.vetor, f.dimensao,
                           e.vetor, i.ncm, i.cest, i.origem, i.cst, i.csosn, i.cbenef, i.aliquota,
                           i.reducao, i.descricao
                    FROM itens_analisados i JOIN revisoes r ON r.id = i.revisao_id
                    LEFT JOIN vetores_itens v ON v.revisao_id = i.revisao_id AND v.numero = i.numero
                    LEFT JOIN embeddings_itens_f32 f ON f.revisao_id = i.revisao_id
                    AND f.numero = i.numero AND f.modelo = ?
                    LEFT JOIN embeddings_itens e ON e.revisao_id = i.revisao_id
                    AND e.numero = i.numero AND e.modelo = ?
                    WHERE i.ncm BETWEEN ? AND ? AND length(i.ncm) = ? AND i.cfop = ?
                    AND r.uf_emitente = ? AND r.regime_emitente = ?
                    AND r.regime_destinatario = ? AND coalesce(r.modo_analise, 'desconhecido') = ?
                    AND coalesce(r.hash_xml, '') <> ?
                    ORDER BY (i.ncm = ?) DESC, i.revisao_id DESC, i.numero LIMIT 100
                """
                parametros = (modelo_embeddings, modelo_embeddings, minimo, maximo,
                              len(item.ncm), item.cfop, nota.uf_emitente, str(emitente),
                              str(destinatario), modo_analise, hash_xml, item.ncm)
                if consulta_fts:
                    sql_fts = """
                        WITH base AS MATERIALIZED (
                            SELECT i.rowid AS item_rowid, i.revisao_id, i.numero, i.ncm,
                                   i.cest, i.origem, i.cst, i.csosn, i.cbenef, i.aliquota,
                                   i.reducao, i.descricao, v.vetor, r.emissao
                            FROM itens_analisados i JOIN revisoes r ON r.id=i.revisao_id
                            LEFT JOIN vetores_itens v ON v.revisao_id=i.revisao_id AND v.numero=i.numero
                            WHERE i.ncm BETWEEN ? AND ? AND length(i.ncm)=? AND i.cfop=?
                              AND r.uf_emitente=? AND r.regime_emitente=? AND r.regime_destinatario=?
                              AND coalesce(r.modo_analise, 'desconhecido')=?
                              AND coalesce(r.hash_xml, '')<>?
                            ORDER BY (i.ncm=?) DESC, i.revisao_id DESC, i.numero LIMIT 500
                        )
                        SELECT b.revisao_id, b.numero, b.vetor, b.emissao, f.vetor, f.dimensao,
                               e.vetor, b.ncm, b.cest, b.origem, b.cst, b.csosn, b.cbenef,
                               b.aliquota, b.reducao, b.descricao
                        FROM base b CROSS JOIN itens_analisados_fts
                        LEFT JOIN embeddings_itens_f32 f ON f.revisao_id=b.revisao_id
                          AND f.numero=b.numero AND f.modelo=?
                        LEFT JOIN embeddings_itens e ON e.revisao_id=b.revisao_id
                          AND e.numero=b.numero AND e.modelo=?
                        WHERE itens_analisados_fts.rowid=b.item_rowid
                          AND itens_analisados_fts MATCH ?
                        ORDER BY (b.ncm=?) DESC, bm25(itens_analisados_fts), b.revisao_id DESC
                        LIMIT 20
                    """
                    parametros_fts = (minimo, maximo, len(item.ncm), item.cfop, nota.uf_emitente,
                                      str(emitente), str(destinatario), modo_analise, hash_xml,
                                      item.ncm, modelo_embeddings, modelo_embeddings,
                                      consulta_fts, item.ncm)
                    candidatos = banco.execute(sql_fts, parametros_fts).fetchall()
                    if not candidatos:
                        sql_candidatos = sql_candidatos.replace("LIMIT 100", "LIMIT 20")
                        candidatos = banco.execute(sql_candidatos, parametros).fetchall()
                else:
                    candidatos = banco.execute(sql_candidatos, parametros).fetchall()
                ranking = []
                for (rid, numero, salvo, emissao, denso_blob, dimensao, denso_json, ncm, cest, origem, cst, csosn,
                     cbenef, aliquota, reducao, descricao) in candidatos:
                    embedding = (list(struct.unpack(f"<{dimensao}f", denso_blob))
                                 if denso_blob and dimensao else json.loads(denso_json) if denso_json else None)
                    usa_embedding = bool(semantico and embedding and len(embedding) == len(semantico))
                    vetor_salvo = json.loads(salvo) if salvo else vetor_descricao(descricao or "")
                    score = cosseno_denso(semantico, embedding) if usa_embedding else similaridade(vetor, vetor_salvo)
                    exato = ncm == item.ncm
                    limite = (0.65 if usa_embedding else 0.35) if exato else 0.80
                    if score >= limite and (rid, numero) not in atuais:
                        ranking.append((exato, score, rid, numero, emissao, ncm, usa_embedding,
                                        cest, origem, cst, csosn, cbenef, aliquota, reducao))
                for exato, score, rid, numero, emissao, ncm, sem, cest, origem, cst, csosn, cbenef, aliquota, reducao in sorted(ranking, reverse=True)[:max(0, 3 - n_achados_item)]:
                    prefixo = f"Item {numero}: "
                    decisoes = banco.execute(
                        "SELECT alerta, decisao, codigo FROM conferencias WHERE revisao=? AND alerta LIKE ? ORDER BY alerta",
                        (rid, prefixo + "%"),
                    )
                    anterior = {"cst": cst, "csosn": csosn, "cest": cest,
                                "cbenef": cbenef, "aliquota": aliquota, "reducao": reducao}
                    diferencas = {campo: {"atual": getattr(item, campo), "anterior": anterior.get(campo)}
                                  for campo in ("cst", "csosn", "cest", "cbenef", "aliquota", "reducao")
                                  if anterior and getattr(item, campo) != anterior.get(campo)}
                    achados.append({
                        "item": item.numero, "revisao_id": rid, "item_historico": numero, "diferencas_xml": diferencas,
                        "emissao": emissao, "similaridade": round(score, 3),
                        "metodo": "semantico" if sem else "lexical", "ncm_historico": ncm,
                        "tipo_reaproveitamento": "contexto aproximado; não comprova identidade",
                        "correspondencia": "mesmo NCM" if exato else "mesma subposição (6 dígitos)",
                        "conferencias": [{"alerta": alerta[len(prefixo):], "decisao": decisao, "codigo": codigo or codigo_de(alerta)}
                                         for alerta, decisao, codigo in decisoes if decisao in ("correto", "divergente")],
                    })
                    n_achados_item += 1
        return achados

    def preferencia(self, chave: str, novo: dict | None = None, *,
                    padrao: dict) -> dict[str, object]:
        """Lê ou atualiza a preferência guardando o último valor efetivo."""
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            if novo is not None:
                banco.execute("BEGIN IMMEDIATE")
            linha = banco.execute(
                "SELECT valor, valor_anterior, alterada_em FROM preferencias WHERE chave=?",
                (chave,),
            ).fetchone()
            atual, anterior, quando = padrao, None, None
            if linha:
                atual = json.loads(linha[0])
                anterior = json.loads(linha[1]) if linha[1] is not None else None
                quando = linha[2]
            if novo is not None and novo != atual:
                anterior, atual = atual, novo
                quando = datetime.now(timezone.utc).isoformat()
                banco.execute("""INSERT INTO preferencias VALUES (?, ?, ?, ?)
                    ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor,
                    valor_anterior=excluded.valor_anterior, alterada_em=excluded.alterada_em""",
                    (chave, json.dumps(atual), json.dumps(anterior), quando))
            return {"valores": atual, "anterior": anterior, "alterada_em": quando}

    def recentes(self) -> list[dict[str, object]]:
        """Lista os 50 registros mais recentes do histórico."""
        with closing(sqlite3.connect(self.caminho)) as banco:
            banco.row_factory = sqlite3.Row
            linhas = banco.execute("""
                SELECT id, criada_em, emissao, uf_emitente
                FROM revisoes ORDER BY id DESC LIMIT 50
            """)
            return [dict(linha) for linha in linhas]

    def obter(self, id_revisao: int) -> dict[str, object] | None:
        """Recupera o resultado original sem rodar a validação novamente."""
        with closing(sqlite3.connect(self.caminho)) as banco:
            linha = banco.execute(
                "SELECT resultado FROM revisoes WHERE id = ?", (id_revisao,),
            ).fetchone()
            decisoes = dict(banco.execute(
                "SELECT alerta, decisao FROM conferencias WHERE revisao=? ORDER BY alerta", (id_revisao,)))
            respostas = dict(banco.execute("SELECT alerta, resposta FROM conferencias WHERE revisao=? AND resposta IS NOT NULL", (id_revisao,)))
        if linha is None:
            return None
        resultado = json.loads(linha[0])
        # A chave só aparece quando há respostas: o painel a lê com `?.` e o resultado
        # reaberto fica idêntico ao salvo para revisões sem respostas.
        if respostas:
            resultado["respostas_conferencia"] = respostas
        if decisoes:
            resultado["alertas_confirmados"] = list(decisoes)
            resultado["decisoes_alertas"] = decisoes
        resultado["id_historico"] = id_revisao
        return resultado

    def conferir(self, revisao: int, alertas: list[str], confirmar: bool, decisao: str = "anterior", resposta: str = "") -> None:
        """Registra ou reabre alertas existentes da mesma revisão em uma transação."""
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            banco.execute("BEGIN IMMEDIATE")
            linha = banco.execute("SELECT resultado FROM revisoes WHERE id=?", (revisao,)).fetchone()
            if not linha:
                raise ValueError("Revisão ausente.")
            resultado = json.loads(linha[0])
            if not set(alertas).issubset(resultado.get("alertas", [])):
                raise ValueError("Alerta ausente nesta revisão.")
            if resultado.get("parecer"):
                resultado["estado_validacao_parecer"] = "desatualizado"
                banco.execute("UPDATE revisoes SET resultado=? WHERE id=?",
                              (json.dumps(resultado, ensure_ascii=False), revisao))
            if confirmar:
                banco.executemany("INSERT OR REPLACE INTO conferencias(revisao, alerta, decisao, resposta, codigo) VALUES (?,?,?,?,?)",
                                  [(revisao, alerta, decisao, resposta or None, codigo_de(alerta)) for alerta in alertas])
            else:
                banco.executemany("DELETE FROM conferencias WHERE revisao=? AND alerta=?",
                                  [(revisao, alerta) for alerta in alertas])

    def atualizar(self, id_revisao: int, resultado: dict[str, object]) -> None:
        """Atualiza o JSON de uma revisão existente, preservando seus índices."""
        dados = {campo: valor for campo, valor in resultado.items() if campo not in ("id_historico", "alertas_confirmados", "decisoes_alertas", "respostas_conferencia")}
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            banco.execute("UPDATE revisoes SET resultado = ? WHERE id = ?",
                          (json.dumps(dados, ensure_ascii=False), id_revisao))

    def reenfileirar(self, numero: int, pedido: dict) -> None:
        """Reabre apenas trabalhos interrompidos, sem alterar as conferências."""
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            banco.execute("""UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia',json(?))
                WHERE id=? AND json_extract(resultado,'$.fila_ia.estado')='interrompido'""",
                (json.dumps(pedido), numero))

    def solicitar_conclusao(self, numero: int, respostas: dict[str, str], pedido: dict) -> None:
        """Salva a complementação e agenda o novo parecer em uma transação."""
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            banco.execute("BEGIN IMMEDIATE")
            linha = banco.execute("SELECT resultado FROM revisoes WHERE id=?", (numero,)).fetchone()
            if not linha:
                raise ValueError("Revisão não encontrada.")
            dados = json.loads(linha[0])
            if dados.get("modo_analise") != "real" or dados.get("fila_ia", {}).get("estado") in (
                    "pendente", "executando", "aguardando"):
                raise ValueError("Aguarde a conclusão da fila de revisão real.")
            usar_conferencias = not respostas
            if usar_conferencias:
                respostas = {
                    alerta: f"Decisão do revisor: {decisao}. {detalhe or ''}".strip()
                    for alerta, decisao, detalhe in banco.execute(
                        "SELECT alerta, decisao, resposta FROM conferencias WHERE revisao=?", (numero,))
                }
            if not respostas or any(k not in dados["alertas"] or not isinstance(v, str)
                                    or not v.strip() or len(v) > 500 for k, v in respostas.items()):
                raise ValueError("Confira as respostas e os itens selecionados.")
            if usar_conferencias:
                dados["informacoes_usuario"] = respostas
            else:
                dados.setdefault("informacoes_usuario", {}).update(respostas)
            for campo in ("parametros_parecer", "pareceres_parciais", "progresso_parecer", "fontes_citadas", "aviso_parecer", "modelo_parecer"):
                dados.pop(campo, None)
            dados.update(fila_ia=pedido, parecer="", origem_parecer="pendente")
            banco.execute("UPDATE revisoes SET resultado=? WHERE id=?", (json.dumps(dados), numero))
