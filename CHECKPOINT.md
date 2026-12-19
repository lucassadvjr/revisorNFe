# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Persistência: teste de recuperação do backup da retenção pelo comando documentado, incluindo decisão, resposta, perfil por CNPJ e recusa de sobrescrita.
- Acesso ao painel: permissões do operador e da manutenção do SQLite documentadas, com regressão para consultas e alterações no Render.
- Testes de navegador: um processo Chromium por módulo, com contextos descartados por cenário. Medição local dos 11 fluxos: 32,95 s antes e 18,97 s depois.
- Fixture fiscal canônica SP → MG compartilhada pelos testes da CLI, API, histórico e Chromium e incluída no retrato do motor.
- Frontend: documentados os limites do JavaScript nativo e os gatilhos de reavaliação. O Chromium verifica foco, rota ativa e preservação da revisão ao voltar pelo navegador.
- Auditoria do parecer: recuperação de processo interrompido ou sem progresso registra evento correlacionado após gravar o novo estado da fila.
- API do histórico: consulta e ações compartilham a validação do identificador. Os testes HTTP cobrem entradas inválidas e preservam as respostas de erro públicas.
- Retenção: teste com relógio fixo verifica o corte UTC estrito pela data de gravação e a equivalência entre prévia e exclusão.
- Pesquisa oficial do Gemini: usa a URL dos metadados de busca e valida o destino final, com regressão para redirecionamentos e títulos sem URL.
- Busca do Gemini: fallback sem Google Search no HTTP 429, com motivo visível e conferência humana antes de solicitar novo parecer.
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
- [~] R15.5 Tabela de alíquotas internas de SP por NCM e lista de mercadorias na ST (para calcular o 426-A e trocar os 18% presumidos). Parcial (15/12/2026): `aliquotas-internas-sp.json` (107 códigos dos arts. 53 a 55-A, gerado de `corpus/ricms-sp/livro_I.txt` por `python -m revisor_fiscal.aliquotas_sp`) gera aviso no DIFAL calculado com 18% presumidos; o cálculo não muda. Pendente: validar os incisos e suas condições com o contador e só então usar como alíquota.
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
## Branch feature/tolerancias-no-motor
- [x] T1 Módulo `revisor_fiscal/tolerancias.py` (reaproveitado da branch `tolerancias-fiscais`, padrão de carga 0,02 p.p. como no motor), funções de integridade e ICMS recebem `tolerancias` (padrão idêntico ao anterior; golden inalterado), `revisar(..., tolerancias=)`, `Resultado.tolerancias`, memória de cálculo da nota e `--tolerancias-json` no CLI. 1.051 testes.
- [x] T2 Preferência em `preferencias` (esquema 3, com cópia de segurança antes de migrar), rotas GET/POST `/api/configuracao-tolerancias`, `--tolerancias-json` fixa as tolerâncias e deixa a tela somente leitura; preferência ilegível volta ao padrão.
- [x] T3 Seção "Tolerâncias de arredondamento" (web/js/tolerancias.js): 5 campos com padrão e máximo, salvar, restaurar, aviso do contador; a revisão mostra os limites personalizados em "Limites desta revisão" e no espelho de impressão. Verificado no Chromium em 1366 e 390 px, sem erros de JS (o 400 do log é a tentativa inválida do roteiro).
- [x] Limite visível ao lado de cada diferença: coluna "Diferença" da memória de cálculo e linha de ICMS do item ("limite aceito R$ 0,02"). Verificado: o mesmo XML (vICMS com R$ 0,02 a mais) diverge no padrão e confere com limite de R$ 0,02.
- Observação do ambiente: a consulta cadastral automática do CNPJ responde 502 sem rede; não afeta a revisão.
- [x] T4 `parametros_do_parecer` (lotes_parecer.py): o texto das premissas inclui "Tolerâncias desta revisão" e o SHA-256 passa a identificar o conjunto (mesma nota com margens diferentes gera hashes diferentes); a IA recebe `tolerancias` e `premissa_tolerancias` no contexto (só quando a revisão as registrou), o que também invalida grupos de parecer já gerados com outra margem. O SHA-256 de pareceres anteriores não é comparável com o novo.
- Fora do escopo configurável (centavo fixo): FCP, diferimento, IBS/CBS, PMPF, `TOLERANCIA_INVERSAO` (0,05 p.p., heurística do pRedBC invertido).
## Reaproveitamento de análises: avaliação da branch `reaproveitamento-fiscal` (02/12/2026)
- Verificado de ponta a ponta (painel real, XMLs sintéticos do mesmo fornecedor): decisão "correto" no item 1 da revisão #1 gerou sugestão no mesmo produto da revisão #2 e #3 ("Mesmo produto deste fornecedor... revisão #1"), sem sugestão para outro produto com o mesmo código de achado. A chave atual de `memorias_decisoes` (CNPJ, NCM, CFOP, CST, CSOSN, cBenef, código do achado, versão da regra) cobre o caso principal; a sugestão exige confirmação do usuário.
- A `reaproveitamento-fiscal` nasceu de uma base antiga (o diff contra a `main` apaga `pmpf.py`, retenção e o aviso de duplicidade); **não fazer merge** dela. Portar por peças, só o que acrescentar valor medido.
- `MemoriaParecer` (texto de parecer reaproveitado): **não portar por ora.** A assinatura inclui valores e numeração dos itens, o que reduz a chance de acerto entre notas diferentes a quase zero; só ajuda a regerar a mesma nota. Além disso, `item, = dados["itens"]` quebra em grupos com 2 itens (o limite atual é 2) e a tabela usa `sqlite3.connect` sem `PRAGMA foreign_keys` (o CASCADE não vale) e fica fora da retenção.
- Pendentes que ainda valem o porte, nesta ordem: (1) impressão de produto (cProd do fornecedor/GTIN válido) para achar o mesmo produto mesmo com NCM corrigido; (2) FTS5 na descrição e vetores float32, só se o benchmark com histórico grande mostrar ganho sobre os 0,5 s atuais; (3) cartões de comparação e filtros da interface, adaptados aos arquivos de `web/js`.
- Observações da tela: a lista de CEST candidatos é longa e traz "Anexo não identificado" em vários registros; vale revisar a qualidade do snapshot e resumir a lista na tela.

## Branch feature/cest-anexo-derivado
- [x] 425 dos 1.475 registros do `cest-confaz.json` vinham com anexo "não identificado". `CatalogoCEST` agora deriva o anexo pelo segmento do CEST (dois primeiros dígitos) quando o mapa é unívoco no próprio snapshot (1:1 em todos os 1.050 registros identificados); a referência sai como "Anexo XVII, derivado do segmento". O arquivo e o hash do snapshot não mudam. Segmento ambíguo ou sem anexo conhecido continua "não identificado". Limite: é inferência estrutural, não leitura do anexo oficial; refazer a extração com o anexo na origem segue desejável.
- [x] Item na tela: quatro candidatos de CEST à vista e "+N candidatos" recolhido.

## Auditoria do front (acessibilidade)
- Corrigido: rolagem horizontal a 320 px na configuração de IA; rótulos acessíveis distintos em "Conferir/Reabrir", "Pesquisar base legal" e "Ver as contas deste item"; alvos mínimos de 24 px em resumos e links isolados; contraste do botão dentro do aviso de erro no tema escuro.
- Não corrigido: links dentro de frases (17 px, exceção do WCAG 2.2 para links em linha); nomes repetidos dos resumos de memória de cálculo por item; página mobile longa (~20 mil px); leitor de tela real não testado.

## Branch feature/impressao-produto
- Casos semelhantes do histórico indicam `mesmo_produto` ("GTIN" ou "código do fornecedor") e sobem na ordenação, mesmo com descrição diferente; o painel mostra "Mesmo produto (…)". GTIN vale entre fornecedores (8/12/13/14 dígitos, não zerado); cProd só vale no mesmo CNPJ emitente.
- A memória de decisões já incluía `codigo_produto` e `gtin` na assinatura (`versao_regra`), então a sugestão de decisão continua restrita ao mesmo produto. Nada mudou ali.
- Limite: GTIN reaproveitado ou cProd reciclado parece o mesmo produto; por isso a sugestão segue exigindo confirmação.
- Não verificado: XML real; o campo novo no navegador (só `node --check`).

## Branch feature/espelho-bluesoft (fatia 1, somente leitura)
- Modelo observado nas telas do Bluesoft: produto → figura fiscal → várias regras (CFOP de entrada, UF origem/destino, ramo do fornecedor, ramo da loja, regime, vigência → CST/CSOSN). O ERP avisa que as regras valem, por ora, só para a entrada.
- `revisor_fiscal/espelho_bluesoft.py`: importa o texto copiado da grade, lista as regras que casam com a operação e compara o CST/CSOSN esperado com o do XML (compatível / divergente / ambíguo / sem regra). Não escolhe entre regras que casam ao mesmo tempo e não escreve no ERP.
- Ainda NÃO ligado ao painel nem a `entrada.py`. Premissas pendentes listadas no módulo (regime = do fornecedor; coluna "Não" sem significado conhecido; precedência e fim de vigência).

### Espelho Bluesoft: grade completa (fatia 1b)
- Colunas da grade confirmadas pelos prints: Código, Tipo de Regra, CFOP, UF Origem/Destino, Ramo do Fornecedor, Ramo da Loja, Regime Tributário (aceita mais de um, ex. "Regime Normal, Simples"), Operação Fiscal, Tipo de Operação, Destinação, Fornecedor/Cliente, ICMS (CST/CSOSN), Básica, Vigência Inicial/Final, Status, Ativa.
- A coluna "Não" do texto antigo é **Básica**. Vigente ≠ Ativa: há regras vigentes e inativas (ex.: 13135, 17755, 12640).
- `importar_grade` lê a grade copiada com cabeçalho (tabulação); ignora regras inativas, não aprovadas e fora da vigência; regras com restrição por operação, destinação ou fornecedor ficam em `dependentes` até o critério ser informado. O texto legado de 9 linhas continua aceito, mas avisa que Status/Ativa são desconhecidos.
- Removida a heurística "vigência mais recente vence": agora o módulo expõe a ambiguidade em vez de escolher.
- Falta: ligar ao painel/entrada.py; vocabulário de Destinação/Operação Fiscal; precedência real do ERP; regras por NCM (aba "NCM Entrada") e pauta.
- HTML da grade recebido (02/12): o Bluesoft usa AngularJS ui-grid **virtualizado**; o DOM só tinha 19 das 86 linhas e 11 das 18 colunas (sem Código, Tipo de Regra, CFOP, UF Origem). Por isso não serve de importação. Também revelou: ICMS em formatos "041 - SN 400 - Não Trib." e "000 - CSOSN 102 - ICMS 4,00%" (agora lidos, com alíquota), regras de **Venda** com Operação Fiscal "Venda Frente de Caixa PDV" e Destinação "Consumidor" (ignoradas: só entrada), linhas com Ativa = Não mostram "Visualizar/Clonar".
- **Dados reais recebidos (02/12): 86 regras da figura "IST CST 40", JSON interno da grade.** 53 de entrada (36 ativas) e 33 de saída; 55 ativas no total; todas Aprovadas. A chave composta da regra (`chave`) não inclui a vigência: 14 chaves repetem, como versões (a antiga inativa, a nova ativa), e há inativas com vigência POSTERIOR à ativa (ex.: 17755 em 15/07 inativa, 17757 em 01/01 ativa), o que confirma que "vigência mais recente vence" estaria errado. 5 chaves têm duas ativas e 2 não têm nenhuma ativa (ver pendências).
- **Exceções existem como regras por fornecedor** (`pessoasKeys`, chaves internas do ERP, 10 regras). Exemplos: fornecedor 6140 → CSOSN 102 alíquota zero; 2018, 2879 e 3728 → "020 - 18% Red. 61.11%" (carga de 7%) ou "Red. 33.3297% - 18.0%" (carga de 12%). Os campos de cálculo (alíquota interna, IVA-ST, base, pauta, ICMS antecipado) estão todos zerados nesta figura; outras figuras devem usá-los.
- `importar_json` lê esse formato; a exceção por fornecedor prevalece sobre a regra geral de mesmas condições (premissa registrada nas pendências do resultado).
- Os dados reais NÃO foram versionados (repositório público): os testes usam dados sintéticos. Falta mapear chave de fornecedor do ERP → CNPJ.
- **Relatório de Figura Fiscal (PDF, 1545 páginas)** recebido em 02/12: na verdade é a "Classificação Fiscal" dos produtos ativos de SP (Código Interno, Produto, GTIN, NCM, EX, CEST, descrição do NCM), **sem coluna de figura**. ~17,9 mil produtos, ~1,1 mil NCMs. Achados: (a) o campo GTIN guarda códigos internos (ex.: 2000001005149, 375658), então `gtin_valido` agora exige dígito verificador e rejeita faixas 02x/2xx; (b) ~2,5 mil produtos (14%) têm NCM 6904.10.00 "tijolos de cerâmica" mesmo sendo câmeras, buchas etc.: provável NCM genérico no cadastro, a confirmar com o fiscal. Dados do relatório não versionados (repositório público).
- Nomes das figuras vistos no dropdown seguem um padrão: "IST CST 40", "TB 12% CST 00", "ST MVA 64,95% CST 10 RED 00,00% [PIS COFINS 10%]": a figura é um tratamento reutilizável (MVA, CST, redução no nome). Gramática ainda não fechada.
- `revisor_fiscal/catalogo_erp.py`: lê o texto do relatório de produtos do ERP (`pdftotext -layout`), indexa por GTIN válido e compara NCM/CEST do XML com o cadastro. No relatório real: 20.936 produtos, 11.381 (54%) com GTIN válido e únicos, só o NCM 6904.1000 passa de 10% do cadastro (12,2%). Ainda não ligado ao painel; falta persistir o catálogo (SQLite) e importar por tela. `gtin_valido` foi movido para `revisor_fiscal/gtin.py`.
- **Lista completa das figuras (161, 02/12/2026)** lida por `revisor_fiscal/figuras_bluesoft.py`: 127 ST por MVA, 21 tributadas (TB/TRIB), 4 ST por pauta, 3 isentas, 2 uso e consumo, 2 ativo imobilizado, 1 diferida, 1 fora do padrão. `ler_nome` extrai CST, MVA, redução, carga, PC 10%, variante de compra; `figuras_compativeis` acha a figura pelo CST e MVA do XML (e diz se a redução bate com pRedBC ou pRedBCST) e sugere o nome de uma figura nova. Nomes incoerentes na base: ST PAUTA 18% CST 70 com descrição CST 10 (SORVETES); "RED 00,00%%"; uma figura com dois CSTs e duas reduções (ST MVA 41,82%). Premissas pendentes: o que "RED" referencia no XML e o que é "PC 10%". A lista de nomes não foi versionada.
- Resposta do usuário (02/12): pRedBC é redução da base própria (não necessariamente de produto ST); pRedBCST é a dos produtos ST. `figuras_compativeis` agora compara a RED da figura ST primeiro com pRedBCST; coincidir só com pRedBC gera o estado `reducao_so_na_base_propria` (confirmar com o analista). Segue em aberto o significado do 10% de "PC 10%" / "PIS COFINS 10%".

## Espelho Bluesoft no painel (fatia 2)

- Novo: `referencias_erp.py` (importa e guarda figuras, regras por figura e catálogo no mesmo SQLite; `VERSAO_ESQUEMA=4`), rotas `POST /api/bluesoft/importar` e `GET /api/bluesoft/referencias`, `espelho_erp.montar_bloco` e `web/js/bluesoft.js` (painel "Referências do Bluesoft" e bloco "No Bluesoft" por item, dentro de "Entrada no Bluesoft").
- O bloco `bluesoft` é calculado a cada consulta com as referências atuais e **não é gravado** na revisão (`historico._sem_derivados`). Sem referências importadas, nada aparece.
- `figuras_compativeis` cobre também CST 00/20 (alíquota; alíquota cheia + redução) e 40/41/50 (figuras isentas). A figura é só sugerida: o vínculo real do produto continua sendo o do ERP.
- Regra esperada: com o ramo da loja não informado, o resultado é `ambiguo` em vez de escolher uma regra.
- Verificado: `pytest -v` (1117 aprovados), JSON do exemplo do README (`revisada`, 2 itens), `node --check`, e fluxo real com servidor loopback: importar figuras → revisar `exemplo.xml` → bloco presente na resposta e no GET, ausente do JSON gravado.
- Não verificado: tela no navegador (só `node --check`), importação de dados reais do ERP (JSON de 86 regras, PDF do cadastro; o PDF precisa virar texto/TSV na máquina do analista), Windows/Python 3.11, precedência entre regras ativas conflitantes no ERP, significado de "PC 10%", chave do fornecedor → CNPJ.
- Ramo da loja (Varejo/Atacado/Distribuidor) é guardado com as referências e passado a `regras_aplicaveis`. Com os dados reais (IST CST 40, CFOP 1.102, fornecedor normal/atacado, SP→SP): sem ramo = ambíguo (3 regras); Varejo → 748 "040 - Isento"; Distribuidor → 13005 "040 - Isento"; Atacado → 10044 "090 - Outras". Seletor de arquivo na importação.

## Diagnóstico do cadastro do Bluesoft (fatia 3)

- `tools/extrair_catalogo_relatorio.py` converte o PDF do relatório em TSV (Código, Produto, GTIN, NCM, CEST) por coordenadas (`pdftotext -bbox`): 20.952 produtos (a leitura por texto perdia 16 e 2.293 GTINs). O importador do painel aceita a coluna Produto; a tabela `catalogo_erp` ganhou `nome` (migração por `ALTER TABLE`).
- `diagnostico_ncm.py` (puro): NCM concentrado (≥10%) lista todos os seus produtos; sugestão por palavras do nome que quase sempre usam o mesmo NCM em outros produtos (apoio ≥5, pureza ≥70%, duas palavras fora do NCM padrão); divergência por capítulo/posição/subitem; GTIN inválido e repetido. Rotas `GET /api/bluesoft/diagnostico-ncm` (JSON) e `?formato=csv`.
- Dados reais: 2.640 para revisar, 2.565 no NCM 69041000, 422 com capítulo diferente do sugerido, 8.229 sem GTIN válido, 0 GTIN repetido.
- Precisão: amostra manual de 25 suspeitos de capítulo diferente deu cerca de 60% de acerto no apontamento. Marcas confundem a sugestão (Dolce Gusto/Nescafé, NCM de café correto, sugerido como chocolate). É lista de revisão, não correção.
- Não verificado: leitor de tela, outros navegadores, classificação contra a TIPI oficial.

### Diagnóstico de CEST e evidência oficial (fatia 3b)

- `diagnostico_cest.py` confere o cadastro contra `cest-confaz.json` (Convênio ICMS 142/18): produtos sem CEST cujo NCM consta no Convênio, CEST incompatível com o NCM (mostrando o NCM que o Convênio associa ao CEST) e CEST ausente do recorte. Rotas `GET /api/bluesoft/diagnostico-cest` (+`?formato=csv`). `RegistroCEST` ganhou `descricao`.
- No diagnóstico de NCM, produtos do NCM padrão que têm CEST conhecido recebem NCM sugerido pelo CEST (fonte oficial, confiança "pelo CEST"), antes da sugestão por nome.
- Dados reais: 6.588 produtos sem CEST em 306 NCMs, 907 com CEST incompatível com o NCM, 294 com CEST fora do recorte; 511 dos 2.565 do NCM 69041000 têm CEST conhecido.
- Limites: o snapshot não tem vigência por registro e a obrigatoriedade do CEST depende da descrição no anexo; "sem CEST" é triagem e tem muito falso positivo (ex.: NCM 19059090 casa com CEST de pão, mas o produto pode ser outro).

### Rascunho de cadastro para produto não localizado (fatia 3c)

- No bloco "No Bluesoft", item com GTIN ausente/inválido ou fora do cadastro ganha `cadastro_sugerido`: nome, GTIN (só se válido), NCM, CEST, unidade e código do fornecedor do XML, figuras sugeridas, CEST possíveis do Convênio 142/18 quando o XML não traz CEST, produtos parecidos por nome (`CatalogoERP.parecidos`, cosseno de termos, mínimo 0,5) e avisos (NCM concentrado, CEST incompatível, GTIN inválido).
- É rascunho de conferência: os dados são do fornecedor e a figura é só sugerida; nada é gravado no ERP nem no histórico.
- Verificado com o cadastro real importado pela tela: o item 1 do `exemplo.xml` mostrou "Já existe parecido (58%)": LINGUICA SUINA SEARA KG, e o item 2 listou os CEST possíveis. Não verificado: qualidade dos parecidos em XMLs reais (nome do XML costuma ser mais longo que o do ERP), leitor de tela.

## Validação com 4 NF-e reais (03/12/2026)

- Fixtures anonimizadas em `tests/fixtures/nfe_reais_anonimizadas/` (gerador `tools/anonimizar_xml.py`: CNPJ/chave válidos fictícios, sem assinatura, transportadora, responsável técnico nem infCpl). Teste de regressão `tests/test_nfes_reais_anonimizadas.py`; golden regravado (só inserções).
- Achados e correções:
  1. XML com `&` sem escape em `xProd` (Aurora) era rejeitado. Agora é lido, corrigido só na leitura, com alerta `XML_CORRIGIDO` (assinatura do original não confere). Outros defeitos continuam rejeitando.
  2. Emitente de MG com IEST (substituto em SP) e itens com CEST sem ST: o alerta de ST agora cita a IEST (`Nota.ie_st_emitente`).
  3. Figura sugerida para CST 00 interestadual (CFOP 6/7) não compara a alíquota (4%) com o nome da figura: estado `depende_da_regra`, porque a alíquota vem da regra por UF de origem.
  4. Divergência de NCM/CEST entre XML e cadastro mostra qual par combina no Convênio 142/18 (`evidencia_cest`), com a descrição do anexo. Caso real: BISC WAFFLE — ERP 19053100/1705300, XML 19053200/1705800 "Waffles e wafers".
  5. "PC 10%" nas figuras é "PIS COFINS 10%" (confirmado pelo nome completo da figura); o significado do 10% continua por confirmar.
- Fora do alcance atual: ST em SP para os CEST 21.xxx (eletroeletrônicos) em SP→SP e `modBC=0` em CST 00 não geram alerta; precisam de decisão fiscal.

### Memória das decisões do cadastro e busca de parecidos indexada (fatia 3d)

- O fiscal pode marcar "Manter: está correto" num apontamento de NCM, de CEST incompatível ou de NCM sem CEST. A decisão é gravada (`decisoes_cadastro`) para o valor decidido: se o NCM/CEST do produto mudar numa nova importação, o apontamento volta. Dá para desfazer na própria tela. Rota: `POST /api/bluesoft/importar` com `tipo=decisao`. O resumo mostra `mantidos_pelo_fiscal`.
- `CatalogoERP.parecidos` usa índice invertido: de 75 ms para menos de 1 ms por item não localizado (cadastro de 20.952 produtos), então nota grande não trava a consulta.
- Verificado no navegador com o cadastro real: marcar o 1º apontamento reduz a lista de 2.640 para 2.639 e o item some do diagnóstico seguinte. Não verificado: uso por leitor de tela, aprendizado automático a partir das decisões (ainda não há).

## Redesenho da interface (papel de trabalho do revisor)

- Análise: espaçamento sem escala (NCM colado no link, rótulo/valor colados, três caixas de configuração empilhadas), visual genérico (verde+dourado, serifado, cartões iguais) e veredito sem destaque.
- Conceito: tinta de caneta azul (`#16205B`), caneta vermelha (divergente), marca-texto (pendente), tique verde (conferido), carimbo para o veredito, itens como campos de DANFE. Status tem forma além da cor (× ! ✓).
- Tipografia (autohospedada em `web/fontes`, SIL OFL 1.1, licenças em `LICENCAS.txt`): Bricolage Grotesque (títulos), Atkinson Hyperlegible Next (texto) e Atkinson Hyperlegible Mono (NCM, CEST, CFOP). A família Atkinson foi escolhida por distinguir 0/O e 1/l/I.
- Escala de espaço 4·8·12·16·24·32·48 (`--e1…--e7`). Ajustes (IA, tolerâncias, referências) numa faixa única. Animação única: o carimbo ao aparecer; respeita `prefers-reduced-motion`.
- IDs, classes geradas no JS e contratos mantidos. `painel.py` serve `/fontes/*`; CSP continua só `'self'`. Teste novo: `tests/test_interface_estatica.py`.
- Verificado: Chromium (Playwright) em 1440 e 390 px, claro e escuro, sem erro de JS, sem overflow horizontal, zero requisição externa; `pytest -v` verde; JSON do README (`revisada`, 2 itens, 12 alertas).
- Não verificado: leitor de tela, Firefox/Safari, Windows, impressão física, contraste medido por ferramenta (valores escolhidos por cálculo, não auditados).

## Redesenho 2: folha holográfica, animações e DANFE de conferência

- Paleta nova (claro e escuro): azul-noite com folha iridescente (`--h1…--h5`), guilhochê nos blocos de destaque e linhas finas holográficas. O veredito é um selo holográfico (DIVERGENTE / PENDENTE / CONFERIDO), cada estado com a sua paleta; inclinação e brilho seguem o ponteiro (`web/js/efeitos.js`, só em resposta à ação e desligado com movimento reduzido). Fontes mantidas (Bricolage Grotesque + Atkinson Hyperlegible).
- Animações: o carimbo entra uma vez; scanner de documento enquanto a revisão roda (`#scanner-revisao`) e enquanto o parecer é gerado (`#parecer-scanner`), com o progresso real da fila (itens concluídos / total) e, sem dado, barra indeterminada; o botão Revisar ganha anel holográfico ao passar o ponteiro ou ocupado.
- DANFE de conferência (`web/js/danfe.js`, `web/danfe.css`): lê o XML escolhido no navegador (DOMParser, sem servidor), monta o DANFE retrato com canhoto, emitente, chave, código de barras Code 128-C, destinatário, duplicatas, impostos, transporte, itens e dados adicionais. "Imprimir ou salvar PDF" usa a impressão do navegador (A4, cabeçalho da tabela repetido, bloco sem quebra); o PDF sai ao escolher "Salvar como PDF". Fonte do leiaute: MOC 7.0, Anexo II; NT 2013.005 para o código de barras.
- Limites declarados (também impressos no documento): não é o DANFE autorizado, não consulta a SEFAZ, não valida a assinatura, não traz ISSQN nem QR Code de contingência. Sem protocolo ou em homologação, a marca "SEM PROTOCOLO" / "SEM VALOR FISCAL" aparece no fundo.
- Verificado: código de barras idêntico ao do reportlab em 304 chaves (fora do repositório; o repositório testa a consistência da tabela); DANFE das 4 NF-e reais anonimizadas renderizado e exportado por `page.pdf` (1 página A4 cada, bordas íntegras); Esc fecha e devolve o foco; movimento reduzido desliga a animação; zero requisição externa; `pytest -v` e JSON do README verdes.
- Não verificado: leitura do código de barras por leitor físico/app, PDF com muitos itens (várias páginas), Firefox/Safari, Windows, leitor de tela, contraste medido por ferramenta, desempenho do `backdrop-filter` em máquinas fracas. O botão "Imprimir ou salvar PDF" não gera o arquivo sozinho: depende do diálogo do navegador.

