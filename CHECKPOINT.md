# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A: achados no JSON/histórico e painel com fonte/vigência; revisões legadas preservadas.
- Etapa B: snapshot CEST offline e atualização explícita; cobertura/vigência por registro; mapa art. 39 versionado; amostra isolada da revisão real.
- Etapa C1: fundamentos mecânicos no motor, IA somente interpretativa/documental, grupos de até dois e parcial mecânico em falha. Commit `24c1b32`.
- Etapa C2: memória por fornecedor com chave fiscal exata e SHA-256 da regra; sugestão com origem/data e confirmação manual. Commit `d51aaf7`.
- Etapa D1: XMLs sintéticos para os 12 CSTs, 10 CSOSNs e campos especiais. Commit `ad35553`.
- Etapa D2: teste de limites em 31/12/2026, 01/01/2027 e 01/06/2027; expiração gera aviso. Commit `6b43531`.
- Etapa D3: gabarito `gabarito-exemplo.json` com nove critérios por código/cobertura, vinculado ao hash do XML. Commit pendente.
- Histórico de commits anteriores: `ca42c40`, `2071869`, `8abc261`, `d88aeaa`, `2515d19`, `4d537f5`, `24c1b32`, `d51aaf7`, `ad35553`, `6b43531`.
- Testes etapa D: `pytest -v` 228 passed em 4.87s (Python 3.13.2). Exemplo README: `revisada`; homologação com 9 critérios e 0 divergências.

## Etapa em curso
- Etapa E1: dividir `revisar()` em pipeline de regras pequenas, preservando a saída do exemplo.

## Decisões
- Revisão não acessa CONFAZ; atualização por `python -m revisor_fiscal.atualizar_cest`.
- Vigências por registro que não existem estruturadas na fonte ficam nulas; não inferir datas.
- Mapa art. 39 é triagem, não prova enquadramento; validar com contador e revalidar antes de 2027.
- Memória sugere somente com chave exata e versão da regra idêntica; nunca aplica automaticamente.
- Fixture registra FCP/diferimento sem interpretar; aguarda fonte oficial.
- Nenhuma dependência de runtime adicionada.

## Pendências
- E1: decompor `revisar()` e provar equivalência da saída do exemplo.
- E2: FCP/diferimento/desoneração com fontes oficiais; grupos IBS/CBS/IS vigentes; limites do cálculo ST.
- Validar com contador simplificações tributárias ainda pendentes.

## Endurecimento
- Etapa 1 concluída: fontes oficiais consultadas em 29/11/2026; sem edição de 2027 confirmada. Avisos das janelas locais no resultado real. Snapshot CEST atualizado, 1.475 registros e 123 fora da extração; parte sem anexo identificado. 234 testes passaram; CLI revisada.
- Etapa 2 em curso: reproduzir Host inválido, proteger todas as rotas e verificar segurança no navegador.
- Pendentes: etapas 3 a 6 e escolha de licença.

- Etapa 2 concluída: Host/Origin centralizados, políticas HTTP, cache cadastral de 30 dias, logs sem URL, teste de chave e Chromium sem violação no exemplo. 241 testes passaram.
- Próxima etapa: conexões SQLite, retenção e duplicidade.

- Etapa 3 concluída: conexões SQLite com WAL, espera de 10 s e foreign_keys; retenção com modo de listagem, backup e exclusão transacional; duplicidade por chave com retorno da revisão existente. 244 testes passaram e CLI revisada.
- Etapa 4 em curso: consultar documentação oficial antes das validações de FCP, diferimento e demais campos.

- Etapa 4.1 concluída: leitura, evidência e códigos de FCP próprio, FCP-ST e FCP-ST retido. 249 testes passaram. Pendentes: diferimento CST 51 e demais campos da etapa 4; FCP diferido e incidência a validar com contador.

- Etapa 4.2 concluída: ICMS diferido CST 51 com evidência, classificação de divergência e distinção entre ausência e formato inválido. Próximo ponto: unidade tributável e GTIN.

