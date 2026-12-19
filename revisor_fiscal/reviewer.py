"""Orquestra a revisão sem depender da interface de linha de comando."""
from datetime import date
from .diferimento import conferir_diferimento
from .fcp import alertas_percentual_fcp, conferir_fcp
from .memoria_calculo import montar_memoria
from .credito_simples import alertas_credito_simples, conferir_credito_simples
from .cobranca import conferir_cobranca
from .desoneracao import alertas_desoneracao, conferir_desoneracao
from .st_retido import alertas_st_retido, conferir_st_retido
from .ibscbs import (alertas_condicao_uso_ibscbs, alertas_enquadramento_ibscbs, conferir_aliquota_ibscbs, conferir_enquadramento_ibscbs, conferir_ibscbs,
                     conferir_totais_ibscbs)
from .icms_pescado import alertas_icms_pescado, conferir_icms_pescado
from .referencias_declaradas import referencias_declaradas
from .observacoes import conferir_observacoes
from .acordos_st import classificar as classificar_acordo_st
from .complementar_st import conferir_complementar
from .embalagem import conferir_gtin
from .ipi import alertas_ipi, conferir_ipi
from .interestadual import mva_equivalentes

ORIGENS_FCI = frozenset({"3", "5", "8"})
from .emissao_propria import conferir_emissao_propria
from .pis_cofins import (alertas_cst_ncm, alertas_pis_cofins, conferir_cst_ncm, conferir_pis_cofins,
                         conferir_totais_pis_cofins)
from .vigencias import avisos_janelas
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field

from .catalogs import BENEFICIOS_SP, NCM_CEST, Beneficio
from .cbenef import Edicao
from .cbenef_go import (
    alertas_cbenef_go, alertas_deson_go, alertas_interna_go, alertas_protege_go, carregar as carregar_cbenef_go, carregar_anexo_ix, erros_deson_go, validar_cbenef_go,
)
from .cest import CatalogoCEST
from .llm_analyzer import Analisador, AnalisadorSimulado
from .cadastro import Contexto
from .st_exclusoes import conferir_exclusao_st, exclusao_vigente
from .beneficio_nao_declarado import alertas_beneficio_nao_declarado
from .cesta import MAPA_ART39, conferir_cesta, conferir_art39, carga_xml, prova_art3, prova_art39
from .prova import coletar as coletar_provas, resumo_provas
from .aliquotas_sp import conferir_aliquota_interna
from .aliquotas_go import alertas_aliquota_interna_go, conferir_aliquota_interna_go
from .st_go import alertas_st_mva_go, conferir_st_mva_go
from .pmpf_go import alertas_pmpf_go, carregar_catalogo_pmpf_go, conferir_pmpf_go
from .mva_go import carregar_catalogo_mva_go
from .confirmacoes import aplicar as aplicar_confirmacoes, chave_produto
from .validators import CST_COM_CBENEF, GRUPOS_CST, GRUPOS_CSOSN, conferir_campos_grupo_icms, validar_grupo_icms
from .fichas import aplicar_ficha, validar_fichas
from .regras import codigo_de, consolidar_achados, montar_achados
from .icms import (
    conferir_aliquota_interestadual, conferir_base_icms, conferir_base_mva, conferir_carga, conferir_icms,
    conferir_icms_st, conferir_st_simples, conferir_aliquota_interna_mg, inconsistencias_rota_mg, FONTE_ST_MG,
)
from .integridade import (
    alertas_cfop_cst, conferir_consumidor_final, conferir_produto, conferir_sentido_operacao, conferir_totais, conferir_vnf, validar_autorizacao,
    validar_cfop_uf, validar_chave, validar_cnpjs,
)
from .models import UFS_DESTINO_REVISADAS, Item, Nota, Regime
from .tolerancias import PADRAO, Tolerancias
from .pmpf import MODALIDADES_BCST, conferir_iva_refrigerante, conferir_pmpf, indicio_modalidade_st
from .validators import (
    INICIO_CBENEF_SP, alertas_cest, conferir_enquadramento_cest, indica_st, alertas_item, validar_cbenef, validar_crt,
    validar_ncm_cest, validar_regime, validar_st, validar_cfop,
)


@dataclass
class Resultado:
    regime_emitente: Regime
    regime_destinatario: Regime
    uf_destinatario: str
    status: str = "ignorada"
    mensagem: str | None = None
    erros: list[str] = field(default_factory=list)
    alertas: list[str] = field(default_factory=list)
    achados: list[dict[str, object]] = field(default_factory=list)
    itens: list[dict[str, object]] = field(default_factory=list)
    parecer: str | None = None
    tabela_cbenef: dict[str, str | None] | None = None
    tabela_cest: dict[str, object] | None = None
    mapa_art39: dict[str, object] | None = None
    catalogo_ncm_cest: dict[str, object] | None = None
    premissa_alimentacao_humana: bool = False
    itens_art39_compativeis: list[int] = field(default_factory=list)
    # Limites da própria revisão (catálogos, janelas, recortes). Informam, mas não pedem decisão.
    avisos_cobertura: list[str] = field(default_factory=list)
    # Contas da revisão com os valores do XML, por item e da nota (modo real).
    memoria_calculo: dict[str, object] | None = None
    # Limites aritméticos usados nesta revisão (padrão ou personalizados). Entram na memória de cálculo.
    tolerancias: dict[str, object] | None = None
    # Nota de entrada emitida pela própria loja (tpNF 0): hipótese, referência, FUNRURAL e isenção.
    emissao_propria: dict[str, object] | None = None
    # Achados agrupados por causa raiz e classe (irregularidade, divergência, indício, cobertura...).
    consolidacao: dict[str, object] | None = None
    # Declarações do rodapé (infCpl, infAdFisco, obsCont, obsFisco) confrontadas com os campos do XML.
    observacoes_nota: dict[str, object] | None = None
    # NF complementar (finNFe 2): ICMS-ST complementado contra a ST a menor apurada na revisão da original.
    complementar_st: dict[str, object] | None = None
    # Itens comprovados (sem alerta e sem presunção), presumidos (sem alerta, com presunção) e sem conclusão.
    provas_resumo: dict[str, int] | None = None

    def para_saida(self, nota: Nota, *, demonstracao: bool = False) -> dict[str, object]:
        """Serializa o resultado fiscal comum ao CLI e à API."""
        return {**asdict(self), "modo_analise": nota.modo_analise(demonstracao=demonstracao)}