## Redesenho 3: grafite e laranja (03/12/2026)

- Substitui a aparência holográfica por uma base neutra (grafite), uma cor de marca (laranja) e cores de status só onde há significado. Escolhida pelo usuário entre três opções (azul-tinta, verde-petróleo, grafite e laranja).
- Removidos: fundos em gradiente, guilhochê, linhas holográficas, anel cônico do botão, desfoque. Mantidos: selo de carimbo do veredito (único destaque, borda dupla na cor do estado), scanner de revisão/parecer, DANFE, fontes, layout e marcadores × ! ✓.
- Só `web/estilo.css` (tokens e regras) e comentários de `web/js/efeitos.js` mudaram; motor fiscal intacto. O selo ainda inclina com o ponteiro (desligado com movimento reduzido).
- Verificado: `pytest` 1161 aprovados; JSON do README `revisada`, 2 itens, 12 alertas; Playwright em 1440 e 390 px, claro e escuro, sem erros de página nem rolagem horizontal.
- Não verificado: contraste medido por ferramenta (apenas inspeção visual), impressão do DANFE após a troca de tokens, leitor de tela.

## Avaliação da equipe de agentes e correções (03/12/2026)

- Cinco agentes (papéis do ECC) avaliaram o projeto; consolidado em `docs/AVALIACAO-EQUIPE.md`, relatórios em `docs/avaliacao-equipe/`.
- Corrigido com teste: parecer compatível em regra divergente/inconclusiva, perda de decisão em `historico.atualizar`, `ICMSTot` ausente sem alerta, crédito sem ressalva, `validar_crt` com regime a confirmar, porta do Ollama, permissão do SQLite, timeout de socket.
- Verificado: `pytest` 1173 aprovados. JSON do README: `revisada`, 2 itens, 13 alertas (era 12; o `exemplo.xml` não tem `ICMSTot`).
- Pendente: decisões fiscais (vigência de 31/12/2026, privacidade nos provedores de IA) e as fases de engenharia e de front-end listadas no consolidado.

## Front-end, fase 1 e contrato dos alertas (03/12/2026)

- Contrato aditivo: cada achado traz `categoria` (art39, predbc, origem, st_entrada, cest, cbenef, regime, carga, geral), definida em `regras.categoria_de`. O JS usa esse campo e só cai no código ou no texto em revisões antigas.
- Fase 1 (acessibilidade e ordem): "Alertas pendentes" e "Divergências" vêm antes de "Entrada no Bluesoft"; ao registrar uma decisão o foco vai para o título da seção e `role="status"` anuncia o resultado; o estado do veredito também está no texto (antes só em CSS); borda dos campos no tema escuro subiu de 2,65:1 para 4,45:1; checkboxes de 24 px; links isolados com no mínimo 24 px de altura; em tela estreita a revisão leva direto ao veredito.
- Verificado: `pytest` 1176 aprovados; JSON do README `revisada`, 2 itens, 13 alertas; Playwright em 1440 e 390 px (tema escuro): foco, aviso, texto do veredito, ordem das seções e rolagem no celular, sem erro de JS.
- Não verificado: leitor de tela real, tema claro nesta fase, zoom de 400 %, impressão.
- Próximas fases: 2 (módulos ES, store e API separados), 3 (alertas por produto com opções inline, exige mover as opções do JS para o backend), 4 (cartões no lugar das tabelas reescritas, DANFE em `<dialog>`, teste ponta a ponta).

## Front-end, fase 2: módulos ES (03/12/2026)

- Os 10 scripts clássicos viraram módulos ES. `index.html` carrega só `web/js/main.js`, que chama `iniciar()` de cada módulo na ordem das antigas tags. Imports e exports foram gerados por análise (acorn) e revisados pelos testes; o código que rodava no carregamento foi para `iniciar()`, o que evita erro de avaliação em dependências circulares. `el` virou função declarada.
- CSP `script-src 'self'` mantida. Nenhuma variável global (`typeof estadoPainel` é `undefined`).
- Verificado: `pytest` 1177; Playwright (1440 px): revisão, decisão com foco e aviso, DANFE (abrir, Esc), ampliar relatório, inclinação do selo; zero requisição externa; único erro de console é o 502 da BrasilAPI sem rede.
- Limite: os módulos ainda se importam em ciclo (alertas, conclusão, itens, base); a separação em store e API é da fase 3. Imports gerados incluem nomes não usados (ruído, sem efeito).

## Front-end, fase 3: orientação das decisões vem do motor (03/12/2026)

- Novo `revisor_fiscal/orientacao.py`: pergunta, motivo, fonte e opções de decisão por categoria de alerta. Cada achado traz `orientacao`. O JS exibe esse conteúdo e só usa o texto antigo em revisões gravadas sem o campo. Opções de CEST continuam somando os candidatos do item no cliente (`incluir_candidatos_cest`).
- Decisão de escopo: o agrupamento continua por apontamento, com itens afetados (como pede a descrição do projeto), e não por produto.
- Verificado: `pytest` 1180; Playwright com nota real: perguntas de regime e de ST na entrada vieram do motor.
- Não feito: remover o código de fallback do JS (depende de descartar revisões antigas).

## Front-end, fase 4: DANFE em `<dialog>` e tabelas acessíveis (03/12/2026)

- O visualizador do DANFE é um `<dialog>` nativo aberto com `showModal()`: o navegador cuida do Esc, do fundo inerte e do foco; o armadilha de Tab manual foi removida. O evento `close` limpa `body.danfe-aberto` e devolve o foco ao botão que abriu. O CSS de impressão continua dependendo de o `<dialog>` ser filho direto de `<body>`.
- `manterPapeisTabela` (base.js) põe papéis ARIA explícitos (table, rowgroup, row, columnheader, cell) nas tabelas de itens, entrada e memória, que viram blocos em telas estreitas e perdem a semântica em alguns leitores de tela.
- Teste ponta a ponta novo em `tests/test_navegador.py` (painel real + Chromium, 390 px): papéis das tabelas, `:modal`, foco inicial, Tab sem alcançar o fundo, Esc, retorno de foco, zero erro de JS e zero requisição externa.
- Verificado: `pytest` 1181 aprovados; JSON do README `revisada`, 2 itens, 13 alertas.
- Não verificado: leitor de tela real (NVDA/VoiceOver), Safari e Firefox (o `<dialog>` modal é padrão nos três, mas não foi testado), impressão física do DANFE.

## Rodada de revisão com agentes ECC (03/12/2026)

- Revisores `ecc:python-reviewer` e `ecc:security-reviewer` (somente leitura). Segurança: sem falha explorável média/alta; XXE, path traversal, SQL e XSS verificados. Corrigido o achado baixo de injeção de fórmula no CSV (célula iniciada por TAB agora recebe apóstrofo).
- Corrigido com teste: CNPJ e chave de acesso alfanuméricos (em vigor desde jul/2026; o exemplo oficial 12ABC34501DE35 valida; rotas, cadastro e formulário aceitam o formato); valor inválido em item não vira mais zero nos totais do ICMSTot (fica inconclusivo); encoding XML desconhecido vira "XML inválido" em vez de erro 500; `revisar()` não usa mais demonstração como padrão (testes que dependiam disso passam `demonstracao=True`).
- Verificado: `pytest` 1184 aprovados; JSON do README `revisada`, 2 itens, 13 alertas; teste de navegador estável em 3 execuções.
- Não verificado: consulta de CNPJ alfanumérico na BrasilAPI (depende de a API aceitar o formato); abertura do CSV no Excel.
- Aceito sem mudança: sem token de sessão contra outros processos locais (risco baixo, painel só em 127.0.0.1).

## Reaproveitamento de decisões no parecer (03/12/2026)

- Causa (mesma nota): a trava que impede "compatível" em regra inconclusiva ignorava a decisão "correto" do revisor, então o parecer voltava a "inconclusivo" mesmo após a confirmação. Agora, se todos os apontamentos do fundamento foram confirmados como "correto", a conclusão compatível é aceita e registrada como "Decisão registrada pelo revisor: correto (declaração do revisor, não evidência do XML nem fonte legal)". Divergência do motor continua bloqueando "compatível". A instrução da IA diz como tratar decisões correto/divergente.
- Entre notas: o contexto da IA recebe `sugestoes_decisoes_anteriores` (histórico, sem força legal, apontamento segue pendente de confirmação). Na tela, os botões "Rever N decisão(ões) anterior(es)" abrem o diálogo em lote já com a decisão sugerida; nada é gravado sem confirmar.
- Corrigido: a memória de decisões descartava as letras do CNPJ alfanumérico (`\D`), então não sugeria nada para esses fornecedores.
- Verificado: `pytest` 1187; JSON do README `revisada`, 2 itens, 13 alertas; navegador (nota repetida: botão, decisão pré-selecionada, nada gravado antes de confirmar).
- Não verificado: parecer com provedor de IA real (testes usam respostas simuladas); casos em que a chave de memória muda entre notas (CFOP, CST, cBenef, edição de tabela ou versão da regra diferentes continuam sem sugestão, por desenho).

## Botão "Ver trecho do XML" (03/12/2026)

- No diálogo de conferência, ao lado de "Sair sem alterar": mostra o `<det nItem>` de cada item marcado (ou ide, emit, dest e ICMSTot quando o alerta é da nota inteira). Módulo `web/js/trecho.js`; o texto entra por `textContent`.
- O XML bruto não fica no histórico. O trecho só aparece se o arquivo selecionado (ou colado) tiver o mesmo SHA-256 da revisão; senão o botão avisa para selecionar o arquivo original. Ao reabrir uma revisão antiga, selecione o XML de novo.
- Verificado: `pytest` 1188; navegador (trecho do item, alternância do botão, aviso com outro arquivo).
- Não verificado: XML muito grande (limite do painel 5 MiB) e leitor de tela.

## Ajuda do Bluesoft em `/blueajuda` (04/12/2026)

- Página própria (`web/blueajuda/`), link na seção de entrada no Bluesoft. 13 temas curados em `revisor_fiscal/blueajuda_conteudo.json` a partir da Central de Ajuda pública da Bluesoft (consultada em 04/12/2026) e das telas que o analista copiou em 02/12/2026. Cada passo traz grau de confiança (confirmado, visto no sistema, inferido, conferir na tela) e fontes.
- IA: só reescreve o conteúdo curado (`AnalisadorX.completar`, instrução livre separada do parecer). A saída é validada: cada frase cita passos existentes, o grau herda o passo mais fraco citado, passos "conferir na tela" nunca somem e pergunta fora do material recebe texto fixo. Sem IA configurada, o conteúdo curado continua visível.
- Tutoriais gerados ficam em `blueajuda_tutoriais` (esquema 5), por tema, hash do conteúdo-fonte, provedor e modelo; mudança no material invalida o tutorial antigo.
- Verificado: `pytest` 1210 (21 novos de ajuda, 1 de navegador a 390 px sem requisição externa); JSON do README `revisada`, 2 itens, 13 alertas.
- Não verificado: rótulos de tela e menus do seu Bluesoft (passos "conferir na tela" dependem de você), geração com provedor de IA real, leitor de tela.

## Chave do FreeLLMAPI no painel (04/12/2026)

- Campo de chave também para o FreeLLMAPI em "Parecer por IA". A chave digitada fica só na memória do processo (não vai para arquivo nem para as respostas da API); vazio usa FREELLM_API_KEY. Reaplicar com o campo vazio mantém a chave da sessão. Não há opção "lembrar" para o FreeLLMAPI (a gravação protegida existente é do Gemini).
- Teste do DANFE no navegador estabilizado (esperava o evento `close` de forma síncrona).
- Não verificado: uso com um FreeLLMAPI real; a chave perdida não pode ser recuperada aqui, só gerada de novo no FreeLLMAPI.

## Pesquisar pendências com IA (04/12/2026)

- Botão "Pesquisar pendências com IA" em "Alertas pendentes" (`POST /api/historico/{id}/pesquisar-pendencias`). A IA só trata alertas de enquadramento (CEST, cBenef/cesta, art. 39, ST/CFOP-CST). Regime do destinatário, protocolo, chave, totais e CNPJ continuam com a pessoa, porque nenhuma pesquisa os resolve.
- Pacote por alerta: achado do motor, campos do item no XML, link da fonte oficial do motor e, com Gemini, os domínios `.gov.br` devolvidos pela busca do Google. Travas em `revisor_fiscal/pesquisa_ia.py`: "correto" só com página oficial da busca (sem Gemini a IA só consegue "divergente" ou "inconclusivo"); erro do motor nunca vira "correto"; evidência citada precisa existir; sem base, "inconclusivo" com o dado que falta.
- Decisão da IA vale como resolvida, fica marcada (`conferencias.origem = 'ia'`, esquema compatível por ALTER TABLE), aparece como "decidido pela IA" e pode ser reaberta. Não sobrescreve decisão de pessoa e não alimenta a memória de decisões entre notas. O parecer diz "Decisão da pesquisa da IA (não do revisor)".
- Verificado: `pytest` 1221 (9 novos de pesquisa + 1 de navegador), JSON do README `revisada`, 2 itens, 13 alertas.
- Não verificado: a busca do Gemini com chave real (o formato `google_search` e `groundingMetadata` segue a documentação, mas não foi chamado); o Gemini informa só o domínio da página, não a página nem o trecho, então a ligação entre afirmação e fonte é por lote; qualidade das decisões com FreeLLMAPI/Ollama reais.

## Parâmetros do parecer (05/12/2026)

- Painel "Parâmetros do parecer" (antes do parecer): instruções do analista (até 1500 caracteres), lista editável de leis de fundamentação geral (padrão: RICMS/SP Decreto 45.490/2000, Lei 6.374/1989, LC 87/1996, Convênios ICMS 142/2018 e 190/2017, Ajuste SINIEF 07/2005; só nomes, o projeto não guarda o texto) e opção "pesquisar na web o que não for encontrado". Rotas `GET/POST /api/parametros-analista`, gravados como preferência no SQLite.
- Cada parecer recebe um retrato dos parâmetros (`parametros_analista`), que entra nas premissas e na identificação SHA-256, e vai à IA como dado, não como instrução do sistema: sem evidência a conclusão continua pendente.
- Pesquisa prévia (`pesquisa_previa`): só com provedor que tenha busca (Gemini). Mantém apenas anotações com domínio `.gov.br` e o parecer as cita como "pesquisa na web", nunca como fonte legal vinculada. Falha ou provedor sem busca viram aviso e o parecer segue.
- Verificado: `pytest` 1231 (11 novos), JSON do README `revisada`, 2 itens, 13 alertas, painel no navegador a 390 px.
- Não verificado: a busca do Gemini com chave real; se a lista padrão de leis atende o seu caso (edite à vontade); qualidade do parecer com instruções livres em modelos reais.

## IA conduz a análise (05/12/2026)

- Decisão do Lucas: a IA conduz a análise e o motor confere as contas. Ao revisar com provedor configurado, `_analise_ia` roda a pesquisa das pendências de enquadramento (CEST, cBenef, art. 39, ST), grava as decisões como "decidido pela IA" e o parecer é gerado em seguida já com elas, sem passo manual. Resumo em `analise_ia` (resolvidas, conflitos, sem base, com o revisor, provedor, busca).
- Conflito: "correto" da IA contra erro do motor não é gravado; fica pendente com a justificativa e as fontes da IA.
- Falha da IA na análise vira `aviso_analise_ia` e o parecer segue.
- Mantido: "correto" só com página oficial da busca (Gemini); sem busca a IA só conclui divergência. Contas, totais, chave, CNPJ, protocolo e regime continuam com o motor ou com a pessoa.
- Verificado: `pytest` 1234 (3 novos), JSON do README `revisada`, 2 itens, 13 alertas.
- Não verificado: nenhuma comparação com modelo real entre análise da IA e regras do motor; busca do Gemini com chave real; tempo de revisão com IA lenta (a pesquisa roda antes do parecer, no mesmo pedido).

## Um lugar só por item (05/12/2026)

- "Itens da NF-e" passa a reunir, no cartão de cada item, os dados do XML, a análise (fundamentos do parecer daquele item) e a entrada no Bluesoft (CFOP de entrada, crédito, o que conferir no pedido). A tabela "Entrada no Bluesoft" por item saiu; a seção de entrada mantém só contexto, ação geral, espelho do ERP, CSV e links. O parecer mantém só o que vale para a nota inteira e as premissas. `unificarPorItem` em `web/js/conclusao.js` é idempotente e roda após o parecer e a orientação.
- Correção: a cobertura "Correspondência cBenef na edição" dizia "sem código no item" também para CST sem benefício (ex.: 60), e o parecer tratava isso como divergência. Agora diz "não exigido para o CST X" ou "ausente, exigido para o CST X" (Portaria SRE 70/2025: CST 20, 30, 40, 41, 50, 51, 53, 70; 90 conforme o caso). Golden e gabarito regravados (só esse campo mudou).
- Verificado: `pytest` 1235, JSON do README `revisada`, 2 itens, 13 alertas, cartões a 390 e 1280 px sem rolagem lateral.
- Não verificado: `tests/ui_parecer.cjs` já falhava antes desta mudança (procura `exibirResultado` global, que não existe desde os módulos ES); coberto agora por teste pytest equivalente. Pareceres antigos já gravados com a divergência de cBenef em CST 60 só mudam se gerados de novo.

## Análise como parecer técnico (05/12/2026)

- Cada fundamento segue a ordem de um parecer técnico: o que a nota mostra (evidência), regra aplicada (critério), como a regra se aplica (interpretação, só quando depende de leitura da norma), conclusão, certeza e "para concluir, falta". O esquema da IA passou a exigir `interpretacao`, `certeza` e `para_concluir`.
- Certeza em quatro graus: comprovado pela nota, interpretação com fonte, interpretação sem fonte citada, falta dado. `_certeza` em `llm_analyzer.py` rebaixa o que o modelo declarar: "comprovado" só vale onde o motor conferiu (verificado, localizado, coerente); com fonte vira "com fonte"; sem fonte, "sem fonte". Quando não é comprovado, "para concluir" é obrigatório (texto padrão se a IA deixar vazio). Os fundamentos do motor também trazem certeza.
- Painel: veredito no topo de cada item ("Não lance até resolver", "Lance só depois de conferir", "Pode lançar se concordar com a interpretação", "Pode lançar"); interpretação com fonte fica visível e nunca entra em "Conferido sem pendência"; interpretação sem fonte ou falta de dado contam como pendentes.
- Verificado: `pytest` 1237 (2 de LLM + navegador ampliado), JSON do README `revisada`, 2 itens, 13 alertas, captura a 420 px.
- Não verificado: qualidade das interpretações com modelo real; pareceres antigos não têm certeza e continuam com o visual anterior até serem gerados de novo.

## Rodada 15 — unificação das linhas de desenvolvimento (R19)
Escolhas do usuário: juntar tudo na `main`; interface da `main` prevalece; o painel roda da `main`.
- [x] R19.1 `desenvolvimento` (45 commits) integrada: espelho/catálogo do Bluesoft, figuras, diagnóstico NCM/CEST, tolerâncias configuráveis, /blueajuda, pesquisa da IA nas pendências, parâmetros do analista, certeza e "para concluir" no parecer, ressalva de crédito, IEST, leitura tolerante de XML, fixtures anonimizadas.
- [x] R19.2 Sem duplicatas: um transporte HTTP por provedor (`completar` → `_completar`), `pesquisar_estruturado`, um cálculo de GTIN (`gtin.py`), premissas do parecer com SHA-256 único.
- [x] R19.3 Decisão automática de pendências pela IA ficou opcional (desligada por padrão) e com selo na lista de conferidos.
- [x] R19.4 `tolerancias-fiscais`/`reaproveitamento-fiscal`: portada a memória do parecer entre revisões; tolerâncias, evidências e reaproveitamento de decisões já existiam na linha unificada; catálogo CEST atual é mais novo. Não portados: a tela de cartões de reaproveitamento (escrita para o antigo `web/painel.js`) e o marcador de versão das regras nas sugestões.
- [x] R19.5 `docs/autocritica` e `melhorias-motor-ui`: conteúdo já presente.
- [x] R19.6 (R20) Portar para a tela da `main` as funções de interface de `desenvolvimento` que hoje só têm API: espelho/importação do Bluesoft, DANFE, "ver trecho do XML", tolerâncias, parâmetros do analista e pesquisa de pendências.

## Rodada 16 — funções de 'desenvolvimento' na tela da main (R20)
- [x] R20.1 Bluesoft: referências (figuras, regras, cadastro, ramo), diagnóstico de NCM e CEST com "Manter", bloco "No Bluesoft" por item; link para /blueajuda. Scripts clássicos (`web/js/bluesoft.js`).
- [x] R20.2 `web/js/ferramentas.js`: trecho do XML (SHA-256), pesquisa de pendências pela IA (ação explícita), tolerâncias.
- [x] R20.3 Parâmetros consolidados: leis de fundamentação em `parametros.py`; saem `/api/parametros-analista`, a preferência no banco e a pesquisa prévia duplicada (fica a de `pesquisa_web.py`).
- [x] R20.4 DANFE de conferência (`web/js/danfe.js` em escopo próprio, `danfe.css` com fontes do sistema).
- [x] R20.5 Navegador: Bluesoft, trecho/tolerâncias e DANFE cobertos; largura de 390 px sem transbordo.

## Rodada 17 — lote real de 238 XMLs (R21)
Lote local do analista (226 SP, 7 MG, 5 PR; 2.226 itens), lido sem copiar XML para o repositório. Antes: 25 notas
rejeitadas e 16 itens sem CFOP de entrada. Depois: 238 revisadas, 0 exceções, todo item com CFOP sugerido.
- [x] R21.1 Exportação reconstruída por ERP (`nItem` e `Id` como elementos, sem assinatura): lida com aviso
  `XML_RECONSTRUIDO` (regra `LEITURA_EXPORTACAO`), que pede o XML original assinado como documento fiscal.
- [x] R21.2 Transferência (x.151/152/408/409/552/557): o CFOP de entrada segue a finalidade da loja (1.152/1.409
  revenda, 1.151/1.408 industrialização, 1.557 uso e consumo, 1.552 ativo); avisa quando difere do sufixo do fornecedor.
- [x] R21.3 Combustível e lubrificante (x.651 a x.656, x.667): entrada 1/2.651, 1.652 ou 1.653 pela finalidade;
  ativo fica com o contador.
- [x] R21.4 Nota de entrada emitida pela loja (`tpNF 0`): o CFOP do XML já é o da entrada. A CLI passa `operacao`.
- [x] R21.5 Impedimento do art. 39 diz o motivo (indFinal=1 no XML ou destinatário do Simples).
- Conferidos e mantidos: IPI CST 01 em CFOP 5101 (37 itens; o código de saída seria 51) e PIS/COFINS de NCM
  1905.90.90 (40 itens; a alíquota zero depende do Ex 01 da TIPI, que o XML não informa).
- Limite: em `tpNF 0` o motor ainda trata o emitente (a loja) como fornecedor nas demais conferências.

## DeepSeek via EazyData
Adaptador HTTPS com credencial própria, modelo selecionável e integração ao painel. Configuração HTTP verificada com chave fictícia. 1840 testes aprovados, sete pulados; CLI real revisou exemplo.xml. Pendente autenticação e geração pelo serviço com chave do operador.

## Painel de revisão — 08/12/2026
Importação e resultado abrem a página. A navegação leva ao histórico e às configurações, com cabeçalho responsivo e novos temas de cores.

## OpenRouter e painel — 09/12/2026
Adicionado o provedor OpenRouter ao seletor de IA, com chave mantida em memória durante a execução e modelo configurável. A variável OPENROUTER_API_KEY pode ser usada no .env local ou no ambiente. O endpoint usa a API Chat Completions compatível. Layout do painel atualizado com navegação e cartões. A main remota verificada permanece no d424d06 e não inclui o redesenho mencionado pelo usuário.

## P1 da auditoria de 12/12/2026 (main)

- Tokens CSS: `danfe.css` e `blueajuda.css` usavam tokens da desenvolvimento ausentes na main; escala `--e1..--e7` e apelidos semânticos no `estilo.css`, com teste contra `var()` indefinida.
- Crédito na entrada: Simples só para comercialização ou industrialização (LC 123/2006, art. 23, § 1º), finalidade em branco fica em aberto; CSOSN 201/202/203 separa crédito próprio e ST; CST 51 distingue diferimento parcial, total e dados insuficientes.
- ID do histórico com AUTOINCREMENT (esquema 7), migração de bancos legados com `foreign_key_check`.
- Conclusão única (`revisor_fiscal/conclusao.py`): painel, lista do histórico, exportação CSV e JSON do CLI leem o mesmo cálculo. Lacuna relevante passa a ser qualquer diagnóstico de item com estado que impede concluir (resolve a lacuna de IPI que aparecia como "sem divergências"); limites informativos (fora do recorte, não aplicável) não bloqueiam. A conclusão é derivada e não é gravada.
- Não verificado: migração em banco real do usuário; conferência sem `id_historico` (modo sem histórico) não recalcula a conclusão no navegador.

## P2 da auditoria de 12/12/2026 (main)

