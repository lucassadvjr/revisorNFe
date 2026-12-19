"""Persistência do resultado e dos dados de contexto da revisão."""
import json
import hashlib
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from functools import cache
from pathlib import Path
from .conclusao import concluir
from .confirmacoes import fila
from .turso import ClienteTurso
from .banco import conectar

from .gtin import gtin_valido
from .models import Item, Nota, Regime
from .embeddings import cosseno_denso
from .integridade import dv_cnpj_valido
from .regras import REGRAS, NAO_CLASSIFICADO, classificar, codigo_de, separar_item
from .similaridade import quadrados, similaridade, vetor_descricao


# Campos reaproveitáveis por CNPJ. O regime do destinatário e a finalidade usual da compra são do
# estabelecimento que recebe; CNAE e atividade efetiva descrevem o fornecedor.
PAPEIS_PERFIL = {
    "destinatario": frozenset({"regime", "finalidade"}),
    "fornecedor": frozenset({"cnae", "atividade"}),
}
# Campos do item que identificam o produto e o tratamento fiscal declarado. Valores, quantidades e
# descrição ficam fora: a mesma decisão vale para o mesmo produto em outra nota do fornecedor.
CAMPOS_MEMORIA_ITEM = (
    "codigo_produto", "gtin", "ncm", "cest", "cst", "csosn", "cbenef", "cfop", "grupo_icms", "origem",
    "aliquota", "reducao", "modalidade_base_st", "mva_st", "reducao_st", "aliquota_st",
)
# Regras cujo resultado depende dos valores da nota: a decisão anterior não se transfere.
REGRAS_SEM_MEMORIA = frozenset({
    "ICMS_PROPRIO", "BASE_ICMS", "ICMS_ST", "PMPF", "BASE_MVA", "TOTAIS", "PRODUTO", "DIFERIMENTO", "FCP", "IBSCBS", "PIS_COFINS", "GTIN", "IPI", "CREDITO_SIMPLES", "ST_RETIDO", "ST_SIMPLES", "DESONERACAO", "IVA_REFERENCIA",
})



class RevisaoDuplicada(Exception):
    """Identifica a revisão existente para a mesma chave."""

    def __init__(self, identificador: int) -> None:
        super().__init__("Já existe uma revisão para esta chave de acesso.")
        self.identificador = identificador


_NAO_DIGITO = re.compile(r"\D")


def _digitos(valor: object) -> str:
    return _NAO_DIGITO.sub("", str(valor or ""))


def identidade_produto(atual: dict, anterior: dict, mesmo_emitente: bool) -> str | None:
    """Diz por qual identificador o item anterior é o mesmo produto, sem inferir por descrição.

    GTIN válido (8, 12, 13 ou 14 dígitos, não zerado) vale entre fornecedores; o código interno (cProd)
    só identifica o produto dentro do mesmo CNPJ emitente. Limite: um GTIN reaproveitado pelo fabricante
    ou um cProd reciclado pelo fornecedor ainda pareceria o mesmo produto; por isso a sugestão segue
    dependendo de confirmação do analista.
    """
    return _identidade(*_chaves_produto(atual.get("gtin"), atual.get("codigo_produto")), anterior, mesmo_emitente)


def _chaves_produto(gtin: object, codigo: object) -> tuple[str, str]:
    """GTIN só com dígitos (vazio se inválido) e cProd normalizado do item atual, calculados uma vez."""
    digitos = _digitos(gtin)
    return (digitos if gtin_valido(digitos) else "", str(codigo or "").strip().casefold())


def _identidade(gtin: str, codigo: str, anterior: dict, mesmo_emitente: bool) -> str | None:
    """Mesma regra de `identidade_produto`, com as chaves do item atual já normalizadas."""
    anterior_gtin = str(anterior.get("gtin") or "")
    if gtin and (anterior_gtin == gtin or gtin == _digitos(anterior_gtin)):
        return "GTIN"
    if mesmo_emitente and codigo and codigo == str(anterior.get("codigo_produto") or "").strip().casefold():
        return "código do fornecedor"
    return None


CAMPOS_CONFERENCIA = frozenset({
    "alertas_confirmados", "decisoes_alertas", "respostas_conferencia", "alertas_decididos_pela_ia",
})


def _sem_derivados(resultado: dict) -> str:
    """Serializa a revisão sem duplicar dados consultados separadamente."""
    derivados = CAMPOS_CONFERENCIA | {"bluesoft", "aviso_bluesoft", "conclusao"}
    return json.dumps({k: v for k, v in resultado.items() if k not in derivados}, ensure_ascii=False)


def carregar_conferencias(banco: sqlite3.Connection, revisao: int, resultado: dict) -> None:
    """Recompõe as decisões, as respostas e sua origem a partir das conferências salvas."""
    registros = banco.execute(
        "SELECT alerta, decisao, resposta, origem FROM conferencias WHERE revisao=? ORDER BY alerta",
        (revisao,),
    ).fetchall()
    for campo in CAMPOS_CONFERENCIA:
        resultado.pop(campo, None)
    if registros:
        resultado["alertas_confirmados"] = [a for a, _, _, _ in registros]
        resultado["decisoes_alertas"] = {a: d for a, d, _, _ in registros}
    if respostas := {a: r for a, _, r, _ in registros if r is not None}:
        resultado["respostas_conferencia"] = respostas
    if pela_ia := [a for a, _, _, origem in registros if origem == "ia"]:
        resultado["alertas_decididos_pela_ia"] = pela_ia


COLUNAS_REVISOES = """id INTEGER PRIMARY KEY AUTOINCREMENT,
                    criada_em TEXT NOT NULL,
                    emissao TEXT NOT NULL,
                    uf_emitente TEXT NOT NULL,
                    resultado TEXT NOT NULL"""


