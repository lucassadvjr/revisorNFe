"""Guarda no SQLite as referências importadas do Bluesoft: produtos, nomes de figuras e regras por figura.

Cada importação substitui a anterior do mesmo tipo. As regras são guardadas como o texto original, já validado
na importação, e relidas a cada uso; os dados reais do ERP ficam só no banco local do analista.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
import re

from .banco import conectar
from . import catalogo_erp, espelho_bluesoft, figuras_bluesoft

LIMITE_TEXTO = 12 * 1024 * 1024
# Ramos de atividade da loja como o Bluesoft os lista nas regras observadas.
RAMOS_LOJA = ("Varejo", "Atacado", "Distribuidor")


def _nomes_de_figuras(texto: str) -> list[str]:
    """Aceita um nome por linha ou o HTML copiado da lista do ERP (select2)."""
    if "select2-result-label" in texto:
        brutos = re.findall(r'select2-result-label[^>]*>(?:<span[^>]*></span>)?([^<]+)<', texto)
    else:
        brutos = texto.splitlines()
    nomes = [re.sub(r"\s+", " ", n).strip() for n in brutos]
    return list(dict.fromkeys(n for n in nomes if n and n.casefold() != "selecione"))


class ReferenciasERP:
    def __init__(self, caminho) -> None:
        self.caminho = caminho
        with closing(conectar(caminho)) as banco, banco:
            banco.execute("""CREATE TABLE IF NOT EXISTS referencias_erp (
                chave TEXT PRIMARY KEY, valor TEXT NOT NULL, atualizado_em TEXT NOT NULL)""")
            banco.execute("""CREATE TABLE IF NOT EXISTS catalogo_erp (
                codigo TEXT PRIMARY KEY, gtin TEXT NOT NULL, ncm TEXT NOT NULL, cest TEXT NOT NULL)""")
            banco.execute("""CREATE TABLE IF NOT EXISTS decisoes_cadastro (
                dominio TEXT NOT NULL, codigo TEXT NOT NULL, valor TEXT NOT NULL, decidido_em TEXT NOT NULL,
                PRIMARY KEY (dominio, codigo, valor))""")
            if "nome" not in {c[1] for c in banco.execute("PRAGMA table_info(catalogo_erp)")}:
                banco.execute("ALTER TABLE catalogo_erp ADD COLUMN nome TEXT NOT NULL DEFAULT ''")
        self._cache: tuple | None = None

    def _gravar(self, banco, chave: str, valor: dict) -> None:
        agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
        banco.execute("INSERT OR REPLACE INTO referencias_erp VALUES (?,?,?)",
                      (chave, json.dumps(valor, ensure_ascii=False), agora))

    def importar_figuras(self, texto: str) -> dict:
        nomes = _nomes_de_figuras(texto)
        if not nomes:
            raise ValueError("Nenhum nome de figura encontrado.")
        with closing(conectar(self.caminho)) as banco, banco:
            self._gravar(banco, "figuras", {"nomes": nomes})
        self._cache = None
        avisos = [f"{f.nome}: {a}" for f in map(figuras_bluesoft.ler_nome, nomes) for a in f.avisos]
        return {"figuras": len(nomes), "avisos": avisos}

    def importar_regras(self, figura: str, texto: str) -> dict:
        figura = re.sub(r"\s+", " ", figura).strip()
        if not figura:
            raise ValueError("Informe o nome da figura a que as regras pertencem.")
        texto = texto.strip()
        if texto.startswith("["):
            regras, formato = espelho_bluesoft.importar_json(texto), "json"
        elif "\t" in texto.splitlines()[0]:
            regras, formato = espelho_bluesoft.importar_grade(texto), "grade"
        else:
            regras, formato = espelho_bluesoft.importar_regras(texto), "legado"
        with closing(conectar(self.caminho)) as banco, banco:
            self._gravar(banco, "regras:" + figura, {"formato": formato, "texto": texto})
        self._cache = None
        entrada = [r for r in regras if r.tipo_regra.casefold() == "entrada"]
        return {"figura": figura, "regras": len(regras), "entrada": len(entrada),
                "ativas_entrada": sum(r.ativa is not False for r in entrada), "formato": formato}

    def importar_catalogo(self, texto: str) -> dict:
        produtos = catalogo_erp.importar(texto)
        with closing(conectar(self.caminho)) as banco, banco:
            banco.execute("DELETE FROM catalogo_erp")
            banco.executemany("INSERT OR REPLACE INTO catalogo_erp (codigo, gtin, ncm, cest, nome) VALUES (?,?,?,?,?)",
                              [(p.codigo, p.gtin, p.ncm, p.cest, p.nome) for p in produtos])
            self._gravar(banco, "catalogo", {"produtos": len(produtos)})
        self._cache = None
        catalogo = catalogo_erp.CatalogoERP(produtos)
        return {"produtos": catalogo.total, "com_gtin_valido": catalogo.com_gtin_valido,
                "ncm_concentrados": {n: round(f, 3) for n, f in catalogo.ncm_concentrados.items()}}

    def definir_ramo_loja(self, ramo: str) -> dict:
        """Ramo de atividade da loja que recebe; vazio volta a "não informado"."""
        ramo = ramo.strip()
        if ramo and ramo not in RAMOS_LOJA:
            raise ValueError("Ramo da loja desconhecido: use " + ", ".join(RAMOS_LOJA) + " ou deixe em branco.")
        with closing(conectar(self.caminho)) as banco, banco:
            if ramo:
                self._gravar(banco, "ramo_loja", {"ramo": ramo})
            else:
                banco.execute("DELETE FROM referencias_erp WHERE chave='ramo_loja'")
        self._cache = None
        return {"ramo_loja": ramo or None}

    def decidir(self, dominio: str, codigo: str, valor: str, decisao: str) -> dict:
        """Guarda que o fiscal considerou correto o NCM/CEST do produto ("mantido") ou desfaz a decisão.

        A decisão vale só para o valor decidido: se o NCM/CEST do produto mudar numa nova importação, o apontamento volta.
        """
        if dominio not in ("ncm", "cest", "sem_cest") or decisao not in ("mantido", "desfazer"):
            raise ValueError("Decisão inválida: use domínio ncm, cest ou sem_cest e decisão mantido ou desfazer.")
        codigo, valor = codigo.strip(), valor.strip()
        if not codigo or len(codigo) > 40 or len(valor) > 40:
            raise ValueError("Informe o código do produto (ou NCM, em sem_cest) e o valor decidido.")
        with closing(conectar(self.caminho)) as banco, banco:
            if decisao == "mantido":
                banco.execute("INSERT OR REPLACE INTO decisoes_cadastro VALUES (?,?,?,?)",
                              (dominio, codigo, valor, datetime.now(timezone.utc).isoformat(timespec="seconds")))
            else:
                banco.execute("DELETE FROM decisoes_cadastro WHERE dominio=? AND codigo=? AND valor=?", (dominio, codigo, valor))
        return {"dominio": dominio, "codigo": codigo, "valor": valor, "decisao": decisao}

    def mantidos(self, dominio: str) -> set[tuple[str, str]]:
        with closing(conectar(self.caminho)) as banco:
            return {(c, v) for c, v in banco.execute("SELECT codigo, valor FROM decisoes_cadastro WHERE dominio=?", (dominio,))}

    def apagar(self, tipo: str, figura: str = "") -> None:
        with closing(conectar(self.caminho)) as banco, banco:
            if tipo == "catalogo":
                banco.execute("DELETE FROM catalogo_erp")
                banco.execute("DELETE FROM referencias_erp WHERE chave='catalogo'")
            elif tipo == "figuras":
                banco.execute("DELETE FROM referencias_erp WHERE chave='figuras'")
            elif tipo == "regras":
                banco.execute("DELETE FROM referencias_erp WHERE chave=?", ("regras:" + figura,))
            else:
                raise ValueError("Tipo desconhecido.")
        self._cache = None

    def resumo(self) -> dict:
        with closing(conectar(self.caminho)) as banco:
            linhas = dict((c, (json.loads(v), a)) for c, v, a in banco.execute("SELECT chave, valor, atualizado_em FROM referencias_erp"))
        return {"catalogo": {"produtos": linhas["catalogo"][0]["produtos"], "atualizado_em": linhas["catalogo"][1]} if "catalogo" in linhas else None,
                "figuras": {"total": len(linhas["figuras"][0]["nomes"]), "atualizado_em": linhas["figuras"][1]} if "figuras" in linhas else None,
                "ramo_loja": linhas["ramo_loja"][0]["ramo"] if "ramo_loja" in linhas else None,
                "regras": [{"figura": c[len("regras:"):], "atualizado_em": a} for c, (_, a) in sorted(linhas.items()) if c.startswith("regras:")]}

    def carregar(self) -> dict:
        """Catálogo, figuras e regras prontos para o espelho; refaz só quando algo foi importado."""
        with closing(conectar(self.caminho)) as banco:
            token = tuple(banco.execute("SELECT chave, atualizado_em FROM referencias_erp ORDER BY chave").fetchall())
            if self._cache and self._cache[0] == token:
                return self._cache[1]
            linhas = {c: json.loads(v) for c, v in banco.execute("SELECT chave, valor FROM referencias_erp")}
            produtos = [catalogo_erp.ProdutoERP(*r) for r in banco.execute("SELECT codigo, gtin, ncm, cest, nome FROM catalogo_erp")] \
                if "catalogo" in linhas else []
        leitores = {"json": espelho_bluesoft.importar_json, "grade": espelho_bluesoft.importar_grade,
                    "legado": espelho_bluesoft.importar_regras}
        dados = {"ramo_loja": linhas.get("ramo_loja", {}).get("ramo"),
                 "catalogo": catalogo_erp.CatalogoERP(produtos) if produtos else None,
                 "figuras": [figuras_bluesoft.ler_nome(n) for n in linhas.get("figuras", {}).get("nomes", [])],
                 "regras_por_figura": {c[len("regras:"):]: leitores[v["formato"]](v["texto"])
                                       for c, v in linhas.items() if c.startswith("regras:")}}
        self._cache = (token, dados)
        return dados