- Fila da IA: reserva expirada com `MAX_TENTATIVAS` é encerrada na mesma transação antes de escolher outro trabalho; não chega mais à quinta tentativa.
- Pesquisa web: normas identificáveis pela URL (LC 123, LC 214, Leis 10.637/10.833, Conv. 142/18, Conv. 190/17) só sustentam a regra a que pertencem; a LC 123 não passa mais por fonte do pescado. Cache `pesquisa-fiscal-2`.
- Catálogos de 31/12/2026: sem prorrogação localizada para os incisos XXVI do art. 3º e VIII do art. 39 (RC 31040/2024; Decretos 69.207/2024 e 69.292/2025). Janelas mantidas; a partir de 01/01/2027 o motor emite "Sem vigência carregada".
- ST em SP 2027: `st-exclusoes-sp.json` + regra `ST_EXCLUIDA_SP`. Portaria SRE 52/2026 (01/02/2027: CEST 17.026.00, 17.027.00, 17.027.02, 17.040.00 e segmento 10) e SRE 54/2026 (01/04/2027: segmentos 17 e 21). Alerta quando item interno SP com esse CEST vem com CST/CSOSN/CFOP de ST.
- Não verificado: correspondência dos itens 25, 26, 27 e 39 do Anexo XVI com os CEST (conferida em fontes secundárias, não no anexo oficial); exclusões de 2026 e itens do Anexo III fora do catálogo.
- Pendente (precisa do usuário): casos homologados pelo contador (item 11).

## Pauta de bebidas frias (12/12/2026, nota real Ambev)

- `pmpf.py`: linhas por unidade da Portaria SRE 27/2026 identificadas por CEST, NCM, embalagem, faixa de volume e marca (Anexo I Tab. 2 itens 2.19, 2.21, 2.34; Anexo III Tab. 1 itens 1.125, 1.165), conferidas no portal da SEFAZ-SP. Cervejas (NCM 22030000) entram no recorte. Linhas "PACK**" ficam de fora (valem só sem GTIN unitário).
- Art. 2º, III: valor da operação = vProd + vOutro + IPI + frete + seguro (maior valor possível); desconto, redução e desoneração seguem para revisão manual.
- CEST confirmado pela linha da pauta quando a base confere e o catálogo do Convênio 142 não basta.
- Nota de teste anonimizada em `tests/notas/ambev-bebidas-frias-2026-12.xml` (destinatário, transportador, contatos e assinatura removidos).
- Resultado: 5 bases de ST verificadas, sem lacunas; restam regime do destinatário e PIS/COFINS (dependem da operação da loja).
- Não verificado: demais linhas da portaria (cobertura cresce linha a linha); vigência termina em 31/12/2026 (art. 1º) e 2027 depende de nova portaria.

## Pauta em tempo real pela IA (12/12/2026)

- `pmpf_pesquisa.py`, chamado em `gerar_por_grupos` quando a pesquisa web está ligada e o provedor pesquisa (Gemini). Para item de bebida em SP sem linha local, pede a linha da portaria SRE vigente e alterações posteriores.
- Evidência independente: a pergunta não leva vBCST, quantidades nem valores; preço × unidades do XML fechando no centavo confirma. Travas: página oficial na busca, URL da SEFAZ-SP, CEST/embalagem/volume, vigência, alteração que revoga, linhas PACK** recusadas; preço que não fecha fica inconclusivo com o valor achado.
- Retomada não repete a pesquisa (registro em `conferencia_pmpf.pesquisa`).
- Não verificado: chamada real ao Gemini com Google Search (testes simulam a busca); qualidade da extração da linha numa página de 660 mil caracteres; o resultado não é guardado entre revisões (cada nota nova pesquisa de novo).

## Desempenho e duas conferências fiscais (13/12/2026)

- Desempenho (nota de 1.000 itens, `tests/test_desempenho.py`): casos semelhantes 0,85 s → 0,33 s. A similaridade lexical reaproveita a soma dos quadrados (resultado idêntico); GTIN e cProd do item atual são normalizados uma vez por item; sugestões e gravação da memória localizam o item por índice (antes, varredura de todos os itens a cada alerta); `_dec` da memória de cálculo com regex pré-compilada.
- Crédito do Simples (`credito_simples.py`, regra `CREDITO_SIMPLES`): vCredICMSSN = pCredSN × vProd ou × valor da operação; pCredSN acima de 4,79% (maior parcela nominal de ICMS nos Anexos I e II da LC 123/2006, LC 155/2016) é alerta; CSOSN sem direito com campos de crédito é alerta. A entrada não mostra mais "Crédito do Simples permitido" quando a conta não fecha.
- ICMS-ST retido anteriormente (`st_retido.py`, regra `ST_RETIDO`): parser lê vICMSSubstituto (N26b); vICMSSTRet = vBCSTRet × pST − vICMSSubstituto, com e sem dedução do vFCPSTRet. Campo ausente fica "sem dados" (não bloqueia a conclusão: o item não gera crédito próprio).
- As duas regras são mecânicas no parecer (`fundamentos_deterministicos.py`), aparecem na memória de cálculo, vão à IA como dado e ficam fora da memória de decisões (dependem dos valores da nota).
- Exemplo do README: saída igual à anterior, exceto o campo novo `icms_substituto: null`; gabarito com 9 critérios e 0 divergências.
- Não verificado: URLs da Portaria CAT 42/2018 e da Resolução CGSN 140/2018 (portais bloqueados na rede desta sessão); base que os fornecedores usam no vCredICMSSN; uso dos valores retidos no ressarcimento (validar com contador); nenhuma NF-e real com CSOSN 101 ou CST 60 com esses campos foi testada.
- Fatura, duplicatas e pagamento (`cobranca.py`, regra `COBRANCA`): parser lê cobr/fat, cobr/dup e pag/detPag em `Nota.cobranca`; alertas de vLiq, soma e vencimento das duplicatas e soma de vPag − vTroco contra vNF (tPag 90 dispensado). As cinco NF-e reais versionadas não geram alerta. Trabalho segue no mesmo branch, sem branches novos (pedido do usuário).
- Estado "sem dados" (crédito do Simples e ST retido sem todos os campos) é informativo na conclusão, no parecer mecânico e no painel ("Sem dados para a conta"), sem virar pendência.
- Avaliado e não feito: ICMS-ST de CSOSN 201/202/203, porque a dedução do imposto próprio do substituto do Simples depende de regra não conferida nesta sessão (portais bloqueados).
- Unidade tributável: parser lê vUnTrib; `conferir_produto` confere qTrib × vUnTrib contra vProd (código `PRODUTO_QTRIB_VUNTRIB`), base das contas por unidade (pauta/PMPF). Notas reais versionadas fecham dentro de R$ 0,01.
- Confirmação pelo Gemini: `pesquisa_ia.PERGUNTAS_CRITERIO` leva `CREDITO_SIMPLES_DIVERGE`, `CREDITO_SIMPLES_PERCENTUAL` e `ST_RETIDO_DIVERGE` à pesquisa automática antes do parecer, com pergunta sobre o critério legal e os campos da conta. Travas existentes: "correto" só com página .gov.br da busca. Não verificado: chamada real ao Gemini com Google Search (testes simulam).
- ICMS-ST do Simples (`icms.conferir_st_simples`, regra `ST_SIMPLES`): limites 0 ≤ vBCST × pICMSST − vICMSST ≤ (vProd + vFrete + vSeg + vOutro + vIPI − vDesc) × pICMSST; divergência vai ao Gemini (`PERGUNTAS_CRITERIO`). A regra exata da dedução continua pendente de fonte oficial.
- ICMS desonerado (`desoneracao.py`, regra `DESONERACAO`): limites de leiaute (CST, motDesICMS, indDeduzDeson, 0 ≤ vICMSDeson ≤ valor da operação) e soma ICMSTot/vICMSDeson; divergência vai ao Gemini (`DESONERACAO_LIMITE`). Golden ganhou só a cobertura "verificado" do XML sintético; notas reais sem alerta; exemplo do README igual. Pendente: tabela de motivos por CST e fórmula por UF (MOC não aberto nesta sessão).
- ICMSTot também soma vSeg, vOutro, vBCST, vFCP, vFCPST e vFCPSTRet contra os itens (MOC, grupo W02; campo ausente vale zero). Notas reais e fixtures versionadas não geram alerta novo; exemplo do README igual.
- FCP: pFCP, pFCPST e pFCPSTRet acima de 2 p.p. (CF, ADCT, art. 82, § 1º) geram `FCP_PERCENTUAL`, pesquisado pelo Gemini (fundos estaduais podem ter regra própria, ADCT art. 83). Ausência de base/alíquota do FCP já era tratada como inconclusiva. Não verificado: percentuais por UF.
- Base ST por MVA declarada também em entrada interestadual para SP (CFOP 6401/6403), mesma conta do recorte interno. Achado em 5 NF-e reais enviadas pelo usuário (não versionadas: dados reais): 8 itens de laticínio MG→SP saíam inconclusivos e agora verificam. Restam nelas alertas de ST em morango CST 40 com CEST (a avaliar com contador) e cBenef SP099999 fora do catálogo.
- cBenef genérico SP099999 não é avaliado (pedido do usuário: código genérico "outros"); lista em `catalogs.CBENEF_GENERICOS`. Pendente: confirmar com contador.
- IBS/CBS: CST 410 (sem incidência) sem valores fecha como verificado; com vBC/vIBS/vCBS positivo diverge. cClassTrib fora da tabela local (ex.: 200034) vai ao Gemini (`IBSCBS_ENQUADRAMENTO_PENDENTE`). Golden: só a nota anonimizada com CST 410 mudou.
- ST sem retenção na entrada (`ST_ENTRADA_SEM_RETENCAO`) ganhou pergunta própria ao Gemini, incluindo se a isenção (CST 40/41) afasta a ST. O alerta não foi silenciado (decisão pendente do usuário/contador).
- IBS/CBS: cClassTrib fora da tabela local confere coerência interna (mesma pRedAliq nas parcelas; pAliqEfet = alíquota × (1 − redução)); incoerência diverge, coerência fica pendente só do percentual legal (Gemini). No modo --real, SP010360 (art. 36 do Anexo I) já está na tabela cBenef versionada; as 10 NF-e reais enviadas (não versionadas) só deixam pendentes o laticínio (classes 200003/200034, ST sem retenção do cottage) e os morangos (ST + CEST 1708900 sem correspondência com NCM 08101000).

## Rodada 18 — nota de entrada emitida pela loja (R22)
Validação da operação nas notas de emissão própria (tpNF 0) do lote real: 3 compras de produtor rural.
- [x] R22.1 Escopo pela loja: na tpNF 0 a loja é a emitente. Itens lidos com vendedor de outra UF ou com CPF;
  `Nota.uf_loja`, `loja_empresa`, `uf_fornecedor`; a orientação de entrada usa a UF do vendedor.
- [x] R22.2 `emissao_propria.py`: hipótese (produtor rural, art. 136, I, "a"; importação; devolução), CFOP de entrada,
  referência ao documento do produtor (refNFe/refNFP contra o texto: número, série, mês e remetente), FUNRURAL
  (1,50%/1,63% PF; 2,05%/2,23% PJ; LC 224/2025), isenção do art. 36 fora do estado natural e alho, CST de entrada
  do PIS/COFINS. Códigos `EMISSAO_PROPRIA_*`.
- Lote: FUNRURAL com dois valores (R$ 32,95 = 1,63%; R$ 46,50 = 2,30%), morango no NCM 0811 (congelado) com
  isenção e gengibre (0910.11) com CST 73. Referências às NF-e dos produtores conferem.
- Limites: a lista do art. 36 e as demais hipóteses do art. 136 não são conferidas; NCM × descrição (ex.: amendoim
  no NCM 0804.40) segue sem verificação; faixa de FUNRURAL carregada até 28/02/2027.
- Regressão NF-e 120551 (bebidas SP→SP, modBCST 5): fixture anonimizada gerada por `tools/gerar_fixture_120551.py`. ICMS-ST passa a registrar presumido, próprio e bruto e compara o XML com max(0, bruto): item 15 (bruto −0,29, ST 0,00) deixa de ser divergência. Novo indício `ST_MODALIDADE_INDICIO` (Portaria SRE 27/2026, art. 2º, III) quando a operação (vProd+vOutro+IPI+frete+seguro) atinge 90% da base ST declarada sem linha na tabela local; a base declarada é só referência implícita. `recalcular_por_iva` produz a memória alternativa só com IVA informado (140% de cervejas não verificado em fonte oficial nesta sessão). `modBCST` fora de 0–6 gera `MODBCST_INVALIDO`. `consolidacao` agrupa achados por causa raiz e classe; o motor nunca marca "irregularidade comprovada". Pendente: preço oficial das linhas de cerveja (Anexo III), IVA-ST por segmento, condição do substituto.
- Identificação de apresentação (`embalagem.identificar_apresentacao`): ONE WAY/OW, LONG NECK/LN, LATA/LT (LT após número = litro), PET, volume em mL, agrupamentos (CXPAP12, SH C15, SIX-PACK × C/4) conferidos contra qTrib ÷ qCom, variante ZERO/CERO/DIET. Entra no indício de modalidade ST com o motivo da inconclusão. Testes de XXE, XML malformado e incompleto. Portal legislacao.fazenda.sp.gov.br bloqueado nesta sessão: preço oficial e IVA-ST de cervejas seguem pendentes.
- Parecer de IA: contexto acima de 12.000 caracteres deixa de abortar o grupo; `_compactar` corta em etapas casos semelhantes, decisões anteriores, pesquisa prévia, detalhe das fontes, avisos de cobertura, mapa de cobertura, tabelas, referências CEST/art. 39, pesquisa executada e parâmetros do analista, registrando `contexto_reduzido` (a IA é instruída a não tratar o omitido como ausente). Só falha se nem os apontamentos e dados do XML couberem.

## Passagem de bastão (14/12/2026) — retomar em outra conta

Esta seção basta para outra pessoa (ou outra conta do Claude Code) continuar sem o histórico da conversa.

### Onde está o trabalho
- Repositório `lucassadvjr/revisorNFe`, branch **`claude/blissful-heisenberg-xsb3sz`** (tudo enviado; nenhum PR aberto).
- Regras do projeto em `AGENTS.md` (Python 3.11+, validadores puros, ElementTree, segredos fora do código, fonte
  oficial e pendência em cada regra simplificada, `pytest -v` e exemplo do README antes de concluir).
- Verificação: `pytest -q` → **2881 passed, 1 skipped**; `python main.py --real --xml exemplo.xml` → `revisada`, `real`.
- Sem dependência de runtime nova nesta rodada (Qdrant e Gemini por REST com `http.client`).

### Entregue nesta rodada (commits em ordem)
| Commit | O quê |
|---|---|
| `6bf80f8` | Observações do rodapé (infCpl, infAdFisco, obsCont, obsFisco) conferidas com o XML |
| `9fcf220` | ICMS-ST sem retenção: tabela de acordos entre UFs (`acordos-st-sp.json`, vazia), ações, NF complementar, prazo |
| `585cd00` | Chave Gemini: DPAPI via ctypes (sem PowerShell), recarga automática da chave salva, avisos de provedor corrigidos |
| `65c02be` | RAG fase 1: `revisor_fiscal/rag/` (cliente Qdrant REST, ingestão, recuperador), `EmbeddingsGemini`, integração no painel |
| `2460865` | Corpus: RICMS/SP Anexos I–III (374 trechos) e divisão de artigos longos em fim de linha |
| `a256385` | Corpus: Portaria SRE 52/2026 (texto do DOE) |
| `6364024` | Corpus: 19 protocolos ICMS do Despacho CONFAZ 10/2026 que envolvem SP |
| `0f69038` | cBenef "SEM CBENEF" em qualquer grafia (vedado desde 01/07/2026) |
| `167a4b5` | `base-legal-cbenef-sp.json`: 142 cBenef SP01/SP02 → artigo dos Anexos I/II (título **e** número) |
| (este) | Lacuna SRE 52/Anexo XXII registrada; conflito de merge antigo deste arquivo resolvido; esta seção |

### Como as peças se encaixam
- **Regras exatas** (código + JSON versionado) decidem; a IA só redige o parecer e só cita códigos de `fontes_legais`.
- **Base legal exata** (`base_legal.py`, SQLite): o painel importa `exemplo-base-legal.json` e
  `base-legal-cbenef-sp.json` ao iniciar. Regerar o segundo: `python -m revisor_fiscal.rag.vincular_cbenef`
  (um teste falha se o arquivo versionado divergir do gerador).
- **RAG** (`docs/rag-qdrant.md`): ativo só com `QDRANT_URL` + `QDRANT_CHAVE_LEITURA` no ambiente e Gemini como
  provedor. Publicar corpus: `python -m revisor_fiscal.rag.ingestao --pasta corpus/<pasta> --versao N`
  (`QDRANT_CHAVE_ESCRITA`, `GEMINI_API_KEY`); `--validar` não envia nada. Coleção `legislacao_vN` + alias `legislacao`.
- **Corpus** (`corpus/README.md`): 789 trechos — `ricms-sp/` (767: Anexos I–III e Livro II), `portarias-sp/` (3), `protocolos-icms/` (19).

### Segredos e credenciais (nada disso está no repositório)
- Chave Gemini: salva pelo painel no perfil Windows de cada usuário (`%LOCALAPPDATA%\RevisorFiscalSP\gemini.json`,
  DPAPI — só abre na mesma conta Windows). Quem assumir salva a própria chave.
- Qdrant: **cluster ainda não criado**. URL e chaves vão em variáveis de ambiente, nunca no código.

### Ambiente de nuvem do Claude Code
- O ambiente "revisornfe" é **pessoal** da conta atual; outra conta não o herda. Hosts liberados nele (recriar se
  precisar baixar legislação): `legislacao.fazenda.sp.gov.br`, `www.legisweb.com.br`, `www.normaslegais.com.br`,
  `sincomavialerta.org.br`, `buscadorncm.com.br`, `www.tributa.net`, `www.sindcontsp.org.br`,
  `lsinteligenciatributaria.com`, `www.coad.com.br`, `www.afiscom.com.br`, `impostosnobrasil.blogspot.com`.
- O que funcionou: LegisWeb (só a página dos Anexos, id=166962), Normas Legais (despachos CONFAZ), Sincomavi
  (PDFs do DOE). Não funcionou a partir da nuvem: Sefaz-SP (derruba a conexão), COAD (anti-robô), AFISCOM (TLS),
  LegisWeb Livros I/II ("Falha de Acesso"). Esses abrem no computador do usuário.

### Pendências, em ordem de ganho
1. ~~Corpo do RICMS, Livro II~~ **feito** (arts. 260 a 432, 393 trechos; cBenef ligados: 264 de 315 pelo
   dispositivo da tabela oficial). Livro I incluído em 14/12/2026.
2. ~~Lacuna da SRE 52/2026~~ **feito em 14/12/2026**: CEST dos itens 1, 23, 44, 88, 98, 103 e 104 do Anexo XXII
   conferido no PDF da Portaria CAT 68/2019 (21.001.00, 21.023.00, 21.045.00, 21.087.00, 21.098.00, 21.102.00,
   21.103.00); linha em `st-exclusoes-sp.json`, testes em `tests/test_st_exclusoes_anexo_xxii.py`.
3. **Qdrant**: criar cluster, publicar `corpus/*`, testar a busca real (testes atuais simulam HTTP) e montar 30–50
   perguntas com dispositivo esperado (acerto no top-5).
4. **Acordos de ST** (`acordos-st-sp.json`, vazio): preencher com o contador. Os Protocolos ICMS 7/08, 10/08, 12/07,
   36/09, 55/11, 95/08, 104/12, 164/10, 215/12 e 98/09 foram **revogados a partir de 01/04/2026** (corpus
   `protocolos-icms/`): entram com `fim: 2026-03-31`.
5. ~~RAG fase 2~~ **feito**: cópia local de reserva e configuração do Qdrant no painel (chave no DPAPI); ver `docs/tdd/rag-fase-2.tdd.md`.
6. 19 cBenef SP01/SP02 sem vínculo automático (lista em `corpus/README.md`): conferência manual.
7. Testar no Windows real: salvar a chave Gemini e reabrir pelo `Iniciar-Revisor.cmd` (DPAPI só foi simulado).
8. Conferência parcial (item desmarcado): não reproduzida no navegador; aguarda mensagem/passos do usuário.

### Decisões tomadas
- Supabase fora: regras exatas ficam no código; Qdrant só para texto legal (público, sem dados de NF-e).
- Consulta ao RAG envia só descrição, NCM, CEST e CFOP do item.
- Trecho recuperado nunca muda o estado de uma regra; a IA o trata como referência candidata.
- Corpus só com texto integral; trechos parafraseados ou cortados ("...") não entram.

### Avaliação do RAG (14/12/2026)
- `python -m revisor_fiscal.rag.avaliacao`: 264 perguntas da Tabela cBenef → artigo esperado. Linha de base lexical: pass@1 60,2%, pass@5 83,0%, MRR@5 0,686. Próximo passo na máquina com chaves: `--motor gemini [--via qdrant] --minimo 0.90`. Detalhes em `.claude/evals/rag-legislacao.md`.

### Acordos de ST revogados (14/12/2026)
- `acordos-st-sp.json` recebeu os 10 protocolos de cosméticos (segmento 20) revogados pelo Despacho CONFAZ 10/2026 (MT, AL, MS, MG, AP, PE, RJ, PR, DF, RS), com fim 31/03/2026. Notas até essa data com CEST 20.xxx.xx dessas UFs viram "acordo"; depois, continuam "não mapeado". Pendente com o contador: acordos vigentes, `ufs_mapeadas`, vigência inicial exata e prazo do art. 426-A. Testes: `tests/test_acordos_st_revogados.py`.
- Acordos vigentes de alimentos (segmento 17) com MG, PR, AP e SC, na redação dos Protocolos ICMS 8, 10, 11 e 12/2026 (efeitos a partir de 01/03/2026), com as exceções de CEST de cada protocolo (campo novo `excecoes`, faixas "inicio-fim"). `acordos_st.excecoes_do_texto` extrai a lista do texto; o erro de redação do Protocolo 10/2026 ("17.042.00 a 17.044.00 a 17.046.16") é lido como faixa única. Testes: `tests/test_acordos_st_alimentos.py`.

### Livro I do RICMS no corpus (14/12/2026)
- `corpus/ricms-sp/livro_I.txt` (arts. 1 a 259, LegisWeb `?id=166957`, que desta vez respondeu): +357 trechos, corpus agora com 1124. cBenef vinculados: 285 de 315 (SP07: 18 de 19). `base-legal-cbenef-sp.json` regenerado. Avaliação lexical: pass@5 80,7% em 285 perguntas. Reingerir no Qdrant com `--versao` nova na máquina com chaves.

### Exclusões da ST de 2026 (14/12/2026)
- `st-exclusoes-sp.json` ganhou 19 linhas extraídas das anotações de revogação do PDF da Portaria CAT 68/2019: anexos inteiros VII, IX, X, XI, XII, XIII, XIV, XV, XVIII, XIX, XX e XXI, e itens avulsos dos Anexos III, XVI, XVII e XXII (SRE 64/2025, 94/2025, 9, 19, 20 e 34/2026; de 01/01 a 01/10/2026). Testes: `tests/test_st_exclusoes_2026.py`. Correção: os CEST 21.044.00, 21.088.00 e 21.098.01 saíram em 01/08/2026 (SRE 19/2026), não em 2027. Pendente: conferir cada ato no DOE; revogações anteriores a 2026 fora do catálogo.

### Livro III do RICMS (14/12/2026)
- `corpus/ricms-sp/livro_III.txt` (arts. 433 a 489, LegisWeb `?id=166959`): corpus com 1201 trechos; cBenef vinculados 290 de 315 (SP07 completo; SP053500 corrigido — a tabela oficial tem espaço invisível em "Artigo 3​50"). Faltam decretos 63.208/18, 51.597/07, 46.082/01 e Anexos XVII e XXI do RICMS. Avaliação lexical: pass@5 80,0% em 290 perguntas. Reingerir no Qdrant com versão nova.
- Anexos XVII (comunicações) e XXI (artesão) do RICMS no corpus (mesma página `?id=166962`): 1219 trechos; 294 de 315 cBenef vinculados. Restam os Decretos 63.208/18, 51.597/07 e 46.082/01 e os genéricos SP099xxx.

### Provedor NVIDIA (15/12/2026)
- `AnalisadorNvidia` (integrate.api.nvidia.com, `/v1/chat/completions`), modelo padrão `qwen/qwen4-35b-a3b`, `enable_thinking` ligado (`NVIDIA_THINKING=0` desliga), sem streaming, `<think>` descartado. Painel: opção "NVIDIA", `NVIDIA_API_KEY`/`NVIDIA_MODEL`, `--autorizar-ia-externa nvidia`. Testes com HTTP simulado em `tests/test_llm_nvidia.py`; chamada real não testada (host fora da rede da nuvem). Pendente: confirmar o identificador do modelo no catálogo da conta.

### Qdrant real (15/12/2026)
- Cluster do usuário (sa-east-1, AWS) liberado na rede da configuração "revisornfe"; chaves salvas como Network secrets (Qdrant: cabeçalho `api-key`; Gemini: `x-goog-api-key`). Nesta nuvem o Python precisa do túnel pelo proxy da sessão e do cabeçalho de chave ausente (script auxiliar fora do repositório).
- Ingestão: `--pasta` aceita várias pastas (1241 trechos), `--lote` (padrão 100; chave gratuita: 20), `--cache-vetores` retoma após a cota. Embeddings repetem após HTTP 429.
- Bloqueio: a chave gratuita do Gemini tem 1000 embeddings/dia e foi esgotada em 15/12 pelas tentativas. Cluster ainda vazio. Próximo: rodar com `--cache-vetores` em dois dias (ou ativar faturamento) e então `python -m revisor_fiscal.rag.avaliacao --motor gemini --via qdrant --minimo 0.90`.
- **15/12/2026 — índice publicado** com embeddings NVIDIA (`nemotron-3.5-embed-1b`, 1024 dim.): `legislacao_v1`, 1241 pontos, alias `legislacao`. Avaliação real: pass@5 91,8% (meta 90%), contra 79,6% da busca lexical. Painel: `RAG_EMBEDDINGS=nvidia` + `NVIDIA_API_KEY`. Correções do dia: porta 443 por padrão no Qdrant em HTTPS, nota mínima por modelo (NVIDIA 0,25), `--motor nvidia`, `--cache-vetores`, repetição após 429. Gemini descartado para o índice (cota gratuita de 1000/dia). Pendente: calibrar a nota mínima com o gabarito do contador; testar o painel na máquina da empresa.