## Parecer com alertas omitidos pela IA
Correção concluída. Cada alerta omitido aparece no relatório com o texto do motor e a decisão registrada ou a indicação de pendência. Item inteiro sem fundamento continua bloqueando o parecer. Testes locais aprovados. Pendente de validação com chamada real ao Gemini.

## Rodada de revisão com XMLs reais (30/11/2026)
- Branch `melhorias-motor-ui`. Cinco NF-e reais (Hortifruti 8973, Polico, Seara, Bravium/MG, Casas Bahia/RJ) usadas como referência; não versionadas. Fixture sintética `tests/fixtures/predbc_invertido.xml` reproduz os valores da 8973.
- Motor: carga efetiva e `PREDBC_INVERTIDO`; `avisos_cobertura`; CEST com regra única por item; vNF (W16); IPI na base com indFinal=1; alíquota interestadual × origem; ST na entrada; CST 60 com CFOP comum; parser com pedido, tpNF, natOp, idDest, indIEDest, infCpl e IBSCBS (informativo).
- Histórico: memória por campos fiscais do produto (política 3; memórias antigas deixam de casar); regras aritméticas fora da memória; perfis por CNPJ (`perfis_cnpj`).
- IA: `RespostaTruncada` divide o grupo.
- Painel: entrada por item (`entrada.py`), finalidade, perfis, limites da revisão, perguntas por código e novo visual.
- Alertas nas notas reais: 8973 de 27 para 11; Polico 13 → 7; Seara 11 → 7; interestaduais 6 → 3 e 2 (com regime informado, cai também o pendente do destinatário).
- Pendências: validar com contador o mapeamento de CFOP de entrada e crédito; hipóteses de recolhimento da ST na entrada em SP; exceções da RSF 13/2012; vNFTot da Reforma Tributária; XML da nota Ambev (pauta, FCP-ST e IBS/CBS) para teste.

## Rodada 2 — backlog com checkpoint
Regra: um item por ciclo; teste focado → `pytest -q` → commit → marcar aqui. Ao retomar, comece pelo primeiro `[ ]`.
- [x] R2.1 CEST: candidatos sem repetir o mesmo código (snapshot traz linhas duplicadas por anexo).
- [x] R2.2 Parecer: conclusão de CEST/cBenef sem fonte respeita a decisão registrada pelo revisor.
- [x] R2.3 Painel: aceitar `localhost:<porta>` além de 127.0.0.1; rotas GET ignoram query string.
- [x] R2.4 Teste de segurança: toda mensagem gerada nas fixtures tem código estável.
- [x] R2.5 Cesta: comparação de descrição sem acento/pontuação (CEBOLA, ALHO).
- [x] R2.6 Contexto do fornecedor: mensagens de atividade/CNAE uma vez por nota, não por item.
- [x] R2.7 Histórico: lista mostra NF, fornecedor e pendências, não só id/data/UF.
- [x] R3.1 Base legal de exemplo com os dispositivos já citados pelo motor (art. 3º e art. 39 do Anexo II, Conv. 142/18), com vigência de vigencias.json.
- [x] R3.2 Espelho de impressão inclui os limites da revisão.
- [x] R3.3 CLI real aceita --cnae e --atividade (mesmo contexto do painel).
- [x] R3.4 (maior) Decompor revisar() em etapas nomeadas, com saída idêntica nas fixtures.
- [x] R4.1 Nota Ambev recebida: virou tests/fixtures/st_pauta_ibscbs.xml (R6.3).
- [x] R4.2 web/painel.js dividido em web/js/{base,formulario,alertas,conclusao,itens,acoes}.js (scripts clássicos com defer, em ordem, escopo global compartilhado; migração para módulos ES fica para quando o estado global for encapsulado).
- [x] R4.3 Teste de regressão "golden" das fixtures (script de comparação em uso: gera 540 combinações).
- [ ] R4.4 Validar com contador: CFOP de entrada/crédito, ST na entrada em SP, exceções da RSF 13/2012.
- [~] R4.5 Desoneração: vNF segue indDeduzDeson dos itens (NT 2023.004). Pendente: cálculo de vICMSDeson (metodologia varia por UF; sem fórmula nacional única) e FCP diferido.
- [x] R5.1 Teto de saída da IA em 4.096 tokens (Gemini e Ollama; antes 2.048 e 900).
- [x] R5.2 Hipóteses do art. 39 que diferem só no inciso viram um grupo de decisão; o inciso aparece por item.
- [x] R6.1 PMPF fora da tabela local (NCM, marca/embalagem, data, UF) vira aviso de cobertura da nota, não alerta por item (Ambev: 6 alertas sem decisão possível).
- [x] R6.2 IBS/CBS: aritmética por item (vBC × pIBSUF/pIBSMun/pCBS) e soma contra IBSCBSTot; base não validada (regra de transição a confirmar).
- [x] R6.3 Fixture sintética da nota Ambev (CST 10, pauta, FCP-ST, IPI, IBS/CBS, pedido) e golden regravado.
- [x] R6.4 IBS/CBS com redução de alíquota (gRed/pAliqEfet): achado na nota Polico (cClassTrib 200014, redução de 100%) que gerava falso alerta.
- [x] R7.1 Memória de cálculo (revisor_fiscal/memoria_calculo.py): por item, cada conta com fórmula, valores do XML, resultado, diferença, tolerância e fonte; totais da nota (soma dos itens × ICMSTot e vNF).
- [x] R7.2 Painel: seção "Memória de cálculo" por item e da nota; espelho de impressão.

