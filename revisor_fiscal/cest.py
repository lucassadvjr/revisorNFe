"""Consulta ao recorte de NCM e CEST extraído dos anexos do CONFAZ."""
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path

from .models import Item
from .prova import prova

FONTE_CEST = "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18"


def _data_iso(valor: str | None) -> date | None:
    try:
        return date.fromisoformat(valor) if valor else None
    except (TypeError, ValueError):
        return None


def _descricao(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto.casefold())
    sem_acentos = "".join(c for c in normalizado if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", sem_acentos))


def hash_snapshot(dados: dict) -> str:
    """Calcula o hash determinístico do snapshot sem incluir o próprio hash."""
    conteudo = {chave: valor for chave, valor in dados.items() if chave != "snapshot_sha256"}
    serializado = json.dumps(conteudo, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(serializado.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RegistroCEST:
    anexo: str
    item: str
    cest: str
    prefixos: tuple[str, ...]
    vigencia_inicio: str | None = None
    vigencia_fim: str | None = None
    anexo_derivado: bool = False  # anexo inferido pelo segmento do CEST; o snapshot não o trazia
    descricao: str = ""  # descrição do item no anexo, como extraída do Convênio

    @property
    def rotulo(self) -> str:
        """Texto usado nas referências: anexo (marcado quando derivado) e item."""
        anexo = f"Anexo {self.anexo}" + (", derivado do segmento" if self.anexo_derivado else "")
        return f"{self.cest} ({anexo}, item {self.item})"

    def vigencia_em(self, emissao: date | None) -> bool | None:
        """Avalia a vigência documentada. Retorna None se faltar evidência temporal."""
        inicio = _data_iso(self.vigencia_inicio)
        fim = _data_iso(self.vigencia_fim)
        if emissao is None or inicio is None or (self.vigencia_fim is not None and fim is None):
            return None
        if fim is not None and inicio > fim:
            return None
        return inicio <= emissao and (fim is None or emissao <= fim)


ANEXO_NAO_IDENTIFICADO = "não identificado"


def anexos_por_segmento(registros: list[dict]) -> dict[str, str]:
    """Mapeia o segmento do CEST (dois primeiros dígitos) ao anexo, só quando a relação é unívoca.

    No Convênio ICMS 142/18 cada segmento pertence a um único anexo. A extração do CONFAZ perdeu o
    anexo de parte dos registros; o segmento permite recuperá-lo sem inventar dado. Se o snapshot
    trouxer dois anexos para o mesmo segmento, o segmento fica fora do mapa (sem derivação).
    """
    vistos: dict[str, set[str]] = {}
    for linha in registros:
        anexo = linha.get("anexo")
        if anexo and anexo != ANEXO_NAO_IDENTIFICADO and len(str(linha.get("cest", ""))) == 7:
            vistos.setdefault(str(linha["cest"])[:2], set()).add(anexo)
    return {segmento: next(iter(anexos)) for segmento, anexos in vistos.items() if len(anexos) == 1}


@dataclass(frozen=True)
class CatalogoCEST:
    fonte: str
    consulta: str
    por_cest: dict[str, list[RegistroCEST]]
    por_prefixo: dict[str, list[RegistroCEST]]
    snapshot_sha256: str
    fonte_sha256: str | None
    registros_lidos: int | None
    registros_fora_extracao: int | None
    registros_sem_vigencia: int
    vigencia_por_registro: str
    validade_dias: int
    cobertura_legal_inicio: str | None = None
    cobertura_legal_fim: str | None = None

    def buscar(self, ncm: str, cest: str | None) -> list[RegistroCEST]:
        """Localiza o CEST informado ou candidatos pelo prefixo NCM."""
        if cest:
            return self.por_cest.get(cest, [])
        return list(dict.fromkeys(registro for tamanho in range(4, len(ncm) + 1)
                                  for registro in self.por_prefixo.get(ncm[:tamanho], [])))

    def cobre_emissao(self, emissao: date | None) -> bool:
        """Exige cobertura histórica atestada e extração contabilizada sem perdas."""
        inicio = _data_iso(self.cobertura_legal_inicio)
        fim = _data_iso(self.cobertura_legal_fim)
        consulta = _data_iso(self.consulta[:10])
        return bool(
            emissao and inicio and fim and consulta and inicio <= emissao <= fim <= consulta
            and self.origem_auditavel()
            and self.registros_fora_extracao == 0 and self.registros_sem_vigencia == 0
            and self.registros_lidos == sum(map(len, self.por_cest.values()))
        )

    def origem_auditavel(self) -> bool:
        """Indica se o snapshot declara fonte oficial e hash do conteúdo original."""
        return self.fonte == FONTE_CEST and bool(re.fullmatch(r"[a-f0-9]{64}", self.fonte_sha256 or ""))

    @classmethod
    def carregar(cls, caminho: Path, validade_dias: int = 90) -> "CatalogoCEST":
        """Carrega e indexa a extração local do catálogo oficial."""
        if type(validade_dias) is not int or not 1 <= validade_dias <= 3650:
            raise ValueError("A validade do snapshot CEST deve ficar entre 1 e 3650 dias.")
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        hash_calculado = hash_snapshot(dados)
        if dados.get("snapshot_sha256") != hash_calculado:
            raise ValueError("Hash do snapshot CEST inválido. Atualize com python -m revisor_fiscal.atualizar_cest.")
        por_cest: dict[str, list[RegistroCEST]] = {}
        por_prefixo: dict[str, list[RegistroCEST]] = {}
        segmentos = anexos_por_segmento(dados["registros"])
        for linha in dados["registros"]:
            anexo = linha["anexo"]
            derivado = anexo == ANEXO_NAO_IDENTIFICADO and str(linha["cest"])[:2] in segmentos
            if derivado:
                anexo = segmentos[str(linha["cest"])[:2]]
            registro = RegistroCEST(
                anexo, linha["item"], linha["cest"], tuple(linha["prefixos"]),
                linha.get("vigencia_inicio"), linha.get("vigencia_fim"), derivado, linha.get("descricao", ""),
            )
            por_cest.setdefault(registro.cest, []).append(registro)
            for prefixo in registro.prefixos:
                por_prefixo.setdefault(prefixo, []).append(registro)
        return cls(
            dados["fonte"], dados["consulta"], por_cest, por_prefixo,
            hash_calculado, dados.get("fonte_sha256"), dados.get("registros_lidos"),
            dados.get("registros_fora_extracao"),
            sum(registro.vigencia_inicio is None and registro.vigencia_fim is None
                for grupo in por_cest.values() for registro in grupo),
            dados.get("vigencia_por_registro", "não informada"),
            validade_dias,
            dados.get("cobertura_legal_inicio"), dados.get("cobertura_legal_fim"),
        )

    def idade_dias(self, hoje: date | None = None) -> int | None:
        """Retorna a idade do snapshot; datas ausentes ou inválidas ficam inconclusivas."""
        try:
            consultada = date.fromisoformat(self.consulta[:10])
        except (TypeError, ValueError):
            try:
                consultada = datetime.strptime(self.consulta, "%d/%m/%Y").date()
            except (TypeError, ValueError):
                return None
        return ((hoje or date.today()) - consultada).days


# --- Casamento da descrição do produto com a do anexo -----------------------------------------------------
# Recorte heurístico (Convênio ICMS 142/18, cláusula sétima: CEST pela descrição e NCM do anexo). Pendente: validar
# as abreviações e as faixas com o contador; o resultado "nenhum" só dispensa o alerta, não afirma a dispensa legal.
_ABREVIACOES = {
    "CERV": "CERVEJA", "REFRIG": "REFRIGERANTE", "REFRI": "REFRIGERANTE", "BISC": "BISCOITO", "CHOC": "CHOCOLATE",
    "BEB": "BEBIDA", "LTE": "LEITE", "QJO": "QUEIJO", "IOG": "IOGURTE", "DESINF": "DESINFETANTE",
    "AMAC": "AMACIANTE", "DET": "DETERGENTE", "PAP": "PAPEL", "ABS": "ABSORVENTE", "REQ": "REQUEIJAO",
    "MANT": "MANTEIGA", "MARG": "MARGARINA", "ACHOC": "ACHOCOLATADO", "SAB": "SABAO", "LT": "LATA",
    "MAIZENA": "MAISENA", "CRACKER": "CRACKER",
}
_VAZIAS = {"DE", "DO", "DA", "DOS", "DAS", "E", "OU", "OS", "AS", "O", "A", "PARA", "COM", "SEM", "TIPO", "TIPOS",
           "OUTROS", "OUTRAS", "SIMILARES", "INCLUSIVE", "TODOS", "TODAS", "EM", "NO", "NA", "AO", "AOS", "UM", "UMA",
           "MESMO", "QUE", "SE", "SUAS", "SEUS", "DERIVADOS", "PRODUTOS", "PREPARACOES", "CONTEUDO", "EMBALAGEM",
           "EMBALAGENS", "RECIPIENTE", "RECIPIENTES", "CAPACIDADE", "INFERIOR", "SUPERIOR", "IGUAL", "KG", "ML",
           "LITRO", "LITROS", "G", "L"}
_EMBALAGENS = {"LATA", "VIDRO", "PET", "ALUMINIO", "RETORNAVEL", "DESCARTAVEL", "BARRIL"}
_BEBIDAS_COM_FAMILIA = {"CERVEJA", "CERVEJAS", "REFRIGERANTE", "REFRIGERANTES"}
_UNIDADE = {"KG": ("massa", 1000), "G": ("massa", 1), "GR": ("massa", 1), "L": ("volume", 1000),
            "LT": ("volume", 1000), "LITRO": ("volume", 1000), "LITROS": ("volume", 1000), "ML": ("volume", 1)}


def _tem_long_neck(palavras: list[str]) -> bool:
    return bool(_BEBIDAS_COM_FAMILIA.intersection(palavras)) and (
        "LN" in palavras or any(a == "LONG" and b == "NECK" for a, b in zip(palavras, palavras[1:]))
    )


def _palavras(texto: str) -> list[str]:
    limpo = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().upper()
    # LT após um número é unidade de volume, não "lata"; _quantidade mantém a leitura do volume.
    limpo = re.sub(r"(?<=\d)\s*LT\b", " ", limpo)
    palavras = [_ABREVIACOES.get(p, p) for p in re.findall(r"[A-Z]+", limpo)]
    # Convenção de cadastro, não definição legal: LN/long neck é indício de garrafa de vidro descartável.
    # Fonte para a distinção das embalagens: Conv. ICMS 142/18, Anexo IV (FONTE_CEST).
    # Pendente: homologar as abreviações e as apresentações efetivas no lote real com o contador.
    if _tem_long_neck(palavras):
        palavras.extend(("VIDRO", "DESCARTAVEL"))
    return palavras


def _raiz(palavra: str) -> str:
    return palavra[:5]


def _quantidade(descricao: str) -> tuple[str, float] | None:
    limpo = unicodedata.normalize("NFKD", descricao or "").encode("ascii", "ignore").decode().upper()
    marca = re.search(r"(\d+(?:[.,]\d+)?)\s*(KG|GR|G|ML|LT|L)\b", limpo)
    if not marca:
        return None
    tipo, fator = _UNIDADE[marca.group(2)]
    return tipo, float(marca.group(1).replace(",", ".")) * fator


def _faixas(descricao: str) -> list[tuple[str, str, float]]:
    """Restrições de quantidade do anexo: (operador, tipo, valor em g ou ml)."""
    limpo = unicodedata.normalize("NFKD", descricao).encode("ascii", "ignore").decode().lower()
    saida = []
    padroes = [("<=", r"inferior ou igual a"), (">=", r"igual ou superior a"), ("<", r"inferior a"),
               (">", r"superior a"), ("==", r"(?<!ou )igual a")]
    for operador, frase in padroes:
        # O número pode vir seguido do valor por extenso ("20 (vinte) litros") e a unidade pode ser compartilhada
        # com o limite seguinte ("igual ou superior a 10 (dez) e inferior a 20 (vinte) litros").
        for marca in re.finditer(frase + r"\s+(\d+(?:[.,]\d+)*)\s*(?:\([^)]*\)\s*)?(kg|g|ml|litros?|l)?\b", limpo):
            unidade = marca.group(2)
            if unidade is None:
                seguinte = re.search(r"\b(kg|g|ml|litros?|l)\b", limpo[marca.end():marca.end() + 60])
                if not seguinte:
                    continue
                unidade = seguinte.group(1)
            numero = float(marca.group(1).replace(".", "").replace(",", "."))
            tipo, fator = _UNIDADE[unidade.upper()]
            saida.append((operador, tipo, numero * fator))
        limpo = re.sub(frase + r"\s+\d", " ", limpo)  # evita contar "inferior a" dentro de "inferior ou igual a"
    return saida


def _cabe(quantidade: tuple[str, float] | None, faixas: list) -> bool:
    if not quantidade:
        return True
    tipo, valor = quantidade
    teste = {"<=": valor.__le__, ">=": valor.__ge__, "<": valor.__lt__, ">": valor.__gt__, "==": valor.__eq__}
    return all(teste[op](limite) for op, t, limite in faixas if t == tipo)


def _identidade_suficiente(cabeca: str, produto: set[str]) -> bool:
    """Veto lexical para famílias em que uma palavra comum não identifica a mercadoria."""
    # Recorte dos Anexos IV e XVII do Conv. ICMS 142/18 (FONTE_CEST, snapshot de 16/12/2026).
    # São sinais mínimos da descrição, não condições legais completas. Pendente: homologar no lote real
    # e com o contador; outras famílias, sinônimos, composição e exceções não estão integralmente cobertos.
    texto = " ".join(_palavras(cabeca))
    if texto.startswith(("BARRA DE CEREAIS", "BARRAS DE CEREAIS")):
        return {"BARRA", "CEREA"} <= produto
    if texto.startswith("OVOS DE PASCOA"):
        return "PASCO" in produto and bool({"OVO", "OVOS"} & produto)
    if texto.startswith("CAIXAS DE BOMBONS"):
        return {"CAIXA", "BOMBO"} <= produto
    if texto.startswith("BEBIDAS ENERGETICAS"):
        return "ENERG" in produto
    if texto.startswith("BEBIDAS HIDROELETROLITICAS"):
        return bool({"HIDRO", "ISOTO"} & produto)
    if texto.startswith("BEBIDAS ALIMENTARES PRONTAS A BASE DE"):
        return "BEBID" in produto and bool({"ALIME", "SOJA", "LEITE", "CACAU", "LACTE"} & produto)
    if "CONTENDO CACAU" in texto or "QUE CONTENHAM CACAU" in texto:
        # O ingrediente sozinho não é o produto. Em "outras preparações alimentícias", a cabeça
        # restante é genérica: não basta para isolar uma linha só pelas palavras.
        identidade = re.split(r"\b(?:CONTENDO|QUE CONTENHAM) CACAU\b", texto, maxsplit=1)[0]
        return bool({_raiz(p) for p in identidade.split()
                     if p not in _VAZIAS and p not in {"ALIMENTICIA", "ALIMENTICIAS"}} & produto)
    return True


def casar_descricao(descricao: str, candidatos: list["RegistroCEST"]) -> tuple[str, list[str]]:
    """("unico" | "familia" | "nenhum", CESTs) pela descrição do produto contra as linhas vigentes candidatas.

    Família: algum substantivo do início da descrição do anexo aparece no produto. Pontuação: palavras da parte
    positiva somam, as do trecho "exceto" subtraem. Quantidade e embalagem descartam linhas incompatíveis.
    Uma identidade genérica na linha vencedora veta a conclusão, sem promover a segunda colocada.
    """
    palavras = _palavras(descricao)
    produto = {_raiz(p) for p in palavras if p not in _VAZIAS}
    embalagem_produto = set(palavras) & _EMBALAGENS
    if _tem_long_neck(palavras) and embalagem_produto & {"RETORNAVEL", "PET", "LATA", "ALUMINIO", "BARRIL"}:
        # Sinais contraditórios: não arbitrar a embalagem por uma abreviação.
        return ("familia", [])
    quantidade = _quantidade(descricao)
    familia = []
    for registro in candidatos:
        texto = registro.descricao or ""
        partes = re.split(r"(?i)\bexceto\b", texto, maxsplit=1)
        positiva, excecao = partes[0], partes[1] if len(partes) > 1 else ""
        cabeca = re.split(r"(?i)\b(em|de conteúdo|com capacidade)\b|[(;]", positiva)[0]
        nucleo = {_raiz(p) for p in _palavras(cabeca) if p not in _VAZIAS}
        if not nucleo & produto:
            continue
        pontos = len({_raiz(p) for p in _palavras(positiva) if p not in _VAZIAS} & produto)
        pontos -= 2 * len({_raiz(p) for p in _palavras(excecao) if p not in _VAZIAS} & produto - nucleo)
        embalagem_anexo = {p for p in _palavras(positiva) if p in _EMBALAGENS}
        if embalagem_produto and embalagem_anexo and not embalagem_produto & embalagem_anexo:
            continue
        if not _cabe(quantidade, _faixas(positiva)):
            continue
        proprias = {_raiz(p) for p in _palavras(positiva) if p not in _VAZIAS and p not in _EMBALAGENS}
        familia.append((pontos, registro.cest, proprias, bool(embalagem_anexo),
                        _identidade_suficiente(cabeca, produto)))
    if familia:
        # Nas famílias de cerveja/refrigerante, volume ou "garrafa" genérica não identifica material
        # nem autoriza concluir "outras embalagens" só pela ausência de palavras qualificadoras.
        codigos_familia = sorted({f[1] for f in familia})
        if _BEBIDAS_COM_FAMILIA.intersection(palavras) and not embalagem_produto and len(codigos_familia) > 1:
            return ("familia", codigos_familia)
        comuns = set.intersection(*(f[2] for f in familia))
        alguma_sem_embalagem = not all(f[3] for f in familia)
        # Palavra que distingue a linha das irmãs ("maisena", "grão") e falta no produto tira um ponto; a linha que
        # exige embalagem ("em lata") também perde um ponto se o produto não cita embalagem e há irmã sem exigência.
        familia = [(p - len(proprias - comuns - produto)
                    - int(exige and not embalagem_produto and alguma_sem_embalagem), c, identidade)
                   for p, c, proprias, exige, identidade in familia]
    if not familia:
        return ("nenhum", []) if not any(_nucleo_casa(r, produto) for r in candidatos) else ("familia", [])
    melhor = max(p for p, _, _ in familia)
    # Não escolher a segunda linha nem transformar um empate em conclusão só por eliminar o termo fraco.
    if any(not identidade for p, _, identidade in familia if p == melhor):
        return ("familia", [])
    codigos = sorted({c for p, c, _ in familia if p == melhor})
    return ("unico", codigos) if len(codigos) == 1 else ("familia", codigos)


def _nucleo_casa(registro: "RegistroCEST", produto: set[str]) -> bool:
    positiva = re.split(r"(?i)\bexceto\b", registro.descricao or "", maxsplit=1)[0]
    cabeca = re.split(r"(?i)\b(em|de conteúdo|com capacidade)\b|[(;]", positiva)[0]
    return bool({_raiz(p) for p in _palavras(cabeca) if p not in _VAZIAS} & produto)


def avaliar_enquadramento_cest(
    item: Item, catalogo: CatalogoCEST | None, emissao: date | None, *, indicio_st_xml: bool,
    semantica=None,
) -> dict[str, object]:
    """Distingue inclusão nos anexos nacionais de incidência estadual de ICMS-ST.

    Fonte: Convênio ICMS 142/18, cláusulas sétima e vigésima, I. A comparação
    federal exige NCM e descrição. Limites: igualdade textual é um recorte
    conservador, sinônimos e exceções precisam de conferência documental.
    A incidência estadual da ST depende de regras próprias por operação.
    """
    registros = []
    if catalogo and re.fullmatch(r"[0-9]{8}", item.ncm):
        registros = [(r, r.vigencia_em(emissao)) for r in catalogo.buscar(item.ncm, None)]
    descricao = _descricao(item.descricao)
    consulta = _data_iso(catalogo.consulta[:10]) if catalogo else None
    fonte_adequada = bool(catalogo and catalogo.origem_auditavel() and emissao and consulta and emissao <= consulta)
    compativeis = [
        r for r, vigente in registros
        if vigente is True and not r.anexo_derivado and r.anexo != ANEXO_NAO_IDENTIFICADO
        and fonte_adequada and descricao and descricao == _descricao(r.descricao)
    ]
    codigos = {r.cest for r in compativeis}
    esperado = next(iter(codigos)) if len(codigos) == 1 else None
    casamento = ("", [])
    if esperado is None and not item.cest and fonte_adequada:
        vigentes = [r for r, vigente in registros
                    if vigente is True and not r.anexo_derivado and r.anexo != ANEXO_NAO_IDENTIFICADO]
        casamento = casar_descricao(item.descricao, vigentes) if vigentes else ("", [])
        if casamento[0] == "unico":
            esperado = casamento[1][0]
    if esperado is not None and casamento[0] == "unico":
        estado, resumo = "obrigatorio_ausente", (
            f"CEST {esperado} exigido pela linha vigente do anexo (descrição do produto compatível com a do anexo; "
            "confira a ficha do produto).")
    elif casamento[0] == "familia" and casamento[1]:
        estado, resumo = "obrigatorio_ausente", (
            f"CEST {' ou '.join(casamento[1])} exigido pela linha vigente do anexo (descrição compatível; "
            "o código depende da embalagem ou da capacidade).")
    elif (casamento[0] == "nenhum" and not indicio_st_xml and semantica is not None
          and (proxima := semantica.escolher(item.descricao, [r.descricao for r in vigentes])) is not None):
        # As palavras não casaram, mas a descrição é semanticamente próxima de uma linha (revisor_fiscal/semantica.py):
        # o item não fica em silêncio. A similaridade nunca conclui sozinha (erra cerca de 1 em 4 no lote calibrado).
        cest_proximo = next(r.cest for r in vigentes if r.descricao == proxima[0])
        estado, resumo = "cobertura_insuficiente", (
            f"A descrição do produto é semanticamente próxima da linha do CEST {cest_proximo} (similaridade "
            f"{proxima[1]:.2f}), mas não casa pelas palavras do anexo. Confirme se o produto está nessa linha.")
    elif casamento[0] == "nenhum" and not indicio_st_xml:
        estado, resumo = "sem_candidato_compativel", (
            "Os CEST candidatos pelo NCM não correspondem à descrição do produto; sem indício de linha do anexo.")
    elif esperado is not None:
        if item.cest == esperado:
            estado, resumo = "validado", f"CEST {esperado} localizado em linha vigente com NCM e descrição coincidentes."
        elif not item.cest:
            estado, resumo = "obrigatorio_ausente", f"CEST {esperado} exigido pela linha vigente do anexo."
        else:
            estado, resumo = "divergente", f"XML informa CEST {item.cest}, mas a linha vigente indica {esperado}."
    elif (catalogo and re.fullmatch(r"[0-9]{8}", item.ncm) and catalogo.cobre_emissao(emissao)
          and not any(vigente is not False for _, vigente in registros) and not indicio_st_xml):
        estado = "divergente" if item.cest else "dispensado"
        resumo = "O NCM não consta dos anexos no intervalo histórico integralmente coberto pelo catálogo."
    else:
        estado = "cobertura_insuficiente"
        resumo = ("Confirme a descrição legal e a vigência dos registros candidatos."
                  if registros else "A extração local não sustenta concluir sobre a obrigatoriedade do CEST.")
    por_palavras = casamento[0] in ("unico", "familia")
    grau, base = {
        "validado": ("comprovado_norma", "NCM e descrição idênticos à linha vigente do anexo"),
        "obrigatorio_ausente": (("presumido", "linha do anexo casada pelas palavras da descrição") if por_palavras
                                else ("comprovado_norma", "NCM e descrição idênticos à linha vigente do anexo")),
        "divergente": ("refutado", "o anexo não sustenta o CEST declarado"),
        "dispensado": ("comprovado_norma", "NCM fora dos anexos no período coberto pelo catálogo"),
        "sem_candidato_compativel": ("presumido", "nenhuma linha candidata casou pelas palavras da descrição"),
    }.get(estado, ("hipotese", "linha candidata sem casamento conclusivo"))
    candidato_descricao = None
    linhas_do_ncm = {r.cest for r, vigente in registros if vigente is True}
    if estado == "cobertura_insuficiente" and item.cest and item.cest in linhas_do_ncm:
        # CEST declarado é linha vigente do NCM: só o NCM decide quando ele tem uma linha só.
        grau, base = (("comprovado_norma", "CEST declarado é a única linha vigente do NCM no anexo")
                      if len(linhas_do_ncm) == 1 else
                      ("presumido", f"CEST declarado entre as {len(linhas_do_ncm)} linhas do NCM; descrição não conferida"))
        if grau == "presumido" and fonte_adequada:
            # Casamento interno de sinais independentes: o NCM restringe as linhas, as palavras da descrição isolam
            # uma única linha e ela é a que o fornecedor declarou. A similaridade semântica, quando há, só veta
            # (aponta outra linha); sozinha nunca conclui (erra ~1 em 4 no lote calibrado).
            # Fonte: critério interno de revisão (18/12/2026), sobre os anexos do Convênio ICMS 142/2018.
            # Pendente: ampliar os vetos de identidade e homologar as famílias restantes na fila de produtos.
            linhas = [r for r, vigente in registros
                      if vigente is True and not r.anexo_derivado and r.anexo != ANEXO_NAO_IDENTIFICADO]
            estado_palavras, codigos_palavras = casar_descricao(item.descricao, linhas)
            if estado_palavras == "unico":
                codigo_palavras = codigos_palavras[0]
                proxima = semantica.escolher(item.descricao, [r.descricao for r in linhas]) if semantica else None
                linha_semantica = {r.cest for r in linhas if r.descricao == proxima[0]} if proxima else None
                if linha_semantica is None or linha_semantica == {codigo_palavras}:
                    if codigo_palavras == item.cest:
                        if proxima is None:
                            grau, base = "comprovado_norma", (
                                f"NCM, palavras da descrição e CEST declarado pelo fornecedor concordam na linha {item.cest}")
                        else:
                            grau, base = "comprovado_norma", (
                                f"NCM, palavras da descrição e similaridade semântica ({proxima[1]:.2f}) concordam no CEST "
                                f"declarado {item.cest}")
                    elif catalogo.cobre_emissao(emissao) and any(r.cest == item.cest for r in linhas):
                        # Convênio ICMS 142/18, cláusula 7ª: NCM e descrição do anexo devem corresponder.
                        # Palavras sugerem outra linha, mas não provam erro nem permitem trocar o CEST ou concluir ST.
                        # Pendente: homologar amostras de divergências com o contador (especialmente núcleos genéricos).
                        candidato_descricao = codigo_palavras
                        estado = "a_verificar"
                        resumo = (f"CEST {item.cest}: indício de divergência pela descrição. "
                                  f"As palavras sugerem o CEST {codigo_palavras} para o NCM informado. "
                                  "Confirme a ficha do produto e a descrição legal antes de decidir.")
                        base = f"As palavras sugerem CEST {codigo_palavras}, diferente do declarado; conferência pendente"
    return {
        "prova": prova(grau, base),
        "estado": estado, "resumo": resumo, "declarado": item.cest, "esperado": esperado,
        "fonte": FONTE_CEST, "dispositivo": "Cláusulas 7ª e 20ª, I, do Convênio ICMS 142/18",
        "snapshot_sha256": catalogo.snapshot_sha256 if catalogo else None,
        "indicio_st_xml": indicio_st_xml, "estado_icms_st": "inconclusivo",
        "candidatos": _agrupar_candidatos(registros, item),
        **({"candidato_descricao": candidato_descricao} if candidato_descricao is not None else {}),
    }


def _agrupar_candidatos(registros: list, item: Item) -> list[dict[str, object]]:
    """Um candidato por código CEST, com o declarado primeiro e todas as descrições das edições do anexo.

    Mantém `referencia` e `descricao` (primeira) para compatibilidade com quem lê o formato anterior.
    """
    grupos: dict[str, dict[str, object]] = {}
    for r, vigente in registros:
        grupo = grupos.setdefault(r.cest, {"cest": r.cest, "referencias": [], "descricoes": [], "prefixo_ncm": "",
                                           "vigente_na_emissao": None})
        if r.rotulo not in grupo["referencias"]:
            grupo["referencias"].append(r.rotulo)
        if r.descricao not in grupo["descricoes"]:
            grupo["descricoes"].append(r.descricao)
        prefixo = max((p for p in r.prefixos if item.ncm.startswith(p)), key=len)
        grupo["prefixo_ncm"] = max(grupo["prefixo_ncm"], prefixo, key=len)
        if vigente is True or (vigente is False and grupo["vigente_na_emissao"] is None):
            grupo["vigente_na_emissao"] = vigente
    ordenados = sorted(grupos.values(), key=lambda g: (g["cest"] != item.cest, g["cest"]))
    return [{**g, "referencia": " · ".join(g["referencias"]), "descricao": g["descricoes"][0]} for g in ordenados]
