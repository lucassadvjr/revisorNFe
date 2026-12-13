"""Reaproveitamento conservador do parecer de um item entre revisões (origem: branch tolerancias-fiscais).

A IA só é dispensada quando a assinatura é idêntica: versão das instruções, dos parâmetros fixos e das
regras do motor; provedor e modelo; identidade do produto (código do fornecedor no mesmo CNPJ ou, na
falta, o GTIN válido); destinatário; dados do item e todo o contexto enviado à IA (tolerâncias,
parâmetros do revisor, fontes, decisões). Qualquer diferença gera nova chamada. O texto reaproveitado
cita a revisão de origem; casos semelhantes e numeração da nota não entram na identidade.

Limites: o reaproveitamento vale só no modo real e com histórico; um parecer sem fundamento da IA
não é guardado. A tabela vive no mesmo banco SQLite do histórico e some com a revisão de origem.
"""
import hashlib
import json
from contextlib import closing

from .banco import conectar

from .gtin import gtin_valido
from .llm_analyzer import INSTRUCOES, PARAMETROS_PARECER, OrigemResposta, _preparar_contexto, gerar_com_origem
from .regras import REGRAS

CAMPOS_IDENTIDADE = frozenset({"numero", "codigo_produto", "gtin", "gtin_trib"})


class MemoriaParecer:
    """Envolve o analisador: consulta por assinatura e registra a revisão que forneceu o texto."""

    def __init__(self, analisador, caminho, revisao: int) -> None:
        self.analisador = analisador
        self.provedor = analisador.provedor
        self.modelo = analisador.modelo
        self.caminho = caminho
        self.revisao = revisao
        regras = sorted((codigo, repr(regra)) for codigo, regra in REGRAS.items())
        self.versao = hashlib.sha256((INSTRUCOES + PARAMETROS_PARECER + repr(regras)).encode("utf-8")).hexdigest()

    def __getattr__(self, nome):
        """Demais capacidades (completar, pesquisar, _completar) seguem para o analisador envolvido."""
        return getattr(self.analisador, nome)

    def assinatura(self, dados: dict) -> str | None:
        """Assinatura do grupo de um item; None quando não há identidade estável do produto."""
        if dados.get("modo_analise") != "real" or len(dados.get("itens", [])) != 1:
            return None
        item = dados["itens"][0]
        cnpj, codigo = dados.get("cnpj_emitente"), item.get("codigo_produto")
        gtins = sorted({item.get(k) for k in ("gtin", "gtin_trib") if gtin_valido(item.get(k))})
        if not (cnpj and codigo) and not gtins:
            return None
        # Código interno só é único dentro do fornecedor; o GTIN identifica entre fornecedores.
        identidade = ["fornecedor", cnpj, codigo] if cnpj and codigo else ["gtin", gtins]
        contexto = json.loads(_preparar_contexto({**dados, "casos_semelhantes": []}))
        for item_contexto in contexto.get("itens", []):
            for campo in CAMPOS_IDENTIDADE:
                item_contexto.pop(campo, None)
        partes = [self.versao, self.provedor, self.modelo, identidade, dados.get("cnpj_destinatario"), contexto]
        return hashlib.sha256(json.dumps(partes, sort_keys=True, ensure_ascii=False,
                                         separators=(",", ":")).encode("utf-8")).hexdigest()

    def gerar_contextual(self, dados: dict) -> tuple[str, list[str]]:
        """Gera o texto e as fontes com o reaproveitamento existente."""
        texto, fontes, _ = self.gerar_com_origem(dados)
        return texto, fontes

    def gerar_com_origem(self, dados: dict) -> tuple[str, list[str], OrigemResposta]:
        """Preserva a origem da geração inicial ao reutilizar um parecer."""
        assinatura = self.assinatura(dados)
        if assinatura is None:
            return gerar_com_origem(self.analisador, dados)
        with closing(conectar(self.caminho, somente_leitura=True)) as db:
            registro = db.execute("""SELECT m.revisao, m.texto, m.fontes, m.origem FROM memoria_parecer m
                JOIN revisoes r ON r.id = m.revisao WHERE assinatura = ?""", (assinatura,)).fetchone()
        if registro:
            revisao, texto, fontes, origem = registro
            resposta = json.loads(origem) if origem else {"provedor": None, "modelo": None, "via_reserva": None}
            resposta["revisao_reutilizada"] = revisao
            return f"Reutilizado da revisão nº {revisao} (mesmo produto e mesmo contexto).\n{texto}", json.loads(fontes), resposta
        texto, fontes, origem = gerar_com_origem(self.analisador, {**dados, "casos_semelhantes": []})
        if "A IA não apresentou fundamento" not in texto:
            with closing(conectar(self.caminho)) as db, db:
                db.execute("INSERT OR IGNORE INTO memoria_parecer VALUES (?, ?, ?, ?, ?)",
                           (assinatura, self.revisao, texto, json.dumps(fontes), json.dumps(origem)))
        return texto, fontes, origem
