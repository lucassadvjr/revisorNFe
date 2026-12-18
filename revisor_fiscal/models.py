"""Dados compartilhados pelo parser, pelas regras e pelo parecer."""
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum


UFS_DESTINO_REVISADAS = frozenset({"SP", "MG", "GO"})
# UF da loja com conferência documental parcial -> origens aceitas (dados locais de cada UF).
ROTAS_DOCUMENTAIS = {"MG": frozenset({"SP", "MG"}), "GO": frozenset({"SP", "GO"})}


def modo_rota_fiscal(origem: str, destino: str) -> str:
    """Classifica a rota pela fronteira fiscal do produto."""
    if destino == "SP":
        return "real"
    if origem in ROTAS_DOCUMENTAIS.get(destino, ()):
        return "conferencia_documental"
    return "fora_escopo"


class Regime(StrEnum):
    A_CONFIRMAR = "a_confirmar"
    NORMAL = "regime_normal"
    SIMPLES_NACIONAL = "simples_nacional"
    LUCRO_PRESUMIDO = "lucro_presumido"
    LUCRO_REAL = "lucro_real"
    MEI = "mei"


@dataclass(frozen=True)
class Item:
    numero: int
    descricao: str
    ncm: str
    cest: str | None
    cst: str | None
    csosn: str | None
    cbenef: str | None
    cfop: str
    aliquota: str | None = None
    reducao: str | None = None
    base_icms: str | None = None
    valor_icms: str | None = None
    grupo_icms: str | None = None
    credito_simples: str | None = None
    percentual_credito: str | None = None
    icms_st: str | None = None
    icms_st_retido: str | None = None
    # Campos opcionais lidos do leiaute (MOC 7.0). Ausentes no XML ficam None.
    origem: str | None = None
    v_prod: str | None = None
    v_frete: str | None = None
    v_seg: str | None = None
    v_outro: str | None = None
    v_desc: str | None = None
    q_com: str | None = None
    v_un_com: str | None = None
    v_icms_deson: str | None = None
    mot_des_icms: str | None = None
    base_icms_st: str | None = None
    mva_st: str | None = None
    reducao_st: str | None = None
    aliquota_st: str | None = None
    base_st_retido: str | None = None
    aliquota_st_retido: str | None = None
    fcp: dict[str, str] = field(default_factory=dict)
    diferimento: dict[str, str | None] = field(default_factory=dict)
    modalidade_base_st: str | None = None
    modalidade_base: str | None = None  # modBC do ICMS próprio (0 margem, 1 pauta, 2 preço tabelado, 3 operação)
    ind_tot: str | None = None
    codigo_produto: str | None = None
    gtin: str | None = None
    gtin_trib: str | None = None
    u_com: str | None = None
    u_trib: str | None = None
    q_trib: str | None = None
    v_ipi: str | None = None
    # Vínculo com o pedido de compra (I60 xPed, I61 nItemPed): base do confronto no ERP.
    pedido: str | None = None
    item_pedido: str | None = None
    # Grupo IBS/CBS da Reforma Tributária (NT 2025.002). Lido para exibição; não é validado.
    ibscbs: dict[str, str] = field(default_factory=dict)
    ind_deduz_deson: str | None = None  # NT 2023.004: 1 = vICMSDeson deduz do total da NF-e
    # Grupos Q (PIS) e S (COFINS) do item: grupo, CST, vBC, alíquota (%), qBCProd, vAliqProd e valor.
    pis: dict[str, str] = field(default_factory=dict)
    cofins: dict[str, str] = field(default_factory=dict)
    # Grupo O (IPI): grupo (IPITrib/IPINT), cEnq, CST, vBC, pIPI, qUnid, vUnid e vIPI.
    ipi: dict[str, str] = field(default_factory=dict)
    n_fci: str | None = None  # I70: número da FCI (Convênio ICMS 38/2013), origens 3, 5 e 8
    # N26b vICMSSubstituto: ICMS próprio do substituto, deduzido do retido (CST 60 e CSOSN 500).
    icms_substituto: str | None = None
    v_un_trib: str | None = None  # I14a vUnTrib: valor unitário na unidade tributável
    referencias_informacoes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Nota:
    modelo: str
    uf_emitente: str
    uf_destinatario: str
    destinatario_empresa: bool
    emissao: date | None
    crt: str | None
    itens: tuple[Item, ...]

    ind_final: str | None = None
    finalidade_nfe: str | None = None

    numero_nota: str | None = None
    serie: str | None = None
    chave: str | None = None
    cnpj_emitente: str | None = None
    nome_emitente: str | None = None
    cnpj_destinatario: str | None = None
    c_uf: str | None = None
    c_stat: str | None = None
    totais: dict[str, str] = field(default_factory=dict)
    chave_protocolo: str | None = None
    tipo_operacao: str | None = None  # tpNF: 0 entrada, 1 saída
    natureza_operacao: str | None = None
    destino_operacao: str | None = None  # idDest: 1 interna, 2 interestadual, 3 exterior
    ind_ie_destinatario: str | None = None
    informacoes_complementares: str | None = None
    nome_destinatario: str | None = None
    referencias: tuple[str, ...] = ()  # BA02: chaves refNFe (devolução, complementar, ajuste)
    ie_st_emitente: str | None = None  # IEST: inscrição do emitente como substituto tributário na UF de destino
    avisos_leitura: tuple[str, ...] = ()  # correções feitas ao ler um XML fora do padrão
    # Grupos Y (cobr: fat e dup) e YA (pag: detPag e vTroco), valores como texto do XML.
    cobranca: dict[str, object] = field(default_factory=dict)
    referencias_informacoes: tuple[str, ...] = ()
    cpf_destinatario: str | None = None
    ie_destinatario: str | None = None
    # BA10 refNFP: documento do produtor rural referenciado (cUF, AAMM, CNPJ ou CPF, IE, mod, serie, nNF).
    referencias_produtor: tuple[dict[str, str], ...] = ()
    # Grupo Z: infAdFisco (Z02) e obsCont/obsFisco (Z04, Z07: grupo, xCampo, xTexto). Lidos para o confronto
    # das observações do rodapé com os dados da nota (``observacoes.py``).
    informacoes_fisco: str | None = None
    observacoes_campos: tuple[dict[str, str], ...] = ()
    referencias_fisco: tuple[str, ...] = ()

    @property
    def emissao_propria(self) -> bool:
        """tpNF 0: a loja emite a nota da própria entrada; o vendedor aparece como destinatário."""
        return self.tipo_operacao == "0"

    @property
    def uf_loja(self) -> str:
        return self.uf_emitente if self.emissao_propria else self.uf_destinatario

    @property
    def loja_empresa(self) -> bool:
        return bool(self.cnpj_emitente) if self.emissao_propria else self.destinatario_empresa

    @property
    def uf_fornecedor(self) -> str:
        return self.uf_destinatario if self.emissao_propria else self.uf_emitente

    def regime_emitente_xml(self) -> Regime:
        """Converte o CRT sem presumir o regime federal de apuração do lucro."""
        regimes = {"1": Regime.SIMPLES_NACIONAL, "2": Regime.SIMPLES_NACIONAL,
                   "3": Regime.NORMAL, "4": Regime.MEI}
        if self.crt not in regimes:
            raise ValueError("CRT ausente ou desconhecido. Informe o regime do emitente.")
        return regimes[self.crt]

    @property
    def em_escopo(self) -> bool:
        """Verifica se a nota pertence ao recorte do projeto."""
        return (
            self.modelo == "55" and self.loja_empresa
            and modo_rota_fiscal(self.uf_fornecedor, self.uf_loja) != "fora_escopo"
        )

    def modo_analise(self, *, demonstracao: bool = False) -> str:
        """Informa o modo público da análise, inclusive para notas ignoradas."""
        if not self.em_escopo:
            return "fora_escopo"
        if demonstracao:
            return "demonstracao"
        return modo_rota_fiscal(self.uf_fornecedor, self.uf_loja)
