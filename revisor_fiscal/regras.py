"""Registro de regras e códigos estáveis para os achados da revisão.

Os validadores continuam devolvendo listas de mensagens. Este módulo é o único lugar que
liga o texto de uma mensagem ao seu código estável. Reescrever uma mensagem exige ajustar o
padrão aqui, e o restante do projeto (filtros do revisor, gabaritos, memória de decisões)
passa a depender do código, não do texto.
"""
import re
from decimal import Decimal
from .pmpf import FONTE as FONTE_PMPF
from dataclasses import dataclass, field
from .orientacao import orientacao_de
from typing import NamedTuple

MOC = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
CV142 = "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18"
CBENEF = "https://portal.fazenda.sp.gov.br/servicos/nfe/Paginas/cBenef.aspx"
ART3 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx"
ART39 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"


@dataclass(frozen=True)
class Regra:
    """Descrição auditável de uma regra do motor."""
    id: str
    descricao: str
    fonte: str
    vigencia: str
    limites: str
    pendente: str = ""


REGRAS: dict[str, Regra] = {r.id: r for r in (
    Regra("ICMS_PESCADO", "Enquadramento jurídico do pescado na saída interna paulista",
          "https://legislacao.fazenda.sp.gov.br/Paginas/art391.aspx", "Recorte a partir de 01/12/2018",
          "Triagem por posição, descrição, saída, CNAE principal e atividade efetiva informados.",
          "Comprovar cadastro e atividade na emissão, destino, exceções e regimes especiais."),
    Regra("REFERENCIA_DECLARADA", "Vigência de atos citados nas informações complementares",
          "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2021/decreto/d10923.htm",
          "Sucessão conhecida de edições da TIPI",
          "A revisão temporal da citação não determina a tributação do produto.",
          "Ampliar o catálogo temporal e resolver referências ambíguas."),
    Regra("OBSERVACOES", "Declarações do rodapé (infCpl, infAdFisco, obsCont, obsFisco) contra os campos do XML: "
          "ST, Simples Nacional, crédito do Simples, isenção, suspensão, diferimento, redução de base, alíquota zero, "
          "monofásico, chave referenciada e pedido",
          "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf",
          "Leiaute 4.00 (grupo Z); LC 123/2006, art. 23",
          "Expressões usuais do texto livre; a declaração vale para a nota inteira; negação tratada só para ST e "
          "Simples; o mérito do dispositivo citado não é avaliado.",
          "Validar as expressões e os códigos esperados com o contador; ampliar para DIFAL, FCP e imunidade."),
    Regra("NCM_CEST", "Formato de NCM e CEST e pares do snapshot local", CV142, "Snapshot datado e identificado por SHA-256",
          "Recorte local; hash de origem e vigência por registro podem estar ausentes.",
          "Atualizar snapshot e importar vigências por registro quando publicadas."),
    Regra("CBENEF", "Presença, formato e compatibilidade do cBenef com o CST", CBENEF,
          "Emitente de SP desde 06/04/2026; edição 20260901",
          "Omissão analisada para destino SP; em SP→MG, somente códigos declarados são confrontados. "
          "Não confirma o benefício na operação interestadual.", "Edições anteriores a 09/2026 e aplicabilidade interestadual."),
    Regra("REGIME", "Coerência entre CRT, regime informado e CST/CSOSN", MOC, "Leiaute 4.00",
          "Não valida o regime do destinatário na emissão."),
    Regra("GRUPO_ICMS", "Código declarado no grupo de ICMS lido", MOC, "Leiaute 4.00", "Grupos do MOC 7.0."),
    Regra("ICMS_PROPRIO", "vICMS contra vBC × pICMS (CST 00, 10, 20, 70)", MOC, "Leiaute 4.00",
          "Aritmética; tolerância de R$ 0,01."),
    Regra("DIFERIMENTO", "Aritmética do ICMS diferido", MOC, "Leiaute 4.00",
          "CST 51. MOC N16c-10 e N17-10. Campos ausentes deixam a revisão inconclusiva.",
          "Validar com contador o direito ao diferimento."),
    Regra("FCP", "Aritmética do FCP próprio e ST", MOC, "Leiaute 4.00",
          "Tolerância local de R$ 0,01. Percentual acima de 2 p.p. (ADCT, art. 82, § 1º) vira alerta; não verifica incidência nem FCP destino.",
          "TODO: conferir FCP diferido e validar com contador."),
    Regra("BASE_ICMS", "vBC contra a base integral reduzida por pRedBC", MOC, "Leiaute 4.00",
          "Não considera IPI nem desoneração; tolerância R$ 0,01 + 0,01% da base.",
          "Validar a composição da base com o contador."),
    Regra("CARGA_EFETIVA", "Carga efetiva (vICMS ÷ base integral) contra pICMS × (1 − pRedBC)", MOC, "Leiaute 4.00",
          "CST 00 e 20; base integral sem IPI e desoneração; tolerância de 0,02 p.p.",
          "Confirmar com o fornecedor o preenchimento de pRedBC quando a base aplicada coincidir com ele."),
    Regra("ALIQUOTA_INTERESTADUAL", "pICMS interestadual × origem da mercadoria",
          "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/congresso/rsf-13-2012.htm", "RSF 22/1989 e RSF 13/2012",
          "12% ou 4% conforme a origem; exceções da RSF 13/2012 e FCI não verificadas.",
          "Confirmar a origem declarada com a FCI quando houver conteúdo de importação."),
    Regra("GO_ALIQUOTA_INTERNA", "Referência da alíquota própria e do adicional PROTEGE em GO",
          "https://appasp.economia.go.gov.br/Legislacao/arquivos/Cte/CTE.htm",
          "Recorte 01/01/2026 a 18/12/2026; CTE art. 27, RCTE art. 20 e Anexos I e XIV",
          "Vendas GO→GO, CRT 3, origem 0, CST 00/10, sem redução ou benefício declarado. "
          "Compatibilidade de NCM e descrição é presumida; Decreto 9.290/2018 permite destaque integrado.",
          "Homologar produtos, condições e regimes especiais; ampliar datas, mercadorias, ST e DIFAL."),
    Regra("MG_ALIMENTOS_ALIQUOTA", "Alíquota interna de alimentos nacionais em MG",
          "https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexoi2023_2.html",
          "RICMS/MG, Anexo I, Parte 1, subitem 4.2",
          "Feijão, fubá e farinhas de milho e mandioca no recorte de vendas internas com CST 00 e origem 0.",
          "Confirmar classificação, produção nacional e eventual regime especial."),
    Regra("MG_ST_ENTRADA", "Incidência e responsabilidade pela ST em MG",
          "https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexovii2023_2.html",
          "RICMS/MG, Anexo VII",
          "Triagem documental por CEST ou indicação de ST; incidência e responsabilidade pendentes.",
          "Cruzar descrição, NCM, CEST, âmbito e vigência da operação."),
    Regra("MG_ARROZ_ALIQUOTA", "Alíquota interna do arroz nacional em MG",
          "https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexoi2023_2.html",
          "RICMS/MG, Anexo I, Parte 1, subitem 4.2",
          "Somente venda interna normal, CST 00, origem 0, com NCM e descrição compatíveis.",
          "Confirmar o enquadramento da mercadoria e eventual regime especial."),
    Regra("LEITURA_XML", "Leitura de XML com defeito tolerado (&amp; ausente)", MOC, "Leiaute 4.00",
          "Só corrige \"&\" sem escape; a assinatura do original não confere com o texto corrigido.",
          "Confirmar a autorização pela chave de acesso."),
    Regra("LEITURA_EXPORTACAO", "Leitura de XML reconstruído por ERP (nItem e Id como elementos)", MOC, "Leiaute 4.00",
          "Aceita os atributos nItem e Id gravados como elementos; ordem dos grupos e assinatura não são conferidas.",
          "Usar o XML original assinado do fornecedor como documento fiscal."),
    Regra("EMISSAO_PROPRIA", "Nota de entrada emitida pela loja (tpNF 0): hipótese, CFOP, referência, FUNRURAL, "
          "isenção do art. 36 e CST de entrada", "https://legislacao.fazenda.sp.gov.br/Paginas/art136.aspx",
          "RICMS/SP vigente; FUNRURAL até 28/02/2027",
          "Só a hipótese de produtor rural é classificada; a lista do art. 36 não é conferida; FUNRURAL lido do infCpl.",
          "Confirmar a hipótese do art. 136 e o enquadramento do produto com o contador."),
    Regra("ACORDO_ST", "Convênio ou protocolo de ST entre a UF de origem e SP para item recebido sem retenção",
          "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18",
          "acordos-st-sp.json: vigência por acordo",
          "Só UFs listadas em ufs_mapeadas concluem 'sem acordo'; a tabela é preenchida pelo revisor com o contador.",
          "Levantar os protocolos e convênios vigentes por segmento e UF; confirmar a responsabilidade da loja."),
    Regra("COMPLEMENTAR_ST", "NF complementar (finNFe 2): refNFe, emitente e ICMS-ST complementado contra a ST a menor "
          "apurada na revisão da original", "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf",
          "Leiaute 4.00 (B25 finNFe, BA02 refNFe)",
          "Depende da revisão da original no histórico; tolerância de R$ 0,01 por item; multa e juros fora.",
          "Validar com o contador o tratamento de multa, juros e ST a maior."),
    Regra("ST_ENTRADA", "Mercadoria com CEST recebida de outra UF sem ST retido", CV142, "Legislação de SP vigente",
          "Só ponto de conferência; não afirma que a ST é devida.",
          "Mapear as hipóteses de recolhimento na entrada previstas no RICMS/SP."),
    Regra("IBSCBS", "Aritmética do IBS e da CBS (base × alíquota) e soma contra IBSCBSTot",
          "https://www.nfe.fazenda.gov.br/portal/principal.aspx", "NT 2025.002",
          "Só aritmética do leiaute; base, cClassTrib, diferimento e crédito presumido fora. Informativo em 2026.",
          "Validar a composição da base com a LC 214/2025 e com o contador."),
    Regra("BENEF_NAO_DECLARADO", "Benefício potencialmente aplicável que o fornecedor não declarou",
          "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx",
          "RICMS/SP, Anexo II, arts. 3º e 39; LC 214/2025, art. 125 e Anexo I",
          "Indício não bloqueante: venda interna SP, regime normal, sem cBenef; art. 39 só pelo capítulo do NCM.",
          "Validar com o contador os termos de descrição por inciso, o Anexo I (arts. 36 e 168) e a gravidade."),
    Regra("IBSCBS_ALIQUOTA", "Alíquota nominal do IBS e da CBS por data de emissão",
          "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm", "LC 214/2025, arts. 343, 344, 346 e 347",
          "Só 2026 (CBS 0,9%, IBS UF 0,1%) e IBS 2027-2028 (0,05% + 0,05%); monofásico e regimes específicos fora.",
          "Carregar a CBS de 2027 em diante quando a alíquota de referência for fixada e tratar o Simples (art. 348, III, c)."),
    Regra("IBSCBS_ENQUADRAMENTO", "Coerência de classificação e redução declarada no IBS/CBS",
          "https://dfe-portal.svrs.rs.gov.br/Cff/ClassificacaoTributaria",
          "NT 2025.002, UB14-20, UB27-10, UB46-10 e UB65-10. LC 214/2025, art. 125 e Anexo I",
          "Recorte 2026 de 000001 e 200003. A hipótese do item 20(c) depende de comprovação da venda e do produto.",
          "Importar tabela versionada completa, validar operação e cobertura histórica antes de concluir o mérito."),
    Regra("PIS_COFINS", "PIS e COFINS: base × alíquota, CST igual nas duas e soma contra ICMSTot",
          "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf", "Leiaute 4.00",
          "Só aritmética e coerência; a composição da base é descrita, não concluída.",
          "Validar a composição da base com o contador."),
    Regra("IPI", "IPI: vBC × pIPI (ou qUnid × vUnid), grupo × CST e CST de saída", MOC, "Leiaute 4.00 (grupo O)",
          "Não confere a alíquota da TIPI, o cEnq nem a composição da base.", "Carregar a TIPI vigente por NCM."),
    Regra("CREDITO_SIMPLES", "Crédito do Simples: vCredICMSSN × pCredSN sobre vProd ou valor da operação; teto de 4,79%",
          "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm", "LC 123/2006, art. 23 e Anexos I e II (LC 155/2016)",
          "Aritmética com tolerância de R$ 0,01 e teto nominal; alíquota efetiva da faixa não conferida.",
          "Validar com o contador a base usada e a alíquota efetiva da faixa do fornecedor."),
    Regra("ST_SIMPLES", "ICMS-ST do Simples (CSOSN 201/202/203): 0 ≤ vBCST × pICMSST − vICMSST ≤ operação × pICMSST",
          MOC, "Leiaute 4.00 (ICMSSN201/202)",
          "Só limites; a regra do ICMS próprio deduzido pelo optante não é aplicada.",
          "Confirmar a dedução do substituto optante do Simples (LC 123/2006, art. 13, § 1º, XIII, a)."),
    Regra("DESONERACAO", "ICMS desonerado: CST, motDesICMS, indDeduzDeson e teto no valor da operação",
          "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf", "MOC 7.0, Anexo I, N27a a N28b",
          "Não recalcula vICMSDeson: a fórmula varia por UF e benefício; o Gemini pesquisa a regra quando o limite falha."),
    Regra("ST_RETIDO", "ICMS-ST retido anteriormente: vBCSTRet × pST − vICMSSubstituto = vICMSSTRet (CST 60, CSOSN 500)",
          MOC, "Leiaute 4.00 (N26 a N27d, NT 2016.002)",
          "Aritmética com tolerância de R$ 0,01; aceita a leitura com e sem dedução do vFCPSTRet; base presumida não recalculada.",
          "Validar com o contador o uso no ressarcimento e complemento (Portaria CAT 42/2018)."),
    Regra("FCI", "Número da FCI (nFCI) nas origens 3, 5 e 8 em operação interestadual",
          "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/manual_fci_1-0-8.pdf", "Convênio ICMS 38/2013",
          "Só presença do número; o conteúdo de importação não é consultado.", "—"),
    Regra("GTIN", "GTIN (cEAN e cEANTrib) com dígito verificador GS1 válido ou \"SEM GTIN\"",
          "https://www.gs1.org/services/how-calculate-check-digit-manually", "Leiaute 4.00 (I03, I12)",
          "Só formato e dígito; cadastro GS1 e GTIN restrito (prefixo 2) não consultados.",
          "Consultar o Cadastro Centralizado de GTIN quando houver acesso."),
    Regra("PIS_COFINS_NCM", "CST do PIS/COFINS × tratamento do NCM (alíquota zero ou incidência concentrada)",
          "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l10.925.htm",
          "Leis 10.147/2000, 10.865/2004 (art. 28, III), 10.925/2004 (art. 1º) e 13.097/2015, até 31/12/2026",
          "Recorte de supermercado em mapa-pis-cofins-ncm.json; Ex TIPI e tipos de leite ou queijo viram conferência; "
          "emitente do Simples fora; autopeças, combustíveis e demais regimes não mapeados.",
          "Validar o mapa com o contador e ampliar para outros regimes concentrados."),
    Regra("ICMS_ST", "Passo final do ICMS-ST: max(0, vBCST × pICMSST − ICMS próprio)", MOC, "Leiaute 4.00",
          "Não verifica MVA, pauta, protocolo nem FCP-ST; CSOSN 201/202/203 fora.", "Recalcular a base de ST."),
    Regra("PMPF", "Comparação da base de ST com o preço de referência", FONTE_PMPF, "01/07 a 31/12/2026",
          "Recorte de packs do Anexo I. Tolerância local de R$ 0,01.",
          "Confirmar a incidência da ST, exceções do art. 2º e enquadramento da embalagem."),
    Regra("GO_PMPF", "PMPF unitário de referência em GO",
          "https://appasp.economia.go.gov.br/Legislacao/arquivos/Superintendencia/SIF/IN/IN_128_2026.htm",
          "IN 128/2026-SIF, art. 1º e Anexo I; IN 001/2019-SIF, art. 1º, §§ 1º a 4º",
          "Recorte de quatro GTINs unitários, descrição exata, modalidade 5, 01/11 a 18/12/2026 (limite da consulta).",
          "Confirmar incidência, preços especiais e embalagem; não aplicar a packs."),
    Regra("GO_MVA_REFERENCIA", "Referência da MVA-ST interna de GO",
          "https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_10799.htm",
          "21/10/2025 a 18/12/2026 (recorte consultado)",
          "Apêndice II, VIII item 1.0 e IX item 5.0; catálogo mva-st-go.json, descrição compatível, modalidade 4.",
          "Confirmar falta do preço do art. 39, regimes especiais e classificação."),
    Regra("GO_BASE_MVA", "Recomposição da base ST com a MVA declarada em GO",
          "https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_08_Substituicao_Tributaria.htm",
          "RCTE, Anexo VIII, art. 40, II, a–c",
          "Mesmo recorte do Apêndice II, sem descontos, desoneração ou redução.",
          "Confirmar modalidade, encargos fora do XML e eventual preço aplicável do art. 39."),
    Regra("BASE_MVA_MG", "Recomposição de vBCST pela MVA declarada em MG",
          "https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexovii2023_2.html",
          "RICMS/MG, Anexo VII, Parte 1, art. 20, I, b, 2",
          "Recorte de revenda com retenção na operação, sem desconto ou desoneração e com encargos no XML.",
          "Conferir incidência, margem legal, redução e encargos adicionais."),
    Regra("BASE_MVA", "Recomposição de vBCST pela MVA declarada", "https://legislacao.fazenda.sp.gov.br/Paginas/textoricms.aspx",
          "RICMS/SP, art. 41", "Tolerância de R$ 0,01. Recorte interno com encargos identificados no XML.",
          "Conferir incidência, percentual, redução e encargos que não aparecem no XML."),
    Regra("IVA_REFERENCIA", "Comparação de pMVAST com o IVA-ST de referência", FONTE_PMPF, "01/07 a 31/12/2026",
          "Recorte de packs do Anexo I pela hipótese do art. 2º, III.",
          "Confirmar a operação e a incidência da ST, inclusive decisões administrativas/judiciais."),
    Regra("CFOP", "Formato do CFOP e primeiro dígito contra as UFs", "Tabela de CFOP do CONFAZ",
          "Tabela vigente", "Só o primeiro dígito."),
    Regra("CFOP_CST", "CFOP de ST contra CST/CSOSN", "Tabela de CFOP do CONFAZ", "Tabela vigente",
          "Só alerta; exceções por convênio não tratadas.", "Validar contra a tabela vigente e com o contador."),
    Regra("ST_EXCLUIDA_SP", "CEST excluído da ST em SP conforme a data de efeitos",
          "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-68-de-2019.aspx",
          "CAT 68/2019 e atos alteradores, vigências individuais em st-exclusoes-sp.json",
          "Recorte por CEST: interna SP e retenção interestadual para SP. Não conclui dispensa da mercadoria.",
          "Conferir NCM, descrição, outro enquadramento, tributação e estoque (Portaria CAT 28/2020)."),
    Regra("CESTA_ART3", "Rol da cesta básica (art. 3º) e cBenef SP020030", ART3, "vigencias.json: cesta_art3",
          "Recorte local do rol.", "Ampliar os incisos."),
    Regra("ART39", "Carga de 12% do art. 39 (SP020390)", ART39, "mapa-art39.json v1; vigencias.json: art39",
          "Triagem por capítulo/posição NCM; não comprova descrição, exclusões ou condições do contribuinte.",
          "Validar com contador o mapa, as exclusões e a vigência na emissão."),
    Regra("CONTEXTO", "Atividade e CNAE declarados pelo usuário", ART39, "Declaração do usuário",
          "Premissa de triagem, não comprovação."),
    Regra("FICHA", "Composição declarada do produto", ART3, "Declaração do usuário", "Só alho e cebola."),
    Regra("CHAVE_ACESSO", "Dígito verificador e consistência da chave de acesso", MOC, "Leiaute 4.00",
          "Não consulta a SEFAZ."),
    Regra("CNPJ", "Dígito verificador dos CNPJs", MOC, "Leiaute 4.00", "Só formato e dígito."),
    Regra("PROTOCOLO", "Protocolo de uso autorizado (cStat 100/150)", MOC, "Leiaute 4.00",
          "Não consulta a SEFAZ.", "Citar a tabela oficial de cStat."),
    Regra("TOTAIS", "Soma dos itens contra ICMSTot e recomposição de vNF", MOC, "Leiaute 4.00",
          "vNF pela regra W16; vNFTot da Reforma Tributária fora do recorte."),
    Regra("COBRANCA", "Fatura (vOrig − vDesc = vLiq), duplicatas (soma e vencimento) e pagamento (vPag − vTroco = vNF)",
          MOC, "Leiaute 4.00 (grupos Y e YA; NT 2016.002 e NT 2020.006)",
          "Tolerância dos totais; tPag 90 (sem pagamento) dispensa a soma; não confronta pedido nem boleto.",
          "Confrontar parcelas com o pedido de compra e o boleto do fornecedor."),
    Regra("PRODUTO", "qCom × vUnCom e qTrib × vUnTrib contra vProd", MOC, "Leiaute 4.00", "Tolerância de R$ 0,01."),
    Regra("VIGENCIA", "Janela de cobertura do recorte local", "vigencias.json", "vigencias.json",
          "Janela do recorte, não prazo legal."),
    Regra("ESCOPO", "Escopo e pendências gerais da revisão", MOC, "—", ""),
)}