def revisar(
    nota: Nota, regime_emitente: Regime, regime_destinatario: Regime,
    *, ncm_cest: Mapping[str, frozenset[str]] | None = None,
    beneficios: Mapping[str, Beneficio] = BENEFICIOS_SP,
    edicoes_cbenef: tuple[Edicao, ...] = (),
    analisador: Analisador | None = None,
    demonstracao: bool = False,
    contexto: Contexto = Contexto(),
    finalidade_compra: str = "",
    fichas: dict[str, str] | None = None,
    catalogo_cest: CatalogoCEST | None = None,
    hoje: date | None = None,
    tolerancias: Tolerancias = PADRAO,
    originais: Mapping[str, Mapping] | None = None,
    semantica=None,
    confirmacoes: Mapping[str, Mapping[str, Mapping[str, str]]] | None = None,
) -> Resultado:
    """Filtra o escopo, agrega os achados por item e solicita o parecer.

    ``semantica`` (opcional, revisor_fiscal/semantica.py): vetores da nota e das linhas oficiais para o CEST.

    ``confirmacoes``: decisões do contador por produto (chave de revisor_fiscal/confirmacoes.py) e tema.

    ``originais``: revisões já gravadas das NF-e referenciadas (refNFe), por chave, para conferir a NF complementar.
    """
    resultado = Resultado(regime_emitente, regime_destinatario, nota.uf_loja)
    catalogo_ncm_cest = ncm_cest if ncm_cest is not None else (NCM_CEST if demonstracao else {})
    resultado.catalogo_ncm_cest = {
        "modo": ("catalogo_explicito" if ncm_cest is not None else
                 "amostra_demonstrativa" if demonstracao else "sem_catalogo_de_pares"),
        "registros": len(catalogo_ncm_cest),
    }
    if nota.modelo != "55":
        resultado.mensagem = f"Nota ignorada. Modelo {nota.modelo} fora do escopo (modelo 55)."
        return resultado
    if nota.uf_loja not in UFS_DESTINO_REVISADAS:
        papel = "Emitente da nota de entrada" if nota.emissao_propria else "Destinatário"
        resultado.mensagem = f"Nota ignorada. {papel} em {nota.uf_loja}, fora do escopo (SP, MG e GO)."
        return resultado
    if not nota.loja_empresa:
        resultado.mensagem = "Nota ignorada. Destinatário sem CNPJ no XML."
        return resultado
    modo = nota.modo_analise()
    if modo == "fora_escopo":
        resultado.mensagem = (
            f"Nota ignorada. Rota {nota.uf_fornecedor}→{nota.uf_loja} fora do escopo. "
            f"A conferência documental de {nota.uf_loja} cobre operações internas e compras de SP."
        )
        return resultado
    destino_sp = modo == "real"
    if not destino_sp and nota.uf_loja == "GO":
        resultado.avisos_cobertura.append(
            "GO: conferência documental parcial para operações internas e compras SP→GO. Conferidos: cBenef GO "
            "(IN 1.518/2022-GSE), vICMSDeson (IN 1.563/2023-GSE), aviso de PROTEGE (RCTE Anexo IX, art. 1º §§ 3º e "
            "3º-A) e alíquota interestadual SP→GO (7%; 4% para importados, RSF 22/1989 e 13/2012). "
            "Alíquota interna e adicional de 2% do PROTEGE comparados em recorte de produtos e emissões de 2026 "
            "até 18/12/2026 (CTE art. 27 e RCTE Anexos I e XIV). ST/MVA interna em recorte de mercadorias do catálogo, "
            "PMPF de quatro bebidas por unidade (IN 128/2026-SIF), sem concluir incidência (RCTE Anexo VIII). Sem cobertura: demais alíquotas internas e mercadorias em ST, "
            "DIFAL de GO, compatibilidade produto × benefício do Anexo IX e cBenef SP aplicado à entrada em GO. "
            "Fonte: https://appasp.economia.go.gov.br/legislacao/arquivos/rcte/RCTE.htm"
        )
        if not carregar_catalogo_mva_go():
            resultado.avisos_cobertura.append(
                "GO: catálogo MVA-ST ausente, inválido ou ambíguo; referência e recomposição desse recorte não avaliadas."
            )
        if not carregar_catalogo_pmpf_go():
            resultado.avisos_cobertura.append(
                "GO: catálogo PMPF ausente, inválido ou ambíguo; referência unitária desse recorte não avaliada."
            )
    elif not destino_sp:
        resultado.avisos_cobertura.append(
            "MG: conferência documental parcial para operações internas e compras SP→MG. "
            "Alíquota interestadual geral conferida apenas na rota SP→MG; alíquota interna comparada "
            "para os alimentos de produção nacional no recorte do subitem 4.2. cBenef SP é conferido apenas quando "
            "declarado pelo emitente paulista, sem validar sua aplicação à entrada em MG. "
            "Demais alíquotas e benefícios de MG, incidência e margem legal de ST e DIFAL não têm cobertura. "
            "Fontes: RICMS/MG, Anexo I, Parte 1, subitem 4.2 "
            "(https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexoi2023_2.html); "
            "RSF 22/1989 (https://legis.senado.leg.br/norma/586152/publicacao) e RSF 13/2012 "
            "(https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/congresso/rsf-13-2012.htm)."
        )
    if fichas is not None:
        validar_fichas(nota, fichas)
    if nota.emissao is None:
        raise ValueError("Data de emissão necessária para revisar a nota.")

    if regime_emitente == Regime.A_CONFIRMAR:
        raise ValueError("Informe o regime do emitente ou utilize o CRT do XML.")
    if regime_destinatario == Regime.A_CONFIRMAR:
        resultado.alertas.append("Regime do destinatário pendente. Confirme o enquadramento na data da emissão.")
    resultado.alertas.extend(nota.avisos_leitura)
    resultado.erros.extend(validar_crt(regime_emitente, nota.crt))
    if nota.uf_emitente == "GO":
        tabela_go, anexo_ix_go = carregar_cbenef_go(), carregar_anexo_ix()
    elif nota.uf_emitente != "SP":
        resultado.avisos_cobertura.append(f"Tabela cBenef SP fora da análise para emitente de {nota.uf_emitente}.")
    elif nota.emissao < INICIO_CBENEF_SP:
        resultado.avisos_cobertura.append("Tabela cBenef SP fora da análise para emissão anterior a 06/04/2026.")

    catalogo = beneficios if demonstracao else {}
    if not demonstracao:
        hoje = hoje or date.today()
        _registrar_catalogos(resultado, catalogo_cest, hoje)
    if not demonstracao:
        erros_chave, alertas_chave = validar_chave(nota)
        resultado.erros.extend(erros_chave + validar_cnpjs(nota) + conferir_sentido_operacao(nota))
        resultado.alertas.extend(alertas_chave + validar_autorizacao(nota) + conferir_totais(nota, tolerancias) + conferir_vnf(nota, tolerancias)
                                 + conferir_cobranca(nota, tolerancias)
                                 + conferir_totais_ibscbs(nota) + conferir_totais_pis_cofins(nota)
                                 + conferir_consumidor_final(nota, finalidade_compra))
        resultado.emissao_propria, alertas_emissao = conferir_emissao_propria(nota)
        resultado.alertas.extend(alertas_emissao)
        resultado.observacoes_nota, alertas_observacoes = conferir_observacoes(nota)
        resultado.alertas.extend(alertas_observacoes)
        resultado.complementar_st, alertas_complementar = conferir_complementar(nota, originais)
        resultado.alertas.extend(alertas_complementar)
    if nota.uf_emitente == "SP" and nota.emissao >= INICIO_CBENEF_SP:
        edicao = next((edicao for edicao in edicoes_cbenef if edicao.cobre(nota.emissao)), None)
        if edicao:
            catalogo = edicao.codigos
            resultado.tabela_cbenef = {
                "versao": edicao.versao, "fonte": edicao.fonte,
                "inicio": edicao.inicio.isoformat(),
                "fim": edicao.fim.isoformat() if edicao.fim else None,
            }
        elif edicoes_cbenef or not demonstracao:
            catalogo = {}
            if any(item.cbenef for item in nota.itens):  # sem cBenef declarado, não há o que conferir
                resultado.avisos_cobertura.append("Nenhuma edição de cBenef cobre a data de emissão.")
        elif beneficios is BENEFICIOS_SP:
            resultado.tabela_cbenef = {
                "versao": "Amostra demonstrativa (20260901)",
                "fonte": "https://portal.fazenda.sp.gov.br/servicos/nfe/Paginas/cBenef.aspx",
            }

    contexto_na_nota = False
    for item in nota.itens:
        dados = asdict(item)
        dados.pop("referencias_informacoes", None)
        beneficio = catalogo.get(item.cbenef) if resultado.tabela_cbenef and item.cbenef else None
        if beneficio and beneficio.dispositivo:
            dados["dispositivo_cbenef"] = beneficio.dispositivo
            if beneficio.descricao_abreviada:
                dados["descricao_cbenef"] = beneficio.descricao_abreviada
        if fichas and (ficha := fichas.get(str(item.numero))):
            resultado.alertas.append(aplicar_ficha(dados, ficha))
        resultado.itens.append(dados)
        erros = (
            validar_ncm_cest(item, catalogo_ncm_cest)
            + validar_regime(item, regime_emitente, nota.crt)
            + (validar_cbenef(item, nota.uf_emitente, nota.emissao, catalogo,
                              exigir_ausente=destino_sp) if nota.uf_emitente == "SP" else [])
            + (validar_cbenef_go(item, nota.emissao, nota.crt, tabela_go)
               + erros_deson_go(item, nota.emissao, nota.crt, nota.finalidade_nfe, tabela_go)
               if nota.uf_emitente == "GO" else [])
            + (validar_st(item) if demonstracao else validar_cfop(item))
        )
        alertas = alertas_item(item, nota.uf_emitente, nota.emissao, catalogo_ncm_cest, catalogo) if destino_sp else []
        if nota.uf_emitente == "GO":
            alertas.extend(alertas_cbenef_go(item, nota.emissao, nota.crt, tabela_go)
                           + alertas_deson_go(item, nota.emissao, nota.crt, nota.finalidade_nfe, tabela_go)
                           + alertas_protege_go(item, nota.emissao, tabela_go)
                           + alertas_interna_go(item, anexo_ix_go))
        if not destino_sp and nota.uf_emitente == "SP" and item.cbenef:
            alertas.extend(
                alerta for alerta in alertas_item(item, nota.uf_emitente, nota.emissao, {}, catalogo)
                if alerta.startswith("cBenef ")
            )
        if not demonstracao:
            t = _Trabalho(item, dados, erros, alertas, beneficio)
            if referencias := referencias_declaradas(nota, item):
                dados["referencias_declaradas"] = referencias
                t.alertas.extend(
                    f"Referência declarada revogada: {r['referencia']} em {r['origem']}. "
                    f"{r['motivo']} {r['fonte']}"
                    for r in referencias if r["estado"] == "revogada"
                )
            estados = _conferir_aritmetica(nota, item, t, tolerancias)
            pescado = conferir_icms_pescado(nota, item, contexto, finalidade_compra, regime_emitente)
            if destino_sp:
                _triagem_beneficios(nota, item, t, regime_destinatario, contexto, resultado,
                                    avaliar_art39=not (pescado and pescado["alternativas"]))
                # A07: benefício que o fornecedor não aplicou (indício não bloqueante; sem repetir o art. 39 já triado).
                t.alertas.extend(alertas_beneficio_nao_declarado(
                    nota, item, excluir_art39=any(codigo_de(a).startswith("ART39") for a in t.alertas)
                    or "premissa_art39" in t.dados, excluir_icms=bool(pescado and pescado["alternativas"])))
            if pescado:
                t.alertas.extend(alertas_icms_pescado(pescado))
            _consultar_cest(item, t, catalogo_cest, nota.emissao, semantica)
            _cest_errado_no_alerta_de_st(t)
            _cobertura(nota, item, t, estados, resultado)
            if pescado:
                dados["diagnostico_icms_pescado"] = pescado
                dados["cobertura"]["ICMS do pescado (enquadramento jurídico)"] = pescado["estado"]
            if destino_sp:
                _conferir_pmpf(nota, item, t)
            if motivos_rota := inconsistencias_rota_mg(nota, item):
                dados["cobertura"]["Coerência da rota fiscal"] = "inconclusivo"
                t.alertas.append("Rota fiscal inconclusiva: " + ". ".join(motivos_rota) + ".")
            if aliquota_mg := conferir_aliquota_interna_mg(nota, item):
                dados["conferencia_aliquota_interna_mg"] = aliquota_mg
                dados["cobertura"]["Alíquota interna de MG"] = aliquota_mg["estado"]
                if aliquota_mg["estado"] == "divergente":
                    t.alertas.append(
                        f"Alíquota interna de MG para {aliquota_mg['produto']} nacional: XML {aliquota_mg['pICMS']}%, "
                        "referência 12% (RICMS/MG, Anexo I, Parte 1, subitem 4.2). "
                        "Confirme o enquadramento e eventual regime especial."
                    )
            if aliquota_go := conferir_aliquota_interna_go(nota, item):
                dados["conferencia_aliquota_interna_go"] = aliquota_go
                dados["cobertura"]["Alíquota interna de GO"] = aliquota_go["estado"]
                t.alertas.extend(alertas_aliquota_interna_go(aliquota_go))
            _conferir_tributos_do_item(nota, item, t)
            _conferir_st_e_valores(nota, item, t, contexto)
            if destino_sp and (art3 := prova_art3(item)):
                dados["prova_art3"] = art3
            if (destino_sp and item.cbenef == "SP020390" and (art39 := prova_art39(item))
                    and not any(codigo_de(a).startswith("ART39") for a in t.alertas)):
                dados["prova_art39"] = art39
            if nota.uf_destinatario == "MG" and (item.cest or indica_st(item)):
                dados["cobertura"]["Incidência e responsabilidade pela ST em MG"] = "inconclusivo"
                dados["referencia_st_mg"] = FONTE_ST_MG
                if not indica_st(item):
                    t.alertas.append(
                        f"ICMS-ST em MG a confirmar: item com CEST {item.cest} sem indicação de retenção. "
                        "Confira descrição, NCM, CEST, âmbito de aplicação e responsabilidade pelo "
                        "recolhimento no Anexo VII do RICMS/MG, na data da operação."
                    )
            dados["provas"] = coletar_provas(dados)
            chave = chave_produto(item.gtin, nota.cnpj_emitente, item.codigo_produto)
            dados["chave_produto"] = chave
            if confirmacoes and chave in confirmacoes:
                dados["provas"] = aplicar_confirmacoes(dados["provas"], confirmacoes[chave])
                for p in dados["provas"]:
                    if p["grau"] == "refutado" and p["base"].startswith("rejeitado pelo"):
                        t.alertas.append(f"Enquadramento ({p['tema']}) rejeitado pelo contador para este produto: "
                                         f"{p['base']}. Corrija o cadastro ou a nota.")
            erros, alertas = t.erros, t.alertas
        # Atividade e CNAE descrevem o fornecedor, não o item: viram um único apontamento da nota.
        mensagens_contexto = set(contexto.avaliar())
        if mensagens_contexto.intersection(alertas):
            contexto_na_nota = True
            alertas = [alerta for alerta in alertas if alerta not in mensagens_contexto]
        resultado.erros.extend(f"Item {item.numero}: {erro}" for erro in erros)
        resultado.alertas.extend(f"Item {item.numero}: {alerta}" for alerta in alertas)

    if contexto_na_nota:
        resultado.alertas.extend(contexto.avaliar())
    sem_tabela = [i["numero"] for i in resultado.itens if (i.get("conferencia_pmpf") or {}).get("fora_recorte")]
    if sem_tabela:
        resultado.avisos_cobertura.append(
            f"PMPF/pauta: {len(sem_tabela)} item(ns) com base de ST por pauta ou preço tabelado sem linha na tabela "
            f"local (itens {', '.join(map(str, sem_tabela))}). A tabela local cobre só os itens 1.43 e 1.44 da "
            "Portaria SRE 27/2026; a vBCST declarada não foi comparada com a referência.")
    resultado.premissa_alimentacao_humana = destino_sp and not demonstracao
    resultado.status = "revisada"
    if not demonstracao:
        resultado.tolerancias = tolerancias.registrar()
        resultado.memoria_calculo = montar_memoria(resultado.itens, nota.totais, tolerancias)
    resultado.achados = [asdict(achado) for achado in montar_achados(
        resultado.erros, resultado.alertas, resultado.avisos_cobertura)]
    resultado.consolidacao = consolidar_achados(resultado.achados, resultado.itens)
    # Duas taxas (revisor_fiscal/prova.py): comprovado × presumido, e o que ainda pede conferência.
    com_alerta = {a.get("item") for a in resultado.achados
                  if a.get("item") is not None and a.get("bloqueante", True)
                  and a.get("severidade") in ("alerta", "cobertura", "erro")}
    resultado.provas_resumo = resumo_provas(resultado.itens, com_alerta)
    motor = analisador if analisador is not None else (AnalisadorSimulado() if demonstracao else None)
    if motor:
        resultado.parecer = motor.gerar(tuple(resultado.erros), tuple(resultado.alertas))
    return resultado