## Rodada 5 — solidez
- [x] R8.1 Suíte completa aprovada em Python 3.11 e 3.12 (446 testes), sem mudança de código.
- [x] R8.2 Robustez: XMLs mutados (valores vazios, negativos, texto, enormes, campos faltando) não derrubam a revisão; toda mensagem com código.
- [x] R8.3 Painel: entradas HTTP inválidas respondem 4xx, nunca 500 nem traceback.
- [x] R8.4 Casos semelhantes: filtros da revisão avaliados uma vez (tabela temporária), consultas repetidas por NCM/CFOP reaproveitadas e itens anteriores lidos uma vez por revisão. 80 itens: 1,05 s → 0,05 s com saída idêntica; 1.000 itens: minutos → 0,5 s. Teste de desempenho com limite de 15 s.
- [x] R8.5 CI (.github/workflows/testes.yml): pytest, exemplo do README e golden; Linux e Windows × Python 3.11 e 3.13 — 4 de 4 aprovados no primeiro push (Windows inclui os testes HTTP por loopback).

## Rodada 6
- [x] R9.1 Migração: banco gravado pela main (com a nota 8973 real, conferência e base legal) abriu na versão nova; histórico, reabertura no navegador, nova conferência, perfis e base legal com cbenef funcionam. Teste com dump SQL da versão antiga (tests/fixtures/banco_v1.sql).
- [x] R9.2 tests/test_navegador.py: fluxo real (revisão, entrada, memória, conferência, perfis, sugestão da memória, histórico, 390 px, sem erros JS nem requisições externas) com a CSP ativa; no CI em Linux.
- [x] R9.3 Estado do painel em `estadoPainel` (web/js/base.js): resultado, operação, nome, consultas e temporizador; nenhum `let` global restante.
- [x] R9.4 Cópia automática e verificada do banco antes de abrir com esquema novo (PRAGMA user_version = 2); não repete após migrado.
- [x] R10.1 Planilha CSV da entrada por item (Excel pt-BR, proteção contra fórmula), coberta pelo teste de navegador.