class _Padrao(NamedTuple):
    codigo: str
    regra: str
    padrao: re.Pattern[str]


def _p(codigo: str, regra: str, expressao: str) -> _Padrao:
    return _Padrao(codigo, regra, re.compile(expressao, re.S))


# A ordem importa: vale o primeiro padrão que casar com a mensagem sem o prefixo "Item N: ".
PADROES: tuple[_Padrao, ...] = (
    _p("ICMS_PESCADO_ENQUADRAMENTO", "ICMS_PESCADO", r"^ICMS do pescado . enquadramento jurídico:"),
    _p("REFERENCIA_DECLARADA_REVOGADA", "REFERENCIA_DECLARADA", r"^Referência declarada revogada:"),
    _p("OBSERVACAO_DIVERGE", "OBSERVACOES", r"^Observações da nota: .+ declara "),
    _p("OBSERVACAO_CHAVE", "OBSERVACOES", r"^Observações da nota: chave \d{44} "),
    _p("OBSERVACAO_PEDIDO", "OBSERVACOES", r"^Observações da nota: pedido "),
    _p("NCM_FORMATO", "NCM_CEST", r"^NCM deve conter oito dígitos"),
    _p("CEST_FORMATO", "NCM_CEST", r"^CEST deve conter sete dígitos"),
    _p("CEST_INCOMPATIVEL_NCM", "NCM_CEST", r"^CEST \d+ incompatível com NCM"),
    _p("NCM_SEM_COBERTURA", "NCM_CEST", r"^NCM \S+ sem cobertura no catálogo NCM/CEST"),
    _p("CEST_CATALOGO_PARCIAL", "NCM_CEST", r"^O catálogo NCM × CEST é um recorte"),
    _p("CEST_AUSENTE_CFOP_ST", "NCM_CEST", r"^CEST ausente para o CFOP de ST"),
    _p("CEST_AUSENTE_CANDIDATOS", "NCM_CEST", r"^CEST não informado\. Há registros"),
    _p("CEST_OBRIGATORIO_AUSENTE", "NCM_CEST", r"^CEST não informado\. CEST \d+(?: ou \d+)* exigido pela linha vigente"),
    _p("CEST_AUSENTE_ST", "NCM_CEST", r"^CEST ausente em item com ST"),
    _p("CEST_SEM_CANDIDATOS_LOCAL", "NCM_CEST", r"^Nenhum candidato CEST localizado no snapshot local"),
    _p("CEST_SEM_CORRESPONDENCIA", "NCM_CEST", r"^(O NCM não coincide com as linhas|CEST ausente do recorte|CEST \d+ (?:ausente do recorte|sem correspondência vigente))"),
    _p("CEST_DESCRICAO_INDICIO", "NCM_CEST", r"^CEST \d{7}: indício de divergência pela descrição"),
    _p("CEST_SNAPSHOT_PENDENTE", "NCM_CEST", r"^Snapshot CEST:"),
    _p("CEST_SNAPSHOT_AUSENTE", "NCM_CEST", r"^Snapshot CEST ausente"),
    _p("CRT_INCOMPATIVEL", "REGIME", r"^CRT \S+ incompatível com o regime"),
    _p("REGIME_CODIGO_ICMS", "REGIME", r"^O regime informado exige somente"),
    _p("REGIME_DESTINATARIO_PENDENTE", "REGIME", r"^Regime do destinatário pendente"),
    _p("GRUPO_ICMS_AUSENTE", "GRUPO_ICMS", r"^Grupo de ICMS ausente"),
    _p("GRUPO_ICMS_INCOMPATIVEL", "GRUPO_ICMS", r"^Grupo \S+ incompatível com o código declarado"),
    _p("GRUPO_ICMS_DESCONHECIDO", "GRUPO_ICMS", r"^Grupo \S+ fora do catálogo de grupos ICMS"),
    _p("GRUPO_ICMS_PREDBC_INDEVIDO", "GRUPO_ICMS", r"^pRedBC \S+ informado no grupo"),
    _p("GRUPO_ICMS_REDUCAO_SEM_PERCENTUAL", "GRUPO_ICMS", r"^CST \d+ anuncia redução da base própria"),
    _p("GRUPO_ICMS_ST_INCOMPLETO", "GRUPO_ICMS", r"^Grupo \S+ cobra ICMS-ST nesta saída"),
    _p("CBENEF_FORA_UF", "CBENEF", r"^Tabela cBenef SP fora da análise para emitente"),
    _p("CBENEF_FORA_DATA", "CBENEF", r"^Tabela cBenef SP fora da análise para emissão"),
    _p("CBENEF_SEM_EDICAO", "CBENEF", r"^Nenhuma edição de cBenef cobre"),
    _p("CBENEF_GO_AUSENTE", "CBENEF", r"^cBenef GO ausente para CST"),
    _p("CBENEF_GO_SEM_BENEF", "CBENEF", r"^Literal SEM CBENEF não admitido"),
    _p("CBENEF_GO_OUTRA_UF", "CBENEF", r"^cBenef \S+ de outra UF em nota de emitente goiano"),
    _p("CBENEF_GO_DESCONHECIDO", "CBENEF", r"^cBenef \S+ não consta da tabela goiana"),
    _p("CBENEF_GO_VIGENCIA", "CBENEF", r"^cBenef \S+ (fora da vigência em|revogado desde)"),
    _p("CBENEF_GO_CST", "CBENEF", r"^cBenef \S+ incompatível com CST \d+ na tabela goiana"),
    _p("DESON_GO_AUSENTE", "CBENEF", r"^vICMSDeson ausente para cBenef GO"),
    _p("DESON_GO_DIVERGENTE", "CBENEF", r"^vICMSDeson \S+ difere do calculado pela IN 1\.563"),
    _p("CBENEF_GO_SO_INTERNA", "CBENEF", r"^cBenef GO\d+ \(.*\) restrito à saída interna em GO"),
    _p("PROTEGE_GO", "CBENEF", r"^cBenef GO\d+ \(.*\) condicionado à contribuição"),
    _p("CBENEF_AUSENTE", "CBENEF", r"^cBenef ausente para CST"),
    _p("CBENEF_SEM_BENEF_VEDADO", "CBENEF", r"^O preenchimento '[^']*' \(sem cBenef\) deixou de ser permitido"),
    _p("CBENEF_SEM_BENEF_INCOMPATIVEL", "CBENEF", r"^'[^']*' \(sem cBenef\) incompatível"),
    _p("CBENEF_FORMATO", "CBENEF", r"^Formato de cBenef paulista inválido"),
    _p("CBENEF_INCOMPATIVEL_CST", "CBENEF", r"^cBenef \S+ incompatível com CST"),
    _p("CBENEF_SEM_SIMPLES", "CBENEF", r"^cBenef \S+ sem indicação de aplicabilidade ao Simples"),
    _p("CBENEF_SEM_COBERTURA", "CBENEF", r"^cBenef \S+ sem cobertura no catálogo paulista"),
    _p("CBENEF_CSOSN_CONFIRMAR", "CBENEF", r"^CSOSN \d+ sem cBenef"),
    _p("CBENEF_SIMPLES_CONFIRMAR", "CBENEF", r"^A tabela indica aplicabilidade ao Simples"),
    _p("ICMS_DIVERGENTE", "ICMS_PROPRIO", r"^ICMS destacado R\$"),
    _p("ICMS_INCONCLUSIVO", "ICMS_PROPRIO", r"^ICMS em reais inconclusivo"),
    _p("DIFERIMENTO_FORMATO", "DIFERIMENTO", r"^Formato inválido no diferimento do ICMS"),
    _p("DIFERIMENTO_INCONCLUSIVO", "DIFERIMENTO", r"^Diferimento do ICMS inconclusivo"),
    _p("DIFERIMENTO_DIVERGENTE", "DIFERIMENTO", r"^Cálculo do diferimento do ICMS diverge"),
    _p("FCP_PERCENTUAL", "FCP", r"^FCP: pFCP"),
    _p("FCP_DIVERGENTE", "FCP", r"^Cálculo de FCP.* diverge"),
    _p("FCP_INCONCLUSIVO", "FCP", r"^Cálculo de FCP.* inconclusivo"),
    _p("FCP_FORMATO", "FCP", r"^Formato inválido no FCP"),
    _p("BASE_ICMS_DIVERGENTE", "BASE_ICMS", r"^vBC R\$ \S+ difere da base integral"),
    _p("PREDBC_INVERTIDO", "CARGA_EFETIVA", r"^pRedBC \S+% parece indicar a base aplicada"),
    _p("BASE_ICMS_INCONCLUSIVA", "BASE_ICMS", r"^Base do ICMS inconclusiva"),
    _p("GO_ALIQUOTA_INTERNA_DIVERGE", "GO_ALIQUOTA_INTERNA", r"^Alíquota interna de GO para "),
    _p("ALIQUOTA_INTERESTADUAL_DIVERGE", "ALIQUOTA_INTERESTADUAL", r"^Alíquota interestadual \S+% com origem"),
    _p("EMISSAO_PROPRIA_HIPOTESE", "EMISSAO_PROPRIA", r"^Emissão própria: hipótese"),
    _p("EMISSAO_PROPRIA_CFOP", "EMISSAO_PROPRIA", r"^Emissão própria: CFOP"),
    _p("EMISSAO_PROPRIA_REFERENCIA", "EMISSAO_PROPRIA", r"^Emissão própria: referência"),
    _p("EMISSAO_PROPRIA_FUNRURAL", "EMISSAO_PROPRIA", r"^Emissão própria: FUNRURAL"),
    _p("EMISSAO_PROPRIA_ESTADO_NATURAL", "EMISSAO_PROPRIA", r"^Emissão própria: isenção do art\. 36"),
    _p("EMISSAO_PROPRIA_PIS_COFINS", "EMISSAO_PROPRIA", r"^Emissão própria: PIS/COFINS"),
    _p("ROTA_FISCAL_INCONCLUSIVA", "CFOP", r"^Rota fiscal inconclusiva:"),
    _p("GO_COBERTURA_DOCUMENTAL", "ESCOPO", r"^GO: conferência documental parcial para operações internas e compras SP→GO\."),
    _p("GO_PMPF_CATALOGO_PENDENTE", "GO_PMPF", r"^GO: catálogo PMPF ausente"),
    _p("GO_MVA_CATALOGO_PENDENTE", "GO_MVA_REFERENCIA", r"^GO: catálogo MVA-ST ausente"),
    _p("MG_COBERTURA_DOCUMENTAL", "ESCOPO", r"^MG: conferência documental parcial para operações internas e compras SP→MG\."),
    _p("MG_ST_ENTRADA_INCONCLUSIVA", "MG_ST_ENTRADA", r"^ICMS-ST em MG a confirmar:"),
    _p("MG_ALIMENTOS_ALIQUOTA_DIVERGE", "MG_ALIMENTOS_ALIQUOTA",
       r"^Alíquota interna de MG para (?:feijão|fubá de milho|farinha de milho|farinha de mandioca) nacional:"),
    _p("MG_ARROZ_ALIQUOTA_DIVERGE", "MG_ARROZ_ALIQUOTA", r"^Alíquota interna de MG para arroz nacional:"),
    _p("XML_RECONSTRUIDO", "LEITURA_EXPORTACAO", r"^XML reconstruído por sistema"),
    _p("XML_TEXTO_FORA_TAGS", "LEITURA_XML", r"^Texto fora das tags do XML"),
    _p("XML_CORRIGIDO", "LEITURA_XML", r'^O XML recebido tem \d+ "&" sem escape'),
    _p("COMPLEMENTAR_SEM_REFERENCIA", "COMPLEMENTAR_ST", r"^NF complementar \(finNFe 2\) sem refNFe"),
    _p("COMPLEMENTAR_EMITENTE", "COMPLEMENTAR_ST", r"^NF complementar: a NF-e referenciada \d+ foi emitida por outro CNPJ"),
    _p("COMPLEMENTAR_ST_DIVERGE", "COMPLEMENTAR_ST", r"^NF complementar: ICMS-ST complementado R\$"),
    _p("COMPLEMENTAR_ST_SEM_BASE", "COMPLEMENTAR_ST", r"^NF complementar com ICMS-ST de R\$ .* não apurou ST a menor"),
    _p("ST_ENTRADA_RETENCAO_OMITIDA", "ACORDO_ST", r"^Item com CEST \d+ recebido de \S+ sem ICMS-ST retido, embora "),
    _p("ST_ENTRADA_SEM_RETENCAO", "ST_ENTRADA", r"^Item com CEST \d+ recebido de \S+ sem ICMS-ST retido"),
    _p("ICMS_ST_DIVERGENTE", "ICMS_ST", r"^ICMS-ST destacado"),
    _p("ICMS_ST_INCONCLUSIVO", "ICMS_ST", r"^ICMS-ST inconclusivo"),
    _p("PMPF_BASE_DIVERGE", "PMPF", r"^PMPF: vBCST"),
    _p("PMPF_INCONCLUSIVO", "PMPF", r"^PMPF inconclusivo"),
    _p("PMPF_FORA_RECORTE", "PMPF", r"^PMPF/pauta: \d+ item"),
    _p("ST_MODALIDADE_INDICIO", "IVA_REFERENCIA", r"^Modalidade ST: valor da operação"),
    _p("MODBCST_INVALIDO", "ICMS_ST", r"^modBCST \S+ fora da tabela"),
    _p("GO_MVA_REFERENCIA_INDICIO", "GO_MVA_REFERENCIA", r"^MVA-ST interna de GO diverge"),
    _p("GO_PMPF_BASE_INDICIO", "GO_PMPF", r"^PMPF de GO: vBCST diverge"),
    _p("GO_BASE_MVA_INDICIO", "GO_BASE_MVA", r"^Base ST por MVA declarada em GO diverge"),
    _p("BASE_MVA_MG_DIVERGE", "BASE_MVA_MG", r"^Base ST por MVA em MG diverge"),
    _p("BASE_MVA_MG_INCONCLUSIVA", "BASE_MVA_MG", r"^Base ST por MVA em MG inconclusiva"),
    _p("BASE_MVA_DIVERGE", "BASE_MVA", r"^Base ST por MVA diverge"),
    _p("BASE_MVA_INCONCLUSIVA", "BASE_MVA", r"^Base ST por MVA inconclusiva"),
    _p("IVA_REFERENCIA_DIVERGE", "IVA_REFERENCIA", r"^IVA-ST declarado diverge"),
    _p("IVA_REFERENCIA_INCONCLUSIVO", "IVA_REFERENCIA", r"^IVA-ST de referência inconclusivo"),
    _p("CFOP_FORMATO", "CFOP", r"^CFOP deve conter quatro dígitos"),
    _p("CFOP_ENTRADA", "CFOP", r"^CFOP \d+ é de entrada"),
    _p("CFOP_EXTERIOR", "CFOP", r"^CFOP \d+ indica operação com o exterior"),
    _p("CFOP_UF", "CFOP", r"^CFOP \d+ incompatível com a operação"),
    _p("CFOP_ST_SUBSTITUIDO_CST", "CFOP_CST", r"^CFOP \d+ indica mercadoria sujeita a ST na condição de substituído"),
    _p("CFOP_ST_SUBSTITUTO_CST", "CFOP_CST", r"^CFOP \d+ indica ST na condição de substituto"),
    _p("CST_ST_CFOP_SEM_ST", "CFOP_CST", r"^CST/CSOSN \d+ cobra ICMS-ST nesta saída"),
    _p("ID_DEST_UF", "CFOP_CST", r"^idDest \d \("),
    _p("IND_FINAL_FINALIDADE", "CFOP_CST", r"^indFinal=1 \(consumidor final\) numa compra declarada"),
    _p("IND_IE_DEST_COM_IE", "CFOP_CST", r"^indIEDest 9 \(não contribuinte\) com IE"),
    _p("ID_DEST_CFOP", "CFOP_CST", r"^CFOP \d+ incompatível com idDest"),
    _p("ST_RETIDA_EM_GRUPO_DE_COBRANCA", "GRUPO_ICMS", r"^Grupo \S+ cobra ICMS-ST nesta saída, mas traz vICMSSTRet"),
    _p("ST_COBRADA_EM_GRUPO_RETIDO", "GRUPO_ICMS", r"^Grupo \S+ é de ICMS-ST retido anteriormente"),
    _p("ALIQUOTA_INTERNA_SEM_FUNDAMENTO", "CFOP_CST", r"^pICMS \S+% abaixo dos 18% da operação interna"),
    _p("CST_ST_CFOP_COMUM", "CFOP_CST", r"^CST/CSOSN \d+ indica ICMS retido anteriormente por ST"),
    _p("ST_EXCLUIDA_SP", "ST_EXCLUIDA_SP", r"^CEST [\d.]+ excluído da substituição tributária em SP"),
    _p("CESTA_VIGENCIA", "CESTA_ART3", r"^Revisar a vigência do rol da cesta"),
    _p("VIGENCIA_A_VENCER", "VIGENCIA", r"^Janela local a vencer"),
    _p("VIGENCIA_VENCIDA", "VIGENCIA", r"^Janela local vencida"),
    _p("VIGENCIA_AUSENTE", "VIGENCIA", r"^Sem vigência carregada"),
    _p("CESTA_CEBOLA_ROL", "CESTA_ART3", r"^Cebola não consta como tal"),
    _p("CESTA_CEBOLA_SECAGEM", "CESTA_ART3", r"^Conferir secagem e ingredientes"),
    _p("CESTA_ALHO", "CESTA_ART3", r"^Alho consta no inciso"),
    _p("CESTA_SEM_CORRESPONDENCIA", "CESTA_ART3", r"^Produto sem correspondência verificada"),
    # Inciso XIV do art. 3º (pães): compatível informa; fora do inciso com SP020030 é indício; bisnaga pede a descrição.
    _p("CESTA_ART3_COMPATIVEL", "CESTA_ART3", r"^Produto compatível com o inciso"),
    _p("CESTA_FORA_INCISO_INDICIO", "CESTA_ART3", r"^Produto fora do inciso"),
    _p("CESTA_BISNAGA_CONDICAO", "CESTA_ART3", r"^O código [\d.]+ consta no inciso XIV .* só para pão tipo bisnaga"),
    _p("CESTA_NATUREZA_OPERACAO", "CESTA_ART3", r"^Confirmar a natureza da operação"),
    _p("CESTA_CARGA_DIVERGE_7", "CESTA_ART3", r"^Carga (nominal|efetiva) de .* Diverge dos 7%"),
    _p("CARGA_DADOS_INSUFICIENTES", "CESTA_ART3", r"^Conferir pICMS e pRedBC"),
    _p("CONTEXTO_CNAE", "CONTEXTO", r"^CNAE principal informado"),
    _p("CONTEXTO_ATIVIDADE", "CONTEXTO", r"^Atividade efetiva declarada"),
    _p("CONTEXTO_ATIVIDADE_NAO_DEMONSTRA", "CONTEXTO", r"^A atividade declarada não demonstra"),
    _p("CONTEXTO_ATACADISTA_PREMISSA", "CONTEXTO", r"^Perfil atacadista considerado apto"),
    _p("ART39_IMPEDIMENTO_DESTINATARIO", "ART39", r"^Art\. 39 exclui consumidor final"),
    _p("ART39_IMPEDIMENTO_ATIVIDADE", "ART39", r"^Art\. 39: impedimento pela atividade"),
    _p("ART39_HIPOTESE", "ART39", r"^Hipótese SP020390"),
    _p("ART39_FORA_ARTIGO_INDICIO", "ART39", r"^SP020390 declarado, mas"),
    _p("ART39_DESTINATARIO_PENDENTE", "ART39", r"^Art\. 39: análise pendente"),
    _p("ART39_CARGA_COINCIDE", "ART39", r"^Art\. 39: a carga calculada .* coincide com "),
    _p("ART39_CARGA_DIFERE", "ART39", r"^Art\. 39: a carga calculada .* difere de "),
    _p("ART39_DADOS_INSUFICIENTES", "ART39", r"^Art\. 39: dados insuficientes"),
    _p("ART39_PRESUMIDO_SEM_CBENEF", "ART39", r"^Art\. 39 presumido na triagem"),
    _p("FICHA_DECLARADA", "FICHA", r"^ficha declarada:"),
    _p("CHAVE_AUSENTE", "CHAVE_ACESSO", r"^Chave de acesso ausente"),
    _p("CHAVE_FORMATO", "CHAVE_ACESSO", r"^Chave de acesso deve conter 44"),
    _p("CHAVE_DV", "CHAVE_ACESSO", r"^Dígito verificador da chave"),
    _p("CHAVE_DIVERGE_XML", "CHAVE_ACESSO", r"^A chave de acesso diverge do XML"),
    _p("CNPJ_INVALIDO", "CNPJ", r"^CNPJ do (emitente|destinatário) inválido"),
    _p("PROTOCOLO_AUSENTE", "PROTOCOLO", r"^XML sem protocolo de autorização"),
    _p("PROTOCOLO_NAO_AUTORIZADO", "PROTOCOLO", r"^Protocolo com cStat"),
    _p("PROTOCOLO_VINCULO_INCONCLUSIVO", "PROTOCOLO", r"^Vínculo do protocolo inconclusivo"),
    _p("PROTOCOLO_CHAVE_DIVERGE", "PROTOCOLO", r"^A chave em infProt/chNFe diverge"),
    _p("TOTAL_INCONCLUSIVO", "TOTAIS", r"^ICMSTot/(vProd|vBC|vICMS|vST|vIPI|vFrete|vDesc|vICMSDeson|vSeg|vOutro|vBCST|vFCP|vFCPST|vFCPSTRet) inconclusivo"),
    _p("CREDITO_SIMPLES_DIVERGE", "CREDITO_SIMPLES", r"^Crédito do Simples: vCredICMSSN "),
    _p("CREDITO_SIMPLES_PERCENTUAL", "CREDITO_SIMPLES", r"^Crédito do Simples: pCredSN "),
    _p("CREDITO_SIMPLES_INCOMPLETO", "CREDITO_SIMPLES", r"^Crédito do Simples: CSOSN \d+ declara crédito do Simples, mas"),
    _p("CREDITO_SIMPLES_CSOSN", "CREDITO_SIMPLES", r"^Crédito do Simples: CSOSN "),
    _p("DESONERACAO_LIMITE", "DESONERACAO", r"^ICMS desonerado: "),
    _p("ST_RETIDO_DIVERGE", "ST_RETIDO", r"^ST retido anteriormente: vICMSSTRet "),
    _p("ST_SIMPLES_LIMITE", "ST_SIMPLES", r"^ICMS-ST do Simples \(CSOSN"),
    _p("FATURA_LIQUIDO_DIVERGE", "COBRANCA", r"^Fatura: vLiq "),
    _p("DUPLICATAS_SOMA_DIVERGE", "COBRANCA", r"^Duplicatas: soma .* difere do valor líquido"),
    _p("DUPLICATAS_ACIMA_VNF", "COBRANCA", r"^Duplicatas: soma .* maior que o valor da nota"),
    _p("DUPLICATA_VENCIMENTO", "COBRANCA", r"^Duplicatas: vencimento anterior"),
    _p("PAGAMENTO_SOMA_DIVERGE", "COBRANCA", r"^Pagamento: soma de vPag"),
    _p("IPI_DIVERGE", "IPI", r"^IPI: vIPI "),
    _p("IPI_CST_SENTIDO", "IPI", r"^IPI: CST do IPI \S+ é de entrada, mas a nota é de saída"),
    _p("IPI_CST", "IPI", r"^IPI: CST do IPI "),
    _p("IPI_OPERANDOS", "IPI", r"^IPI: Operandos "),
    _p("NAO_CONTRIBUINTE", "CFOP", r"^Operação interestadual tratada como venda a não contribuinte"),
    _p("DIFERIMENTO_INTERESTADUAL", "DIFERIMENTO", r"^Diferimento \(CST 51\) em operação interestadual"),
    _p("FCI_AUSENTE", "FCI", r"^FCI: item de origem "),
    _p("GTIN_INVALIDO", "GTIN", r"^GTIN: cEAN(Trib)? \S+ tem formato"),
    _p("PIS_COFINS_NCM_ZERO", "PIS_COFINS_NCM", r"^PIS/COFINS: NCM \S+ tem alíquota zero"),
    _p("PIS_COFINS_NCM_MONOFASICO", "PIS_COFINS_NCM", r"^PIS/COFINS: NCM \S+ está na incidência concentrada"),
    _p("PIS_COFINS_NCM_BEBIDA_FRIA", "PIS_COFINS_NCM", r"^PIS/COFINS: NCM \S+ é bebida fria vendida pela indústria"),
    _p("PIS_COFINS_NCM_CONDICAO", "PIS_COFINS_NCM", r"^PIS/COFINS: NCM \S+ pode ter alíquota zero"),
    _p("PIS_COFINS_CST_DIFERENTE", "PIS_COFINS", r"^CST do PIS \(\S*\) difere do CST da COFINS"),
    _p("PIS_COFINS_GRUPO_CST", "PIS_COFINS", r"^(PIS|COFINS): CST .* pede o grupo"),
    _p("PIS_COFINS_DIVERGE", "PIS_COFINS", r"^(PIS|COFINS): (valor destacado|PISNT|COFINSNT)"),
    _p("PIS_COFINS_TOTAL_DIVERGE", "PIS_COFINS", r"^ICMSTot/v(PIS|COFINS) "),
    _p("IBSCBS_DIVERGE", "IBSCBS", r"^IBS/CBS: valor destacado difere"),
    _p("IBSCBS_CLASSIFICACAO_INCONSISTENTE", "IBSCBS_ENQUADRAMENTO", r"^IBS/CBS: inconsistência de classificação"),
    _p("IBSCBS_ENQUADRAMENTO_PENDENTE", "IBSCBS_ENQUADRAMENTO", r"^IBS/CBS: enquadramento não concluído"),
    _p("IBSCBS_TOTAL_DIVERGE", "IBSCBS", r"^IBSCBSTot/"),
    _p("BENEF_NAO_DECLARADO_POTENCIAL", "BENEF_NAO_DECLARADO", r"^Benefício potencialmente aplicável não declarado"),
    _p("IBSCBS_CONDICAO_USO_INDICIO", "IBSCBS_ENQUADRAMENTO", r"^IBS/CBS: indício de cClassTrib incompatível"),
    _p("IBSCBS_ALIQUOTA_DIVERGE", "IBSCBS_ALIQUOTA", r"^IBS/CBS: alíquota declarada de "),
    _p("IBSCBS_ALIQUOTA_SEM_VIGENCIA", "IBSCBS_ALIQUOTA", r"^IBS/CBS: alíquota legal sem vigência carregada"),
    _p("TOTAL_VNF_INCONCLUSIVO", "TOTAIS", r"^ICMSTot/vNF inconclusivo"),
    _p("TOTAL_AUSENTE", "TOTAIS", r"^ICMSTot ausente"),
    _p("TOTAL_VNF_AUSENTE", "TOTAIS", r"^ICMSTot/vNF ausente"),
    _p("TOTAL_VNF_DIVERGE", "TOTAIS", r"^ICMSTot/vNF R\$"),
    _p("TOTAL_DIVERGE", "TOTAIS", r"^ICMSTot/"),
    _p("PRODUTO_QCOM_VUNCOM", "PRODUTO", r"^vProd R\$ \S+ difere de qCom"),
    _p("PRODUTO_QTRIB_VUNTRIB", "PRODUTO", r"^Unidade tributável: qTrib × vUnTrib"),
)

