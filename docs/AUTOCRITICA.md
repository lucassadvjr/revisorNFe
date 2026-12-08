# Autocrítica do Revisor Fiscal (02/12/2026, branch desenvolvimento 1bb4b35)

Revisão feita como analista fiscal sênior e engenheiro sênior, antes de espelhar o modelo Bluesoft
(produto → figura fiscal → regra fiscal + exceções). Cada ponto diz se foi **verificado** (executei ou li o código)
ou é **inferência**.

## 1. Fiscal

| # | Ponto | Situação |
|---|-------|----------|
| F1 | **DIFAL ausente.** Nenhuma ocorrência de DIFAL/ICMSUFDest no código ou nos testes. Nota de MG para SP, finalidade uso e consumo ou ativo: o painel indica CFOP 2.556/2.551 e "sem crédito", sem avisar que o diferencial de alíquota é devido pelo destinatário (EC 87/2015, LC 190/2022). | Verificado por execução. Maior lacuna fiscal na entrada. |
| F2 | **ST sem distinguir substituto de substituído.** `entrada.py` mapeia qualquer ST para o sufixo 403 (1.403/2.403). Não separa 5.401/5.403 (fornecedor substituto) de 5.405 (substituído, ST já retida). Não consegui confirmar nas fontes consultadas o uso exato de 1.404/1.405. | Mapeamento verificado no código; semântica oficial NÃO confirmada. Conferir na tabela de CFOP (Ajuste SINIEF) antes de usar no espelho. |
| F3 | **Vigências vencem em 31/12/2026.** art. 39, cesta, PMPF e IVA-ST terminam este mês. Em 01/01/2027 o motor passa a `VIGENCIA_VENCIDA` e suspende a conferência. | Verificado. É urgência, não backlog. |
| F4 | **Cobertura de produto parcial.** O recorte NCM×CEST e o catálogo de cBenef são snapshots; o aviso de ambiente existe, mas "sem alerta" não significa "NCM/CEST corretos". | Verificado (README e avisos de cobertura). |
| F5 | **Crédito do destinatário calculado só pelo XML.** Usa vICMS destacado e a finalidade informada. Não trata estorno/limitação quando o fornecedor usa base reduzida, nem ressarcimento de ST. | Inferência; levar ao contador. |
| F6 | **Naturezas fora do recorte.** Devolução, complemento, transferência, remessa e consignação só geram aviso de "confira a natureza". | Verificado em `entrada.py`. |
| F7 | **Autenticidade do XML não verificada.** Sem checagem de assinatura e sem consulta de autorização na SEFAZ; só presença/formato do protocolo. | Verificado (nenhuma ocorrência de Signature). |
| F8 | **Tolerâncias ajustáveis podem mascarar divergência.** Hoje ficam registradas no parecer e entram no SHA-256, mas não há limite superior de bom senso por perfil. | Verificado; risco de uso. |

## 2. Engenharia

| # | Ponto | Situação |
|---|-------|----------|
| E1 | **O contrato entre módulos é texto de mensagem.** Validadores devolvem strings; `regras.codigo_de` liga mensagem a código por regex, e o número do item vem de `"Item N: "` (`separar_item`, `lotes_parecer`). Reescrever uma mensagem sem atualizar a regex gera NAO_CLASSIFICADO. Os testes de códigos estáveis mitigam, mas o espelho Bluesoft precisa de achados estruturados (código, item, evidência, fonte, vigência). | Verificado. Principal obstáculo arquitetural. |
| E2 | **Golden é circular.** O gabarito é regenerado pela própria ferramenta (`tools/atualizar_golden.py`); detecta mudança, não prova correção. | Verificado. |
| E3 | **Todos os testes são sintéticos.** 1075 testes passam, mas nenhum XML real foi usado. | Verificado. |
| E4 | **Ambiente de teste diferente do de uso.** Os testes rodam aqui em Linux/Python 3.13; o projeto roda em Windows com 3.11+. Os 23 testes HTTP já falharam no seu ambiente por loopback (WinError 10013). Python 3.11 não foi testado. | Verificado pelos caches e pelo CHECKPOINT-UI. |
| E5 | **Resultado inteiro em JSON dentro do SQLite.** A fila consulta `json_extract` sobre as revisões a cada segundo (`fila_ia.despachar`). Com histórico grande tende a varrer a tabela inteira. | Inferência pela leitura do código; não medi. |
| E6 | **Módulos grandes.** `painel.py` 844 linhas, `Historico` 519 (revisões, memória, perfis, preferências, similaridade), `reviewer.py` 438. | Verificado. |
| E7 | **Sem CI, tipagem nem LICENSE** (Etapa 7 do prompt de melhorias). | Verificado. |
| E8 | **Front testado só em Chromium**; sem leitor de tela; página mobile com ~20 mil px. | Verificado. |
| E9 | **`reaproveitamento-fiscal` segue sem merge**, com UI paralela de cartões de sugestão. | Verificado. |

## 3. O que falta para o espelho Bluesoft

Hoje o único "cadastro" persistente é o **log de decisões** (CNPJ + NCM + CFOP + CST + CSOSN + cBenef + assinatura).
Não existe produto canônico, figura fiscal, regra fiscal com vigência nem exceção.

Entidades propostas (a confirmar contra o ERP):
- **Produto**: código interno, cProd/GTIN, descrição, NCM, CEST, fornecedor(es).
- **Figura fiscal**: agrupador que reúne tratamento tributário de entrada e saída.
- **Regra fiscal**: condições (UF origem/destino, regime, finalidade, operação) → CFOP de entrada, CST, alíquota, base, crédito, vigência.
- **Exceção**: sobrepõe a regra por NCM, produto, fornecedor, UF ou vigência.

**Não conheço os nomes de campo, telas nem a precedência de exceções do Bluesoft.** Espelhar sem ver isso
seria inventar. Preciso de amostra real: exportação/planilha ou prints de uma figura fiscal, de uma regra e de
uma exceção, e de como o ERP escolhe qual aplicar.

## 4. Ordem proposta

1. Achados estruturados (E1), sem mudar mensagens: base para tudo.
2. DIFAL como ponto de conferência na entrada (F1) e ST substituto/substituído, depois de confirmar a tabela de CFOP (F2).
3. Política de vigência para 2027 (F3) com o contador, antes de 31/12.
4. Espelho em modo leitura: importar figuras/regras/exceções do Bluesoft, comparar com o que o XML e o motor indicam, e orientar "cadastrar/ajustar figura X".
5. Pilotar com 20–30 XMLs reais (E3) e rodar no Windows com Python 3.11 (E4).