## Calibração do corte NVIDIA
Nota mínima 0,25 → 0,37 (recall 97% dos certos, ~43% do ruído cortado, pass@5 90,5% com o corte aplicado). Ver .claude/evals/rag-legislacao.md.

## Teste com NF-e real Spal 25015018 (15/12/2026)
- 36 itens (sucos, néctares, refrigerantes), revisada, 0 erros, 78 alertas. Totais do XML conferem.
- Falha corrigida: SP020390 em NCM excluído do art. 39 passava calado. Item 25 (suco de laranja, NCM 2009.12, CST 20, pRedBC 33,33) agora gera alerta: o inciso XIII exclui o código 2009.1. Teste: `tests/test_art39_ncm_excluido.py`.
- Observação: o infCpl da nota cita "INC XIV ART 39"; pelo texto do artigo, 2202.99 é o inciso XVI e o capítulo 20 é o XIII (XIV é o capítulo 21). O motor indica XVI/XIII.
- Parecer real com NVIDIA (`qwen/qwen4-35b-a3b`, confirmado no catálogo): chamada simples ok (2,4 s); parecer de exemplo.xml rejeitado duas vezes pela trava de valores: 1ª por NCM com pontos (corrigido), 2ª por valor inventado (1.475, trava correta). Pendente: medir a taxa de pareceres aceitos com esse modelo.

## Teste com NF-e real Bimbo 651937 (15/12/2026)
- 35 itens (pães, tortilhas, salgadinhos), revisada, 0 erros. Totais conferem.
- Cesta básica: art. 3º, XIV, do Anexo II coberto (pão de forma 1905.90.10, especiarias 1905.20.90, bisnaga 1905.90.90 com "BISNAGA" na descrição). 22 alertas "sem correspondência" viraram 18 de pão de forma e 4 de bisnaga compatíveis; carga 12% × (1 − 41,67%) = 7% confere. Frutas/chocolate/cobertura na descrição pedem conferência. Teste: `tests/test_cesta_art3_xiv.py`.
- Decidido (usuário, 15/12/2026): a ressalva "sem adição de frutas e chocolate e nem recobertos" alcança o pão de forma; com essas palavras na descrição o item fica fora do XIV. Texto conferido no PDF oficial do art. 3º. Pendente: demais incisos do art. 3º; DN SRE-01/22 (pão de alho).

## Classificação dos alertas do art. 3º XIV e do SP020390 fora do art. 39 (16/12/2026)

- As mensagens novas do art. 3º, XIV e do SP020390 fora do art. 39 caíam em `NAO_CLASSIFICADO` e na classe "alerta informativo". Com isso, "produto fora do inciso" aparecia ao lado de "produto compatível".
- Códigos novos em `regras.PADROES`:
  - `CESTA_ART3_COMPATIVEL`: informativo.
  - `CESTA_FORA_INCISO_INDICIO`: indício.
  - `CESTA_BISNAGA_CONDICAO`: informação complementar.
  - `ART39_FORA_ARTIGO_INDICIO`: indício.
- `CESTA_SEM_CORRESPONDENCIA` passou a "enquadramento inconclusivo".
- Notas reais:
  - Spal: o item 25 (suco de laranja com SP020390) agora é indício.
  - Bimbo: os 22 pães compatíveis formam um grupo informativo.
  - Nenhuma das duas tem mais `NAO_CLASSIFICADO`.
- Fonte: RICMS/SP, Anexo II, art. 3º e art. 39 (https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx, .../an2art039.aspx).
- Pendente: o painel ainda lista `alertas` em texto corrido. Ele deveria exibir `consolidacao.causas`, com os grupos que pedem ação antes dos informativos.

## IVA-ST oficial da indústria alimentícia: Portaria SRE 12/2026 (16/12/2026)

- `iva-st-sp.json`: tem os 69 itens do Anexo Único (CEST 17.xxx, Anexo XVI da CAT 68/19), extraídos do PDF enviado pelo usuário.
  - Vigência: de 01/05/2026 a 31/03/2027 (revogada pela SRE-54/26).
  - Os itens 21, 22, 23 e 30 foram revogados pela SRE-52/26 e valem até 31/01/2027.
- `revisor_fiscal/iva_st_sp.iva_st_oficial(cest, emissao)` devolve o IVA-ST e a referência ao item da portaria.
- `entrada._impostos_na_entrada`: quando a tabela da loja não informa IVA, usa o IVA oficial no cálculo do art. 426-A, aplicando o IVA ajustado.
  - CEST listado na portaria e na vigência = mercadoria na ST em SP.
  - Se a tabela da loja disser `st=não`, ela prevalece.
- Pendências:
  - Portaria SRE-54/26 (IVA a partir de 01/04/2027).
  - Portarias dos demais segmentos.
  - Conferir a descrição do CEST (limites de embalagem e exceções).
  - Portaria CAT 10/2026 e SRE 32/2026, que seguem pendentes no corpus.
- A Portaria CAT 10/2020, enviada antes, foi lida e não incorporada: é dos eletrônicos e foi revogada em 01/10/2023.

## Portaria SRE 54/2026 conferida no texto do ato (16/12/2026)

- Texto colado pelo usuário. A partir de 01/04/2027 revoga:
  - o Anexo XVI (alimentícios) e o Anexo XXII (eletrônicos) da CAT 68/19;
  - os itens 13, 13.1, 13.2 e 15 do Anexo III;
  - as Portarias SRE 12/26 e 32/26 (IVA-ST).
  - O estoque segue a Portaria CAT 28/20.
- Os Anexos XVI e XXII já estavam em `st-exclusoes-sp.json`. Foram acrescentados os itens do Anexo III:
  - CEST 03.013.00, 03.013.01, 03.013.02 (energéticos) e 03.015.00 (isotônicos);
  - a correspondência com o CEST foi conferida no texto consolidado da CAT 68.
- `iva-st-sp.json` já termina em 31/03/2027, coerente com a revogação da SRE 12/26.
- A Portaria SRE 32/2026 (IVA-ST dos eletrônicos) deixa de ser pendência para notas a partir de 01/04/2027. Continua faltando para notas de 26/06/2026 a 31/03/2027.
- Não coberto: o item 14 do Anexo III (03.014.00), revogado em 2021 (CAT-57/21), e outras revogações anteriores a 2026.

## IVA-ST dos eletrônicos: Portaria SRE 32/2026 (16/12/2026)

- `iva-st-sp.json` passou a ter uma lista `portarias`: SRE 12/2026 (alimentícios, 69 itens) e SRE 32/2026 (eletrônicos, 97 itens).
  - Vigência da SRE 32/2026: de 01/08/2026 a 31/03/2027.
  - Os itens 2 a 11 foram revogados pela SRE-34/26, a partir de 01/10/2026.
  - Os itens 1, 15, 27, 66, 73, 74 e 75 foram revogados pela SRE-52/26, a partir de 01/02/2027.
- Como a tabela foi lida e conferida:
  - leitura com pdfplumber;
  - os 63 IVAs comparáveis são iguais aos da extração em texto;
  - os 7 CEST revogados pela SRE-52/26 batem com `st-exclusoes-sp.json`.
- Entrada: quando a ST vem da portaria, o motivo do CFOP 2.403 e o aviso de compra interna citam a portaria, e não a tabela da loja.

## Conferência do catálogo de exclusões com a CAT 68 consolidada (16/12/2026)

- O texto consolidado da CAT 68/19 foi colado pelo usuário, com as alterações até a SRE-54/26. Comparei as revogações de 2026 com `st-exclusoes-sp.json`:
  - SRE 64/25, SRE 9/26, SRE 19/26, SRE 34/26, SRE 52/26 e SRE 54/26: tudo coberto, com uma exceção.
  - A exceção é o **Anexo IV (sorvetes; CEST 23.001.00 e 23.002.00)**, revogado pela SRE 9/26 a partir de 01/07/2026. Foi acrescentado.
- Decisão do usuário (16/12/2026): considerar só as portarias vigentes nos 2 meses anteriores à data de uso. As tabelas históricas de IVA (SRE 43/23, SRE 59/23) e as revogações antigas (CAT-57/21 e anteriores) ficam fora do escopo.
- Ainda na ST depois de 01/04/2027, sem base de cálculo oficial no revisor:
  - Anexo III: refrigerantes, cervejas, chope e xaropes. A base é por pesquisa de preços (portaria específica, não enviada).
  - Anexo I: fumo.
  - Anexo II: cimento.
  - Anexos V e VI: veículos.

## Prazo do ICMS-ST na entrada: RICMS Anexo IV e art. 277, § 4º (16/12/2026)

- Anexo IV (arts. 1º a 3º), PDF enviado pelo usuário: define os CPR por CNAE.
  - Para o imposto **retido** por ST, o art. 3º, § 1º, manda usar o CPR 1200 (dia 20 do mês seguinte).
  - O anexo **não** fixa o prazo do art. 426-A (recolhimento pelo destinatário na entrada), e o texto do 426-A não está no corpus.
  - Por isso, `acordos-st-sp.json > prazos.entrada_426a` continua sem dia, e o regime normal segue com "prazo não configurado".
- Simples Nacional: o art. 277, § 4º, 2 (corpus, Livro II) afasta a antecipação do 426-A e manda recolher em GARE até o último dia do segundo mês subsequente ao das entradas.
  - Implementado em `acordos_st.vencimento_entrada_simples`, usando a emissão como aproximação da entrada.
- Atualização (mesmo dia): chegou o texto dos arts. 426-A a 426-C. O art. 426-A, § 4º, define os dois prazos:
  - item 1, regime normal (RPA): recolher na entrada no território paulista. Implementado em `vencimento_entrada_rpa`, usando a emissão como aproximação. Um prazo de regime especial (Portaria CAT 16/08), se configurado em `prazos.entrada_426a`, tem prioridade.
  - item 2, Simples: confirma a regra do art. 277, § 4º, 2. A citação ao 426-A no texto do cálculo está correta.

## Tabela de preços de bebidas (Portaria SRE 27/2026)
- `precos-bebidas-sp.json`: 1829 linhas dos Anexos I a III, Capítulo I, com as alterações das SRE-41/26, 42/26 e 45/26, além dos IVA-ST do Capítulo II. Vigência de 01/07/2026 a 31/12/2026.
- `revisor_fiscal/precos_bebidas.identificar`: devolve a linha única por CEST, embalagem, faixa de volume e marca. Fica sem resposta (None) para pack, marca genérica, ambiguidade ou data fora da vigência.
- Pendente: ligar ao `pmpf.py` (hoje com 7 linhas curadas à mão) e trocar o IVA "66.00" fixo pelos valores do JSON. Também falta a tabela de 2027, quando for publicada.

## PMPF ligado à tabela completa da SRE 27/2026
- `pmpf._linha_unidade`: se nenhuma das linhas curadas serve, busca a linha em `precos_bebidas.identificar`, passando a data de emissão. Caixa e pack na descrição são aceitos, porque a conta usa o qTrib em unidades.
- A tabela completa só confirma bases. Se a base diverge de uma linha achada automaticamente, o item fica inconclusivo com o motivo, não divergente: pode ser uma submarca de linha genérica, como a Malzbier Brahma, que pertence a "Outras - AMBEV (6)".
- Marca: as duas primeiras palavras da marca são obrigatórias e vence a linha com mais palavras presentes. Versões ZERO, DIET, LIGHT e SEM AÇÚCAR exigem linha própria. One way (OW) conta como vidro não retornável.
- IVA de referência: 140% para cerveja (Anexo III, Cap. II) e 66% para refrigerante. O JSON é a fonte.
- Nota real 120551: 17 itens passaram de "fora do recorte" para verificado, com base exata; 2 ficaram inconclusivos (Malzbier e Corona 269 com valor ≥ 90%). O golden foi regravado.
- A fixture sintética `st_pauta_ibscbs.xml` trocou "SKOL" por "CERVEJA SINTETICA" para continuar fora da tabela.
- Pendente: energéticos (NCM fora do recorte local); IVA do varejista de outro estado; notas de rodapé de sabores.

## Guia para outra IA
- `docs/HANDOFF-IA.md`: divisão de trabalho (extração de dados por outra IA, lapidação pelo Claude), formatos e pendências.

## Cobertura: versão atual × versão sem Qdrant/embeddings (16/12/2026)
- Base de comparação: `585cd00`, último commit antes do RAG. Mesmas 7 notas: 5 reais anonimizadas, mais Ambev e exemplo.xml.
- Motor determinístico: o RAG não entra na revisão. Só alimenta o parecer de IA do painel. A única diferença veio da tabela SRE 27:
  - PMPF verificado: de 11 para 28 conferências.
  - PMPF fora do recorte: de 45 para 26.
  - PMPF inconclusivo: de 0 para 2.
  - Modalidade da base ST (art. 2º, III): de 33 para 15 conferências, porque esses itens agora passam pela linha da portaria.
- Busca de legislação, 294 perguntas:
  - lexical (sem embeddings), medida hoje: pass@5 79,6%, pass@1 56,5%;
  - NVIDIA + Qdrant com corte 0,37, medida em 15/12: pass@5 90,5%, pass@1 80,3%.
  - Reavaliar a NVIDIA hoje falhou: a API de embeddings não respondeu nesta nuvem.

## Legislação complementar no RAG (16/12/2026)
- Os 19 PDFs enviados pelo usuário viraram `corpus/legislacao-complementar/` com 847 trechos, gerados por `tools/importar_pdfs_corpus.py`:
  - LC 214/2025 e LC 224/2025;
  - Lei 10.147/2000;
  - Convênio ICMS 142/2018;
  - RICMS/SP, Anexo VI;
  - Decretos 46.082/01, 51.597/07 e 63.208/18;
  - DN SRE 1/2022;
  - Portarias CAT 28/20 e 68/19 e SRE 9, 12, 19, 20, 27, 32, 34 e 54/26.
- As tabelas das portarias ficaram de fora, porque já estão nos JSON de dados. Dispositivo repetido (redação antiga) mantém só a última versão.
- Vínculo cBenef → artigo: agora aceita decreto estadual (TDD em `tests/test_vincular_decretos.py`). Passou de 294 para 298 de 315 (SP018000, SP028000, SP040100 e SP058810).
- Qdrant: coleção `legislacao_v2` com 2088 pontos (NVIDIA, 1024 dimensões). O alias `legislacao` foi trocado para ela; a `legislacao_v1` continua no cluster para rollback. Reaproveitei o cache `rag-vetores-nvidia.jsonl`, então só os 847 trechos novos geraram embeddings.
- Avaliação nas 294 perguntas: pass@5 90,5% (igual à v1), pass@1 79,3% (v1: 80,3%) e MRR 0,841. O corpus 70% maior não piorou a busca.
- Pendente:
  - conferir as URLs das portarias e da DN (seguem o padrão do portal);
  - PDF do Decreto 63.208/18 sem o art. 1º-A (SP058830);
  - perguntas de avaliação para IBS/CBS, Anexo VI e Convênio 142;
  - Leis 10.485/02 e 10.833/03.
- Nesta nuvem, a ingestão roda com um túnel pelo proxy da sessão (script auxiliar fora do repositório).

## Lote real da loja 1 (651 NF-e de entrada, 01 a 16/12/2026)
- Os XMLs ficaram só no scratchpad e não foram commitados. Todas as notas foram revisadas, sem exceção, em cerca de 4 s.
- Correção: o alerta da bisnaga escreve o NCM com pontos e ficava "NAO_CLASSIFICADO" (14 alertas). Regex ajustada com teste (RED/GREEN).
- 93 notas com indício de erro do fornecedor. Os mais frequentes:
  - SP020030 (cesta) com carga de 12%: 32 notas;
  - CST de IPI de entrada em nota de saída: 18;
  - ST retida em CEST já excluído da ST: 14;
  - ST retido anteriormente incoerente: 13.
- Conferi à mão no XML:
  - 2 notas com ST que, pela fórmula, daria zero;
  - 1 nota com pRedBCST 100% e vBCST positivo;
  - 1 nota com pRedBC declarado e não aplicado;
  - 1 nota sem grupo de ICMS (CFOP 5116).
- Ruído por falta de parâmetro ou dado:
  - regime da loja: com Lucro Real, saem 651 alertas de regime e 398 do art. 39;
  - IBS/CBS (1231): a tabela de redução por cClassTrib só cobre 000001 e 200003; faltam 200014, 200034, 410xxx e outros (fonte: dfe-portal.svrs.rs.gov.br, fora da rede daqui);
  - PIS/COFINS por NCM (1128) pede confirmação da hipótese.
- Pendente: o gabarito do usuário (quais notas estão erradas) para medir acerto e falso positivo; o regime da loja; a tabela cClassTrib.
- Usuário confirmou em 16/12/2026: a loja 1 é do Lucro Real. Com esse regime, o lote perde 1049 alertas (651 de regime pendente e 398 de destinatário do art. 39); os 14 erros continuam. O painel grava o regime por CNPJ do destinatário depois da primeira revisão declarada (`historico.salvar_perfil`), sem mudança de código.

## Tabela oficial de cClassTrib (16/12/2026)
- `cclasstrib-oficial.json`: 173 classificações de IBS/CBS, com vigência e redução por tributo (CBS, IBS UF, IBS município). Gerada por `tools/importar_cclasstrib.py` a partir das migrações SQL do repositório público da calculadora oficial (ReceitaFederal/calculadora-rtc-regime-regular, commit `0d4b073`, de 26/11/2026).
- Ficaram de fora as situações 19 a 25, que são do Imposto Seletivo: ele reutiliza os mesmos códigos a partir de 2027.
- `ibscbs.reducao_oficial` substitui o recorte fixo, que só tinha 000001 e 200003. Para classe coberta, confere o percentual por tributo e a alíquota efetiva. Testes em `tests/test_cclasstrib_oficial.py`.
- Lote da loja 1, com Lucro Real: os alertas de IBS/CBS caíram de 1639 para 398 (o total de alertas foi de 5085 para 3844). Nenhuma divergência nova: todas as reduções declaradas pelos fornecedores batem com a tabela oficial.
- Os 398 restantes são de mérito: o enquadramento do produto no art. 125 e no Anexo I da LC 214 (200003, cesta).
- Pendente: atualizar a tabela a cada nova migração da calculadora; ajustes e redutores ainda não são usados.

## 2026-12-16 — Entrega G1 (outra IA) integrada
- Nenhum ato de 2027 publicado até 16/12/2026 (G1 segue aberto; reconsultar na virada do ano).
- vigencias.json: textos `pendente` de cesta_art3/art39 atualizados.
- Corpus: Capítulo II dos Anexos I–III da Portaria SRE 27/2026 (IVA-ST), vigência aberta; Portaria SRE 27 sem fim (art. 2º segue vigente). 2091 trechos.
- pmpf: contingência de 2027 (art. 2º, IV) — preço tabelado vira inconclusivo pedindo conferência; IVA-ST 66%/140% conferido sem a regra dos 90%.

## 2026-12-16 — G11: cBenef 298 → 310 de 315
- Coleta da outra IA (12 PDFs Sefaz/Confaz): Decretos 51.608, 51.624, 53.051, 54.904, 55.901, 58.977, 59.302, 62.647, 63.208 (agora da Sefaz, com art. 1º-A), RICMS Anexos VIII e XIX (arts. 7º–10), Convênio ICMS 36/2016.
- Importador: nesses textos a redação vigente vem antes das anteriores (PRIMEIRA_REDACAO).
- Vinculador: "Convênio/Protocolo ICMS N/AAAA" → cláusula primeira.
- Pendentes: Protocolo ICMS 35/2018 (SP058826) sem texto; 4 genéricos SP099xxx sem dispositivo; vigência 31/12/2026 de 51.624, 62.647 e 63.208.

## 2026-12-16 — Coleta G2/G12/cBenef (outra IA)
- Corpus: Protocolos ICMS 35/2018, 108/2013 e 28/2009 (redações de 2026), Leis 13.097/2015, 10.925/2004 e 10.865/2004, Decreto 8.442/2015, IN RFB 2.121/2022.
- cBenef: 311/315 (faltam só os 4 genéricos SP099xxx).
- acordos_st: novo estado `excluido` (CEST nas exceções expressas do protocolo) → alerta diz que a loja recolhe na entrada (art. 426-A). Lote loja 1: 128 de 134 alertas de ST com essa resposta. Exceções da tabela conferidas com o texto oficial dos Prot. 108/13 e 28/09: iguais.
- Não usados: Anexo VI do RICMS (tabela antiga, não permite declarar PR/MG completas); "ncm tablea.pdf" (sem fonte oficial nem vigência); Conv. 142 e LC 214 já estavam no corpus — as tabelas de anexos (CEST, LC 214) ficam para a estruturação de dados.

## 2026-12-16 — G2: PIS/COFINS por NCM (1155 → 260 alertas no lote loja 1)
- Transferência entre estabelecimentos (CFOP x151/x152/x408/x409) sem CST tributado: verificado (sem receita; Leis 10.637/2002 e 10.833/2003, art. 1º). 594 alertas eram isso.
- Bebidas frias (Lei 13.097/2015, lida no corpus): indústria/importador/atacadista tributam (art. 25); zero só para o varejista (art. 28, § 1º, I exclui quem industrializa). CST 01/02 → verificado; indústria (x101/x401) com CST 04/06/07 → novo PIS_COFINS_NCM_BEBIDA_FRIA.
- Condição pela descrição (mapa: `confirma`, `fora`, `excecao_estreita`): leite fluido/fermentado/bebida láctea com CST 06, queijos da lista do inciso XII com CST 06, creme de leite e pães que não são pão comum (Ex 01) tributados → verificado.
- Itens conclusivos no lote: 51,4% → 61,9%.
- Pendente (contador): iogurte com polpa/ingredientes (≈190 alertas) — entra no "leite fermentado" do inciso XI? Palavras-chave do mapa a validar.
- Decisão do usuário (16/12/2026): iogurte, com ou sem polpa, tratado como leite fermentado (inciso XI, alíquota zero); registrado no mapa como pendente de confirmação do contador. Lote: PIS/COFINS NCM 260 → 120; itens conclusivos 64,1%.

## 2026-12-16 — G3: snapshot CEST refeito a partir do PDF do Convênio 142
- Página HTML do CONFAZ: host liberado no ambiente, mas o site derruba a conexão TLS desta rede. Novo `tools/importar_cest_pdf.py` lê o PDF impresso da página (pdftotext sem -layout).
- Redação vigente com início dos efeitos; redações encerradas com fim; "sem efeitos" e "REVOGADO" descartados; anexo pelo cabeçalho (para no XXVII, que não é catálogo).
- Snapshot: 1147 registros lidos com vigência + 24 mantidos do anterior (páginas com células fora de ordem). Sem anexo: 425 → 5. Sem vigência: 1475 → 24. CEST distintos: 969 → 1041.
- Lote loja 1: CEST_SEM_CORRESPONDENCIA 112 → 63. Aviso do snapshot não lista mais contagem zero.
- Pendente: os 24 sem vigência (ler à mão ou com o HTML); CEST_AUSENTE_CANDIDATOS (423) depende de casar a descrição do produto com a do anexo.

## CEST: casamento da descrição com o anexo (2026-12-17)
- `cest.casar_descricao` compara a descrição do produto com as linhas candidatas do Conv. ICMS 142/2018 (núcleo, exceções, embalagem, capacidade).
- Uma linha → CEST_OBRIGATORIO_AUSENTE "CEST X"; família → "CEST A ou B" (depende de embalagem ou capacidade); nenhuma linha compatível e sem indício de ST no XML → sem alerta (vai só para `pesquisa_cest`).
- Lote loja 1: CEST_AUSENTE_CANDIDATOS 423 → 5; CEST_AUSENTE_ST 97 → 33; CEST_OBRIGATORIO_AUSENTE 0 → 200.
- Pendente: o contador precisa validar o casamento por palavras (regra heurística; a fonte é o Anexo do Conv. 142/2018).

## Entrega da outra IA: CEST e LC 214 (2026-12-17)
- CEST: vigências dos 21 CEST pendentes (Conv. 142/2018 compilado, Confaz, 16/12/2026). O catálogo não tem mais registro sem vigência nem sem anexo.
- IBS/CBS: `lc214-anexos.json` (Anexos I, VII, VIII e XV, Planalto) ligado ao cClassTrib 200003/200034/200035/200014.
  - NCM fora do anexo → divergência.
  - Exclusão por código → resolvida pelo NCM; exclusão por espécie ("exceto os cogumelos… classificados") → pela descrição.
  - "Em conformidade com a legislação específica" → não bloqueia. "Sem adição de açúcar" → presumida se a descrição não cita açúcar, xarope ou calda.
  - Lote: IBSCBS_ENQUADRAMENTO_PENDENTE 398 → 96; divergências novas 37 (tomate com código da cesta, cebola seca no XV etc.). Conclusivos 67,7% → 70,3%.
- Pendente: integrar `anexo2-art3-art39.json` e `acordos-st-pr-mg.json` (mesma entrega); o contador deve validar as presunções acima.

## Art. 3º, art. 39 e ST com PR e MG (2026-12-17)
- `anexo2-art3-art39.json` (Sefaz, 16/12/2026). `cesta.inciso_art3`: incisos com NCM pelo texto; incisos sem NCM pela descrição (palavras do inciso, primeira palavra, códigos internos ignorados).
  - Ressalvas: XX sem cacau, recheio ou cobertura; XXI pão francês; XVIII mistura para panificação. VIII por NCM 0302 a 0305.
  - Produto compatível com o inciso → sem alerta (resta a carga de 7%). Fora de todos os incisos → conclusão (SP020030 indevido).
- Art. 39: SP020390 declarado com carga de 12%, destinatário conhecido e produto fora do art. 3º → sem alerta de hipótese.
- `acordos-st-sp.json`: PR e MG em `ufs_mapeadas` (Confaz, 16/12/2026); só as direções UF → SP e SP ↔ UF.
  - Ato sem lista de CEST → `escopo: ncm_descricao` → `nao_mapeado` citando o ato (não prova acordo nem ausência).
- Lote: CESTA_SEM_CORRESPONDENCIA 281 → 81; CESTA_ART3_COMPATIVEL 127 → 0; ART39_HIPOTESE 398 → 104. Conclusivos 70,3% → 79,2%.
- Pendente: o contador deve validar as palavras do art. 3º; falta o CEST dos atos de ST com escopo por NCM.