_PREFIXO_ITEM = re.compile(r"^Item (\d+): (.*)$", re.S)
NAO_CLASSIFICADO = "NAO_CLASSIFICADO"


@dataclass(frozen=True)
class Achado:
    """Apontamento da revisão com código estável, independente da redação."""
    codigo: str
    regra: str
    item: int | None
    severidade: str
    mensagem: str
    fonte: str
    vigencia: str
    categoria: str = "geral"
    orientacao: dict = field(default_factory=dict)
    bloqueante: bool = True


def categoria_de(codigo: str) -> str:
    """Tipo de pergunta que o painel faz ao analista para este código. Contrato com a interface:
    o front usa este valor em vez de reconhecer o texto da mensagem."""
    if codigo == "ART39_HIPOTESE":
        return "art39"
    if codigo == "PREDBC_INVERTIDO":
        return "predbc"
    if codigo == "ALIQUOTA_INTERESTADUAL_DIVERGE":
        return "origem"
    if codigo in ("ST_ENTRADA_SEM_RETENCAO", "ST_ENTRADA_RETENCAO_OMITIDA"):
        return "st_entrada"
    if codigo.startswith("CEST"):
        return "cest"
    if codigo.startswith(("CBENEF", "CESTA")):
        return "cbenef"
    if codigo.startswith("REGIME") or codigo == "ART39_DESTINATARIO_PENDENTE":
        return "regime"
    if codigo in ("ART39_DADOS_INSUFICIENTES", "CARGA_DADOS_INSUFICIENTES"):
        return "carga"
    return "geral"