def _migrar_id_estavel(caminho: Path) -> None:
    """Reconstrói `revisoes` com AUTOINCREMENT: o ID público de uma revisão apagada nunca volta a ser usado.

    Segue o procedimento de alteração de esquema do SQLite (chaves estrangeiras desligadas durante a troca) e
    desfaz tudo se a verificação de chaves estrangeiras falhar. IDs apagados antes desta migração não são recuperáveis.
    """
    with closing(conectar(caminho)) as banco:
        linha = banco.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='revisoes'").fetchone()
        if not linha or "AUTOINCREMENT" in linha[0].upper():
            return
        banco.execute("PRAGMA foreign_keys=OFF")
        try:
            with banco:
                banco.execute("BEGIN IMMEDIATE")
                banco.execute(f"CREATE TABLE revisoes_nova ({COLUNAS_REVISOES})")
                banco.execute("INSERT INTO revisoes_nova (id, criada_em, emissao, uf_emitente, resultado) "
                              "SELECT id, criada_em, emissao, uf_emitente, resultado FROM revisoes")
                banco.execute("DROP TABLE revisoes")
                banco.execute("ALTER TABLE revisoes_nova RENAME TO revisoes")
                banco.execute("INSERT OR REPLACE INTO sqlite_sequence(name, seq) "
                              "SELECT 'revisoes', coalesce(max(id), 0) FROM revisoes")
                if banco.execute("PRAGMA foreign_key_check").fetchall():
                    raise sqlite3.IntegrityError("Vínculos quebrados ao migrar o ID das revisões; nada foi alterado.")
        finally:
            banco.execute("PRAGMA foreign_keys=ON")


SQL_TABELA_CONFIRMACOES = """CREATE TABLE IF NOT EXISTS confirmacoes_produto (
    chave TEXT NOT NULL, tema TEXT NOT NULL, decisao TEXT NOT NULL, por TEXT NOT NULL,
    em TEXT NOT NULL, descricao TEXT NOT NULL DEFAULT '', PRIMARY KEY (chave, tema))"""