@dataclass
class _Trabalho:
    """Estado de um item durante a revisão: os achados se acumulam nas listas."""
    item: Item
    dados: dict[str, object]
    erros: list[str]
    alertas: list[str]
    beneficio: Beneficio | None


def _conferir_aritmetica(nota: Nota, item: Item, t: _Trabalho, tolerancias: Tolerancias = PADRAO) -> dict[str, object]:
    """Grupo ICMS, ICMS próprio, base, carga, CFOP, alíquota interestadual e passo final da ST."""
    erros_grupo = validar_grupo_icms(item)
    t.erros.extend(erros_grupo)
    if not erros_grupo:
        erros_campos, alertas_campos = conferir_campos_grupo_icms(item)
        t.erros.extend(erros_campos)
        t.alertas.extend(alertas_campos)
    reconhecido = item.grupo_icms in GRUPOS_CST or item.grupo_icms in GRUPOS_CSOSN
    if item.grupo_icms and not reconhecido:
        t.alertas.append(f"Grupo {item.grupo_icms} fora do catálogo de grupos ICMS. Conferir o leiaute vigente.")
    carga = carga_xml(item)
    if carga is not None:
        t.dados["carga_nominal_xml"] = format(carga, ".2f")
    evidencia = conferir_icms(item, nota.finalidade_nfe, tolerancias)
    t.dados["conferencia_icms"] = evidencia
    if evidencia["estado"] == "divergente":
        t.erros.append(f"ICMS destacado R$ {item.valor_icms}, calculado R$ {evidencia['calculado']}; diferença R$ {evidencia['diferenca']} (MOC N17-20).")
    elif evidencia["estado"] == "inconclusivo":
        t.alertas.append("ICMS em reais inconclusivo. " + evidencia["motivo"])
    erros_cfop_uf = validar_cfop_uf(item, nota.uf_emitente, nota.uf_destinatario, nota.tipo_operacao)
    t.erros.extend(erros_cfop_uf)
    t.alertas.extend(alertas_cfop_cst(item) + conferir_exclusao_st(nota, item) + conferir_produto(item, tolerancias))
    t.alertas.extend(conferir_aliquota_interna(item, nota.uf_emitente, nota.uf_destinatario))
    base_icms = t.dados["conferencia_base_icms"] = conferir_base_icms(item, nota.finalidade_nfe, nota.ind_final, tolerancias)
    carga_conf = conferir_carga(item, nota.ind_final, tolerancias)
    if carga_conf:
        t.dados["conferencia_carga"] = carga_conf
        t.dados["carga_efetiva_xml"] = carga_conf["carga_efetiva"]
    if carga_conf and carga_conf["estado"] == "predbc_invertido":
        # Um único achado explica a base e a carga: o pRedBC traz a base aplicada.
        t.alertas.append(
            f"pRedBC {item.reducao}% parece indicar a base aplicada, não a redução: vBC R$ {item.base_icms} "
            f"é {carga_conf['base_aplicada_percentual']}% da base integral R$ {carga_conf['base_integral']}. "
            f"Carga efetiva {carga_conf['carga_efetiva']}% (vICMS ÷ base integral); pelos percentuais "
            f"declarados seria {carga_conf['carga_nominal']}%. O destaque confere com vBC × pICMS; "
            f"o pRedBC coerente seria {carga_conf['predbc_esperado']}%. Compare a carga efetiva com o benefício declarado."
        )
    elif base_icms["estado"] == "divergente":
        ipi = ("Inclui vIPI (indFinal=1)." if "ipi_na_base" in base_icms
               else "Sem IPI na base (operação entre contribuintes).")
        t.alertas.append(f"vBC R$ {base_icms['vBC']} difere da base integral reduzida R$ {base_icms['calculado']} "
                       f"(diferença R$ {base_icms['diferenca']}, tolerância R$ {base_icms['tolerancia']}). "
                       f"{ipi} Desoneração fora do cálculo. Confira a composição da base.")
    elif base_icms["estado"] == "inconclusivo":
        t.alertas.append("Base do ICMS inconclusiva. " + base_icms["motivo"])
    interestadual = _conferir_interestadual(nota, item, t)
    icms_st = t.dados["conferencia_icms_st"] = conferir_icms_st(item, tolerancias)
    if icms_st["estado"] == "divergente":
        t.erros.append(f"ICMS-ST destacado R$ {item.icms_st}, calculado R$ {icms_st['calculado']}; "
                     f"diferença R$ {icms_st['diferenca']}. Conferido só o passo vBCST × pICMSST − ICMS próprio.")
    elif icms_st["estado"] == "inconclusivo":
        t.alertas.append("ICMS-ST inconclusivo. " + icms_st["motivo"])
    return {"erros_grupo": erros_grupo, "reconhecido": reconhecido, "evidencia": evidencia,
             "base_icms": base_icms, "carga_conf": carga_conf, "interestadual": interestadual,
             "icms_st": icms_st, "erros_cfop_uf": erros_cfop_uf}


