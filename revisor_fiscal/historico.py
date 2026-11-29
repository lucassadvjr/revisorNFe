"""Persistência do resultado e dos dados de contexto da revisão."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .models import Nota, Regime
from .embeddings import cosseno_denso
from .regras import codigo_de
from .similaridade import similaridade, vetor_descricao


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

    def salvar(
        self, resultado: dict[str, object], emissao: str, uf_emitente: str,
        *, nota: Nota | None = None,
        modelo_embeddings: str | None = None, embeddings: dict[int, list[float]] | None = None,
    ) -> int:
        """Grava uma revisão completa em uma transação."""
        criada_em = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(sqlite3.connect(self.caminho)) as banco, banco:
            cursor = banco.execute(
                "INSERT INTO revisoes (criada_em, emissao, uf_emitente, resultado) VALUES (?, ?, ?, ?)",
                (criada_em, emissao, uf_emitente, json.dumps(resultado, ensure_ascii=False)),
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
        with closing(sqlite3.connect(self.caminho)) as banco:
            for item in nota.itens:
                vetor = vetor_descricao(item.descricao)
                subposicao = item.ncm[:6] if len(item.ncm) == 8 and item.ncm.isascii() and item.ncm.isdigit() else None
                minimo, maximo = (subposicao + "00", subposicao + "99") if subposicao else (item.ncm, item.ncm)
                candidatos = banco.execute("""
                    SELECT v.revisao_id, v.numero, v.vetor, r.emissao, e.vetor, v.ncm
                    FROM vetores_itens v JOIN revisoes r ON r.id = v.revisao_id
                    LEFT JOIN embeddings_itens e ON e.revisao_id = v.revisao_id
                    AND e.numero = v.numero AND e.modelo = ?
                    WHERE v.ncm BETWEEN ? AND ? AND length(v.ncm) = ? AND v.cfop = ? AND r.uf_emitente = ?
                    AND json_extract(r.resultado, '$.regime_emitente') = ?
                    AND json_extract(r.resultado, '$.regime_destinatario') = ?
                    AND coalesce(json_extract(r.resultado, '$.modo_analise'), 'desconhecido') = ?
                    AND json_extract(r.resultado, '$.hash_xml') <> ?
                    ORDER BY (v.ncm = ?) DESC, v.revisao_id DESC, v.numero LIMIT 100
                """, (modelo_embeddings, minimo, maximo, len(item.ncm), item.cfop, nota.uf_emitente, emitente, destinatario, modo_analise, hash_xml, item.ncm))
                semantico = embeddings.get(item.numero) if embeddings else None
                ranking = []
                for rid, numero, salvo, emissao, denso, ncm in candidatos:
                    embedding = json.loads(denso) if denso else None
                    usa_embedding = bool(semantico and embedding and len(embedding) == len(semantico))
                    score = cosseno_denso(semantico, embedding) if usa_embedding else similaridade(vetor, json.loads(salvo))
                    exato = ncm == item.ncm
                    limite = (0.65 if usa_embedding else 0.35) if exato else 0.80
                    if score >= limite:
                        ranking.append((exato, score, rid, numero, emissao, ncm, usa_embedding))
                for exato, score, rid, numero, emissao, ncm, sem in sorted(ranking, reverse=True)[:3]:
                    prefixo = f"Item {numero}: "
                    decisoes = banco.execute(
                        "SELECT alerta, decisao, codigo FROM conferencias WHERE revisao=? AND alerta LIKE ? ORDER BY alerta",
                        (rid, prefixo + "%"),
                    )
                    anterior = banco.execute("""
                        SELECT j.value FROM revisoes r, json_each(r.resultado, '$.itens') j
                        WHERE r.id = ? AND json_extract(j.value, '$.numero') = ? LIMIT 1
                    """, (rid, numero)).fetchone()
                    anterior = json.loads(anterior[0]) if anterior else {}
                    diferencas = {campo: {"atual": getattr(item, campo), "anterior": anterior.get(campo)}
                                  for campo in ("cst", "csosn", "cest", "cbenef", "aliquota", "reducao")
                                  if anterior and getattr(item, campo) != anterior.get(campo)}
                    achados.append({
                        "item": item.numero, "revisao_id": rid, "item_historico": numero, "diferencas_xml": diferencas,
                        "emissao": emissao, "similaridade": round(score, 3),
                        "metodo": "semantico" if sem else "lexical", "ncm_historico": ncm,
                        "correspondencia": "mesmo NCM" if exato else "mesma subposição (6 dígitos)",
                        "conferencias": [{"alerta": alerta[len(prefixo):], "decisao": decisao, "codigo": codigo or codigo_de(alerta)}
                                         for alerta, decisao, codigo in decisoes if decisao in ("correto", "divergente")],
                    })
        return achados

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