## Rodada 7 — parâmetros do parecer
- [x] R11.1 Parâmetros do parecer editáveis no painel (instruções do revisor, pesquisa web, domínios oficiais), gravados em parametros-parecer.json ao lado do banco; entram no prompt e no SHA-256 das premissas.
- [x] R11.2 Fundamentação geral do RICMS/SP (arts. 37–51, 52–56-C, 59–60, 261–267) na base legal, marcada como geral: não basta para concluir CEST/cBenef.
- [x] R11.3 Pesquisa web (Gemini + Google Search) para itens sem fonte específica; só domínios oficiais viram fonte citável, marcadas como "pesquisa web".
  Pendente em R11.3: validar a pesquisa com chamada real ao Gemini (testada só com respostas simuladas e redirecionamentos simulados).

## Rodada 8 — PIS e COFINS (branch pis-cofins, a partir da main f8b15b8 + R11 reaplicado)
- [x] R12.1 Parser lê os grupos PIS/COFINS do item (Aliq, Qtde, NT, Outr, ST).
- [x] R12.2 Conferência: valor = base × alíquota (ou quantidade × valor por unidade), NT sem valores, CST PIS = CST COFINS, soma × ICMSTot; composição da base informada (com ou sem exclusão do ICMS); memória de cálculo.
- [x] R12.3 Entrada: crédito de PIS/COFINS pela loja (regime, finalidade, CST), com estimativa para CST 01/03 em Lucro Real (base sem o ICMS, Lei 14.592/2023).
- [x] R12.4 Pendências documentadas: CST × NCM (monofásicos, alíquota zero) sem tabela; CST 02 (alíquotas diferenciadas) a confirmar com o contador; PIS/COFINS deixam de existir com a CBS (2027).
  Notas reais: Ambev (CST 02), Polico, Seara, Bravium, Casas Bahia e Hortifruti — todos os itens com PIS/COFINS conferidos, nenhum alerta novo.
- [x] R12.5 CST × NCM do PIS/COFINS com mapa versionado (Leis 10.147, 10.865, 10.925 e 13.097). Notas reais: 8 itens CST 06 amparados, nenhum alerta falso.

## Rodada 9 — GTIN, embalagem e custo por unidade (R13)
- [x] R13.1 GTIN com dígito GS1 (alerta `GTIN_INVALIDO`) e orientação do par cEAN/cEANTrib.
- [x] R13.2 Fator de embalagem: XML, descrição ou conteúdo × peso; conferência do conteúdo contra qTrib.
- [x] R13.3 Custo pela nota por embalagem e por unidade; linhas por item fora da chave de agrupamento da tabela; colunas no CSV.
  Notas reais: Seara com fator em 7 de 7 itens (18, 12, 12, 12, 12, 12, 16); Hortifruti 36/24/24; headphone com GTIN-14 no cEANTrib sinalizado.
- [ ] R13.4 Validar com o usuário se o custo deve abater créditos (ICMS e PIS/COFINS) para comparar com o custo do Bluesoft.

## Rodada 10 — IA propõe até 3 conclusões (R14)
- [x] R14.1 Transporte dos provedores separado da leitura (`_completar`), com reserva; parecer sem mudança de comportamento.
- [x] R14.2 `cenarios.py` + `POST /api/cenarios`: 1 a 3 cenários por grupo de alertas, fundamento restrito às opções da tela, validação de valores.
- [x] R14.3 Tela: botão por grupo, cartões por decisão, "Usar este cenário" pré-preenche o diálogo (sem gravar); sessão guarda as sugestões.
- [x] R14.4 Parecer: até 3 cenários por fundamento pendente, exibidos como hipóteses.
- [ ] R14.5 Testar com Gemini/FreeLLMAPI reais e medir qualidade dos cenários nas notas do usuário (sem chave neste ambiente).