def _triagem_beneficios(nota: Nota, item: Item, t: _Trabalho, regime_destinatario: Regime,
                        contexto: Contexto, resultado: "Resultado", *, avaliar_art39: bool = True) -> None:
    """Cesta básica (art. 3º) e art. 39: hipóteses, premissas declaradas e compatibilidade."""
    t.alertas = [alerta for alerta in t.alertas if codigo_de(alerta) not in {"NCM_FORMATO", "NCM_SEM_COBERTURA"}]
    if t.beneficio and item.cbenef == "SP020030":
        t.alertas.extend(conferir_cesta(nota, item, regime_destinatario, contexto))
    elif avaliar_art39 and (contexto.atividade in ("atacadista", "fabricante") or contexto.cnae.startswith("46")
                            or item.cbenef == "SP020390"):
        t.alertas.extend(conferir_art39(nota, item, regime_destinatario, contexto))
    # A premissa comercial vale para a nota. A evidência do art. 39 é por item.
    # Fonte: RICMS/SP, Anexo II, art. 39. A descrição legal exige conferência própria.
    hipotese = next((a for a in t.alertas if codigo_de(a) == "ART39_HIPOTESE"), None)
    if (hipotese and contexto.atividade == "atacadista" and nota.ind_final == "0"
            and regime_destinatario not in (Regime.A_CONFIRMAR, Regime.SIMPLES_NACIONAL, Regime.MEI)
            and not item.csosn and item.cst in {"00", "20"}):
        t.dados["premissa_art39"] = "Art. 39 considerado na triagem pela atividade atacadista declarada."
        t.alertas = [a for a in t.alertas if a != hipotese and a not in contexto.avaliar()]
        if not item.cbenef:
            t.alertas.append("Art. 39 presumido na triagem: XML sem cBenef. Verifique a divergência com o tratamento esperado antes da entrada.")
    coincidencia = next((a for a in t.alertas if codigo_de(a) == "ART39_CARGA_COINCIDE"), None)
    if coincidencia:
        t.alertas.remove(coincidencia)
        t.dados["comparacao_art39"] = coincidencia
        if (item.cbenef == "SP020390" and item.cst == "20" and not t.erros
                and t.beneficio and nota.ind_final == "0" and regime_destinatario != Regime.A_CONFIRMAR
                and contexto.atividade in {"atacadista", "fabricante"}):
            resultado.itens_art39_compativeis.append(item.numero)
            t.alertas = [a for a in t.alertas if codigo_de(a) != "ART39_HIPOTESE"
                       and a not in contexto.avaliar()]