## Piloto de embeddings no motor: CEST e art. 3º (2026-12-17)
- `revisor_fiscal/semantica.py` + `vetores-oficiais-nvidia.json` (1117 linhas oficiais, int8, 1,6 MB; gerado por `tools/gerar_vetores_oficiais.py`). Sem dependência nova.
- Calibração no lote da loja 1:
  - famílias de CEST (várias linhas): a vantagem fica em ~1,0–1,1 e não desempata;
  - linha única: acerta ~3 em 4 (erra pururuca/torresmo → carne fresca, saco cristal → saco de lixo);
  - art. 3º: com os limiares, erra mais do que acerta (água de coco → água mineral, camarão → pescados, pão de leite → leite em pó). **Não ligado.**
- Ligado só no sentido seguro: CEST "nenhuma linha por palavra" + linha semanticamente próxima (limiar 0,18 e vantagem 1,35) → volta a alertar (`cobertura_insuficiente`, com a similaridade no texto). Nunca conclui.
- Painel: `_semantica_da_nota` com as mesmas condições do RAG (provedor externo autorizado e chave NVIDIA).
- Lote: CEST_AUSENTE_CANDIDATOS 5 → 32 (27 itens deixam de passar em silêncio); conclusivos 79,2% → 78,8%.

## Grau de prova e as duas taxas (2026-12-17)
- `revisor_fiscal/prova.py`: graus comprovado_nota, comprovado_norma, presumido, hipotese e refutado; `coletar` (campo `provas` de cada item) e `resumo_provas` (`provas_resumo` do resultado).
- Origens:
  - CEST: linha idêntica, NCM com linha única ou NCM fora dos anexos → comprovado_norma; casamento por palavras ou declarado entre várias linhas do NCM → presumido.
  - IBS/CBS (anexos da LC 214): sem condição → comprovado_norma; requisito genérico, "sem açúcar" ou espécie pela descrição → presumido; condição pendente → hipotese; fora do anexo → refutado.
  - PIS/COFINS: transferência → comprovado_nota; condição pela descrição (inclusive iogurte) → presumido.
  - Art. 3º: NCM do inciso → comprovado_norma; descrição ou inciso XIV → presumido. Art. 39 sem alerta → presumido (capítulo do NCM).
- Catálogo CEST: cobertura histórica atestada (2019-01-01 até a consulta, 16/12/2026) e `registros_lidos` corrigido.
  - NCM fora dos anexos passa a ser "dispensado" (sem CEST) ou "divergente" (com CEST). Depois de 16/12/2026, volta a lacuna até o catálogo ser atualizado.
- Lote loja 1: comprovados 41,2%; presumidos 37,8% (CEST 1747, IBS/CBS 355, PIS 326, art. 3º 219, art. 39 216); sem conclusão 21,1%.
- Pendente: o parecer da IA respeitar o grau (não chamar presumido de comprovado); fila de confirmação por produto.

## Parecer respeita o grau de prova
- llm_analyzer: itens levam `provas` ao contexto; fundamento de regra cujo tema tem prova presumida/hipótese (e conferência não concluída) recebe prefixo "Enquadramento presumido|hipótese pelo motor (base)" e a certeza "comprovado" é rebaixada.
- Teste: tests/test_llm.py::test_parecer_nao_chama_de_comprovado_enquadramento_presumido_pelo_motor.

## Casar informações: cruzamento de sinais do CEST e fila de confirmação por produto
- cest.py: CEST declarado entre várias linhas do NCM vira comprovado_norma quando NCM, palavras da descrição (único) e similaridade semântica concordam na linha declarada. Sinal isolado continua presumido.
- revisor_fiscal/confirmacoes.py: `chave_produto` (GTIN válido ou CNPJ+cProd), `aplicar` (confirmado → comprovado_norma; rejeitado → refutado com alerta) e `fila` (presunções agrupadas por produto e tema).
- reviewer.revisar(confirmacoes=...) e `chave_produto` em cada item.
- Lote loja 1: 55 provas de CEST promovidas (os itens seguem presumidos pelo art. 3º). Fila: 2446 decisões cobrem 4098 presunções; as 500 primeiras cobrem 44%.
- Pendente: persistir as decisões no painel; examinar 434 itens em que as palavras apontam linha diferente do CEST declarado.

## Fila de produtos no painel
- Tabela `confirmacoes_produto` (historico.py): `confirmacoes_produto`, `decidir_produto`, `fila_produtos` (presunções das revisões gravadas, sem as já decididas).
- painel.py: GET/POST `/api/fila-produtos`; a revisão de XML passa as decisões gravadas para `revisar(confirmacoes=...)`.
- Tela `/fila-produtos` (web/js/fila.js): Confirmar/Rejeitar por produto e tema. Verificada no navegador.
- Pendente: desfazer decisão pela tela; filtro por tema/fornecedor; revisões antigas sem `chave_produto` só entram na fila ao revisar de novo.

## Matriz de cruzamentos (17/12/2026), etapa 1: reproduções da seção 4
- validators.conferir_campos_grupo_icms: pRedBC em ICMS00/10 (erro); CST 20/70 com pRedBC ausente/zero/inválido (pendência); grupo com cobrança de ST sem vBCST/pICMSST/vICMSST (erro).
- integridade.alertas_cfop_cst: inversa — CST 10/30/70 ou CSOSN 201/202/203 com CFOP de venda sem ST.
- prova.resumo_provas: item sem nenhuma prova conta como `nao_avaliados`, não como comprovado.
- Códigos novos: GRUPO_ICMS_PREDBC_INDEVIDO, GRUPO_ICMS_REDUCAO_SEM_PERCENTUAL, GRUPO_ICMS_ST_INCOMPLETO, CST_ST_CFOP_SEM_ST. Golden regenerado (exemplo.xml e csosn_201).
- Lote loja 1: nenhum achado novo (sem falso positivo); taxas inalteradas.
- Pendente: demais itens P0 da matriz (C07, C10, C21, C24, C25, C29, C31 etc.) e mapa completo de campos por grupo/versão do leiaute.

## Matriz de cruzamentos, etapa 2: C21 e C24 (C25 já coberto)
- diferimento.conferir_diferimento(vbc=, aliquota=): vICMSOp = vBC × pICMS, além das contas de vICMSDif e vICMS.
- credito_simples: CSOSN 101/201 sem pCredSN e vCredICMSSN → estado "incompleto" e alerta CREDITO_SIMPLES_INCOMPLETO (no 900 continua opcional).
- C25 (CST PIS/COFINS × grupo) já era verificado por pis_cofins._conferir/GRUPO_POR_CST.
- test_interestadual: o item sintético de CST 51 herdava vBC incoerente com vICMSOp; base corrigida para 100,00.
- Lote loja 1: nenhum achado novo; taxas inalteradas.

## Matriz de cruzamentos, etapa 3: C31
- ibscbs.conferir_ibscbs: esfera sem alíquota ou valor deixa o grupo "inconclusivo" (com `faltantes`), em vez de "verificado" pelas demais esferas.
- C29 já coberto: CST × cClassTrib (prefixo), tabela oficial de reduções, alíquota efetiva e CST 410 sem valores.
- Lote loja 1: sem mudança (grupos completos).
- Pendente P0: C07 (modBC/composição da base própria), C10 (carga esperada por CST), C05 (separar S de H), C32–C35.

## Matriz de cruzamentos, etapa 4: C07 e C10
- C07: parser lê modBC (`Item.modalidade_base`). icms.conferir_base_icms só recalcula pelo valor da operação no modBC 3 (ou ausente). modBC 0/1/2 com base igual ao valor da operação: "verificado" com `observacao` (modalidade declarada não corresponde); base diferente: "inconclusivo".
- Lote loja 1: 258 itens com modBC 0, todos com base = valor da operação (margem zero na prática).
- C10: aliquotas_sp.conferir_aliquota_interna — CST 00/10, operação interna SP, pICMS < 18%, sem cBenef e NCM sem essa alíquota nos arts. 53–55-A → alerta ALIQUOTA_INTERNA_SEM_FUNDAMENTO. Lote: 3 alertas (torresmo/pururuca a 4,5%); os 110 itens a 12% estão mapeados no art. 54.
- Pendente: condições de cada inciso das alíquotas internas; refazer margem/pauta da base própria.

## Matriz de cruzamentos, etapa 5: C05 e C32
- C05: conferir_campos_grupo_icms separa ST cobrada (vBCST/vICMSST) de retida (vICMSSTRet): cobrança em ICMS60/ICMSSN500 e retenção em grupo de cobrança viram erro estrutural.
- C32: integridade.conferir_sentido_operacao — tpNF 1: idDest × UFs e idDest × primeiro dígito do CFOP (1→5, 2→6, 3→7); CFOP malformado fica para a regra própria.
- Lote loja 1: tudo coerente, nenhum achado novo.

## Matriz de cruzamentos, etapa 6: C33
- integridade.conferir_consumidor_final: indFinal=1 em compra declarada para revenda/industrialização (IND_FINAL_FINALIDADE) e indIEDest 9 com IE informada em operação interna (IND_IE_DEST_COM_IE).
- Lote loja 1 com finalidade revenda: 71 de 651 notas com indFinal=1 (31 fornecedores; 2 concentram 25) e 2 com indIEDest 9.
- C34/C35 já cobertos em integridade (totais, vNF, chave, CNPJ, protocolo). Pendente: soma do IBS/CBS por NT nova, validação de esquema XSD.

## Frente GO — Fase A: cBenef de emitente goiano (17/12/2026)

Origem: coleta `coleta-legislacao-go-2026-12-17` (rar enviado pelo usuário; extraído fora do repo com `unar`).
Passos já feitos — não repetir:
1. Extração: 133 arquivos; 7 brutos falharam; `pendencias/acordos-sp-go-candidatos.json` veio vazio.
2. Importador `tools/importar_cbenef_go.py` (`python -m tools.importar_cbenef_go <in-1518-2022-gse-tabelas-fonte.json> [saida]`)
   gerou `cbenef-go-20261217.json`: 303 códigos, 6 revogados, 27 com início; CST sem cBenef 00/10/51/60; literal `SEM CBENEF` só CST 90;
   Simples (CRT 1/2/4) dispensado (IN 1.518 art. 1º par. único).
3. RED `tests/test_cbenef_go.py` (commit próprio), GREEN `revisor_fiscal/cbenef_go.py` (`carregar`, `validar_cbenef_go`).
4. `reviewer.revisar`: emitente GO deixa de receber o aviso "fora da análise" e passa pela validação goiana.
5. Códigos estáveis: CBENEF_GO_AUSENTE, _SEM_BENEF, _OUTRA_UF, _DESCONHECIDO, _VIGENCIA, _CST.
6. `pytest`: 3170 passed, 18 skipped; README de exemplo: `revisada`.

Pendente:
- Conferir dispositivo do RCTE por código (RCTE integral e Anexo IX estão em `fontes/go/brutos`, em HTML ainda não extraído).
- Fase B: ST GO↔SP (Anexo VIII e Conv. 142/2018 estão em `fontes/go/brutos`; `acordos-sp-go-candidatos.json` veio vazio).
- Fase C: destinatário GO (GO→GO, SP→GO) — o projeto hoje assume destinatária SP.
- Fase D: corpus/Qdrant de GO — só com aprovação; não mexer no índice `legislacao`.

## Frente GO — levantamento de lacunas (17/12/2026)

Correção: os brutos trazem RCTE integral, Anexo VIII (ST, 31 menções a SP), Anexo IX (benefícios, 33 menções ao PROTEGE),
Anexo XII, Anexo XVI (FUNDEINFRA, só o índice) e os Convênios ICMS 142/2018, 109/2024 e 38/2013. Faltam o Anexo XIX
e os metadados do Anexo XVII (monofásico); o Anexo VI veio vazio. Lote 1: nenhuma nota de emitente GO.

Lacunas, por prioridade, para destinatária SP:
1. vICMSDeson GO (IN 1.563/2023, efeitos a partir de 01/07/2023): isenção e redução exigem o desonerado pela fórmula e o cBenef; o Simples fica dispensado; não incidência e devolução dispensam o valor.
2. Dispositivo e condição de cada cBenef pelo Anexo IX, com a marca "exige PROTEGE" (art. 1º §§ 3º e 3º-A).
   O PROTEGE é recolhido na apuração e não aparece no XML: só dá para informar, não para acusar.
3. ST GO→SP: Anexo VIII art. 32 § 6º X e protocolos com SP, cruzados com o CEST e a MVA.
4. Adicional de 2% do PROTEGE (CTE e Anexo XIV) e FUNDEINFRA: só valem em operação interna de GO ou em produto específico; fora do escopo SP.
5. Destinatário GO (Fase C) e corpus/Qdrant (Fase D): sem mudança.

## Frente GO — vICMSDeson e PROTEGE (17/12/2026)

Passos feitos (não repetir):
1. RED em `tests/test_cbenef_go.py` (commits próprios), GREEN em `revisor_fiscal/cbenef_go.py`.
2. `erros_deson_go`: cBenef GO + CST 40 (isenção) ou 20/70 (redução) sem vICMSDeson → erro. Vale desde 01/07/2023 (IN 1.563/2023 art. 9º).
   Dispensas: CRT 1/2/4 (art. 1º par. único), finNFe 4 = devolução e CST 41 = não incidência (art. 6º).
3. `alertas_deson_go`: fórmula oficial (arts. 3º e 4º), só em interestadual (CFOP 6). AlíqN = 12%, ou 4% para origem 1/2/3/8.
   Preço = vProd + frete + seguro + outras - desconto. Tolerância: R$ 0,05 ou 0,5%.
4. `exigencia_protege` / `alertas_protege_go`: tabela curada da redação vigente do Anexo IX art. 1º § 3º (15%, 10%, 5%) e § 3º-A (LXXVIII 4%, LXXIX 7%).
   Gera só aviso: o PROTEGE é recolhido na apuração e não aparece no XML.
5. Códigos estáveis: DESON_GO_AUSENTE, DESON_GO_DIVERGENTE, PROTEGE_GO. pytest: 3175 passed; README: revisada.

Pendente:
- AlíqN interna GO com o adicional do PROTEGE (CTE e Anexo XIV) e o IPI "quando cabível" no Preço NF.
- Redações do § 3º anteriores às datas da tabela.
- PROTEGE por contribuinte (§ 3º II-A b–d e III b: soja/milho, aves/suínos, frigorífico, Produzir/ProGoiás): exige cadastro.
- Crédito outorgado (art. 11) não tem cBenef na IN 1.518, então o PROTEGE dele só aparece pelo dispositivo, nunca pela nota.
- Nenhuma nota GO no lote 1 para medir.

## Frente GO — coleta complementar do GPT (18/12/2026)

Entrada: `coleta-go-complemento-2026-12-17.zip` (587 arquivos, 228 MB), extraído fora do repo (scratchpad/go_comp).
O próprio relatório da coleta diz "PARCIAL — não liberar para importação automática".

Aproveitado (não repetir):
1. **PROTEGE:** o `protege.json` da coleta (418 remissões, 58 vigentes) bate 100% com a tabela curada em `cbenef_go._PROTEGE`. Nenhuma mudança.
2. **IPI no Preço NF:** RCTE art. 14, I / CTE art. 21, I. Na revenda ou industrialização entre contribuintes o IPI fica fora; no uso/consumo entra.
   Como a destinação não está no XML, `alertas_deson_go` aceita o valor calculado com ou sem IPI.
3. **Anexo IX:** `tools/importar_anexo_ix_go.py` gera `anexo-ix-go-20261217.json` com 47 cBenef cujo inciso começa por "saída/operação/prestação interna" e não cita "interestadual".
   O critério é mais estrito que o `interestadual=false` da coleta, que trazia casos errados, como o art. 8º XLI (7% na interestadual).
4. **Nova regra:** `alertas_interna_go` gera o alerta CBENEF_GO_SO_INTERNA quando um desses códigos aparece com CFOP 6xxx. Testes: 3178 passed; README: revisada.

Não aproveitado (pendente):
- **ST GO→SP** (`st-go-sp.json`, 326 linhas): acordos e direção não fechados, e nenhuma MVA ajustada 12%/4% confiável por CEST. Só usar depois de revisão humana.
- **Anexo IX:** NCM e apêndices (39) ainda sem validação tabular; 197 dispositivos marcados VERIFICAR.
- **Anexo XIX** (monofásico), **pautas** (painel BI sem export integral) e **Anexo VI**: só fontes brutas.
- **FUNDEINFRA:** Anexo XVI revogado, com efeitos até 31/12/2025 (Lei GO 24.133/2026). Não implementar.
- **Correção de referência:** o adicional de 2% do PROTEGE está no CTE art. 27 § 5º e no RCTE art. 20 § 6º.

## Frente GO — coleta de fechamento do GPT (18/12/2026)

Entrada: `coleta-go-fechamento-2026-12-18.zip` (467 arquivos, 75 MB), extraído fora do repo (scratchpad/go_fech).
O próprio relatório pede revisão humana antes de usar em produção.

Aproveitado (não repetir):
1. **ST GO→SP:** `conferir_exclusao_st` passou a cobrir a entrada interestadual em SP com retenção pelo remetente
   (CST 10/30/70, CSOSN 201–203 ou CFOP 6401/6403) quando o CEST saiu da ST paulista. Usa o catálogo `st-exclusoes-sp.json`, que já estava validado.
   CST 60 e CFOP 6404 ficam de fora: são ST da origem, não retenção para SP.
   No lote 1, nenhum alerta interestadual novo; os 34 ST_EXCLUIDA_SP continuam sendo internos.
2. **Anexo IX:** `tools/importar_anexo_ix_go.py --fechado` incorpora os incisos com interestadual NÃO e status CONFIRMADO, e retira os marcados VERIFICAR ou SIM.
   `anexo-ix-go-20261217.json` passou de 47 para 107 códigos; o GO811038 (art. 6º XXXIX) saiu.
3. Testes: 3180 passed; README: revisada.

Candidatos para revisão humana (não importados):
- **ST:** 611 exclusões CONFIRMADO da coleta; cerca de 60 CEST não estão em `st-exclusoes-sp.json` ou têm data de exclusão anterior.
  São Portarias CAT 57/2021, CAT 91/2021, SRE 18/2022, SRE 69/2022, SRE 64/2025, SRE 94/2025, SRE 9/2026 e CAT 68/2019 (02.024.00).
  Conferir cada ato antes de acrescentar ao catálogo.
- **ST:** só 4 linhas confirmam "remetente GO responsável" e 2 "destinatário SP"; 440 seguem VERIFICAR. A MVA ajustada 12%/4% não está comprovada.
- **Apêndices do Anexo IX:** nenhuma das 4.006 linhas liberada (3.670 VERIFICAR).
- **Pautas:** 894 linhas confirmadas, 2.863 VERIFICAR. Pauta é base mínima de GO, pouco útil para destinatária SP.
- **Anexo XIX:** 6 linhas ad rem confirmadas; combustível fora do foco atual.
- **Crédito outorgado:** 226 códigos de ajuste da EFD-GO (tabela 5.1.1 v74). Não há campo na NF-e, então não dá para conferir pela nota.
- **PROTEGE:** não há indicador na NF-e, o que confirma que a regra deve ficar só como aviso.

## Casamento interno do CEST (18/12/2026)

Diagnóstico no lote 1 (não repetir):
- O consenso por GTIN entre fornecedores diferentes resolve só 3 itens: cada produto vem de um fornecedor.
- Propagar a prova entre ocorrências do mesmo produto não muda nada: o grau já é sempre o mesmo por produto.
- Entre os itens "CEST declarado entre N linhas; descrição não conferida": em 359 as palavras isolam justamente o CEST declarado;
  em 434 apontam outra linha; em 733 nenhuma linha casa; os demais caem em família.

Feito:
1. RED/GREEN em `tests/test_confirmacoes.py` e `revisor_fiscal/cest.py`.
   Quando o NCM restringe, as palavras isolam uma linha e ela é o CEST declarado, a prova passa a comprovado_norma.
   A semântica deixou de ser exigida e virou veto: se apontar outra linha, a prova continua presumida.
2. Lote 1: 358 provas de CEST promovidas. Itens comprovados: 41,2% → 44,9% (+209); presumidos: 37,4% → 33,7%; sem conclusão: 21,4%, sem mudança.
3. pytest: 3182 passed; golden inalterado; README: revisada.

Pendente:
- Cerca de 2 das 56 linhas casadas são duvidosas por palavra genérica (ex.: "CHOCOLATE ... CACAU" → barra de cereais contendo cacau).
- Abreviações que resolveriam famílias: LN = long neck = vidro descartável; LT = lata; PET; cápsula.
- Os 434 casos em que as palavras apontam outra linha seguem sem alerta.

## Loja em GO habilitada (18/12/2026)

Feito (não repetir):
1. RED/GREEN em `tests/test_destino_go.py`.
   - `models.UFS_DESTINO_REVISADAS` passou a incluir GO, e foi criado `ROTAS_DOCUMENTAIS` (MG: SP/MG; GO: SP/GO).
   - `modo_rota_fiscal` agora devolve conferencia_documental para GO→GO e SP→GO; a rota RJ→GO continua fora_escopo.
2. `reviewer`: aviso de cobertura "GO:" listando o que é e o que não é conferido. As mensagens de fora do escopo deixaram de ter "MG" fixo.
3. `icms.conferir_aliquota_interestadual`: SP→GO espera 7%, ou 4% para importados (RSF 22/1989 e 13/2012).
4. As regras de GO já existentes (cBenef, vICMSDeson, PROTEGE, Anexo IX) valem na rota GO→GO.
   Os alertas que só fazem sentido em interestadual (Anexo IX interno, fórmula do desonerado) exigem CFOP 6.
5. README atualizado. pytest: 3188 passed; README de exemplo: revisada.

Pendente para destino GO: alíquotas internas de GO com o adicional de 2% (CTE art. 27 § 5º), ST e MVA de GO (Anexo VIII), DIFAL de GO,
cBenef SP aplicado à entrada em GO, outras UFs de origem e parâmetros do parecer por IA/RAG específicos de GO.

## CEST — etapa A: abreviações de embalagem com desempate conservador (18/12/2026)

- RED: ce97b74, `tests/test_cest.py`, com 19 casos sintéticos contra o snapshot oficial (emissão 20/11/2026); 8 falharam e 11 passaram antes da mudança.
- GREEN: `cest.py` expande LN/long neck para vidro descartável somente no contexto de cerveja/refrigerante; LONG isolado e GARRAFA sem material não significam vidro. LT após número é litro, LT independente continua lata. PET, LATA, CERV, REFRIG e cápsula(s) continuam reconhecidos. Também reconhece barril como embalagem.
- Não isola uma linha só por volume ou garrafa genérica nas famílias de bebida, nem quando LN conflita com PET/lata/alumínio/barril/retornável. NCM, palavras e CEST declarado ainda precisam coincidir; a semântica continua podendo vetar. Fonte das linhas de embalagem: Convênio ICMS 142/2018, Anexo IV (https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18), snapshot de 16/12/2026. As abreviações são convenções heurísticas de cadastro, não texto legal; homologação com contador pendente.
- Casos novos: 19/19 passaram; testes de CEST e confirmações: 41 passed. Suíte em Python 3.12/Linux: `pytest -v` 3207 passed, 1 skipped (módulo opcional de navegador, Playwright não instalado; sem mudanças de dependência). Golden inalterado. `python main.py --real --xml exemplo.xml`: revisada.
- Lote loja 1 não disponível neste ambiente: não se estimou a mudança nos 44,9% comprovados, 33,7% presumidos e 21,4% sem conclusão da medição anterior. Pendente executar a comparação nas 651 notas, revisar falsos casamentos e homologar as convenções com o contador.
- Próxima etapa: B, aviso de indício quando palavras isolarem uma linha diferente do CEST declarado (434 casos no diagnóstico anterior), com veto semântico, novo código estável e TDD. Etapa C (núcleo genérico) continua pendente.

## CEST — etapa B: indício de divergência por descrição (18/12/2026)

- RED: 108f540, `tests/test_cest.py`: 16 casos novos; antes da implementação, 4 falharam e 12 passaram.
- GREEN: `cest.avaliar_enquadramento_cest` identifica uma única linha diferente do CEST declarado quando ambas pertencem ao NCM e estão vigentes e identificadas no snapshot de cobertura histórica atestada. A semântica, quando escolhe outra linha, veta o indício; sinal ausente ou inconclusivo não veta.
- `validators.alertas_cest` emite um único alerta `CEST_DESCRICAO_INDICIO` (regra NCM_CEST, classe indício de irregularidade jurídica), diagnóstico `a_verificar`, `candidato_descricao` separado de `esperado` (nulo), grau presumido. Não troca o CEST declarado, não determina ICMS-ST e não classifica irregularidade comprovada.
- Fonte: Convênio ICMS 142/2018, cláusula 7ª e anexos (https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18), snapshot local consultado em 16/12/2026. Pendente homologar a heurística com contador e revisar os núcleos genéricos (etapa C). Conflitos com outras evidências, inclusive pauta, permanecem para conferência.
- Proteções: não duplica alerta de CEST omisso, incompatível ou divergência literal; família ambígua, embalagem contraditória, código igual, catálogo incompleto ou emissão fora da cobertura não geram este indício.
- 16/16 casos novos verdes; suíte focal 70 passed; `pytest -v`: 3223 passed, 1 skipped (Playwright opcional indisponível em Linux). Golden inalterado; `python main.py --real --xml exemplo.xml`: revisada. Sem dependências novas.
- Lote real não disponibilizado neste ambiente: os 434 casos do diagnóstico anterior são candidatos, não quantidade medida de novos alertas. O impacto em comprovados/presumidos/sem conclusão fica pendente. Não habilitar correção automática de CEST nem promover hipóteses com base no alerta.
- Próxima etapa: C (casamentos duvidosos por núcleo genérico, por exemplo chocolate com 40% de cacau × barra de cereais contendo cacau).

## CEST — etapa C: veto de identidade genérica (18/12/2026)