class Historico:
    def __init__(self, caminho: Path, remoto: "ClienteTurso | None" = None) -> None:
        self.caminho = caminho
        self.remoto = remoto  # memória de produto compartilhada (revisor_fiscal/turso.py); None = só local
        self._remoto_pronto = False
        _migrar_id_estavel(caminho)
        with closing(conectar(caminho)) as banco, banco:
            banco.execute("BEGIN IMMEDIATE")
            banco.execute("""
                CREATE TABLE IF NOT EXISTS revisoes (
                    """ + COLUNAS_REVISOES + """
                )
            """)
            banco.execute("""CREATE TABLE IF NOT EXISTS memoria_parecer (
                assinatura TEXT PRIMARY KEY, revisao INTEGER NOT NULL REFERENCES revisoes(id)
                ON DELETE CASCADE, texto TEXT NOT NULL, fontes TEXT NOT NULL, origem TEXT)""")
            if "origem" not in {coluna[1] for coluna in banco.execute("PRAGMA table_info(memoria_parecer)")}:
                banco.execute("ALTER TABLE memoria_parecer ADD COLUMN origem TEXT")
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
            banco.execute("""CREATE TABLE IF NOT EXISTS cadastro_cache (
                cnpj TEXT NOT NULL, fonte TEXT NOT NULL, consultado REAL NOT NULL,
                dados TEXT NOT NULL, PRIMARY KEY (cnpj, fonte)
            )""")
            banco.execute("""CREATE TABLE IF NOT EXISTS blueajuda_tutoriais (
                tema TEXT NOT NULL, hash_fonte TEXT NOT NULL, provedor TEXT NOT NULL, modelo TEXT NOT NULL,
                gerado_em TEXT NOT NULL, conteudo TEXT NOT NULL, PRIMARY KEY (tema, hash_fonte, provedor, modelo)
            )""")
            banco.execute("CREATE TABLE IF NOT EXISTS conferencias (revisao INTEGER, alerta TEXT, PRIMARY KEY(revisao, alerta))")
            if "decisao" not in {r[1] for r in banco.execute("PRAGMA table_info(conferencias)")} :
                banco.execute("ALTER TABLE conferencias ADD COLUMN decisao TEXT DEFAULT 'anterior'")
            if "resposta" not in {r[1] for r in banco.execute("PRAGMA table_info(conferencias)")}:
                banco.execute("ALTER TABLE conferencias ADD COLUMN resposta TEXT")
            # Código estável do achado (regras.py). Migração aditiva: registros antigos são
            # preenchidos pelo texto, que continua sendo a chave primária.
            if "origem" not in {r[1] for r in banco.execute("PRAGMA table_info(conferencias)")}:
                banco.execute("ALTER TABLE conferencias ADD COLUMN origem TEXT NOT NULL DEFAULT 'revisor'")
            if "codigo" not in {r[1] for r in banco.execute("PRAGMA table_info(conferencias)")}:
                banco.execute("ALTER TABLE conferencias ADD COLUMN codigo TEXT")
            banco.executemany("UPDATE conferencias SET codigo=? WHERE revisao=? AND alerta=?",
                              [(codigo_de(alerta), revisao, alerta) for revisao, alerta in
                               banco.execute("SELECT revisao, alerta FROM conferencias WHERE codigo IS NULL").fetchall()])
            banco.execute("CREATE INDEX IF NOT EXISTS idx_vetores_fiscais ON vetores_itens (ncm, cfop)")
            banco.execute("""CREATE TABLE IF NOT EXISTS memorias_decisoes (
                id INTEGER PRIMARY KEY,
                cnpj_emitente TEXT NOT NULL,
                ncm TEXT NOT NULL,
                cfop TEXT NOT NULL,
                cst TEXT NOT NULL,
                csosn TEXT NOT NULL,
                cbenef TEXT NOT NULL,
                codigo_achado TEXT NOT NULL,
                versao_regra TEXT NOT NULL,
                decisao TEXT NOT NULL,
                resposta TEXT,
                revisao_origem INTEGER NOT NULL,
                item_origem INTEGER NOT NULL,
                alerta_origem TEXT NOT NULL,
                criada_em TEXT NOT NULL
            )""")
            banco.execute("""CREATE INDEX IF NOT EXISTS idx_memorias_decisao_chave ON memorias_decisoes
                (cnpj_emitente, ncm, cfop, cst, csosn, cbenef, codigo_achado, versao_regra, id DESC)""")
            banco.execute("""CREATE TABLE IF NOT EXISTS perfis_cnpj (
                cnpj TEXT NOT NULL, papel TEXT NOT NULL, dados TEXT NOT NULL, atualizado_em TEXT NOT NULL,
                revisao_origem INTEGER, PRIMARY KEY (cnpj, papel)
            )""")
            banco.execute("""CREATE TABLE IF NOT EXISTS preferencias (
                chave TEXT PRIMARY KEY, valor TEXT NOT NULL, atualizado_em TEXT NOT NULL
            )""")
            banco.execute("""CREATE TABLE IF NOT EXISTS confirmacoes_produto (
                chave TEXT NOT NULL, tema TEXT NOT NULL, decisao TEXT NOT NULL, por TEXT NOT NULL,
                em TEXT NOT NULL, descricao TEXT NOT NULL DEFAULT '', PRIMARY KEY (chave, tema)
            )""")
            # Decisões ainda não enviadas ao Turso (gravadas sem rede); saem da fila no envio bem-sucedido.
            banco.execute("""CREATE TABLE IF NOT EXISTS confirmacoes_envio_pendente (
                chave TEXT NOT NULL, tema TEXT NOT NULL, PRIMARY KEY (chave, tema)
            )""")
            banco.execute("""
                CREATE TABLE IF NOT EXISTS embeddings_itens (
                    revisao_id INTEGER NOT NULL,
                    numero INTEGER NOT NULL,
                    modelo TEXT NOT NULL,
                    vetor TEXT NOT NULL,
                    PRIMARY KEY (revisao_id, numero, modelo)
                )
            """)

    def preferencia(self, chave: str) -> dict | None:
        """Lê uma preferência do painel (JSON) com a data da última alteração; None se nunca gravada."""
        with closing(conectar(self.caminho)) as banco:
            linha = banco.execute("SELECT valor, atualizado_em FROM preferencias WHERE chave=?", (chave,)).fetchone()
        return None if linha is None else {"valor": json.loads(linha[0]), "atualizado_em": linha[1]}

    def salvar_preferencia(self, chave: str, valor: dict) -> None:
        """Grava (ou substitui) uma preferência do painel."""
        agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("INSERT OR REPLACE INTO preferencias VALUES (?,?,?)",
                          (chave, json.dumps(valor, ensure_ascii=False), agora))

    def apagar_preferencia(self, chave: str) -> None:
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("DELETE FROM preferencias WHERE chave=?", (chave,))

    def _preparar_remoto(self) -> bool:
        """Cria a tabela no Turso na primeira chamada; False quando não há remoto ou ele está fora do ar."""
        if self.remoto is None:
            return False
        if not self._remoto_pronto:
            try:
                self.remoto.executar(SQL_TABELA_CONFIRMACOES)
            except (OSError, RuntimeError, ValueError):
                return False
            self._remoto_pronto = True
        return True

    def sincronizar_remoto(self) -> dict[str, int]:
        """Envia ao Turso as decisões gravadas sem rede; devolve quantas foram enviadas e quantas restam."""
        with closing(conectar(self.caminho)) as banco:
            pendentes = banco.execute("""SELECT c.chave, c.tema, c.decisao, c.por, c.em, c.descricao
                FROM confirmacoes_envio_pendente p JOIN confirmacoes_produto c USING (chave, tema)""").fetchall()
        enviadas = 0
        if pendentes and self._preparar_remoto():
            for linha in pendentes:
                try:
                    self.remoto.executar("INSERT OR REPLACE INTO confirmacoes_produto VALUES (?,?,?,?,?,?)", linha)
                except (OSError, RuntimeError, ValueError):
                    break  # rede caiu no meio: o resto fica para a próxima sincronização
                with closing(conectar(self.caminho)) as banco, banco:
                    banco.execute("DELETE FROM confirmacoes_envio_pendente WHERE chave=? AND tema=?", linha[:2])
                enviadas += 1
        return {"enviadas": enviadas, "pendentes": len(pendentes) - enviadas}

    def _baixar_remoto(self) -> None:
        """Envia as pendências e traz as decisões das outras máquinas (a última gravação vale), sem sobrescrever
        decisão local que ainda não chegou ao Turso."""
        if not self._preparar_remoto():
            return
        self.sincronizar_remoto()
        try:
            linhas = self.remoto.executar("SELECT chave, tema, decisao, por, em, descricao FROM confirmacoes_produto")
        except (OSError, RuntimeError, ValueError):
            return
        with closing(conectar(self.caminho)) as banco, banco:
            pendentes = set(banco.execute("SELECT chave, tema FROM confirmacoes_envio_pendente").fetchall())
            banco.executemany("INSERT OR REPLACE INTO confirmacoes_produto VALUES (?,?,?,?,?,?)",
                              [tuple(linha) + ("",) * (6 - len(linha)) for linha in linhas
                               if tuple(linha[:2]) not in pendentes])

    def confirmacoes_produto(self) -> dict[str, dict[str, dict[str, str]]]:
        """Decisões do contador por produto e tema, no formato de revisor_fiscal/confirmacoes.aplicar.
        Com o Turso configurado, sincroniza antes; sem rede, usa só a cópia local."""
        self._baixar_remoto()
        with closing(conectar(self.caminho)) as banco:
            linhas = banco.execute("SELECT chave, tema, decisao, por, em FROM confirmacoes_produto").fetchall()
        saida: dict[str, dict[str, dict[str, str]]] = {}
        for chave, tema, decisao, por, em in linhas:
            saida.setdefault(chave, {})[tema] = {"decisao": decisao, "por": por, "em": em}
        return saida

    def decidir_produto(self, chave: str, tema: str, decisao: str, por: str = "contador", descricao: str = "") -> None:
        """Grava (ou substitui) a decisão do contador para o produto e o tema."""
        if decisao not in ("confirmado", "rejeitado"):
            raise ValueError("Decisão deve ser confirmado ou rejeitado.")
        em = datetime.now(timezone.utc).date().isoformat()
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("INSERT OR REPLACE INTO confirmacoes_produto VALUES (?,?,?,?,?,?)",
                          (chave, tema, decisao, por, em, descricao))
            if self.remoto is not None:
                banco.execute("INSERT OR IGNORE INTO confirmacoes_envio_pendente VALUES (?,?)", (chave, tema))
        if self.remoto is not None:
            self.sincronizar_remoto()  # sem rede, a decisão fica na fila e sai na próxima sincronização

    def fila_produtos(self, limite: int = 200) -> dict[str, object]:
        """Presunções ainda sem decisão, agrupadas por produto e tema, a partir das revisões gravadas."""
        decididas = {(c, t) for c, temas in self.confirmacoes_produto().items() for t in temas}
        with closing(conectar(self.caminho)) as banco:
            linhas = banco.execute("SELECT json_extract(resultado, '$.itens') FROM revisoes").fetchall()
        entradas = [{"chave": item.get("chave_produto"), "descricao": item.get("descricao", ""),
                     "provas": [p for p in item.get("provas") or []
                                if (item.get("chave_produto"), p.get("tema")) not in decididas]}
                    for (bruto,) in linhas if bruto for item in json.loads(bruto) if isinstance(item, dict)]
        grupos = fila(entradas)
        return {"fila": grupos[:limite], "total": len(grupos), "decididos": len(decididas)}

    def tutorial_blueajuda(self, tema: str, hash_fonte: str) -> dict | None:
        """Último tutorial gerado para o tema com o conteúdo-fonte atual; None se o material mudou ou nunca foi gerado."""
        with closing(conectar(self.caminho)) as banco:
            linha = banco.execute("""SELECT conteudo, provedor, modelo, gerado_em FROM blueajuda_tutoriais
                                     WHERE tema=? AND hash_fonte=? ORDER BY gerado_em DESC LIMIT 1""",
                                  (tema, hash_fonte)).fetchone()
        return None if not linha else {**json.loads(linha[0]), "provedor": linha[1], "modelo": linha[2], "gerado_em": linha[3]}

    def salvar_tutorial_blueajuda(self, tema: str, hash_fonte: str, provedor: str, modelo: str, conteudo: dict) -> None:
        """Grava (ou substitui) o tutorial do tema para este conteúdo-fonte e este modelo; versões antigas ficam."""
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("""INSERT OR REPLACE INTO blueajuda_tutoriais VALUES (?, ?, ?, ?, ?, ?)""",
                          (tema, hash_fonte, provedor, modelo, datetime.now(timezone.utc).isoformat(timespec="seconds"),
                           json.dumps(conteudo, ensure_ascii=False)))

    def perfil(self, cnpj: str | None, papel: str) -> dict | None:
        """Devolve o último contexto declarado para o CNPJ no papel (destinatario ou fornecedor)."""
        if papel not in PAPEIS_PERFIL or not dv_cnpj_valido(cnpj or ""):
            return None
        with closing(conectar(self.caminho)) as banco:
            linha = banco.execute("""SELECT dados, atualizado_em, revisao_origem FROM perfis_cnpj
                WHERE cnpj=? AND papel=? AND (revisao_origem IS NULL OR EXISTS
                    (SELECT 1 FROM revisoes WHERE id=perfis_cnpj.revisao_origem))""", (cnpj, papel)).fetchone()
        if not linha:
            return None
        return {**json.loads(linha[0]), "atualizado_em": linha[1], "revisao_origem": linha[2]}

    def salvar_perfil(self, cnpj: str | None, papel: str, dados: dict[str, str],
                      revisao: int | None = None) -> None:
        """Grava somente campos conhecidos e preenchidos; campos ausentes preservam o valor anterior."""
        permitidos = PAPEIS_PERFIL.get(papel)
        if permitidos is None or not dv_cnpj_valido(cnpj or ""):
            return
        novos = {campo: valor for campo, valor in dados.items()
                 if campo in permitidos and isinstance(valor, str) and valor and valor != Regime.A_CONFIRMAR}
        if not novos:
            return
        agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("""INSERT INTO perfis_cnpj (cnpj, papel, dados, atualizado_em, revisao_origem)
                SELECT ?, ?, ?, ?, ?
                WHERE ? IS NULL OR EXISTS (SELECT 1 FROM revisoes WHERE id=?)
                ON CONFLICT(cnpj, papel) DO UPDATE SET
                    dados=CASE WHEN perfis_cnpj.revisao_origem IS NULL OR EXISTS
                        (SELECT 1 FROM revisoes WHERE id=perfis_cnpj.revisao_origem)
                        THEN json_patch(perfis_cnpj.dados, excluded.dados) ELSE excluded.dados END,
                    atualizado_em=excluded.atualizado_em, revisao_origem=excluded.revisao_origem""",
                (cnpj, papel, json.dumps(novos, ensure_ascii=False), agora, revisao, revisao, revisao))

    def cadastro_cache(self, cnpj: str, fonte: str, *, ttl_dias: int = 30) -> dict | None:
        """Carrega uma consulta cadastral ainda dentro do prazo."""
        agora = datetime.now(timezone.utc).timestamp()
        with closing(conectar(self.caminho)) as banco:
            linha = banco.execute(
                "SELECT dados FROM cadastro_cache WHERE cnpj=? AND fonte=? AND consultado>=?",
                (cnpj, fonte, agora - ttl_dias * 86400),
            ).fetchone()
        return json.loads(linha[0]) if linha else None

    def salvar_cadastro_cache(self, cnpj: str, fonte: str, dados: dict) -> None:
        """Atualiza o cadastro de um fornecedor após consulta bem-sucedida."""
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute(
                "INSERT OR REPLACE INTO cadastro_cache VALUES (?,?,?,?)",
                (cnpj, fonte, datetime.now(timezone.utc).timestamp(), json.dumps(dados)),
            )

    def salvar(
        self, resultado: dict[str, object], emissao: str, uf_emitente: str,
        *, nota: Nota | None = None,
        modelo_embeddings: str | None = None, embeddings: dict[int, list[float]] | None = None,
    ) -> int:
        """Grava uma revisão completa em uma transação."""
        criada_em = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(conectar(self.caminho)) as banco, banco:
            if nota and nota.chave and len(nota.chave) == 44 and nota.chave.isascii() and nota.chave.isdecimal():
                banco.execute("BEGIN IMMEDIATE")
                anterior = banco.execute(
                    "SELECT id FROM revisoes WHERE json_extract(resultado, '$.documento.chave')=? "
                    "ORDER BY id DESC LIMIT 1", (nota.chave,),
                ).fetchone()
                if anterior:
                    raise RevisaoDuplicada(anterior[0])
            cursor = banco.execute(
                "INSERT INTO revisoes (criada_em, emissao, uf_emitente, resultado) VALUES (?, ?, ?, ?)",
                (criada_em, emissao, uf_emitente, _sem_derivados(resultado)),
            )
            revisao_id = int(cursor.lastrowid)
            if nota:
                banco.executemany("INSERT INTO vetores_itens VALUES (?, ?, ?, ?, ?)", [
                    (revisao_id, item.numero, item.ncm, item.cfop, json.dumps(vetor_descricao(item.descricao)))
                    for item in nota.itens
                ])
            if modelo_embeddings and embeddings:
                banco.executemany("INSERT INTO embeddings_itens VALUES (?, ?, ?, ?)", [
                    (revisao_id, numero, modelo_embeddings, json.dumps(vetor))
                    for numero, vetor in embeddings.items()
                ])
            return revisao_id

    def semelhantes(
        self, nota: Nota, emitente: Regime, destinatario: Regime, hash_xml: str,
        *, modo_analise: str = "real", modelo_embeddings: str | None = None, embeddings: dict[int, list[float]] | None = None,
    ) -> list[dict[str, object]]:
        """Recupera até três itens anteriores por item, com contexto fiscal compatível e descrição semelhante."""
        achados = []
        with closing(conectar(self.caminho)) as banco:
            # Filtros da revisão avaliados uma vez (cada json_extract relê o resultado inteiro).
            banco.execute("CREATE TEMP TABLE IF NOT EXISTS elegiveis (id INTEGER PRIMARY KEY, emissao TEXT)")
            banco.execute("DELETE FROM temp.elegiveis")
            banco.execute("""
                INSERT INTO temp.elegiveis SELECT r.id, r.emissao FROM revisoes r
                WHERE r.uf_emitente = ? AND json_extract(r.resultado, '$.regime_emitente') = ?
                AND json_extract(r.resultado, '$.regime_destinatario') = ?
                AND coalesce(json_extract(r.resultado, '$.modo_analise'), 'desconhecido') = ?
                AND json_extract(r.resultado, '$.hash_xml') <> ?
            """, (nota.uf_emitente, emitente, destinatario, modo_analise, hash_xml))
            if not banco.execute("SELECT 1 FROM temp.elegiveis LIMIT 1").fetchone():
                return []
            consultas: dict[tuple, list] = {}
            itens_anteriores: dict[int, dict[int, dict]] = {}
            cnpjs_anteriores: dict[int, str] = {}
            conferencias: dict[tuple[int, int], list] = {}
            # Os vetores do histórico são somente leitura durante a busca.
            ler_vetor = cache(json.loads)

            @cache
            def ler_lexical(texto: str) -> tuple[dict[str, int], int]:
                salvo = json.loads(texto)
                return salvo, quadrados(salvo)

            cnpj_atual = _digitos(nota.cnpj_emitente)
            for item in nota.itens:
                vetor = vetor_descricao(item.descricao)
                quadrados_vetor = quadrados(vetor)
                gtin_atual, codigo_atual = _chaves_produto(item.gtin, item.codigo_produto)
                subposicao = item.ncm[:6] if len(item.ncm) == 8 and item.ncm.isascii() and item.ncm.isdigit() else None
                minimo, maximo = (subposicao + "00", subposicao + "99") if subposicao else (item.ncm, item.ncm)
                chave_consulta = (minimo, maximo, len(item.ncm), item.cfop, item.ncm)
                if chave_consulta not in consultas:
                    consultas[chave_consulta] = banco.execute("""
                        SELECT v.revisao_id, v.numero, v.vetor, r.emissao, e.vetor, v.ncm
                        FROM vetores_itens v JOIN temp.elegiveis r ON r.id = v.revisao_id
                        LEFT JOIN embeddings_itens e ON e.revisao_id = v.revisao_id
                        AND e.numero = v.numero AND e.modelo = ?
                        WHERE v.ncm BETWEEN ? AND ? AND length(v.ncm) = ? AND v.cfop = ?
                        ORDER BY (v.ncm = ?) DESC, v.revisao_id DESC, v.numero LIMIT 100
                    """, (modelo_embeddings, minimo, maximo, len(item.ncm), item.cfop, item.ncm)).fetchall()
                candidatos = consultas[chave_consulta]
                semantico = embeddings.get(item.numero) if embeddings else None
                ranking = []
                for rid, numero, salvo, emissao, denso, ncm in candidatos:
                    embedding = ler_vetor(denso) if denso else None
                    usa_embedding = bool(semantico and embedding and len(embedding) == len(semantico))
                    if usa_embedding:
                        score = cosseno_denso(semantico, embedding)
                    else:
                        salvo_vetor, salvo_quadrados = ler_lexical(salvo)
                        score = similaridade(vetor, salvo_vetor, quadrados_vetor, salvo_quadrados)
                    exato = ncm == item.ncm
                    if rid not in itens_anteriores:
                        linha = banco.execute("""SELECT json_extract(resultado, '$.itens'),
                            json_extract(resultado, '$.cnpj_emitente') FROM revisoes WHERE id = ?""", (rid,)).fetchone()
                        itens_anteriores[rid] = {i.get("numero"): i for i in json.loads(linha[0] or "[]")} if linha else {}
                        cnpjs_anteriores[rid] = _digitos(linha[1]) if linha else ""
                    produto = _identidade(
                        gtin_atual, codigo_atual, itens_anteriores[rid].get(numero, {}),
                        bool(cnpj_atual) and cnpj_atual == cnpjs_anteriores[rid])
                    limite = (0.65 if usa_embedding else 0.35) if exato else 0.80
                    if produto and exato:
                        # Mesmo produto por identificador: a descrição pode variar entre notas.
                        ranking.append((True, 1.0 + score, rid, numero, emissao, ncm, usa_embedding, produto))
                    elif score >= limite:
                        ranking.append((exato, score, rid, numero, emissao, ncm, usa_embedding, produto))
                for exato, score, rid, numero, emissao, ncm, sem, produto in sorted(
                        ranking, key=lambda r: (r[7] is not None, r[0], r[1], r[2]), reverse=True)[:3]:
                    prefixo = f"Item {numero}: "
                    chave_conferencias = (rid, numero)
                    if chave_conferencias not in conferencias:
                        conferencias[chave_conferencias] = banco.execute(
                            "SELECT alerta, decisao, codigo FROM conferencias WHERE revisao=? AND alerta LIKE ? ORDER BY alerta",
                            (rid, prefixo + "%"),
                        ).fetchall()
                    decisoes = conferencias[chave_conferencias]
                    anterior = itens_anteriores[rid].get(numero, {})
                    diferencas = {campo: {"atual": getattr(item, campo), "anterior": anterior.get(campo)}
                                  for campo in ("cst", "csosn", "cest", "cbenef", "aliquota", "reducao")
                                  if anterior and getattr(item, campo) != anterior.get(campo)}
                    achados.append({
                        "item": item.numero, "revisao_id": rid, "item_historico": numero, "diferencas_xml": diferencas,
                        "emissao": emissao, "similaridade": round(score, 3),
                        "metodo": "semantico" if sem else "lexical", "ncm_historico": ncm,
                        "correspondencia": "mesmo NCM" if exato else "mesma subposição (6 dígitos)",
                        "mesmo_produto": produto,
                        "conferencias": [{"alerta": alerta[len(prefixo):], "decisao": decisao, "codigo": codigo or codigo_de(alerta)}
                                         for alerta, decisao, codigo in decisoes if decisao in ("correto", "divergente")],
                    })
        return achados

    def recentes(self) -> list[dict[str, object]]:
        """Lista os 50 registros mais recentes do histórico."""
        with closing(conectar(self.caminho)) as banco:
            banco.row_factory = sqlite3.Row
            linhas = banco.execute("""
                SELECT r.id, r.criada_em, r.emissao, r.uf_emitente,
                       json_extract(r.resultado, '$.documento.numero') AS numero,
                       COALESCE(json_extract(r.resultado, '$.operacao.emitente'),
                                json_extract(r.resultado, '$.cnpj_emitente')) AS emitente,
                       COALESCE(json_array_length(r.resultado, '$.erros'), 0) AS erros,
                       MAX(0, COALESCE(json_array_length(r.resultado, '$.alertas'), 0)
                           - (SELECT COUNT(*) FROM conferencias c WHERE c.revisao = r.id)) AS pendentes
                       , r.resultado AS resultado_json
                FROM revisoes r ORDER BY r.id DESC LIMIT 50
            """)
            registros = []
            for linha in linhas.fetchall():
                registro = dict(linha)
                resultado = json.loads(registro.pop("resultado_json"))
                carregar_conferencias(banco, registro["id"], resultado)
                registro["conclusao"] = concluir(resultado)  # mesmo cálculo do painel e da exportação
                registros.append(registro)
            return registros

    def por_chave(self, chave: str) -> dict[str, object] | None:
        """Revisão mais recente da NF-e com esta chave de acesso, sem conferências nem derivados; None se não houver."""
        if not (len(chave) == 44 and chave.isascii() and chave.isdecimal()):
            return None
        with closing(conectar(self.caminho)) as banco:
            linha = banco.execute(
                "SELECT id, resultado FROM revisoes WHERE json_extract(resultado, '$.documento.chave')=? "
                "ORDER BY id DESC LIMIT 1", (chave,),
            ).fetchone()
        if linha is None:
            return None
        return {**json.loads(linha[1]), "id_historico": linha[0]}

    def obter(self, id_revisao: int) -> dict[str, object] | None:
        """Recupera o resultado original sem rodar a validação novamente."""
        with closing(conectar(self.caminho)) as banco:
            linha = banco.execute(
                "SELECT resultado FROM revisoes WHERE id = ?", (id_revisao,),
            ).fetchone()
            if linha is None:
                return None
            resultado = json.loads(linha[0])
            carregar_conferencias(banco, id_revisao, resultado)
        if sugestoes := self._sugestoes_memoria(resultado, id_revisao):
            resultado["sugestoes_memoria"] = sugestoes
        resultado["id_historico"] = id_revisao
        resultado["conclusao"] = concluir(resultado)
        return resultado

    @staticmethod
    def _versao_regra(regra_id: str) -> str:
        regra = REGRAS[regra_id]
        definicao = json.dumps(regra.__dict__, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(definicao.encode("utf-8")).hexdigest()

    @staticmethod
    def _chave_memoria(resultado: dict, alerta: str, itens_por_numero: dict[object, dict] | None = None) -> tuple | None:
        cnpj = re.sub(r"[^0-9A-Z]", "", str(resultado.get("cnpj_emitente") or "").upper())
        numero, _ = separar_item(alerta)
        if not dv_cnpj_valido(cnpj) or numero is None:
            return None
        if itens_por_numero is None:
            itens_por_numero = Historico._indice_itens(resultado)
        item = itens_por_numero.get(numero)
        if not item:
            return None
        codigo, regra_id = classificar(alerta)
        if codigo == NAO_CLASSIFICADO or regra_id in REGRAS_SEM_MEMORIA:
            return None
        campos = tuple(str(item.get(campo) or "") for campo in ("ncm", "cfop", "cst", "csosn", "cbenef"))
        tabela_cbenef = resultado.get("tabela_cbenef") or {}
        tabela_cest = resultado.get("tabela_cest") or {}
        mapa_art39 = resultado.get("mapa_art39") or {}
        pmpf = item.get("conferencia_pmpf") or {}
        fatos = {
            "politica": 3,
            "regra": Historico._versao_regra(regra_id),
            "item": {campo: item.get(campo) for campo in CAMPOS_MEMORIA_ITEM},
            "evidencias": {campo: item.get(campo) for campo in (
                "ficha_declarada", "referencias_cest", "dispositivo_cbenef", "premissa_art39",
                "carga_nominal_xml", "carga_efetiva_xml",
            )},
            "operacao": {campo: resultado.get(campo) for campo in (
                "uf_emitente", "uf_destinatario", "regime_emitente", "regime_destinatario",
                "crt_emitente", "ind_final", "finalidade_nfe", "contexto_declarado", "modo_analise",
            )},
            "edicoes": {
                "cbenef": tabela_cbenef,
                "cest": tabela_cest.get("snapshot_sha256"),
                "art39": (mapa_art39.get("versao"), mapa_art39.get("consultado_em")),
            },
        }
        if pmpf and regra_id == "PMPF":
            fatos["referencia_pmpf"] = {campo: pmpf[campo] for campo in (
                "linha", "ato", "preco", "consulta_em", "vigencia_inicio", "vigencia_fim", "estado", "motivo",
            ) if campo in pmpf}
        if regra_id == "IVA_REFERENCIA":
            iva = item.get("conferencia_iva") or {}
            fatos["referencia_iva"] = {campo: iva.get(campo) for campo in (
                "linha", "ato_iva", "margem_referencia", "limite_operacao", "consulta_em", "estado", "motivo",
            )}
        # O índice existente guarda a assinatura; registros antigos continuam no histórico.
        assinatura = json.dumps(fatos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        versao = hashlib.sha256(assinatura.encode("utf-8")).hexdigest()
        return (cnpj, *campos, codigo, regra_id, versao, numero)

    @staticmethod
    def _indice_itens(resultado: dict) -> dict[object, dict]:
        """Itens por número; o primeiro de cada número prevalece, como na busca sequencial."""
        indice: dict[object, dict] = {}
        for item in resultado.get("itens", []):
            indice.setdefault(item.get("numero"), item)
        return indice

    def sugestoes_memoria(self, resultado: dict, revisao_atual: int) -> list[dict]:
        """Decisões anteriores do mesmo fornecedor e produto para os alertas pendentes (não as aplica)."""
        return self._sugestoes_memoria(resultado, revisao_atual)

    def _sugestoes_memoria(self, resultado: dict, revisao_atual: int) -> list[dict]:
        confirmados = set(resultado.get("alertas_confirmados", []))
        pendentes = [alerta for alerta in resultado.get("alertas", []) if alerta not in confirmados]
        sugestoes = []
        indice = self._indice_itens(resultado)
        with closing(conectar(self.caminho)) as banco:
            for alerta in pendentes:
                chave = self._chave_memoria(resultado, alerta, indice)
                if chave is None:
                    continue
                cnpj, ncm, cfop, cst, csosn, cbenef, codigo, regra_id, versao, item = chave
                anterior = banco.execute("""SELECT decisao, resposta, revisao_origem, item_origem,
                    alerta_origem, criada_em FROM memorias_decisoes
                    WHERE cnpj_emitente=? AND ncm=? AND cfop=? AND cst=? AND csosn=? AND cbenef=?
                    AND codigo_achado=? AND versao_regra=? AND revisao_origem<>? AND decisao IN ('correto','divergente')
                    ORDER BY id DESC LIMIT 1""",
                    (cnpj, ncm, cfop, cst, csosn, cbenef, codigo, versao, revisao_atual)).fetchone()
                if anterior:
                    decisao, resposta, origem, item_origem, alerta_origem, criada_em = anterior
                    sugestoes.append({"alerta": alerta, "codigo": codigo, "regra": regra_id,
                        "versao_regra": versao, "decisao": decisao, "resposta": resposta,
                        "criada_em": criada_em, "origem": {"revisao": origem, "item": item_origem,
                        "alerta": alerta_origem}})
        return sugestoes

    def conferir(self, revisao: int, alertas: list[str], confirmar: bool, decisao: str = "anterior", resposta: str = "") -> None:
        """Registra ou reabre alertas existentes da mesma revisão em uma transação."""
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("BEGIN IMMEDIATE")
            linha = banco.execute("SELECT resultado FROM revisoes WHERE id=?", (revisao,)).fetchone()
            if not linha:
                raise ValueError("Revisão ausente.")
            resultado = json.loads(linha[0])
            if not set(alertas).issubset(resultado.get("alertas", [])):
                raise ValueError("Alerta ausente nesta revisão.")
            if resultado.get("parecer"):
                resultado["estado_validacao_parecer"] = "desatualizado"
            resultado["versao_conferencias"] = resultado.get("versao_conferencias", 0) + 1
            banco.execute("UPDATE revisoes SET resultado=? WHERE id=?",
                          (_sem_derivados(resultado), revisao))
            if confirmar:
                banco.executemany("INSERT OR REPLACE INTO conferencias(revisao, alerta, decisao, resposta, codigo) VALUES (?,?,?,?,?)",
                                  [(revisao, alerta, decisao, resposta or None, codigo_de(alerta)) for alerta in alertas])
                if decisao in ("correto", "divergente"):
                    criada_em = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    memorias = []
                    indice = self._indice_itens(resultado)
                    for alerta in alertas:
                        chave = self._chave_memoria(resultado, alerta, indice)
                        if chave is None:
                            continue
                        cnpj, ncm, cfop, cst, csosn, cbenef, codigo, _regra_id, versao, item = chave
                        memorias.append((cnpj, ncm, cfop, cst, csosn, cbenef, codigo, versao,
                            decisao, resposta or None, revisao, item, alerta, criada_em))
                    banco.executemany("""INSERT INTO memorias_decisoes
                        (cnpj_emitente,ncm,cfop,cst,csosn,cbenef,codigo_achado,versao_regra,decisao,
                         resposta,revisao_origem,item_origem,alerta_origem,criada_em)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", memorias)
            else:
                banco.executemany("DELETE FROM conferencias WHERE revisao=? AND alerta=?",
                                  [(revisao, alerta) for alerta in alertas])

    def conferir_pela_ia(self, revisao: int, decisoes: list[tuple[str, str, str]]) -> list[str]:
        """Grava decisões da pesquisa da IA só em alertas ainda pendentes e devolve os alertas gravados.

        Cada tupla é (alerta, "correto" ou "divergente", justificativa com as fontes). A decisão de uma pessoa
        nunca é substituída, e a decisão da IA não entra na memória entre notas (que guarda só o que o revisor confirmou).
        """
        gravados: list[str] = []
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("BEGIN IMMEDIATE")
            linha = banco.execute("SELECT resultado FROM revisoes WHERE id=?", (revisao,)).fetchone()
            if not linha:
                raise ValueError("Revisão ausente.")
            resultado = json.loads(linha[0])
            existentes = set(resultado.get("alertas", []))
            for alerta, decisao, resposta in decisoes:
                if alerta not in existentes or decisao not in ("correto", "divergente"):
                    continue
                cursor = banco.execute(
                    "INSERT OR IGNORE INTO conferencias(revisao, alerta, decisao, resposta, codigo, origem) VALUES (?,?,?,?,?,'ia')",
                    (revisao, alerta, decisao, resposta[:480] or None, codigo_de(alerta)))
                if cursor.rowcount:
                    gravados.append(alerta)
            if gravados:
                if resultado.get("parecer"):
                    resultado["estado_validacao_parecer"] = "desatualizado"
                resultado["versao_conferencias"] = resultado.get("versao_conferencias", 0) + 1
                banco.execute("UPDATE revisoes SET resultado=? WHERE id=?", (_sem_derivados(resultado), revisao))
        return gravados

    def atualizar(self, id_revisao: int, resultado: dict[str, object]) -> None:
        """Atualiza o JSON de uma revisão existente, preservando seus índices."""
        dados = {campo: valor for campo, valor in resultado.items() if campo not in (
            "id_historico", "alertas_confirmados", "decisoes_alertas", "respostas_conferencia", "sugestoes_memoria",
        "alertas_decididos_pela_ia")}
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("BEGIN IMMEDIATE")
            linha = banco.execute("SELECT resultado FROM revisoes WHERE id=?", (id_revisao,)).fetchone()
            if linha:
                # Uma decisão registrada depois da leitura (outra aba) não pode sumir: preserva a versão do banco
                # e mantém o parecer como desatualizado, em vez de gravá-lo como consistente.
                versao_banco = json.loads(linha[0]).get("versao_conferencias", 0)
                if versao_banco != dados.get("versao_conferencias", 0):
                    dados["versao_conferencias"] = versao_banco
                    if dados.get("parecer"):
                        dados["estado_validacao_parecer"] = "desatualizado"
            banco.execute("UPDATE revisoes SET resultado = ? WHERE id = ?",
                          (_sem_derivados(dados), id_revisao))

    def reenfileirar(self, numero: int, pedido: dict) -> None:
        """Reabre apenas trabalhos interrompidos, sem alterar as conferências."""
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("""UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia',json(?))
                WHERE id=? AND json_extract(resultado,'$.fila_ia.estado')='interrompido'""",
                (json.dumps(pedido), numero))

    def solicitar_conclusao(self, numero: int, respostas: dict[str, str], pedido: dict) -> None:
        """Salva a complementação e agenda o novo parecer em uma transação."""
        with closing(conectar(self.caminho)) as banco, banco:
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
            for campo in ("parametros_parecer", "pareceres_parciais", "progresso_parecer", "fontes_citadas",
                          "aviso_parecer", "modelo_parecer", "respostas_ia_parecer"):
                dados.pop(campo, None)
            dados.update(fila_ia=pedido, parecer="", origem_parecer="pendente")
            banco.execute("UPDATE revisoes SET resultado=? WHERE id=?", (json.dumps(dados), numero))