def _juntar_por_codigo(rotulos: list[str]) -> list[str]:
    """'0301001 (Anexo IV, item 10.1)' e '0301001 (Anexo IV, item 34)' viram uma linha só com as duas edições."""
    grupos: dict[str, list[str]] = {}
    for rotulo in rotulos:
        codigo, _, resto = rotulo.partition(" ")
        detalhes = grupos.setdefault(codigo, [])
        if resto and resto.strip("()") not in detalhes:
            detalhes.append(resto.strip("()"))
    return [f"{codigo} ({'; '.join(d)})" if d else codigo for codigo, d in grupos.items()]


def _consultar_cest(item: Item, t: _Trabalho, catalogo_cest: CatalogoCEST | None, emissao: date | None,
                    semantica=None) -> None:
    """Referências do snapshot CEST e o apontamento único de CEST do item."""
    diagnostico = conferir_enquadramento_cest(item, catalogo_cest, emissao, semantica)
    t.dados["diagnostico_cest"] = diagnostico
    if catalogo_cest and len(item.ncm) == 8 and item.ncm.isascii() and item.ncm.isdecimal():
        registros = catalogo_cest.buscar(item.ncm, item.cest)
        correspondencias = list(dict.fromkeys(
            registro.rotulo
            for registro in registros if item.ncm.startswith(registro.prefixos)
        ))
        t.dados["referencias_cest"] = _juntar_por_codigo(correspondencias)
        t.alertas.extend(alertas_cest(item, registros, correspondencias, t.dados, diagnostico=diagnostico))


def _cobertura(nota: Nota, item: Item, t: _Trabalho, estados: dict[str, object], resultado: "Resultado") -> None:
    """Estado de cada regra aplicada ao item, usado no parecer e no painel."""
    erros_grupo, reconhecido, evidencia, base_icms, icms_st, interestadual, carga_conf, erros_cfop_uf = (
        estados[c] for c in ("erros_grupo", "reconhecido", "evidencia", "base_icms", "icms_st",
                             "interestadual", "carga_conf", "erros_cfop_uf"))
    t.dados["cobertura"] = {
        "Grupo e código ICMS": "divergente" if erros_grupo else "verificado" if reconhecido else "sem cobertura",
        "ICMS em reais": evidencia["estado"],
        "Base do ICMS": base_icms["estado"],
        "ICMS-ST": icms_st["estado"],
        **({"Alíquota interestadual": interestadual["estado"]} if interestadual else {}),
        **({"Carga efetiva × declarada": {"coerente": "verificado", "predbc_invertido": "divergente"}.get(
            carga_conf["estado"], carga_conf["estado"])} if carga_conf else {}),
        "Formato do CFOP": "divergente" if validar_cfop(item) else "verificado",
        "CFOP × operação": "divergente" if erros_cfop_uf else "verificado",
        "Correspondência cBenef na edição": _cobertura_cbenef(nota, item, t, resultado),
        "CEST": ("CEST do XML localizado" if item.cest and t.dados.get("referencias_cest") else
                 "referências candidatas" if t.dados.get("referencias_cest") else
                 "sem correspondência no recorte" if "referencias_cest" in t.dados else "consulta não realizada"),
    }