- Diagnóstico reproduzido no snapshot de 16/12/2026, com emissão sintética de 20/11/2026: "chocolate 40% cacau" (NCM 18063220), barra de proteína com cacau, barra sem qualificador e cereal matinal podiam selecionar CEST de barra de cereais (17.043.00 ou 17.042.00). "Bebida lata" podia selecionar energética; "creme com cacau" podia selecionar bebida alimentar.
- RED: 79b577e, 22 casos novos em `tests/test_cest.py`: 14 falharam e 8 controles passaram antes da mudança.
- GREEN: `cest.casar_descricao` mantém a pontuação, mas veta a conclusão quando uma das linhas vencedoras depende só de termo genérico ou ingrediente. Para barra de cereais exige barra e cereal; para ovos de páscoa e caixas de bombons, os componentes da identidade; para bebidas energéticas, hidroeletrolíticas e alimentares, os sinais característicos; para preparações contendo cacau, não usa o ingrediente sozinho como identidade. Retorna família sem código conclusivo, sem promover a segunda colocada nem desempatar artificialmente.
- Fonte: Convênio ICMS 142/2018, Anexos IV e XVII (https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18), snapshot versionado. É veto heurístico de descrição, não confirmação de composição ou dispensa legal de CEST/ST. Mantém o CEST declarado e não promove prova nem emite `CEST_DESCRICAO_INDICIO` pelo casamento frágil; omissão continua inconclusiva. O veto do sinal semântico da etapa B permanece. Não altera embeddings, Qdrant, catálogo legal, códigos de alerta nem dependências.
- Verificação: 22/22 novos casos verdes; testes de CEST e confirmações: 79 passed. `pytest -v`: 3245 passed, 1 skipped (Playwright opcional não instalado neste ambiente). Golden inalterado; `python main.py --real --xml exemplo.xml`: revisada. Aplicado o fluxo de diagnóstico, TDD e verificação do Superpowers.
- Pendente: medir precisão, falsos negativos e grau de prova nas 651 notas do lote 1 (não disponibilizado; 44,9% comprovados é a medição anterior, não desta etapa). Homologar as amostras e ampliar os vetos para outras famílias, sinônimos, composição e exceções. Preferir indeterminação a uma conclusão artificial; isso pode diminuir o percentual de comprovados. Etapas B e C ficam na branch de desenvolvimento até autorização de subida à main.
- Próxima etapa sugerida: D, conferência oficial dos candidatos à exclusão de ST paulista, sem importar exclusões ainda não verificadas.

## ST paulista — etapa D: lacunas históricas auditadas (18/12/2026)

- Conferidos os 60 CEST candidatos do fechamento GO no HTML oficial da [CAT 68/2019 consolidada](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-68-de-2019.aspx) e nos sete atos abaixo, consultados em 18/12/2026. Cruzamento literal anexo/item/CEST; a data é de efeitos, não de assinatura ou DOE.
- RED: 85d5e21, `tests/test_st_exclusoes_historicas.py`: 110 casos positivos (55 CEST × SP→SP e GO→SP, véspera e primeiro dia) falharam antes da mudança; 9 controles passaram.
- GREEN: 55 lacunas corrigidas em `st-exclusoes-sp.json` (52 CEST distintos novos e 3 datas antecipadas, de 440 para 492 CEST explícitos, sem contar regras por segmento). Mantida a regra/código `ST_EXCLUIDA_SP`. Mensagem e metadados esclarecem que o CEST revogado não prova por si só a dispensa da ST para a mercadoria; conferir NCM, descrição e outro enquadramento.
- Conferência por ato (os CEST individuais constam do teste e do catálogo):

| Ato oficial | Dispositivo | Efeitos | CEST lacunas | Resultado |
|---|---|---|---:|---|
| [CAT 68/2019](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-68-de-2019.aspx) | art. 2º, Anexo X item 24 | 2020-02-01 | 1 | 02.024.00: corrigido de 2026-01-01 |
| [CAT 57/2021](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-57-de-2021.aspx) | arts. 1º a 4º, Anexo III itens 1, 2, 4, 14, 16 | 2021-08-07 | 5 | não importados como exclusão da ST: reenquadramento |
| [CAT 91/2021](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-91-de-2021.aspx) | arts. 1º e 4º, Anexo XVI itens 5 e 6 | 2022-01-01 | 2 | incluídos |
| [SRE 18/2022](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-18-de-2022.aspx) | arts. 1º e 3º, Anexo XVII itens 17, 19, 37, 56, 71 | 2022-04-01 | 5 | incluídos |
| [SRE 69/2022](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-69-de-2022.aspx) | arts. 2º e 4º, Anexo XIV item 112 | 2022-10-01 | 1 | 01.110.00: corrigido de 2026-10-01 |
| [SRE 64/2025](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-64-de-2025.aspx) | art. 1º, III e VI, Anexo XIV item 15, Anexo XVII item 32 | 2026-01-01 | 2 | 01.015.00: corrigido de 2026-10-01; 10.033.00 incluído |
| [SRE 94/2025](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-94-de-2025.aspx) | arts. 1º e 4º, Anexo XI | 2026-04-01 | 27 | incluídos (69 CEST distintos no anexo completo) |
| [SRE 9/2026](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-9-de-2026.aspx) | art. 1º, I, d e art. 3º, Anexo XIX | 2026-07-01 | 17 | incluídos (34 CEST distintos no anexo completo) |

- **Não importar como ausência de ST os cinco CEST da CAT 57/2021:** 03.001.00, 03.002.00, 03.004.00, 03.014.00, 03.016.00. A CAT 57 alterou/acrescentou linhas das mesmas famílias de água, energéticos e isotônicos no Anexo III. Os códigos antigos saíram em 07/08/2021 (a coleta anterior indicava erroneamente 01/09/2021; o art. 4º fixa efeitos na publicação, salvo inciso II do art. 1º, não a revogação). Para a mercadoria concreta, conferir o CEST sucessor e a vigência respectiva. Não é uma pendência de obter o texto: é uma pendência de regra específica de reenquadramento. Nenhum desses cinco gera o alerta de exclusão automático.
- Verificação: 119/119 novos casos verdes; testes focais de ST e regras: 266 passed. `pytest -v`: 3364 passed, 1 skipped (Playwright opcional não instalado). Golden inalterado; `python main.py --real --xml exemplo.xml`: revisada. Sem nova dependência do projeto (BeautifulSoup usada somente no ambiente temporário de conferência dos HTMLs). ECC indisponível nesta sessão; pesquisa oficial e TDD executados diretamente.
- Pendente: lote 1 (651 notas) não disponível; impacto em alertas e provas não medido. Reavaliar outros atos/itens de ST não incluídos no recorte, reenquadramento de CEST e validação do NCM e da descrição, sem deduzir dispensa legal. Não alterar Qdrant ou embeddings. Etapas B/C/D mantidas na branch de desenvolvimento.
- Próxima etapa sugerida: E, alíquota interna e adicional PROTEGE de GO (apenas conferência documental, com fonte oficial vigente); posteriormente ST/MVA e DIFAL.

## Loja em GO — etapa E1: alíquotas próprias e adicional PROTEGE (18/12/2026)