def separar_item(mensagem: str) -> tuple[int | None, str]:
    """Separa o prefixo 'Item N: ' do texto da mensagem."""
    partes = _PREFIXO_ITEM.match(mensagem)
    return (int(partes[1]), partes[2]) if partes else (None, mensagem)


# Alertas que informam sem impedir a conclusão do item nem da nota (simplificação local, 19/12/2026):
# - CEST_DESCRICAO_INDICIO: só as palavras da descrição apontam outra linha; o CEST declarado segue válido
#   para o NCM (Convênio ICMS 142/2018, Anexos II a XXVI). Pendente: decidir com a ficha do produto.
# - IPI_CST_SENTIDO: o fornecedor usou CST de entrada numa saída. Falha formal do emitente (MOC 7.0, Anexo I,
#   grupo O); não muda crédito nem custo da destinatária comercial. Pendente: tratar estabelecimento industrial.
NAO_BLOQUEANTES = frozenset({"CEST_DESCRICAO_INDICIO", "IPI_CST_SENTIDO", "IBSCBS_ALIQUOTA_SEM_VIGENCIA",
                             "IBSCBS_CONDICAO_USO_INDICIO", "BENEF_NAO_DECLARADO_POTENCIAL"})


def bloqueante(mensagem: str) -> bool:
    """Indica se o alerta impede a conclusão (False para indícios e falhas formais sem efeito na destinatária)."""
    return classificar(mensagem)[0] not in NAO_BLOQUEANTES