def _cobertura_cbenef(nota: Nota, item: Item, t: _Trabalho, resultado: "Resultado") -> str:
    """Descreve separadamente a checagem de cBenef paulista e sua aplicabilidade."""
    if nota.uf_emitente != "SP":
        return "fora do escopo paulista"
    if nota.uf_destinatario == "MG":
        if not item.cbenef:
            return "omissão não avaliada para entrada em MG"
        if not resultado.tabela_cbenef:
            return "edição indisponível"
        return ("aplicação na entrada em MG não conferida" if t.beneficio
                else "código não localizado na edição SP para uso interestadual")
    if nota.uf_destinatario != "SP":
        return "fora do escopo paulista"
    if not item.cbenef:
        return (f"ausente, exigido para o CST {item.cst}" if item.cst in CST_COM_CBENEF else
                f"não exigido para o CST {item.cst}" if item.cst else "sem código no item")
    if not resultado.tabela_cbenef:
        return "edição indisponível"
    return "localizado" if t.beneficio else "ausente na edição"


def _conferir_interestadual(nota: Nota, item: Item, t: _Trabalho) -> dict | None:
    """Operação vinda de outra UF: alíquota interestadual, MVA, não contribuinte, diferimento, FCI e ST.
    Devolve a conferência da alíquota interestadual (None quando não se aplica)."""
    interestadual = conferir_aliquota_interestadual(nota, item)
    if interestadual:
        t.dados["conferencia_aliquota_interestadual"] = interestadual
        if interestadual["estado"] == "divergente":
            t.alertas.append(
                f"Alíquota interestadual {item.aliquota}% com origem {item.origem}: para destino {nota.uf_destinatario} espera-se "
                f"{interestadual['esperada']}% (RSF 22/1989 e 13/2012). Confira a origem e a FCI.")
    rota_interestadual = (nota.uf_emitente, nota.uf_destinatario)
    if ((nota.uf_destinatario == "SP" and nota.uf_emitente not in ("SP", "", "EX")
         or rota_interestadual == ("SP", "MG"))
            and item.cfop.startswith("6") and item.origem in ORIGENS_FCI and not item.n_fci
            and not inconsistencias_rota_mg(nota, item)):
        t.alertas.append(
            f"FCI: item de origem {item.origem} em operação interestadual sem o número da FCI (nFCI). A origem 3, 5 "
            "ou 8 depende do conteúdo de importação apurado na FCI (Convênio ICMS 38/2013); peça o número ao fornecedor.")
    if nota.uf_destinatario != "SP":
        return interestadual
    if (nota.uf_emitente not in ("SP", "", "EX") and item.cfop.startswith("6") and item.icms_st
            and (leitura := mva_equivalentes(asdict(item)))):
        t.dados["conferencia_mva_interestadual"] = leitura
    if nota.uf_emitente not in ("SP", "", "EX") and (item.cfop in ("6107", "6108") or nota.ind_ie_destinatario == "9"):
        t.alertas.append(
            f"Operação interestadual tratada como venda a não contribuinte (CFOP {item.cfop}, indIEDest "
            f"{nota.ind_ie_destinatario or 'ausente'}): a loja é contribuinte. Confira a inscrição estadual no XML; "
            "o fornecedor pode ter aplicado a alíquota interna da origem e recolhido o diferencial (DIFAL) indevidamente.")
    if item.cst == "51" and item.cfop.startswith("6"):
        t.alertas.append("Diferimento (CST 51) em operação interestadual: o diferimento é instrumento da legislação "
                         "interna de cada UF. Confirme o CST com o fornecedor antes da entrada.")
    exclusao = (exclusao_vigente(item.cest, nota.emissao)
                if nota.uf_emitente != "SP" and nota.uf_destinatario == "SP" and item.cest else None)
    if exclusao and item.cfop.startswith("6") and not indica_st(item):
        # Produto fora da ST paulista na data: entrada sem ICMS-ST retido é o tratamento correto.
        t.dados["st_sp"] = {"estado": "excluido", "ato": exclusao["ato"], "inicio": exclusao["inicio"],
                            "fonte": exclusao["fonte"]}
    elif (nota.uf_emitente != "SP" and nota.uf_destinatario == "SP" and item.cest
            and item.cfop.startswith("6") and not indica_st(item)):
        acordo = classificar_acordo_st(item.cest, nota.uf_emitente, nota.emissao)
        t.dados["acordo_st"] = acordo
        iest = (f" O emitente informa IEST {nota.ie_st_emitente} (substituto tributário na UF de destino): "
                "pergunte por que este item veio sem ST retido." if nota.ie_st_emitente else "")
        if acordo["estado"] == "acordo":
            t.alertas.append(
                f"Item com CEST {item.cest} recebido de {nota.uf_emitente} sem ICMS-ST retido, embora {acordo['ato']} "
                "atribua a retenção ao remetente. " + ACAO_RETENCAO_OMITIDA + iest + f" {acordo['fonte']}")
        else:
            leitura = (f" Pela tabela de acordos (consulta {acordo['consultado_em']}), {nota.uf_emitente} não tem "
                       "convênio ou protocolo com SP para este item: se a mercadoria estiver na ST em SP, o "
                       "recolhimento cabe à loja na entrada (RICMS/SP, art. 426-A)."
                       if acordo["estado"] == "sem_acordo" else
                       f" O CEST está excluído expressamente do {acordo['ato']}: a retenção não cabia ao fornecedor. "
                       "Se a mercadoria estiver na ST em SP, o recolhimento cabe à loja na entrada (RICMS/SP, art. 426-A). "
                       + acordo["fonte"]
                       if acordo["estado"] == "excluido" else
                       f" {acordo['motivo']} Com convênio ou protocolo, a retenção cabia ao fornecedor: "
                       "peça a NF complementar. Sem acordo, a loja recolhe na entrada (RICMS/SP, art. 426-A).")
            t.alertas.append(
                f"Item com CEST {item.cest} recebido de {nota.uf_emitente} sem ICMS-ST retido. Confirme se a "
                "mercadoria está sujeita à ST em SP na data da entrada e, se estiver, quem recolhe o imposto."
                + leitura + iest)
    return interestadual


# Ação quando a retenção cabia ao fornecedor. A CC-e não corrige variáveis que determinam o valor do imposto
# (Convênio SINIEF s/nº de 1970, art. 7º, § 1º-A, I); a correção é a NF complementar do emitente. A responsabilidade
# da loja enquanto a complementar não vem depende da legislação de SP: confirmar o dispositivo com o contador.
ACAO_RETENCAO_OMITIDA = (
    "Peça ao fornecedor a NF complementar com o ICMS-ST (finalidade 2, referenciando esta NF-e); a carta de correção "
    "não corrige valor de imposto. Registre o pedido por escrito. Enquanto a complementar não vier, a loja pode "
    "responder pelo imposto: confirme com o contador se deve recolher na entrada.")

AVISO_CEST_ST = (" O NCM não coincide com o CEST informado no snapshot do Convênio ICMS 142/18: o indício de ST "
                 "pode vir de CEST errado do fornecedor; confira o CEST antes de concluir pela ST.")