## Rodada 11 — auditoria dos tributos e notas interestaduais (R15)
Auditoria nas notas reais: ICMS, base, carga, alíquota interestadual (MG/RJ → SP a 4%, origem 2), PIS/COFINS e IBS/CBS conferem; "fora do recorte" só em CST 40/60. Lacunas encontradas: IPI sem conferência e FCI não verificada.
- [x] R15.1 IPI: aritmética, grupo × CST, CST de saída; memória de cálculo e fundamento determinístico.
- [x] R15.2 FCI ausente em origem 3/5/8 interestadual.
- [x] R15.3 DIFAL com base dupla (art. 117) para uso e consumo e ativo vindos de outra UF.
- [x] R15.4 ICMS-ST na entrada (art. 426-A): VA, IC, CFOP 2.403 e GARE 063-2 para item com CEST sem retenção.
- [ ] R15.5 Tabela de alíquotas internas de SP por NCM e lista de mercadorias na ST (para calcular o 426-A e trocar os 18% presumidos).
- [x] R15.6 MVA nas interestaduais com ST retido: leitura como original e como ajustada (confere com a RC 26528/2022). IVA-ST de SP por segmento segue pendente.

## Rodada 12 — matriz de cenários (R16)
- [x] R16.1 `tools/matriz_cenarios.py`: 294 combinações (CST/CSOSN × interna/interestadual × finalidade × finNFe) + 13 CFOPs especiais; zero lacunas exigido em teste.
- [x] R16.2 Correções reveladas: crédito de ativo com ST, CST 51 sem destaque, CSOSN 900 sem vCredICMSSN, DIFAL para CST 40/41/50/51 e base reduzida, alerta de diferimento interestadual.
- [x] R16.3 CFOPs especiais: devolução, complementar, ajuste, entrega futura, venda à ordem, transferência (LC 204/2023), grupo 9; refNFe lido.
- [x] R16.4 Venda a não contribuinte (6107/6108, indIEDest 9) para a loja.
- [x] R16.5 (via tabela da loja, R17) Alíquota interna de SP por NCM: cesta básica por redução de base (Anexo II, art. 3º), § 7º do art. 54 (carga 13,3%) — precisa de validação do contador antes de virar tabela.
- [x] R16.6 (via tabela da loja, R17) Lista de mercadorias na ST em SP por CEST e IVA-ST por segmento.

## Rodada 13 — tabela fiscal da loja (R17)
- [x] R17.1 `tabela_loja.py`: CSV validado (tipo, chave, alíquotas, ST, IVA-ST, vigência), índice por chave, CEST com precedência, prefixo de NCM mais longo.
- [x] R17.2 Entrada: DIFAL com a alíquota da tabela; art. 426-A com IVA-ST ajustado (portarias CAT, RC 17337/2018) e CFOP 2.403; fora da ST suprime o 426-A; interna na ST sem retenção avisa.
- [x] R17.3 Painel (GET/POST /api/tabela-loja, tela em Parâmetros), CLI (`--tabela-loja`) e SHA-256 nas premissas do parecer.
- [ ] R17.4 Conteúdo da tabela é responsabilidade da empresa; validar com o contador antes do uso real.

## Rodada 14 — piloto: integração, testes de tela, organização e gabarito (R18)
- [x] R18.1 PRs #2 a #7 integradas na `main` (merge commit, em ordem); `CONTRIBUTING.md` com o fluxo sem PRs empilhadas. Branches antigas no GitHub aguardam exclusão manual (o ambiente bloqueou a exclusão remota).
- [x] R18.2 `test_navegador.py`: cenários da IA (rota interceptada; nada gravado sem confirmação) e tabela da loja (importar, usar na entrada, remover).
- [x] R18.3 Refatoração sem mudança de comportamento (golden igual): revisor em etapas `_conferir_interestadual`, `_conferir_pmpf`, `_conferir_tributos_do_item`; `orientar_entrada` em `_Contexto`, `_orientar_item`, `_impostos_na_entrada`; `_post` do painel em despacho + `_revisar_xml` (173 → 16 linhas). Corrigido o texto de limites que citava 18% mesmo com tabela da loja.
- [x] R18.4 Testes diretos de `diferimento.py` e `fichas.py`.
- [x] R18.5 `tools/gabarito.py` (gerar/avaliar) para a homologação com o contador.
- [ ] R18.6 Preencher o gabarito com o contador (20 a 30 notas reais) e medir a taxa de acerto.
- [ ] R18.7 Testar o parecer e os cenários com Gemini/FreeLLMAPI reais.