def classificar(mensagem: str) -> tuple[str, str]:
    """Devolve (código, regra) da mensagem, com ou sem o prefixo do item."""
    texto = separar_item(mensagem)[1]
    for padrao in PADROES:
        if padrao.padrao.search(texto):
            return padrao.codigo, padrao.regra
    return NAO_CLASSIFICADO, "ESCOPO"


def codigo_de(mensagem: str) -> str:
    """Atalho para o código estável de uma mensagem."""
    return classificar(mensagem)[0]


def montar_achados(erros: list[str], alertas: list[str], cobertura: list[str] = ()) -> list[Achado]:
    """Converte erros, alertas e avisos de cobertura em achados com código, regra e fonte."""
    achados = []
    for severidade, mensagens in (("erro", erros), ("alerta", alertas), ("cobertura", cobertura)):
        for mensagem in mensagens:
            codigo, regra = classificar(mensagem)
            categoria = categoria_de(codigo)
            definicao = REGRAS[regra]
            achados.append(Achado(codigo, regra, separar_item(mensagem)[0], severidade, mensagem,
                                  definicao.fonte, definicao.vigencia, categoria,
                                  orientacao_de(categoria, separar_item(mensagem)[1]),
                                  codigo not in NAO_BLOQUEANTES))
    return achados