def _cest_errado_no_alerta_de_st(t: _Trabalho) -> None:
    """Quando o CEST não corresponde ao NCM, o alerta de ST sem retenção avisa que o indício pode ser o CEST errado."""
    if not any(a.startswith("O NCM não coincide com as linhas do snapshot local") for a in t.alertas):
        return
    t.alertas[:] = [a + AVISO_CEST_ST if a.startswith("Item com CEST ") and "sem ICMS-ST retido" in a else a
                    for a in t.alertas]


def _cest_pela_pauta(item: Item, t: _Trabalho, pmpf: dict) -> None:
    """A linha da pauta que identificou o item (mesmo CEST, NCM, embalagem e marca) confirma o CEST declarado.

    Só quando a base conferiu e o catálogo do Convênio 142 não bastou (descrição legal nunca é igual à do XML).
    """
    diagnostico = t.dados.get("diagnostico_cest")
    if (pmpf.get("estado") != "verificado" or not pmpf.get("linha") or not diagnostico
            or diagnostico.get("estado") != "cobertura_insuficiente" or not item.cest):
        return
    diagnostico.update(estado="validado", esperado=item.cest, fonte=pmpf["fonte"],
                       dispositivo=f"{pmpf['ato']}, item {pmpf['linha']}",
                       resumo=f"CEST {item.cest} confirmado pela linha {pmpf['linha']} da {pmpf['ato']}, "
                              "que identifica o produto por CEST, embalagem, volume e marca.")


def _conferir_pmpf(nota: Nota, item: Item, t: _Trabalho) -> None:
    """Base do ICMS-ST pela tabela de PMPF (pauta)."""
    if pmpf := conferir_pmpf(nota, item):
        t.dados["conferencia_pmpf"] = pmpf
        _cest_pela_pauta(item, t, pmpf)
        # Sem linha da tabela local para o item: limite da revisão, registrado uma vez na nota.
        fora = bool(pmpf.get("fora_recorte"))
        t.dados["cobertura"]["Base ICMS-ST por PMPF"] = "fora do recorte" if fora else pmpf["estado"]
        if not fora and pmpf["estado"] == "divergente":
            t.alertas.append(
                f"PMPF: vBCST R$ {pmpf['base_xml']} difere da referência R$ {pmpf['base_referencia']} "
                f"({pmpf['ato']}, item {pmpf['linha']}). Confirme embalagem e aplicabilidade."
            )
        elif not fora and pmpf["estado"] == "inconclusivo":
            t.alertas.append("PMPF inconclusivo. " + pmpf["motivo"])
    if indicio := indicio_modalidade_st(nota, item):
        t.dados["conferencia_modalidade_st"] = indicio
        t.dados["cobertura"]["Modalidade da base ST (art. 2º, III)"] = indicio["estado"]
        if indicio["estado"] == "inconclusivo":
            t.alertas.append(
                f"Modalidade ST: valor da operação R$ {indicio['valor_operacao']} é {indicio['proporcao']}% da base ST "
                f"declarada R$ {indicio['referencia_implicita']} (modBCST {indicio['modBCST']}, {indicio['modalidade']}). "
                "Proporção igual ou acima de 90% indica conferir o IVA-ST pelo art. 2º, III, da Portaria SRE 27/2026; "
                "o preço oficial da linha não está na tabela local e a base declarada não o comprova.")
    if item.modalidade_base_st is not None and item.modalidade_base_st not in MODALIDADES_BCST:
        t.alertas.append(f"modBCST {item.modalidade_base_st} fora da tabela do leiaute (0 a 6; MOC 7.0, Anexo I, N18).")


def _conferir_tributos_do_item(nota: Nota, item: Item, t: _Trabalho) -> None:
    """GTIN, IPI, PIS/COFINS (cálculo e CST × NCM) e IBS/CBS."""
    t.alertas.extend(conferir_gtin(item.gtin, item.gtin_trib))
    if credito := conferir_credito_simples(item):
        t.dados["conferencia_credito_simples"] = credito
        t.dados["cobertura"]["Crédito do Simples (cálculo)"] = credito["estado"]
        t.alertas.extend(alertas_credito_simples(credito))
    if deson := conferir_desoneracao(item):
        t.dados["conferencia_desoneracao"] = deson
        t.dados["cobertura"]["ICMS desonerado (limites)"] = deson["estado"]
        t.alertas.extend(alertas_desoneracao(deson))
    if ipi := conferir_ipi(item):
        t.dados["conferencia_ipi"] = ipi
        t.dados["cobertura"]["IPI (cálculo)"] = ipi["estado"]
        t.alertas.extend(alertas_ipi(ipi))
    if contribuicoes := conferir_pis_cofins(item):
        t.dados["conferencia_pis_cofins"] = contribuicoes
        t.dados["cobertura"]["PIS/COFINS (cálculo)"] = contribuicoes["estado"]
        t.alertas.extend(alertas_pis_cofins(contribuicoes))
        if cst_ncm := conferir_cst_ncm(item, nota.emissao, nota.crt):
            contribuicoes["cst_ncm"] = cst_ncm
            t.dados["cobertura"]["PIS/COFINS (CST × NCM)"] = cst_ncm["estado"]
            t.alertas.extend(alertas_cst_ncm(item, cst_ncm))
    if ibscbs := conferir_ibscbs(item):
        t.dados["conferencia_ibscbs"] = ibscbs
        t.dados["cobertura"]["IBS/CBS (cálculo)"] = ibscbs["estado"]
        if ibscbs["estado"] == "divergente":
            t.alertas.append("IBS/CBS: valor destacado difere de base × alíquota: " + "; ".join(ibscbs["divergencias"])
                             + ". Valores informativos em 2026; confira com o fornecedor.")
    if enquadramento := conferir_enquadramento_ibscbs(item, nota.emissao):
        t.dados["enquadramento_ibscbs"] = enquadramento
        t.dados["cobertura"]["IBS/CBS (classificação e redução)"] = enquadramento["estado"]
        t.alertas.extend(alertas_enquadramento_ibscbs(enquadramento))
    t.alertas.extend(conferir_aliquota_ibscbs(item, nota.emissao, crt=nota.crt) + alertas_condicao_uso_ibscbs(item, nota))