- RED: 16dfc59, `tests/test_aliquotas_go.py`: 55 novos casos sintéticos, 37 falharam e 18 controles passaram antes da implementação. A asserção da classe do achado foi ajustada no GREEN para consultar `consolidacao.causas` (classe não pertence ao achado bruto).
- GREEN: `revisor_fiscal/aliquotas_go.py` cruza NCM e identidade inicial da descrição em 14 padrões (15 apresentações testadas), somente GO→GO, CRT 3, origem 0, vendas normais CST 00 (5101/5102) e ICMS próprio do CST 10 (5401/5403). Não aplica se houver cBenef, redução, desoneração, diferimento ou incoerência de grupo/rota. Recorte de emissão 01/01/2026 a 18/12/2026, limite da consulta; **não é data legal de término do benefício**. A alíquota geral de 19% não é usada como conclusão para itens desconhecidos.
- Fontes oficiais, consultadas em 18/12/2026: [CTE Lei 11.651/1991, art. 27, I, II, a, III, b e § 5º](https://appasp.economia.go.gov.br/Legislacao/arquivos/Cte/CTE.htm), [RCTE art. 20, I, § 1º e § 6º](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/RCTE.htm), [Anexo I (25%)](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_01_Aliquota_de_25.htm) e [Anexo XIV (+2 p.p.)](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_14_MERCADORIAS_SUJEITAS_AO_ADICIONAL_DE_2_POR_CENTO_OPERACOES_INTERNAS.htm). A [ADI 7371](https://portal.stf.jus.br/processos/listarProcessos.asp?classe=ADI&numeroProcesso=7371) invalidou a exceção legal da cerveja de mandioca; o CTE consolidado registra a redação restaurada.
- Referências nominais do recorte: arroz, feijão, café torrado, fubá e macarrão 12%; papel higiênico 19%; refrigerante, sorvete/picolé, perfume, shampoo, cerveja sem álcool e bebida energética/isotônica identificados 19% + 2 p.p.; cerveja de malte/chope e vinho 25% + 2 p.p. Os NCM de identificação são heurísticos; não são códigos literalmente enumerados no art. 27, II, a.
- [Decreto GO 9.290/2018, arts. 1º e 2º](https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_09290.htm): dispensa os campos próprios do FCP quando adicional incorporado ao pICMS e vICMS. Com destaque separado, compara pICMS e pFCP como componentes, não só a soma, e exige coerência aritmética e de base do FCP próprio. Sem aferir recolhimento ou declarar a forma separada juridicamente comprovada. FCP-ST não entra nessa comparação. Não confundir adicional com a contribuição por benefício do Anexo IX.
- Novo código estável `GO_ALIQUOTA_INTERNA_DIVERGE`, classe indício de irregularidade jurídica. Evidência estruturada no JSON, cobertura, memória de cálculo e contexto do parecer, grau presumido na comparação e hipótese se inconclusivo. Não promove a comprovado_norma, não altera alíquota XML nem determina ST. README e aviso de cobertura de GO atualizados.
- Verificação: 55/55 casos verdes; testes focais da etapa, códigos e robustez: 817 passed. `pytest -v`: 3419 passed, 1 skipped (Playwright opcional indisponível em Linux/Python 3.12); teste golden passou, sem alteração. `python main.py --real --xml exemplo.xml`: revisada. Sem dependências novas, sem alteração no Qdrant, embeddings ou XMLs reais.
- Pendente: ampliar mercadorias e períodos, validar classificação, condições especiais e benefícios; medir no lote 1 (651 notas não disponíveis neste ambiente; última medição 44,9% comprovados, anterior a estas mudanças). Nenhuma estimativa de ganho de precisão ou prova no lote GO. Conferência documental não é revisão fiscal completa de GO. ECC indisponível neste ambiente, verificação e TDD executados diretamente.
- Próxima etapa E2: ST/MVA de GO no Anexo VIII, começando por recorte com atos oficiais, mercadoria, condições e vigência comprováveis; depois DIFAL. Main não alterada.

## Loja em GO — etapa E1b: correção de higiene e ampliação para carcaças e cachaça (18/12/2026)

- RED: 0610b67. Novos 39 casos sintéticos, 2 asserções anteriores corrigidas; antes da implementação, 20 falharam e 74 passaram (94 no arquivo).
- **Retificação da etapa E1:** papel higiênico não tem alíquota nominal de 19%, mas de 12% (CTE art. 27, II, h; RCTE art. 20, § 1º, II, a, 9). Incluídos no mesmo fundamento os recortes de absorvente higiênico feminino, água sanitária, fósforo, pasta dental, sabão em barra e sabonete em barra. Sem adicional do Anexo XIV nesses recortes. A linha histórica E1 com 19% não deve ser usada.
- GREEN: `aliquotas_go.py` passou de 14 a 23 padrões. Cada padrão identifica seu dispositivo, não se deduz fundamento apenas pela alíquota. Carcaça/meia-carcaça bovina (0201.10.00/0202.10.00) e suína (0203.11.00/0203.21.00), com espécie e conservação compatíveis: 12% sem adicional (CTE art. 27, II, b; RCTE art. 20, § 1º, II, a, 6). Cachaça/aguardente de cana no NCM 2208.40.00: 25% + 2 p.p. (CTE art. 27, III, b e § 5º; RCTE Anexos I e XIV). A ADI 7371 só aparece para cerveja de malte, não para vinho ou cachaça.
- Veto a descrição genérica/discordante, carcaça não comestível, resíduo/ração, espécie ou conservação incompatível, cachaça sem álcool, absorvente hospitalar, sabonete líquido em código de barra e produtos que apenas compartilham NCM. Grau presumido no recorte, hipótese nas lacunas; preservados os controles de rota, CRT, data, CST e cBenef. Nenhum cálculo de benefício a partir da mera descrição. Sem alteração de código estável.
- Fontes oficiais consultadas em 18/12/2026: [CTE art. 27, II, b e h](https://appasp.economia.go.gov.br/Legislacao/arquivos/Cte/CTE.htm), [RCTE art. 20, § 1º, II, a, 6 e 9](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/RCTE.htm), [Anexo I](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_01_Aliquota_de_25.htm), [Anexo XIV](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_14_MERCADORIAS_SUJEITAS_AO_ADICIONAL_DE_2_POR_CENTO_OPERACOES_INTERNAS.htm). NCM de identificação das carcaças: [MAPA, Portaria 835/2025, relação de produtos](https://www.gov.br/agricultura/pt-br/assuntos/vigilancia-agropecuaria/tratamento-administrativo/tratamento-administrativo-arq/RelaodeprodutossujeitosatratamentoadministrativopeloMapanaimportao.SiscomexImportao1212.pdf/@@download/file); não consta literalmente na alínea b.
- Verificação: 94/94 casos focais verdes, suíte completa 3458 passed, 1 skipped (Playwright opcional), golden inalterado, CLI de exemplo revisada. Lote real indisponível; não medidos efeitos em provas/alertas. Sem dependências novas, sem tocar no Qdrant, embeddings ou XMLs reais. ECC não encontrado no catálogo desta sessão; TDD e pesquisa executados diretamente.
- Pendente: demais cortes/espécies e apresentações; benefício de 7% GO→SP (art. 8º XLI, cBenef GO821025) e benefícios específicos de fabricante/atacadista (art. 8º VIII) requerem validação de condições, não se confundem com a alíquota nominal GO→GO. Próxima etapa E2: recomposição de base da ST por MVA declarada e depois margem legal por mercadoria e vigência. Main não alterada.

## Loja em GO — etapa E2a: MVA e base ST para aparelhos/lâminas de barbear (18/12/2026)

- RED: 35 casos sintéticos, 6 falharam e 29 passaram. Exigem distinguir margem de referência da recomposição com a margem declarada, somar encargos/IPI e vetar rota, data, CST, CEST/NCM/descrição ou modalidade incompatíveis. Sem alterar revisão de SP ou MG.
- Recorte confirmado no RCTE, Anexo VIII, Apêndice II, VIII, item 1.0 (Decreto 10.799/2025, art. 1º e Anexo Único, efeitos em 21/10/2025). A margem de referência interna é 30%. Aplicação condicionada à hipótese do art. 40, II, a–c (na falta do preço do art. 39); o XML não demonstra ausência de preço tabelado/sugerido ou regime especial. Não aplicar a pauta do Apêndice I nem margem ajustada interestadual.
- GREEN: `st_go.py` valida o recorte cruzando CEST 2006400, NCMs 82121020/82122010, descrição restrita, operação de revenda GO→GO, CRT 3, CST 10, modalidade 4 e data. Veta preço/pauta/regime especial mencionados, importação, descontos, benefícios, redução e dados inválidos. Recompõe com pMVAST declarado, não com o percentual da tabela, incluindo encargos e IPI; 1 centavo de tolerância. Compara a margem legal de 30% independentemente. Dois códigos estáveis `GO_MVA_REFERENCIA_INDICIO` e `GO_BASE_MVA_INDICIO` (alertas, não erro fiscal comprovado). Evidência, memória de cálculo, contexto do parecer e grau presumido integrados. Sem mudança de dependência.
- Fontes oficiais consultadas em 18/12/2026: [Decreto 10.799/2025](https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_10799.htm), [RCTE Anexo VIII, arts. 39 e 40 e Apêndice II](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_08_Substituicao_Tributaria.htm).
- 35/35 casos focais verdes; suíte `pytest -v`: 3493 passed, 1 skipped; golden inalterado; exemplo CLI revisada. Lote real não disponibilizado. O recorte não afirma incidência nem ausência de preço/regime especial. Próximo: recortes de ST/MVA por CEST com fonte e modalidade documentadas, e DIFAL. Sem Qdrant, embeddings ou XML real. Main não alterada.

## Loja em GO — etapa E2b: catálogo versionado de MVA e recorte LED (18/12/2026)

- Base publicada: `ca3025a` na main e na branch de trabalho; etapas A/B/C/D/E1/E1b/E2a não repetidas.
- RED: 30 casos sintéticos adicionais em `tests/test_st_mva_go.py`; 17 falharam e 48 passaram (65 ao todo), antes de implementar. Cobre margem/base de lâmpada LED, vetos de NCM/CEST/descrição/modalidade, datas, catálogo inválido/ausente/ambíguo, sorvetes condicionados, e avisos com códigos estáveis.
- Pesquisa: Decreto 10.799/2025, art. 1º e Anexo Único, incisos VIII, IX e XVIII (DOE 21/10/2025); RCTE/GO Anexo VIII, arts. 39 e 40, II e § 12. Lâmpadas LED (09.005.00; 8539.52.00) têm MVA interna de 63,67%; sorvetes (23.001.00) 70% e preparados para fabricação em máquina (23.002.00) 328%. Para sorvetes há hipótese específica de preço sugerido e limiar de 80% no § 12, II; não habilitar alerta a partir da mera declaração de modBCST 4.
- GREEN: criado `mva-st-go.json` com 4 linhas legais (2 habilitadas, 2 condicionadas somente para pesquisa), inclusive MVA interna e colunas 4/7/12%, CEST, NCM literal sem pontuação, ato, dispositivo, início, fim legal nulo e data de consulta. A data de consulta limita a seleção; não implica revogação. `mva_go.py` valida e seleciona uma única referência, falha fechado em catálogo inválido/ausente/ambíguo e não realiza chamada de rede. As margens não ficam fixas em `st_go.py`. O recorte ativo passa a cobrir também LED, exigindo identidade específica de lâmpada e NCM/CEST exatos; fita/luminária/refletor/descrição genérica não autorizam casamento. Mantidos os vetos de operação, declaração de modBCST, cBenef, desconto, redução, origem, regime especial e a prova presumida. A base continua recomposta com a margem declarada, independentemente da comparação da margem legal.
- Sorvetes e preparados (70%/328%): registrados somente como referência, sem alertas automáticos; falta comprovar a hipótese de preço aplicável (art. 39 e art. 40, § 12, II). As colunas interestaduais são transcrição, não aplicação: responsabilidade e acordos não estabelecidos. Não inferir alíquota interna/adicional PROTEGE de MVA.
- Correção do aviso de cobertura GO: reconhece recorte de ST/MVA, com código estável `GO_COBERTURA_DOCUMENTAL`; catálogo indisponível ganha `GO_MVA_CATALOGO_PENDENTE`. Preservados `GO_MVA_REFERENCIA_INDICIO` e `GO_BASE_MVA_INDICIO`. README e HANDOFF atualizados.
- Fontes oficiais consultadas em 18/12/2026: [Decreto 10.799/2025, Anexo Único, VIII, IX e XVIII](https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_10799.htm); [RCTE Anexo VIII, art. 39 e art. 40, II e § 12](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_08_Substituicao_Tributaria.htm), lidos também no HTML oficial da coleta de 17/12. Não foram encontradas alterações posteriores das linhas examinadas na pesquisa.
- Verificação: 65/65 testes focais (30 novos); `pytest -v` 3523 passed, 1 skipped (Playwright opcional ausente no ambiente isolado), 30,44 s; golden inalterado; CLI de exemplo revisada. Sem mudança de dependência do projeto. ECC novamente indisponível no catálogo desta sessão; pesquisa e TDD executados diretamente. Lote real não fornecido; sem medição de ganho. Main permanece no commit publicado anteriormente.
- Pendente: E2c, confirmar outras linhas com identidade de produto e modalidade específica antes de ativar; recortes de sorvetes com preço sugerido verificável, PMPF de bebidas, pauta e exceções do Apêndice I, ampliação das referências de higiene/limpeza sem confundir marketing direto com varejo. Testar versões temporais adicionais e migração das fontes de achado quando forem incorporados novos atos. E3 (DIFAL) após solidificar E2. Não alterar Qdrant, embeddings ou XML real.

## Loja em GO — etapa E2c: PMPF de bebidas (18/12/2026)

- RED: 58 testes sintéticos em `tests/test_pmpf_go.py`, prova de unidade, GTIN × descrição × NCM × CEST, vigência, comparação de vBCST, código estável, vetos de modalidade, operação, quantidades/embalagens e catálogo inválido. Antes da implementação: 15 falharam e 43 passaram. O objetivo é conferir somente quatro linhas da IN 128/2026-SIF, sem presumir incidência nem estender a outras modalidades.
- RED complementar: teste de aviso estável ao ficar sem catálogo PMPF (a mensagem genérica de cobertura não basta); falhou antes da implementação do aviso, com os 58 casos iniciais já verdes no trabalho ainda não commitado.
- GREEN: `pmpf-go.json` versiona 4 linhas (3 Crystal água saborizada zero PET 510 ml a R$ 3,75 por unidade e Amstel zero álcool lata 350 ml a R$ 3,40), com PCMS, GTIN, descrição, origem e preço da tabela, início 2026-11-01, fim legal nulo e consulta 2026-12-18. CEST/NCM são filtros cruzados com o Apêndice II do Anexo VIII; não constam da tabela de preços.
- Fontes oficiais consultadas em 18/12/2026: [IN 128/2026-SIF, art. 1º, Anexo I e art. 3º](https://appasp.economia.go.gov.br/Legislacao/arquivos/Superintendencia/SIF/IN/IN_128_2026.htm), [IN 001/2019-SIF, art. 1º §§ 1º–4º](https://appasp.economia.go.gov.br/legislacao/arquivos/superintendencia/sif/in/IN_001_2019.htm) e [RCTE Anexo VIII, art. 40, § 1º, I e Apêndice II](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_08_Substituicao_Tributaria.htm). IN 128: efeitos a partir de 01/11/2026; última alteração da tabela localizada na consolidação. Não deduzir o fim legal da data de consulta.
- `pmpf_go.py` seleciona exclusivamente GO→GO, CRT 3, CST 10, CFOP 5401/5403, modalidade 5, origem 0, venda normal a contribuinte para revenda, GTIN unitário coincidente em cEAN e cEANTrib, UN/UN, quantidades inteiras iguais, descrição integral (normaliza caixa, acentos e espaços), CEST/NCM coerentes e data documentada. Sem redução, desoneração, benefício, MVA, desconto ou encargos. Abstém-se se a operação supera a referência (veto conservador, não regra legal de limiar), menção de regime especial, packs, conflito ou identificação incompleta. A IN 001 estabelece prevalência da descrição se conflitante com GTIN; aqui não se tenta resolver tal conflito. Base = quantidade × PMPF, tolerância R$ 0,01; prova presumida. Não declara incidência de ST.
- Novo `GO_PMPF_BASE_INDICIO` (alerta), `GO_PMPF_CATALOGO_PENDENTE`; catálogo ausente/inválido/ambíguo falha fechado. Evidência, memória de cálculo e contexto do parecer, README/HANDOFF atualizados. Não usa a tabela paulista nem interfere com MVA de GO.
- Verificação: 59/59 casos focais verdes; `pytest -v`: 3582 passed, 1 skipped (Playwright opcional), 29,44 s; golden inalterado; `python main.py --real --xml exemplo.xml`: revisada. Sem dependência nova, Qdrant, embeddings ou XML real. Lote real não disponível, não medido ganho de provas. ECC indisponível; pesquisa oficial e TDD executados diretamente.
- Pendente E2d: ampliar tabela completa por período, GTIN e descrição, packs somente com quantidade comprovada, alterações posteriores e regimes especiais. Recorte textual estrito pode deixar muitos itens sem comparação. Ampliar MVA a partir de linhas oficiais, não inferir pauta nem ativar sorvetes sem a condição de preço sugerido. E3 DIFAL depois. Main não alterada nesta etapa.

## Etapa E2d/RAG — consolidação GO, segurança da publicação e eficiência (18/12/2026)

- RED: 27 regressões em `tests/test_rag_consolidacao.py`, todas falharam antes da implementação. Objetivos: corpus GO com escopo de origem/destino e horizonte de consulta, leitura recursiva sem duplicatas, proteção da coleção ativa, verificação de contagem/identidade/modelo, validação dos vetores e deduplicação de consultas iguais, preservando a associação por item. Autorização do dono para consolidar o Qdrant; credenciais de escrita/NVIDIA ausentes do ambiente, não reutilizar chaves em chat. ECC não encontrado novamente no catálogo.
- GREEN: 40 trechos de GO em 12 JSONs no corpus (proveniência, hashes e recortes em `docs/rag-fontes-go.md`). IN 1.518/2022 e alterações, IN 1.563/2023, IN 001/2019 e 128/2026-SIF, RCTE Anexo VIII/IX recortes, CTE art. 27 recortes e Decreto 9.290/2018. Não misturar redações anteriores no mesmo trecho; § 3º-A do PROTEGE com duas janelas distintas. Não anexar tabelas de preço/MVA; não inferir alíquota/mercadoria. A fonte grande RCTE/GO não abriu via web em 18/12, preservada data 17/12 dos HTMLs oficiais arquivados. Total recursivo 3.497 (3.457 anteriores + 40 novos).
- RAG: novo filtro `uf_emitente` + `uf_destinatario`, vigência, modelo e horizonte opcional; pontos antigos sem novos campos compatíveis. Reserva SQLite com mesma semântica. Consultas idênticas deduplicadas, lotes de 64, associação a todos os itens. Sem alterar regras fiscais.
- Ingestão: validação recursiva global de códigos, vetores e contagem; preparação não troca alias; `--ativar` confere IDs/payloads e preserva códigos/modelo da coleção ativa. Fonte API oficial Qdrant: https://api.qdrant.tech/api-reference/points/count-points e https://qdrant.tech/documentation/filtering/. A API de alias não oferece trava de concorrência, não rodar publicadores simultâneos. Não houve acesso real nem envio por falta de variáveis de ambiente. Processo documentado.
- Verificação: 27/27 novos casos verdes, testes focais RAG 82 passed; `pytest -v` 3609 passed, 1 skipped, 30,36 s; golden inalterado; CLI revisada. Próximo: avaliação contextual GO e SP, reaproveitar vetores comprovadamente idênticos, executar contra coleção candidata e só então ativar; E2d fiscal (mais PMPF/MVA) e E3 DIFAL pendentes.

### E2d complementar — reuso de vetores e avaliação por rota (18/12/2026)
- RED: 12 casos em `tests/test_rag_eficiencia.py`, falharam antes da implementação. Reusar somente vetores do mesmo código, texto integral e modelo, dimensão válida; não chamar NVIDIA quando o vetor puder ser reaproveitado. Avaliação contextual com a coleção candidata (sem troca de alias), filtro real de origem/destino/data/modelo e rejeição de respostas incompletas.
- GREEN complementar: opção `--reutilizar-ativos` reaproveita vetores do alias apenas se código, dispositivo, texto, modelo e dimensão coincidirem; rejeita vetores degenerados/ambíguos, verifica inventário/alias e envia só textos faltantes. Cache em disco continua utilizável. Testes simulados, nenhum crédito NVIDIA real consumido.
- `docs/rag-perguntas-go.json`: 30 perguntas contextuais com dispositivo, UF origem/destino e emissão, incluindo PROTEGE histórico, ST, PMPF, desoneração, cBenef e alíquota. `avaliacao.py --perguntas ... --colecao ...` mede candidata com o filtro da produção; o grader rejeita respostas incompletas. No corpus completo lexical (sem corte por score): pass@1 43,3%, pass@5 56,7%, MRR@5 0,492. Resultado baixo, não é avaliação NVIDIA. Muitas falhas de GO→SP com legislação destino superando a de origem; investigar reserva de fontes por UF antes de ativar.
- 12/12 casos novos verdes, suíte `pytest -v` 3621 passed, 1 skipped (Playwright opcional), 30,11 s, CLI revisada, golden inalterado. Qdrant real não acessado.
- RED adicional: 8 casos de reserva de fontes da origem GO sem repetir embedding, preservar primeiro global, evitar duplicações e manter filtros/score, falharam antes da implementação. A mudança deve ser aferida nas mesmas 30 perguntas, não alterar a meta de 90% para acomodar resultado.
- GREEN da reserva: busca global mantém primeira referência, até 2 referências específicas da origem GO (mesmo vetor, mesmos filtros de período/modelo/destino e corte), completa com ranking global sem duplicatas. Outros emitentes mantêm busca original. Limite geral de 20 fontes permanece; para nota grande pode haver perda de referências na seleção final. Mesmo algoritmo no avaliador contextual remoto/local.
- Avaliação lexical local no mesmo corpus e nas mesmas 30 perguntas: pass@1 43,3%→43,3%, pass@5 56,7% (17/30)→86,7% (26/30), MRR@5 0,492→0,633. +30,0 p.p., nove perguntas adicionais. Falhas GO-03/14/22/28; investigar sem reduzir meta 90%. NÃO é avaliação NVIDIA nem ganho de acerto fiscal em NF-e.
- 8/8 novos testes desta mudança verdes; 102 testes focais RAG no total. Suíte final `pytest -v`: 3629 passed, 1 skipped (Playwright opcional), 28,77 s, golden inalterado, CLI revisada. 47 novos testes na sprint E2d/RAG. Sem dependências novas, sem uso de XML real, sem acesso ao Qdrant/embeddings reais pela ausência de credenciais. Não alegar publicação real: versão candidata ainda precisa ser criada, avaliada e ativada no cluster. ECC indisponível; execução direta com TDD. Main não alterada.

## E2e/RAG — enriquecimento do contexto de indexação e cobertura (18/12/2026)

- RED inicial: `tests/test_rag_contexto_busca.py` testa metadado editorial de busca separado do texto legal, validação e compatibilidade de vetores legados. Conjunto original congelado (30 perguntas, 86,7% top-5); novo controle interno de 16 paráfrases, fixado antes da implementação, 68,8% top-5, MRR 0,510. Não é gabarito independente do contador. ECC não disponível; ambiente sem variáveis NVIDIA/Qdrant.
- RED: 14 falharam (campo ainda inexistente), 1 controle passou. GREEN: 15/15 verdes; 40 rótulos editoriais em 12 JSONs, `contexto_busca` separado de texto legal, <=300 caracteres, validado; texto de embedding inclui rótulo, reuso de vetores verifica igualdade do campo. Preservados corpus de 3497 códigos, URLs, literalidade e datas. Fontes: IN 1518 e IN 1566 nos links já presentes nos trechos (reconsulta oficial 18/12); demais recortes a partir das fontes arquivadas em docs/rag-fontes-go.md.
- Avaliação lexical: original 30 perguntas: pass@1 43,3%→86,7%; pass@5 86,7%→96,7% (29/30), MRR 0,633→0,917. Controle 16 paráfrases: pass@1 37,5%→56,2%, pass@5 68,8%→93,8% (15/16), MRR 0,510→0,695. Quatro falhas originais recuperadas, nova falha GO-12; H-01 pendente. Conjuntos sintéticos internos, não validação independente nem NVIDIA.
- `pytest -v`: 3644 passed, 18 skipped (Playwright opcional não instalado; ambiente reiniciado), 1 aviso do plugin anyio, 37,42 s. CLI revisada, golden inalterado. Sem dependência nova (reinstalado pytest já declarado). Qdrant não acessado; alteração da indexação exige preparar candidata e reavaliar.
- RED complementar E2e: busca exata condicionada a uma ocorrência literal de cBenef, simultânea à semântica mas sem gerar outro embedding; a consulta deve levar CST/CSOSN e cBenef em formato válido, sem inferir situação fiscal. Seleção final de fontes deve favorecer itens ainda não cobertos, sem aumentar teto de 20. Novo `tests/test_rag_codigo_cobertura.py`, contrato de consulta atualizado em test_rag.py.
- RED complementar: 13 falharam, 7 controles passaram (19 novos casos e 1 contrato anterior atualizado). GREEN: metadado `codigos_cbenef` derivado apenas do texto legal (UF+6 dígitos); seleção exata condicionada ao campo cBenef da nota, não a palavra em descrição. Mantém filtro de modelo, vigência, origem e destino; mesmo vetor, até uma ocorrência literal sem corte semântico, corretamente rotulada como referência candidata. Cache SQLite reproduz match em array (fonte oficial https://qdrant.tech/documentation/filtering/, consulta 18/12/2026). Não determina se benefício se aplica; limitações: códigos com outros formatos seguem via semântica, menção pode ser revogação, candidata antiga sem array não tem busca exata.
- Consulta inclui CST/CSOSN/cBenef com formato válido, sem valores ou dados pessoais, e preserva deduplicação de consultas idênticas. Pode haver mais consultas distintas quando códigos fiscais diferem; busca literal acrescenta carga de busca mas não outro embedding. Seleção gulosa das 20 fontes favorece cobertura marginal de itens; cenário sintético com 20 referências concorrentes de um item e referências dos demais: 1/4 → 4/4 itens cobertos, mesmo teto. Não garante cobertura integral nem preservação de todas as fontes exatas em notas grandes.
- Medição final lexical: original 30/30 top-5 (100%, pass@1 90%, MRR 0,950), controle 15/16 (93,8%, pass@1 56,2%, MRR 0,695). H-01 (data de início da obrigação da IN 1518) não recuperou o artigo esperado. 45/46 nas duas baterias internas, sem afirmar precisão de nota ou NVIDIA. Não alterar gabarito para acomodar falhas.
- Verificação final: 136 focais RAG, `pytest -v` 3663 passed, 18 skipped (navegador Playwright opcional), 1 aviso de depreciação do plugin anyio, 38,40 s; golden inalterado, CLI exemplo revisada. 34 novos testes nesta sprint. Corpus permanece 3497, 40 trechos GO enriquecidos, literalidade preservada. Qdrant real não acessado (variáveis ausentes); preparar candidata e homologar também o conjunto controle antes de ativar, verificar economia efetiva do reuso. Main não alterada. Pendente medir lote real, H-01 e validação NVIDIA/cluster; próximos recortes fiscais, ampliar PMPF/MVA GO e DIFAL somente com fonte oficial.

## Análise de inconclusivos e correções (19/12/2026)

Diagnóstico no lote 1 (651 notas, 5.636 itens):
- "Sem conclusão" = item com alerta pendente.
- Alertas que mais travam itens: CEST_OBRIGATORIO_AUSENTE (200), IPI_CST (185, sendo 173 de um único fornecedor), ST_ENTRADA_SEM_RETENCAO (134),
  ART39_HIPOTESE (104), IBSCBS_ENQUADRAMENTO_PENDENTE (96), PIS_COFINS_NCM_CONDICAO (93), CESTA_* (~170), ST_RETIDO_DIVERGE (74), pescado (60).
- Tempo: o lote inteiro roda em cerca de 5 s; o gargalo é a decisão humana, não o processamento.

Feito (RED/GREEN):
1. **ST de entrada sem retenção:** passou a consultar `st_exclusoes.exclusao_vigente`. Com o CEST fora da ST paulista na data, não há alerta;
   o item recebe `st_sp = {estado: excluido, ato, inicio, fonte}`. ST_ENTRADA_SEM_RETENCAO: 134 → 109.
2. **`st-exclusoes-sp.json`:** no merge, prevaleceu a versão da outra IA, que já trazia as exclusões históricas.
   A CAT 57/2021 ficou de fora: ela revogou códigos de bebidas, mas recriou a mercadoria com outros códigos, que continuam na ST
   (`tests/test_st_exclusoes_historicas.py`).
3. **`cest._faixas`:** passou a ler o número seguido do valor por extenso ("20 (vinte) litros") e a unidade compartilhada entre dois limites.
   Água de 350 ml ou 1,5 L deixou de casar com garrafão de 10–20 L ou de 20 L.
4. Lote 1: sem conclusão 21,4% → 21,3%; alertas 2.994 → 2.970. pytest: 3192 passed; golden regenerado (só saíram ST_ENTRADA_SEM_RETENCAO); README: revisada.

## Alertas não bloqueantes (19/12/2026)

- `regras.NAO_BLOQUEANTES` = {CEST_DESCRICAO_INDICIO, IPI_CST_SENTIDO}; `regras.bloqueante(msg)`; `Achado.bloqueante`.
- Novo código IPI_CST_SENTIDO (CST de entrada em nota de saída do fornecedor), separado de IPI_CST.
- `conclusao.concluir` ignora não bloqueantes e os devolve em `indicios`; `resumo_provas` só considera achados bloqueantes.
- Lote 1 (651 notas): sem_conclusao 27,0% → 18,3%; comprovados 44,8% → 47,3%.
- Pendente: o painel ainda lista os indícios junto dos alertas (sem destaque visual próprio).
- `tools/medir_lote.py`: mede um lote (taxas, conclusões por nota, códigos bloqueantes) e, com `--base`, falha se "sem conclusão" subir mais de 0,5 p.p. Regra registrada no AGENTS.md. Linha de base do lote 1 (scratchpad, fora do repo): sem_conclusao 18,0%, 422 notas pendentes, 226 sem divergências, 3 divergentes.
- ST_ENTRADA_SEM_RETENCAO do CEST 1708700 (PR, 103 casos): mantido; o CEST está excluído do acordo e o recolhimento na entrada cabe à loja se houver ST em SP (RICMS/SP, art. 426-A).

## Memória de produto no Turso (19/12/2026)

- `revisor_fiscal/turso.py`: cliente HTTP do Turso (/v2/pipeline) só com a biblioteca padrão; `do_ambiente()` lê TURSO_DATABASE_URL e TURSO_AUTH_TOKEN.
- `Historico(caminho, remoto=...)`: `decidir_produto` grava local e envia ao Turso; `confirmacoes_produto` baixa do Turso para a cópia local e cai para a cópia local sem rede. O painel liga o remoto pelo ambiente.
- Não testado contra o Turso real: o host *.turso.io não está liberado na rede desta sessão; os testes usam um transporte falso.
- Pendentes: reenviar as decisões gravadas sem rede; resolver conflitos por data e hora; compartilhar o painel na rede do Radmin (hoje o painel local aceita só 127.0.0.1; precisa de um modo de rede com senha).

## Painel na rede do Radmin VPN (19/12/2026)

- `painel.py --rede IP`: reaproveita o modo Render (tela de senha, sessão assinada, limite de tentativas, checagem de Host e Origin) com `esquema_render="http"` e cookie sem Secure; escuta só no IP informado.
- `configurar_rede(ip, porta, senha)`: exige IPv4 específico (recusa 0.0.0.0 e nomes) e REVISOR_SENHA_REDE com 10 ou mais caracteres.
- `Iniciar-Revisor-Rede.cmd`: detecta o IP 26.x.x.x do Radmin e inicia o painel; o README explica a senha (setx) e a regra de firewall restrita a 26.0.0.0/8.
- Não testado no Windows nem com o Radmin real (só testes HTTP locais). Pendente: identidade individual por pessoa (contas por e-mail).

## Contingência sem Radmin (19/12/2026)

- `Historico.sincronizar_remoto()` + tabela `confirmacoes_envio_pendente`: decisão gravada sem rede entra na fila e é reenviada ao Turso na próxima decisão ou leitura; o download não sobrescreve decisão local ainda pendente.
- `Iniciar-Revisor-Rede.cmd`: aceita `REVISOR_IP_REDE` (ex.: IP da rede do escritório); sem senha ou sem IP do Radmin, abre o painel só na máquina local (`Iniciar-Revisor.cmd`).
- README: tabela de contingência por situação.
- Pendentes: juntar os históricos de revisão gravados em modo local; decisões gravadas antes de configurar o Turso não entram na fila.

## Auditoria A03 — evidência da pesquisa da IA validada por citação (19/12/2026)
- Problema reproduzido com respostas simuladas: qualquer página `.gov.br` da busca (até a do INSS ou a página inicial
  do site) resolvia todos os alertas do lote, porque o id `web` valia para o lote inteiro; `pertinente()` nunca era
  chamado (LC 123 servia para cBenef); "divergente" passava só com o id `motor`.
- Correção (`revisor_fiscal/pesquisa_ia.py`): o esquema pede `citacoes` com url, dispositivo, excerto e vigência. Cada
  citação vale sozinha se: a URL veio da busca, é `.gov.br` com caminho; a norma é pertinente à regra do alerta;
  há dispositivo (art., §, inciso, anexo, cláusula, item, alínea); excerto ≥ 40 caracteres que não copia o alerta;
  vigência ISO ≤ emissão da nota; e, fora das perguntas de critério, o excerto ou o dispositivo cita NCM (4 dígitos),
  CEST ou cBenef do item. "correto"/"divergente" exigem uma citação válida; "divergente" exige também o id `xml`.
  Fontes exibidas = só as URLs validadas. Erro do motor contra "correto" continua virando conflito.
- Testes: `tests/test_pesquisa_ia_evidencias.py` (12; 8 falham no código anterior). Ajustados os testes antigos que
  aceitavam página inicial e "divergente" sem página (agora mandam citação e a emissão, como o painel faz).
  Suíte: 3694 passed, 18 skipped. Exemplo do README: `revisada`.
- Lote 1 (motor, sem IA): sem conclusão 18,0% → 18,0% (a mudança só afeta a pesquisa da IA).
- Impacto esperado: menos falsos "resolvidos pela IA" (FP); mais pendências ficam com a pessoa quando a busca não traz
  o dispositivo. Provedores sem busca (Ollama, FreeLLM) não decidem mais nenhuma pendência, nem "divergente".
- Limitações: o excerto não é conferido contra o texto da página (não baixamos a página); a vigência informada pela
  IA não é conferida contra o histórico da norma; o vínculo com o item é por código, não por descrição. Fonte da
  pertinência: `pesquisa_web.NORMAS_POR_URL` (recorte de normas conhecidas).

## Auditoria A21 — leitor estrito do JSON da IA (19/12/2026)
- Problema reproduzido (fuzz com respostas simuladas): raiz `[1]`/`null`/`{}` gerava TypeError/KeyError no parecer;
  aninhamento profundo gerava RecursionError, que escapava das capturas dos transportes; `indice` lista ou objeto
  quebrava a pesquisa da IA e `indice` duplicado deixava a última decisão vencer; `alerta` lista quebrava os cenários;
  na pauta PMPF, `NaN`, `Infinity`, `1E+999999`, `alteracoes=5` derrubavam a fila, e `volume=false`/`360.9`/
  `linha={"x":[1]}` passavam; cenários do parecer com objeto ou número viravam texto; U+202E, NUL e ESC passavam.
- Correção: `revisor_fiscal/json_ia.py` (só biblioteca padrão; nenhuma dependência nova) com `ler_json_ia`: limite de
  256 kB, recusa de chave repetida, de NaN/Infinity e de número infinito, captura de RecursionError, recusa de
  caracteres Cc (exceto \n \t \r) e Cf, raiz obrigatoriamente objeto. Usado em `_ler_parecer`, `pesquisa_ia._ler`,
  `cenarios.ler_cenarios`, `blueajuda._ler_json` e `pmpf_pesquisa._json`. Tipos conferidos: campos dos cenários do
  parecer só texto; `alerta` dos cenários só texto; `indice` só inteiro e sem repetição; na PMPF, faixa de volume em
  inteiros, `alteracoes` lista, `linha` texto ou inteiro, `preco` decimal em texto (até 4 casas).
- Testes: `tests/test_json_ia.py` (52; 40 falhavam antes). Suíte: 3746 passed, 18 skipped. Exemplo: `revisada`.
- Lote 1 (motor): sem conclusão 18,0% → 18,0% (a mudança só afeta respostas de IA).
- Limitações/pendente: os esquemas enviados ao modelo não são conferidos campo a campo no leitor (cada módulo confere
  o que usa); o `json.loads` dos envelopes HTTP dos provedores (llm_analyzer, leitura de até 1 MB) não passou pelo
  leitor estrito; `fila_ia.processar` continua capturando só `ParecerIndisponivel`.

## Auditoria A04 — parecer da IA sem contradição com o motor (19/12/2026)
- Problema reproduzido com JSON simulado: o parecer aceitava "Compatível" em estados que a conclusão trata como
  pendência (cobertura_insuficiente, ambiguo, condicional, a_verificar, depende_da_regra, pendente, referências
  candidatas); aceitava "Item regular"/"Tributação adequada"/"Item em conformidade" em regra inconclusiva; aprovava o
  erro do motor citado pelo próprio fundamento e alerta bloqueante sem decisão; valores inventados (R$ 99,99, 60,00%,
  18%) passavam fora da evidência; "Art. 313-Z-99"/"Convênio 999/2030" passavam sem fonte; o caminho sem fundamentos
  aceitava "Nota aprovada" com erro do motor.
- Correção (`revisor_fiscal/llm_analyzer.py`, `_ler_parecer`): `ESTADOS_SEM_CONFORMIDADE` inclui
  `conclusao.ESTADOS_RELEVANTES`, "pendente" e "referências candidatas"; conclusão positiva (regex ampliada, com
  negação próxima) é tratada como "compatível"; fundamento que cita `erros-*` não aprova; "compatível" com `alertas-*`
  bloqueante exige decisão "correto"; decimais e percentuais (inclusive inteiros) de todos os campos e cenários
  precisam existir no item ou nos apontamentos (CEST/NCM pontuados são códigos, não valores); sem fonte vinculada,
  critério e interpretação não citam artigo, lei, convênio, decreto, portaria, resolução, protocolo, ajuste,
  instrução normativa ou solução de consulta; no caminho sem fundamentos, texto que aprova a nota com erro é recusado.
  Recusa leva ao fluxo existente de parecer inconsistente (reserva e parecer mecânico).
- Testes: `tests/test_parecer_contradicoes.py` (25; 23 falhavam). Ajustados em `tests/test_llm.py`: compatível com
  alerta citado agora exige decisão "correto"; item fictício ganhou a alíquota 18 citada; critério sem fonte não cita
  convênio. Suíte: 3771 passed, 18 skipped. Exemplo: `revisada`. Lote 1 (motor): sem conclusão 18,0% → 18,0%.
- Impacto: menos pareceres com conclusão positiva onde o motor deixou pendência (FP); pode aumentar recusas de parecer
  da IA (mais quedas para o parecer mecânico) — medir em uso real.
- Limitações/pendente: `MemoriaParecer.gerar_com_origem` devolve texto guardado sem revalidar; a regex de aprovação
  não cobre todas as paráfrases; números inteiros sem "%" não são conferidos.

## Auditoria A23 — anonimização do que sai para a nuvem (19/12/2026)
- Problema reproduzido: a supressão só pegava CNPJ/CPF com máscara, e-mail e chave de 44 dígitos colados. Passavam
  CNPJ/CPF sem máscara (inclusive o CNPJ da mensagem de integridade da chave), `CNPJ nº`, chave em grupos ou com
  prefixo `NFe`, IE, telefone, CEP, placa, chave PIX e dados bancários. `tools/anonimizar_xml.py` quebrava com
  emitente/destinatário CPF ou idEstrangeiro e mantinha infAdProd, infAdFisco, placa, refNFe, nFat, cAut, IM e cNF.
- Correção: `revisor_fiscal/anonimizacao.py` (pura, só biblioteca padrão) — CNPJ/CPF sem máscara suprimidos só com
  dígito verificador válido (módulo 11, Receita Federal), preservando GTIN, NCM, CEST, CFOP, cBenef e valores; chave
  inteira, com prefixo ou agrupada; IE/IM/placa/agência/conta rotuladas; telefone e CEP com hífen; UUID; e-mail.
  `llm_analyzer._redigir_identificadores` passa a usá-la (todos os transportes de nuvem já chamavam essa função).
  `tools/anonimizar_xml.py`: aceita CPF e idEstrangeiro, gera CPF fictício válido, remove os campos de texto livre e
  identificação acima e troca refNFe (com DV), nFat e cNF.
- Testes: `tests/test_anonimizacao.py` (19; 15 falhavam). Suíte: 3790 passed, 18 skipped. Exemplo: `revisada`.
  Lote 1 (motor): sem alteração (a mudança só atua no texto enviado à IA).
- Pendente com autorização: os textos enviados para gerar embeddings (NVIDIA/Gemini; `rag/recuperador.py`,
  `semantica.preparar`) seguem sem supressão — mudar a entrada dos embeddings exige aprovação (regra do Qdrant).
- Limitações: nomes e endereços em texto livre (xProd, infCpl) não são reconhecíveis por regex; GTIN-14 com dígito que
  coincida com o de um CNPJ também é suprimido (≈1%); o Ollama local não passa pela supressão (não sai da máquina).

## Autocrítica do Sprint 1 — revisão independente e correções (19/12/2026)
- Revisão independente (agente revisor, somente leitura) reproduziu 9 achados; corrigidos 8 e mitigado 1:
  1. `pesquisa_ia.validar`: `decisao` lista/objeto gerava TypeError fora das capturas do painel → só texto é aceito.
  2. Âncora forjada: o NCM escrito só no `dispositivo` (texto livre da IA) resolvia a pendência; número que apenas
     começava como o NCM (processo, lei) ancorava → âncora só no excerto, como prefixo de 4+ dígitos do NCM do item,
     excerto com 6+ palavras distintas.
  3. ReDoS no parecer: regex de decimais e percentuais quadráticas (20 mil dígitos = 14,5 s) → quantificadores
     limitados, início de sequência fixo e recusa imediata de sequência com 19+ dígitos.
  4. ReDoS no e-mail da anonimização (256 kB = 67 s) → partes do e-mail limitadas e lookbehind ampliado (0,14 s).
  5. Rótulos apagavam valores, datas e NCM ("conta 1.234,56", "ag. 2026-12-19", "IE 2106.90.10") → padrão próprio
     por rótulo (IE/IM com 8 a 14 dígitos e sem forma de NCM; agência 3–5 dígitos; c/c ou conta corrente; placa no
     formato de placa); "conta" sozinha não é rótulo.
  6. Remissões numeradas ("anexo 1.2", "cláusula 2.1") recusavam o parecer → removidas antes de extrair valores;
     inteiros de campos de código do item (NCM, cProd, CFOP etc.) não autorizam mais percentuais.
  7. Aprovação parafraseada (mitigado): incluídas "sem inconsistências", "não há divergências", "está conforme",
     "tudo certo", "item/nota ok". Limitação: lista de palavras; o ideal é um campo estruturado de status no esquema.
  8. Vigência "2019-08-01 e depois 2099" passava → só AAAA-MM-DD exato.
  9. Cópia do alerta com pontuação trocada passava → comparação por palavras normalizadas (contém/está contido).
     A sobreposição de palavras foi descartada: recusava excertos legítimos de fórmula do MOC.
- Testes: `tests/test_sprint1_revisao.py` (25; 21 falhavam). Suíte: 3815 passed, 18 skipped. Exemplo: `revisada`.
  Lote 1: sem conclusão 18,0% → 18,0%.

## Auditoria A02 — vigência por redação no RAG (19/12/2026)
- Problema reproduzido (corpus local, recuperador falso, sem Qdrant): o filtro do Qdrant confere só a vigência da
  norma inteira (`inicio`/`fim` do `.meta.json`; todo o RICMS com 2000-12-01 e fim aberto). Para emissão em
  01/05/2026, o art. 391 era entregue na redação do Decreto 70.667 de 03/06/2026; o art. 39 do Anexo II era entregue
  para emissão de 2027, embora `vigencias.json` encerre o benefício em 31/12/2026; fim nulo era lido como vigente.
- Correção sem reindexar (coleção ativa intocada): `revisor_fiscal/rag/vigencia.py` (puro) classifica cada trecho
  pelas anotações datadas do próprio texto ("Redação/Acrescentado/Revogado ... DE dd/mm/aaaa"):
  `fora` (norma fora do intervalo, alteração posterior à emissão, art. 39 do Anexo II fora da janela) é excluído em
  `RecuperadorLegislacao.buscar`; `nao_comprovada` (sem início, ou fim aberto sem consulta posterior à emissão)
  segue com `aviso_vigencia` à frente do resumo e o aviso sobrevive ao corte de contexto (`_resumir_fontes`).
  `ingestao.validar` passa a levantar ValueError sem início.
- Corpus atual (3.497 trechos): emissão 01/06/2025 → 199 fora, 3.243 não comprovadas, 55 vigentes; 01/05/2026 →
  79/3.357/61; 01/12/2026 → 8/3.421/68. "Não comprovada" reflete a falta de data de consulta por trecho no corpus.
- Testes: `tests/test_rag_vigencia.py` (13; 12 falhavam). Ajustado `tests/test_rag.py` (resumo agora traz o aviso).
  Suíte: 3828 passed, 18 skipped. Exemplo: `revisada`. Lote 1: sem conclusão 18,0% → 18,0% (motor intocado).
- Pendente com autorização: guardar redações anteriores por dispositivo (`redacao_id`, `tipo`) em coleção nova do
  Qdrant para recuperar o texto vigente na emissão; registrar `consultado_em` por trecho; a base legal SQLite
  (`base_legal.py`) ainda lê fim nulo como vigente. Limitação: a revogação de um parágrafo não exclui o artigo.

## Auditoria A28 — procedência, versão e vigência das fontes locais (19/12/2026)
- Problema levantado: só o snapshot CEST tinha hash, data de consulta e checagem de idade. Os outros 20 catálogos da
  raiz tinham, no máximo, uma data; edição manual passava sem aviso; os importadores sobrescrevem sem histórico.
- Correção: `fontes-manifesto.json` (uma entrada por catálogo: url, consultado_em, sha256, versao, vigencia,
  validade_dias=120, oficial, atualizador; campos ausentes no próprio arquivo ficam nulos, sem presunção),
  `revisor_fiscal/fontes.py` (pura: hash divergente, arquivo ausente, consulta ausente/vencida/no futuro, vigência
  que não cobre a emissão, fim aberto com consulta anterior à emissão, fonte não oficial; `registrar` guarda o hash
  anterior) e `tools/fontes.py verificar|registrar`. Um teste garante que todo catálogo da raiz está no manifesto e
  que os hashes conferem: alterar um catálogo exige `python tools/fontes.py registrar ARQ --consultado-em ...`.
- Situação em 19/12/2026 (`tools/fontes.py verificar`): 15 catálogos sem data de consulta; não oficiais ou não
  identificados: base-legal-cbenef-sp (LegisWeb), acordos-st-sp (inclui normaslegais.com.br), aliquotas-internas-sp
  e vetores-oficiais-nvidia (sem URL). Nenhum hash divergente.
- Testes: `tests/test_fontes_manifesto.py` (13). Suíte: 3841 passed, 18 skipped. Lote 1 sem alteração (motor intocado).
- Pendente com autorização: ligar os avisos ao `avisos_cobertura` da revisão (muda a saída de toda nota); trocar o
  início artificial 2026-04-06 da base legal cBenef SP e as URLs do LegisWeb por fontes oficiais (mudança de regra,
  exige medição do lote); preservar `cobertura_legal_*`/vigências em `atualizar_cest.py`; migrar constantes de código
  (pmpf.py, aliquotas_go.py, icms_pescado.py, validators.py) para catálogos com entrada no manifesto; hash do texto
  no payload do Qdrant (exige coleção nova).

## Auditoria A01 — cBenef GO: obrigação separada do início da tabela (19/12/2026)
- Problema: `validar_cbenef_go` usava `inicio_tabela` (01/01/2023, IN 1.518/2022 art. 2º) como data da obrigação.
  Notas de 01/01/2023 a 30/06/2023 sem cBenef eram apontadas como erro (falso positivo) e códigos voluntários
  anteriores a 01/01/2023 nunca eram conferidos.
- Norma: obrigação no RCTE, art. 167-C § 13 e art. 167-S-E, XIII (Decreto 9.952/2021), com efeitos a partir de
  01/07/2023 (Decreto 10.226/2023); dispensa do Simples no art. 167-C § 14 (Decreto 10.086/2022) e no art. 1º,
  parágrafo único, da IN 1.518/2022. **Data obtida em fonte secundária (LegisWeb id=442787)**: o portal da SEFAZ GO
  devolveu 403 na coleta; o catálogo traz `_pendente` para conferência no texto oficial.
- Correção: o catálogo (`cbenef-go-20261217.json`, re-registrado no manifesto A28) ganhou `obrigatoriedade`
  {inicio 2023-07-01, fonte, historico, _pendente}; o importador grava as mesmas constantes. A falta do código só é
  erro a partir da obrigação; código declarado depois do início da tabela é sempre conferido; antes da tabela a
  conferência vira alerta indicativo (`alertas_cbenef_go`). A gravidade desse alerta é decisão do responsável fiscal.
- Testes: 5 novos em `tests/test_cbenef_go.py`; o teste antigo da linha 47 continua válido (ausência antes da tabela).
  Suíte: 3846 passed, 18 skipped. Lote 1: sem emitente GO, sem conclusão 18,0 → 18,0.
- Pendente com autorização: gabaritos GO-03 (`docs/rag-perguntas-go.json`) e H-01 (`docs/rag-perguntas-go-controle.json`)
  esperam GO-IN-1518-2022-art2 como resposta para "data da obrigação"; versioná-los exige antes um trecho do RCTE
  art. 167-C/Decreto 10.226 no corpus, coletado do texto oficial. O `contexto_busca` de
  `corpus/legislacao-go/in-1518-2022.json` (art. 2º descrito como "data inicial da obrigação") entra no texto do
  vetor; corrigi-lo exige reindexação, por isso ficou como está.

## Auditoria A22 — chave fiscal por item (19/12/2026)
- Problema (reproduções no scratchpad da sessão): fontes, âncoras e fundamentos eram ligados ao item só pelo NCM.
  (1) fonte NCM_CEST cadastrada para 17.046.00 contava como "fonte específica" para outro CEST do mesmo NCM, que
  deixava de gerar pesquisa; (2) o excerto oficial sobre 17.046.00 ancorava a decisão de CEST de um salgadinho
  17.053.00 (`pesquisa_ia._menciona_item`); (3) o parecer podia repetir no item 2 o fundamento do item 1, com o CEST do
  item 1; (4) `lotes_parecer.grupos` dividia por posição e misturava perfis; (5) o painel juntava incisos distintos do
  art. 39 numa única decisão.
- Norma: o CEST distingue segmentos dentro do mesmo NCM (Conv. ICMS 142/2018, art. 3º e Anexos); cada inciso do
  art. 39 do Anexo II do RICMS/SP descreve um produto e exige descrição própria.
- Correção: `revisor_fiscal/chave_fiscal.py` (`chave_fiscal` = SHA-256 de NCM, CEST, cBenef, inciso, CST/CSOSN, CFOP,
  origem e, com a nota, UFs, indFinal e regime; `cests_citados`, `cbenefs_citados`, `cita_outro_codigo`). Aplicada em
  `_menciona_item` (texto de outro CEST/cBenef não ancora), `fonte_especifica` (NCM_CEST exige citar o CEST do item),
  `_ler_parecer` (recusa código que pertence a outro item do contexto e não a este), `grupos` (mesma chave no mesmo
  grupo) e `web/js/alertas.js` (inciso entra na chave do grupo; o detalhe "inciso X" continua por ocorrência).
- Testes: `tests/test_chave_fiscal.py` (7). Suíte: 3853 passed, 18 skipped; `tests/ui_parecer.cjs` aprovado.
  Lote 1: sem conclusão 18,0 → 18,0 (o medidor é determinístico; os caminhos de IA alterados não entram na medição).
  Efeito esperado: mais perguntas de pesquisa para itens cujo CEST não aparece na fonte local (menos FN) e recusa
  de pareceres copiados (o parecer cai no modo de reserva/repetição já existente).
- Limitações: `confirmacoes.py` continua chaveado por GTIN x tema (mudar exige migrar decisões salvas — decisão do
  responsável); `memoria_parecer`/`fundamentos_vistos` já eram seguros (avaliação do agente). Código citado de um item
  que não está no mesmo grupo não é detectado. A linha 318 deste arquivo (fonte vinculada por NCM) fica superada.

## Autocrítica independente do Sprint 2 (19/12/2026)
- Revisão independente (agente revisor) de cbba65a..4d94460; achados confirmados e corrigidos:
  1. `rag/vigencia._ANOTACAO` só lia a data colada ao ")" final: anotações com "DOE dd/mm/aaaa", parêntese interno
     ou "- efeitos" passavam sem data (FN silencioso). Agora toda data dentro da anotação conta (um nível de
     parênteses tolerado); teste varre o corpus e exige data em toda anotação datada. Efeito no corpus (2.272
     trechos JSON): 1 trecho a mais "fora" em 01/06/2025; sem mudança em 05/2026 e 12/2026.
  2. `lotes_parecer.grupos` ordenava por chave mas cortava no meio (A,A,A,B → [A,A],[A,B]); agora corta na
     fronteira de chave mais próxima do meio.
  3. `_ler_parecer`: o CEST alheio sem pontos ("1704600", "17 046 00", "17.046-00") escapava; agora comparado com os
     CESTs conhecidos dos outros itens. Comparação explícita com o item nomeado ("difere do item 1, CEST ...") é
     aceita. A checagem roda antes da trava de valores, para a mensagem indicar a causa.
  4. `chave_fiscal._CBENEF` aceitava qualquer `[A-Z]{2}\d{6}` (processos, protocolos); agora só siglas de UF.
- Achado mantido, com justificativa: `fonte_especifica` exige que a fonte NCM_CEST cite o CEST do item. A base
  distribuída (`exemplo-base-legal.json`, `base-legal-cbenef-sp.json`) não tem fonte NCM_CEST, então o lote não muda;
  numa base local com fonte NCM_CEST sem CEST no texto, o item passa a gerar pesquisa em vez de "fonte específica" —
  é o comportamento juridicamente correto (o NCM sozinho não comprova o segmento do CEST, Conv. ICMS 142/2018).
- Achados registrados sem correção: um único trecho com redação posterior exclui o artigo inteiro (depende da
  reindexação por redação, pendente de autorização); `_CEST_PONTUADO` pode casar número de lei "10.833.03" (só pesa
  se o item declarar outro CEST); agrupamento por inciso no painel aumenta o número de decisões (intencional).
- Suíte: 3862 passed, 18 skipped. README: "revisada". Lote 1: sem conclusão 18,0 → 18,0.

## Auditoria A05 e A13 — alíquota IBS/CBS por data; diferimento e devolução no cálculo (19/12/2026)
- Problema: (A05) nenhuma conferência da alíquota declarada contra a legal — pCBS 9% ou pIBSMun 0,05% em 2026 saíam
  "verificado" quando o valor batia com a alíquota errada; alíquota efetiva sem pRedAliq não era conferida contra a
  redução da tabela. (A13) gDif e gDevTrib não eram lidos: CST 510 com 100% diferido saía "divergente" (FP), vDif
  incoerente com pDif passava (FN) e vDevTrib abatido virava divergência (FP).
- Norma (texto local em `corpus/legislacao-complementar/lc-214-2025.json`): art. 346 (CBS 0,9% em 2026), art. 343
  (IBS estadual 0,1% em 2026, sem municipal), art. 344 (IBS 0,05% + 0,05% em 2027-2028), art. 347 (CBS 2027-2028 =
  referência − 0,1 p.p., sem número publicado), art. 7º-A (diferimento). Fórmula do diferimento conforme a
  calculadora oficial RTC (vDif = vBC × alíquota × pDif; devido = calculado − vDif). A NT 2025.002 não está no corpus.
- Correção: parser lê pDif/vDif/vDevTrib por esfera; `conferir_ibscbs` confere vDif e desconta o diferido;
  com vDevTrib aceita o valor com ou sem o abatimento como **inconclusivo** (regra da NT não confirmada);
  `aliquotas-ibscbs.json` (registrado no manifesto A28) + `conferir_aliquota_ibscbs` (alerta
  `IBSCBS_ALIQUOTA_DIVERGE`; sem alíquota legal publicada, `IBSCBS_ALIQUOTA_SEM_VIGENCIA` não bloqueante);
  monofásico (CST 620) fora; efetiva × (1 − redução da tabela) conferida mesmo sem pRedAliq.
- Testes: `tests/test_ibscbs_diferimento.py` (6), `tests/test_ibscbs_aliquotas.py` (7), montador fictício
  `tests/ibscbs_xml.py`. Suíte: 3875 passed, 18 skipped. Lote 1: 5.379 itens com IBSCBS, todos de 2026 com
  0,9/0,1/0; nenhum gDif/gDevTrib; sem conclusão 18,0 → 18,0.
- Pendente com autorização: CBS de 2027 em diante e IBS de 2029 em diante (sem número oficial); vDevTrib como
  abatimento (exige a NT no corpus); Simples Nacional em 2026 (art. 348, III, c); somas de vDif/vDevTrib contra
  IBSCBSTot; exigir gDif no CST 510 (indicadores da tabela cClassTrib — ver A06).

## Auditoria A06 e A08 — redução e grupos por CST; cClassTrib inexistente, encerrado, fora da NF-e e condição de uso (19/12/2026)
- Problema: (A06) cClassTrib com redução (200034, 200014) sem gRed saía "verificado" quando o valor batia com a
  alíquota cheia; pRedAliq sem pAliqEfet era ignorado no cálculo; CST 400 com valor, CST 510 sem gDif e CST 620 sem
  gIBSCBSMono passavam. (A08) código inexistente e código encerrado viravam a mesma pendência genérica "fora do
  recorte"; classe não admitida em NF-e (ex.: 200028) passava; 410999 em CFOP de venda passava; todo "verificado"
  sem regra de mérito parecia validado.
- Fonte: tabela de cClassTrib da calculadora oficial RTC (Receita Federal/Serpro, commit 0d4b073 já usado pelo
  importador): SITUACAO_TRIBUTARIA.SITR_IND_* (grupos exigidos por CST) e TIPO_DFE_CLASSIFICACAO (modelos admitidos).
  `cclasstrib-oficial.json` regerado com `grupos` e `modelos`; as 173 classes ficaram idênticas nos demais campos;
  re-registrado no manifesto. LC 214/2025 arts. 4º, 5º, II, e 6º, II (texto local) para as condições de uso.
- Correção (`revisor_fiscal/ibscbs.py`): `_registro_vigente` (inexistente / fora de vigência com mensagens próprias),
  `_grupos_exigidos` (modelo 55; gIBSCBS proibido com valor), `_grupos_pendentes` (gDif, gIBSCBSMono), redução da
  classe sem gRed → inconsistência; gRed sem pAliqEfet → o cálculo aplica p × (1 − pRedAliq); `alcance` informa
  quando as condições de uso não foram conferidas; `alertas_condicao_uso_ibscbs` (410999 em venda; 410001 em
  transferência da mesma raiz → 410002) como **indício não bloqueante** (`IBSCBS_CONDICAO_USO_INDICIO`).
- Teste antigo ajustado: `test_ibscbs_pauta.py` usava 200099 como "classe fora do recorte"; com a tabela oficial
  completa o código é inexistente (o teste agora exige a mensagem de inexistência). Não é mudança de gabarito.
- Testes: `tests/test_ibscbs_classificacao.py` (12). Suíte: 3887 passed, 18 skipped. README: "revisada".
- Lote 1: sem conclusão **18,0 → 18,1 (+0,1 p.p.)**: 6 itens CST 620006 sem gIBSCBSMono passam a pendência
  (`IBSCBS_ENQUADRAMENTO_PENDENTE` 96 → 102) — exigência do grupo pelo CST na tabela oficial. Indícios não
  bloqueantes no lote: 836 itens 410999 em CFOP 5102 (hortifrútis vendidos) e 13 itens 410001 em CFOP 5409 da mesma
  raiz. Nenhum código inexistente, encerrado ou fora da NF-e no lote.
- Pendente com autorização: gravidade dos indícios de condição de uso (tornar bloqueante somaria ~+14,8 p.p.);
  listas oficiais de NCM por classe (NCM_APLICAVEL da calculadora) para 200004/05/07/08/11/30/31/33/38/39/43/44 —
  importação de dado novo; 410014 com emitente CRT 3 (art. 164); estado "sem cobertura" para classes sem regra de
  mérito (marcar todas as 410xxx somaria ~+37,6 p.p. — não aplicado; o `alcance` registra a limitação).

## Auditoria A07 — benefício potencialmente aplicável e não declarado (19/12/2026)
- Problema: o motor só conferia benefício declarado (cBenef SP020030/SP020390, cClassTrib de benefício). Item SP→SP
  em venda, CST 00 a 18%, sem cBenef, de produto da cesta (art. 3º) ou do art. 39, ou com cClassTrib 000001 para
  produto do Anexo I da LC 214, não gerava nenhum apontamento (FN); o art. 39 só era avaliado com atividade
  atacadista declarada.
- Norma: RICMS/SP, Anexo II, art. 3º (carga de 7%, `corpus/ricms-sp/anexo_II.txt`) e art. 39 (12%, saída de
  fabricante ou atacadista); LC 214/2025, art. 125 e Anexo I (alíquota zero) — texto local.
- Correção: `revisor_fiscal/beneficio_nao_declarado.py` (`alertas_beneficio_nao_declarado`, pura). Condições: SP→SP,
  CFOP 5 de venda (transferência e devolução fora), regime normal (Simples fora), sem cBenef, carga acima da legal,
  vigência carregada (`cesta_art3`/`art39`). Art. 3º por NCM + descrição (`cesta.inciso_art3`); XXVI fora com
  indFinal=1. Art. 39 pelo capítulo, com o texto "depende de o emitente ser fabricante ou atacadista e da descrição
  exigida pelo inciso, não conferida", sem repetir a triagem do perfil atacadista. LC 214: NCM do Anexo I sem
  condição pendente **e** o produto nomeado na descrição (biscoito de polvilho não vira pão francês). Sempre indício
  não bloqueante `BENEF_NAO_DECLARADO_POTENCIAL` ("confirmar condições"), nunca erro nem conformidade.
- Testes: `tests/test_beneficio_nao_declarado.py` (6). Suíte: 3893 passed, 18 skipped. README: "revisada".
- Lote 1: 7 indícios (4 art. 3º, 3 art. 39); sem conclusão 18,1 → 18,1 (não bloqueante).
- Limitações e pendências com autorização: termos de descrição por inciso do art. 39 (hoje só capítulo); arroz ao
  consumidor final (Anexo I, art. 168) e hortifrutigranjeiros isentos (Anexo I, art. 36) sem tabela estruturada;
  crédito/glosa da destinatária quando o fornecedor tributa a mais (decide se é oportunidade ou risco); gravidade;
  `ART39_PRESUMIDO_SEM_CBENEF` (perfil atacadista) continua bloqueante e só pelo NCM — mudar altera o comportamento atual.

## Autocrítica independente do Sprint 3 (19/12/2026)
- Revisão independente (agente revisor) de bfca3c1^..83820cb, com o lote 1 rodado em leitura; nada alto/crítico.
  Corrigidos:
  1. cClassTrib ausente da cópia local virava inconsistência bloqueante; a tabela oficial recebe códigos novos
     (LC 227/2026), então agora é **pendência** "não localizado na cópia local ... confirme na tabela vigente".
     Código encerrado continua inconsistência. `test_ibscbs_pauta.py` ajustado de novo (mesmo caso 200099).
  2. A07 `_produto_nomeado`: uma palavra qualquer bastava ("FORMULA ENERGETICA" → fórmulas infantis) e o plural
     "Feijões" virava FEIJOE (feijão nunca casava). Agora exige o substantivo principal da descrição legal, com
     singular aproximado (OES/AES→AO, -S) e mais palavras genéricas.
  3. `conferir_aliquota_ibscbs` não olhava o regime: Simples Nacional em 2026 fica fora (LC 214, art. 348, III, c).
  4. Texto "Valores informativos em 2026" só aparece em 2026. 5. pDif acima de 100% diverge.
  6. Documentado por que o CST 410 tem conferência própria em `_grupos_exigidos`.
- Suíte: 3898 passed, 18 skipped. README "revisada". Lote 1: sem conclusão 18,1 → 18,1.

## Redesign Arcade 55 — interface (19/12/2026)
- Escopo: somente frontend (`web/`); motor, dados, histórico e configurações de produção intactos. Sem dependência
  nova, sem fonte ou recurso externo (CSP `'self'` mantida), sem recurso de jogos de terceiros.
- Sistema visual próprio `web/arcade.css` (tokens da paleta Arcade 55 em `estilo.css` com `light-dark()`); escuro
  como padrão, "Claro" e "Sistema" preservados (`aplicarTema`). Removidas as duas camadas antigas de redesenho de
  `estilo.css` que redefiniam os tokens (−~380 linhas).
- `web/js/hud.js` (somente leitura do resultado): etapas 1–7 confirmadas pelos campos da resposta (o servidor não
  envia progresso parcial; durante o processamento todas ficam "em andamento", sem simular avanço); HUD com contas
  da memória, dispositivos citados, impacto confirmado, tempo medido no navegador ("—" para revisão do histórico) e
  progresso; painel por tributo (ICMS, ICMS-ST, FCP, PIS, COFINS, IPI, IBS, CBS, CEST, cBenef, CFOP e Documento)
  com declarado × esperado (memória de cálculo), divergências, pendências, impacto, fundamentação, limites e
  providências. Nenhuma conclusão do motor é recalculada.
- Login e Ajuda Bluesoft na mesma identidade; DANFE mantém o papel branco.
- Acessibilidade (revisão WCAG 2.2 AA independente): contraste de texto ≥ 5,9:1 nos dois temas, bordas de campo
  ≥ 3:1, foco visível, abas WAI-ARIA com setas, estados sempre com texto, `prefers-reduced-motion` respeitado.
- Medição (escuro): CLS 320 px 0,148 → 0,003 (390 px); 1440 px 0,036 → 0,010; sem requisições externas.
- Testes: `tests/ui_parecer.cjs` passa a cobrir etapas, HUD e abas. Suíte Python 3898 passed, 18 skipped.
  `test_navegador.py` com Chromium: `test_busca_429_*` (2) já falhava antes do redesign.
- Arena 55 reescrita (seleção, especial, energia, vitória/derrota; `web/arena.css` carregada sob demanda). Pendente: carregar `arena.js` sob demanda; botão "KOF"
  aponta para ROM não oficial e aguarda decisão do responsável.
## A15 — tag de total vazia (19/12/2026)
- Parser preserva `<vX></vX>` em ICMSTot como texto vazio; `conferir_totais` o trata como total declarado inválido (TOTAL_INCONCLUSIVO), em vez de somá-lo como zero. Fonte: MOC Anexo I, grupo W02.
- RED 2 falhas (vICMS, vIPI), GREEN 3. Suíte 3742 passaram, 18 ignorados. CLI exemplo revisada. Lote 18,0% sem conclusão (base 18,1).
- Pendente: obrigatoriedade campo a campo por leiaute; A03/A34 prova independente; homologação H-01 (sem credenciais locais).

## A34 — divergência ancorada no item (19/12/2026)
- `validar` (pesquisa_ia) só aceita "divergente" se a justificativa citar campo ou valor do XML daquele item; texto genérico vira inconclusivo. Filtro mínimo, não comprova mérito jurídico.
- RED 1, GREEN 75 dirigidos; suíte 3743 passaram, 18 ignorados; CLI exemplo revisada. Lote não medido: regra só atua na pesquisa por IA, fora do motor.
- Pendente A03/A34: prova por dispositivo/trecho com vigência (depende do RAG homologado) e validação com provedor real.

## A33 — aplicabilidade por UF (19/12/2026)
- `validar` recebe o contexto da operação; "divergente" que cita sigla de UF diferente do emitente e do destinatário vira inconclusivo. Sem contexto, nada muda.
- Suíte 3744 passaram, 18 ignorados; CLI exemplo revisada. Lote não medido (só pesquisa por IA).
- Pendente: conferir data de emissão contra a vigência do dispositivo citado (depende de prova por trecho/RAG) e UF por extenso ("Paraná").

## Merge astra-fixes → main (19/12/2026)
- Visual Arcade 55 da main preservado (web/ e painel.py idênticos à main).
- pesquisa_ia: mantida a versão da main (A03 com citação por dispositivo, excerto e vigência ≤ emissão, mais forte que o filtro A34 da astra). Portado o A33: contexto da operação sem presumir SP e trava de UF alheia. Índice duplicado continua erro (ValueError).
- cbenef_go: mantido `_obrigatoriedade` da main (mesma função do Decreto 10.226/2023 da astra).
- base-legal-cbenef-sp.json registrado no manifesto (tools/fontes.py).

## A02 — art. 288 RICMS/SP por data (19/12/2026)
- Recorte do art. 288 (Livro II) com início em 01/07/2026: a redação do corpus foi dada pelo Decreto 70.498/2026 com efeitos a partir dessa data. Antes, o trecho valia desde 2000 por herança do arquivo.
- RED 1, GREEN; suíte 3961 passaram, 18 ignorados; CLI exemplo revisada. Lote não medido (só corpus do RAG, fora do motor).
- Pendente: redação anterior do art. 288 (SEFAZ-SP fora do ar na consulta); outros artigos com redação de 2025–2026 (Livro I 79, 124, 212-O; Livro II 278, 350, 395-R; Anexos I, II e III); reindexação só com autorização.

## A02 — artigos acrescentados com efeitos explícitos (19/12/2026)
- Recortes de início: Anexo I art. 184 (01/01/2026, Dec. 70.125/2025), Livro II art. 361-A (01/11/2025, Dec. 70.024/2025), Anexo III art. 51 (01/08/2025, Dec. 69.668/2025) e art. 52 (01/01/2026, Dec. 70.145/2025). Fonte: notas "efeitos a partir de" no texto do corpus.
- RED 4, GREEN; suíte 3965 passaram, 18 ignorados; CLI revisada. Lote não medido (só corpus do RAG).
- Pendente: artigos acrescentados sem data de efeitos explícita (vigência na publicação a confirmar no decreto); redações anteriores de artigos alterados (SEFAZ-SP inacessível); reindexação só com autorização.

## Cobertura de testes: fundamentos_deterministicos e icms_pescado (19/12/2026)
- Novo tests/test_cobertura_pescado_fundamentos.py (48 casos sintéticos, sem dados reais). fundamentos_deterministicos 78% → 100%; icms_pescado 82% → 100%. Pacote 93% (798 → 742 linhas não cobertas).
- Só testes; nenhuma regra alterada. Suíte 4013 passaram, 18 ignorados.

## Cobertura de testes: rag/qdrant e fila_ia (19/12/2026)
- tests/test_qdrant_cliente.py: ClienteQdrant contra servidor HTTP falso em 127.0.0.1 (sem Qdrant real nem rede externa). 59% → 100%.
- tests/test_fila_ia_ramos.py: aviso de configuração, falha definitiva com parecer determinístico, recuperação de reserva, reserva esgotada e despacho com processo falso. 75% → 100%.
- Só testes; código inalterado. Pacote 94% (742 → 660 linhas não cobertas). Suíte 4045 passaram, 18 ignorados.