CLASSES_ACHADO = (
    "irregularidade fiscal comprovada", "divergência matemática", "divergência estrutural",
    "indício de irregularidade jurídica", "enquadramento inconclusivo", "cobertura legislativa insuficiente",
    "informação complementar necessária", "alerta informativo", "validação aprovada",
)
_ESTRUTURAIS = ("CHAVE_", "GRUPO_", "MODBCST_", "NCM_FORMATO", "CFOP_FORMATO", "GTIN_", "TOTAL_")
_INDICIOS = ("ST_MODALIDADE_INDICIO", "ST_ENTRADA_SEM_RETENCAO", "PMPF_BASE_DIVERGE", "ALIQUOTA_INTERESTADUAL_DIVERGE",
             "OBSERVACAO_DIVERGE", "ST_ENTRADA_RETENCAO_OMITIDA", "GO_ALIQUOTA_INTERNA_DIVERGE")


def classe_de(codigo: str, severidade: str) -> str:
    """Classe do achado para consolidação. O motor nunca classifica sozinho como irregularidade comprovada:
    isso exige preço oficial, modalidade legal e condição do contribuinte confirmados por revisão humana."""
    if severidade == "cobertura" or "FORA_RECORTE" in codigo or "SEM_COBERTURA" in codigo or "CATALOGO" in codigo:
        return "cobertura legislativa insuficiente"
    if codigo.startswith(_ESTRUTURAIS):
        return "divergência estrutural"
    if codigo in _INDICIOS or "INDICIO" in codigo:
        return "indício de irregularidade jurídica"
    if severidade == "erro" and ("DIVERG" in codigo or codigo.endswith("_CALCULO")):
        return "divergência matemática"
    if "INCONCLUSIVO" in codigo or "HIPOTESE" in codigo or "SEM_CORRESPONDENCIA" in codigo or "ENQUADRAMENTO" in codigo:
        return "enquadramento inconclusivo"
    if "PENDENTE" in codigo or "CONDICAO" in codigo or "DADOS_INSUFICIENTES" in codigo:
        return "informação complementar necessária"
    if severidade == "erro":
        return "divergência estrutural"
    return "alerta informativo"