def _conferir_st_e_valores(nota: Nota, item: Item, t: _Trabalho, contexto: Contexto) -> None:
    """Base por MVA, IVA de referência, diferimento e FCP."""
    if (nota.uf_destinatario == "SP" or (nota.uf_destinatario == "MG" and nota.uf_emitente in {"SP", "MG"})) \
            and (mva := conferir_base_mva(nota, item)):
        t.dados["conferencia_base_mva"] = mva
        t.dados["cobertura"]["Base ICMS-ST por MVA declarada"] = mva["estado"]
        local = " em MG" if nota.uf_destinatario == "MG" else ""
        if mva["estado"] == "divergente":
            t.alertas.append(f"Base ST por MVA{local} diverge: XML R$ {mva['vBCST']}, cálculo R$ {mva['calculado']}.")
        elif mva["estado"] == "inconclusivo":
            t.alertas.append(f"Base ST por MVA{local} inconclusiva. " + mva["motivo"])
        if nota.uf_destinatario == "SP" and item.ncm == "22021000":
            iva = t.dados["conferencia_iva"] = conferir_iva_refrigerante(nota, item, contexto.atividade)
            t.dados["cobertura"]["IVA-ST de referência"] = iva["estado"]
            if iva["estado"] == "divergente":
                t.alertas.append(f"IVA-ST declarado diverge: XML {iva['margem_xml']}%, "
                               f"referência {iva['margem_referencia']}%. Confirme a aplicabilidade da portaria.")
            elif iva["estado"] == "inconclusivo":
                t.alertas.append("IVA-ST de referência inconclusivo. " + iva["motivo"])
    if mva_go := conferir_st_mva_go(nota, item):
        t.dados["conferencia_st_mva_go"] = mva_go
        t.dados["cobertura"]["MVA-ST de referência em GO"] = mva_go["mva_estado"]
        t.dados["cobertura"]["Base ICMS-ST por MVA declarada em GO"] = mva_go["base_estado"]
        t.alertas.extend(alertas_st_mva_go(mva_go))
    if pmpf_go := conferir_pmpf_go(nota, item):
        t.dados["conferencia_pmpf_go"] = pmpf_go
        t.dados["cobertura"]["Base ICMS-ST por PMPF de GO"] = pmpf_go["estado"]
        t.alertas.extend(alertas_pmpf_go(pmpf_go))
    if st_simples := conferir_st_simples(item):
        t.dados["conferencia_st_simples"] = st_simples
        t.dados["cobertura"]["ICMS-ST do Simples (limites)"] = st_simples["estado"]
        if st_simples["estado"] == "divergente":
            t.alertas.append(f"ICMS-ST do Simples (CSOSN {item.csosn}): {st_simples['motivo']} Confirme com o fornecedor "
                             "o imposto próprio deduzido e o vICMSST.")
    if retido := conferir_st_retido(item):
        t.dados["conferencia_st_retido"] = retido
        t.dados["cobertura"]["ICMS-ST retido anteriormente"] = retido["estado"]
        t.alertas.extend(alertas_st_retido(retido))
    if item.diferimento:
        dif = t.dados["conferencia_diferimento"] = conferir_diferimento(item.diferimento, vbc=item.base_icms, aliquota=item.aliquota)
        t.dados["cobertura"]["Diferimento ICMS"] = dif["estado"]
        if dif.get("invalidos"):
            t.erros.append("Formato inválido no diferimento do ICMS: " + ", ".join(dif["invalidos"]))
        if dif.get("ausentes"):
            t.alertas.append("Diferimento do ICMS inconclusivo. Campos ausentes: " + ", ".join(dif["ausentes"]))
        if dif["estado"] == "divergente":
            t.alertas.append(f"Cálculo do diferimento do ICMS diverge: esperado vICMSDif={dif['vICMSDif_calculado']} e vICMS={dif['vICMS_calculado']}"
                             + (f" e vICMSOp={dif['vICMSOp_calculado']} (vBC × pICMS)" if "vICMSOp_calculado" in dif else "") + ".")
    if item.fcp:
        t.dados["conferencia_fcp"] = conferir_fcp(item.fcp, item.cst, item.base_icms)
        t.alertas.extend(alertas_percentual_fcp(item.fcp))
        for nome, evidencia_fcp in t.dados["conferencia_fcp"].items():
            estado = evidencia_fcp["estado"]
            t.dados["cobertura"][nome] = estado
            if evidencia_fcp.get("invalidos"):
                t.erros.append("Formato inválido no FCP: " + ", ".join(evidencia_fcp["invalidos"]))
            if estado == "divergente":
                t.alertas.append(f"Cálculo de {nome} diverge do XML: esperado {evidencia_fcp['calculado']}.")
            elif estado == "inconclusivo" and not evidencia_fcp.get("invalidos"):
                motivo = evidencia_fcp.get("motivo") or "Campos ausentes: " + ", ".join(evidencia_fcp["ausentes"])
                t.alertas.append(f"Cálculo de {nome} inconclusivo. {motivo}")


def _registrar_catalogos(resultado: "Resultado", catalogo_cest: CatalogoCEST | None, hoje: date) -> None:
    """Identifica mapa, snapshot CEST e janelas do recorte; as lacunas viram avisos de cobertura."""
    if resultado.uf_destinatario == "SP":
        resultado.avisos_cobertura.extend(avisos_janelas(hoje))
        resultado.mapa_art39 = {
            "versao": MAPA_ART39["versao"], "consultado_em": MAPA_ART39["consultado_em"],
            "fonte": MAPA_ART39["fonte"], "vigencia_legal_fim": MAPA_ART39["vigencia_legal_fim"],
            "pendente": MAPA_ART39["pendente"],
        }
    if catalogo_cest:
        idade = catalogo_cest.idade_dias(hoje)
        resultado.tabela_cest = {
            "fonte": catalogo_cest.fonte, "consulta": catalogo_cest.consulta,
            "snapshot_sha256": catalogo_cest.snapshot_sha256,
            "fonte_sha256": catalogo_cest.fonte_sha256,
            "registros_extraidos": sum(map(len, catalogo_cest.por_cest.values())),
            "registros_lidos": catalogo_cest.registros_lidos,
            "registros_fora_extracao": catalogo_cest.registros_fora_extracao,
            "registros_sem_vigencia": catalogo_cest.registros_sem_vigencia,
            "validade_dias": catalogo_cest.validade_dias,
            "idade_dias": idade,
            "vigencia_por_registro": catalogo_cest.vigencia_por_registro,
        }
        pendencias_snapshot = []
        if idade is None:
            pendencias_snapshot.append("data da consulta ausente ou inválida")
        elif idade < 0 or idade > catalogo_cest.validade_dias:
            pendencias_snapshot.append(
                f"snapshot com {idade} dias, limite configurado de {catalogo_cest.validade_dias} dias"
            )
        if not catalogo_cest.fonte_sha256:
            pendencias_snapshot.append("hash do conteúdo original da fonte não registrado")
        if catalogo_cest.registros_fora_extracao is None:
            pendencias_snapshot.append("quantidade de registros não extraídos não contabilizada")
        elif catalogo_cest.registros_fora_extracao:
            pendencias_snapshot.append(
                f"{catalogo_cest.registros_fora_extracao} registro(s) fora da extração normalizada"
            )
        if catalogo_cest.registros_sem_vigencia:
            pendencias_snapshot.append(
                f"{catalogo_cest.registros_sem_vigencia} registro(s) sem vigência individual no snapshot"
            )
        if pendencias_snapshot:
            resultado.avisos_cobertura.append("Snapshot CEST: " + "; ".join(pendencias_snapshot) + ".")
    else:
        resultado.avisos_cobertura.append(
            "Snapshot CEST ausente. Atualize com python -m revisor_fiscal.atualizar_cest."
        )
    resultado.avisos_cobertura.append(
        "O catálogo NCM × CEST é um recorte da publicação consolidada. Confira a descrição, "
        "o segmento, a vigência na emissão e a incidência de ST para a operação."
    )