def consolidar_achados(achados: list[dict], itens: list[dict] = ()) -> dict[str, object]:
    """Agrupa achados pela causa raiz (código estável) sem descartar ocorrências.

    Impacto confirmado: soma das diferenças de ICMS-ST divergentes já recalculadas pelo motor. O impacto potencial
    de modalidade alternativa fica nulo enquanto o preço oficial e o IVA-ST não forem verificados.
    """
    grupos: dict[str, dict[str, object]] = {}
    for achado in achados:
        codigo = str(achado["codigo"])
        grupo = grupos.setdefault(codigo, {"codigo": codigo, "regra": achado["regra"],
                                           "classe": classe_de(codigo, str(achado["severidade"])),
                                           "ocorrencias": 0, "itens": [], "exemplo": achado["mensagem"]})
        grupo["ocorrencias"] += 1
        if achado.get("item") is not None:
            grupo["itens"].append(achado["item"])
    por_classe = {classe: 0 for classe in CLASSES_ACHADO}
    for grupo in grupos.values():
        por_classe[grupo["classe"]] += grupo["ocorrencias"]
    confirmado = sum((abs(Decimal(str((i.get("conferencia_icms_st") or {}).get("diferenca", "0"))))
                      for i in itens if (i.get("conferencia_icms_st") or {}).get("estado") == "divergente"), Decimal(0))
    inconclusivos = {g_item for g in grupos.values()
                     if g["classe"] in ("enquadramento inconclusivo", "indício de irregularidade jurídica")
                     for g_item in g["itens"]}
    return {
        "ocorrencias": len(achados), "causas_distintas": len(grupos),
        "irregularidades_comprovadas": por_classe["irregularidade fiscal comprovada"],
        "itens_inconclusivos": len(inconclusivos),
        "limitacoes_motor": por_classe["cobertura legislativa insuficiente"],
        "impacto_confirmado": f"{confirmado:.2f}", "impacto_potencial": None,
        "por_classe": por_classe,
        "causas": sorted(grupos.values(), key=lambda g: (-g["ocorrencias"], g["codigo"])),
    }
