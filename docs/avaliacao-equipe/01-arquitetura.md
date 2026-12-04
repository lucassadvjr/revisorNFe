# Revisor Fiscal: arquitetura, achados e plano de refatoração

Escopo: leitura de /home/claude/lucassadvjr/revisornfe (AGENTS.md, README.md, CHECKPOINT.md, painel.py, main.py, revisor_fiscal/, web/js/). Nada foi editado. A suíte `pytest -q` rodou sem falhas neste ambiente (execução somente leitura, sem cache). Só está citado o que foi lido; onde não li o corpo de uma função, isso está dito.

Papéis aplicados: architect.md (estado atual, trade-offs, ADR curto) e planner.md (fases mergeáveis, arquivos, risco, critério de saída).

## 1. Mapa da arquitetura atual

```
XML -> parser.py (ElementTree) -> models.Nota/Item (dataclasses imutáveis)
  -> reviewer.revisar()  [reviewer.py:63-187]  orquestra ~20 módulos de regra
       validators / icms / integridade / cesta / pmpf / fcp / diferimento / ibscbs / cest / cbenef
       cada regra devolve list[str] (validators, integridade, cesta) ou dict de evidência (icms, pmpf, fcp)
       reviewer monta o texto dos achados e os acumula em Resultado.erros/alertas (list[str])
  -> regras.montar_achados()  [regras.py:256]  classifica o TEXTO por ~100 regex (PADROES) -> Achado(codigo, regra, fonte, vigencia)
  -> Resultado -> asdict -> dict "saco" ao qual painel.py::_post acrescenta ~20 chaves
       (operacao, documento, orientacao_entrada, bluesoft, fontes_legais, casos_semelhantes, perfis_aplicados, fila_ia...)
  -> historico.py: SQLite, tabela revisoes.resultado = JSON inteiro; conferencias (PK = texto do alerta);
       memorias_decisoes (sugestão por fornecedor+NCM+CFOP+CST+CSOSN+cBenef+codigo+versão da regra)
  -> parecer: lotes_parecer.gerar_por_grupos -> fila_ia (fila/retomada) -> llm_analyzer (FreeLLM/Gemini/Ollama + PARAMETROS_PARECER.md + SHA-256)
  -> entrada.orientar_entrada() + espelho_erp/espelho_bluesoft: orientação de conferência no Bluesoft (3 camadas, sem lançar)
UI: web/index.html + 10 scripts clássicos em web/js (escopo global, estadoPainel em base.js:17) servidos pelo dicionário ARQUIVOS (painel.py:41-60)
CLI: main.py reaproveita revisar() e orientar_entrada(), mas refaz o carregamento de catálogos e o contexto por conta própria
```

Pontos fortes verificados: registro `REGRAS` com fonte, vigência, limites e pendência por regra (regras.py:31-103); códigos estáveis; teste golden de 540 combinações (tests/golden, test_golden.py); migração de banco com backup; tolerâncias registradas por revisão; memória só sugere, nunca aplica.

## 2. Achados priorizados

### ALTO

**A1. O contrato entre regra e restante do sistema é o texto da mensagem.**
- Onde: regras.py:117-218 (PADROES, regex sobre a frase); reviewer.py:268, 276, 284, 292 usam `codigo_de(texto)` para decidir fluxo (remover alertas, marcar art. 39 compatível); as frases são montadas em reviewer.py:212-262 e 342-389, longe do padrão que as reconhece; alertas.js:360 e 376-380 repetem a ideia no front (busca por `endsWith` e regex).
- Impacto: reescrever uma frase muda o código para `NAO_CLASSIFICADO` ou quebra o fluxo do art. 39 sem erro. O teste de códigos estáveis (CHECKPOINT R2.4) pega mensagens sem código, mas não os quatro desvios de fluxo.
- Correção: `class Msg(str)` com atributo `codigo` (continua sendo "lista de mensagens", compatível com AGENTS.md e com JSON). Cada regra devolve `Msg("ART39_HIPOTESE", texto)`. `classificar()` passa a ler o atributo, com a regex só como fallback para revisões antigas. Migrar primeiro os quatro pontos de fluxo do reviewer.

**A2. Uma decisão do usuário é identificada pelo texto do alerta e as opções predefinidas só existem no navegador.**
- Onde: historico.py:98 (`conferencias` PK `(revisao, alerta)` onde alerta é a frase); painel.py:708-733 (`_conferir_alertas` recebe `alertas: list[str]`, decisão restrita a correto/divergente/anterior, resposta de até 480 caracteres); alertas.js:363-431 (`categoriaAlerta`, `orientarConferencia`, `opcoesConferencia` guardam perguntas e opções); alertas.js:111-113 (POST envia `decisao` + texto livre).
- Impacto: o motor e a IA recebem só o texto digitado (llm_analyzer.py:~190 `fundamento_informado`); a opção escolhida ("A ficha confirma a descrição...") não é dado estruturado. Impede responder uma vez e propagar a conclusão para o parecer, para a orientação do Bluesoft e para a memória. O agrupamento "aplicar ao grupo" é só de interface.
- Correção: `achado_id` estável (hash de codigo|item|regra|chave) dentro de `Achado`; catálogo server-side `PERGUNTAS[codigo] -> {pergunta, motivo, opcoes[{id, texto, decisao}]}` enviado no payload; POST `{achado_ids[], opcao_id, texto_livre}`; aceitar o formato antigo por compatibilidade. A IA passa a receber `opcao_id` e o texto da opção.

**A3. A memória de decisões perde trabalho já feito.**
- Onde: historico.py:364-367 `_versao_regra` aplica SHA-256 em `regra.__dict__` inteiro (descrição, fonte, vigência, limites, pendente); a chave também entra em `_chave_memoria` (historico.py:370-416). historico.py:446-480 `conferir`: ao reabrir (`confirmar=False`, linha 479) só apaga de `conferencias`, e `memorias_decisoes` (linha 474, INSERT simples sem UNIQUE) mantém a decisão; confirmações repetidas duplicam linhas.
- Impacto: corrigir uma vírgula em `Regra.pendente` invalida todas as sugestões já gravadas, e o usuário responde de novo; decisão reaberta continua sugerida em outras notas.
- Correção: `Regra.versao_criterio: int` incrementado manualmente quando o critério muda (não a redação); UNIQUE `(revisao_origem, item_origem, codigo_achado)` com upsert; ao reabrir, apagar a memória da origem. Migração aditiva com backup (já existe em backup.antes_de_migrar).

**A4. painel.py concentra HTTP, caso de uso e infraestrutura; a CLI duplica parte disso.**
- Onde: painel.py tem 992 linhas e mais de 35 imports; `_post` (735-905, ~170 linhas) faz perfis, revisão, orientação de entrada, Bluesoft, base legal, embeddings, casos semelhantes, fila de IA, gravação, memória e parecer síncrono; roteamento por cadeia de `if/regex` (735-755); `_recuperar_parecer` (661-706) mistura bloqueio, validação e transição de fila; painel.py:357-362 grava `_referencias_erp` como atributo privado em `Historico`; main.py refaz carga de catálogos, contexto e regimes.
- Impacto: o JSON que o README manda conferir (CLI) não percorre o mesmo caminho do painel (sem perfis, sem histórico, sem memória). Mudança no fluxo exige editar um método de 170 linhas.
- Correção: `revisor_fiscal/servico.py::revisar_nota(xml, parametros, dependencias) -> dict` usado por painel e CLI; painel.py vira roteador (tabela `{(método, padrão): handler}`) e serve `web/` por lista permitida em vez de listar cada arquivo; referências do ERP injetadas na criação do handler.

**A5. Fonte e vigência estão documentadas, mas em três mecanismos que não se falam, e as janelas vencem em 31/12/2026 (hoje é 03/12/2026).**
- Onde: vigencias.json (só `cesta_art3` e `art39`, `fim: 2026-12-31`); constantes em código: validators.py:9-10 (`INICIO_CBENEF_SP`, `FIM_SEM_C_BENEF`), pmpf.py:14-15; texto livre em regras.py:36 ("edição 20260901"), :71 e :77; reviewer.py:107 repete "06/04/2026" como string em vez de derivar de `INICIO_CBENEF_SP`; `Regra.fonte` é uma URL por regra, não por código (regras.py:89 atribui a URL do art. 39 a `CONTEXTO`, que é declaração do usuário).
- Impacto: ao entrar 2027 a cobertura some de forma desigual (o motor avisa para as regras em vigencias.json; PMPF e cBenef dependem de código). Não há teste que garanta que toda regra tenha fonte, data de consulta e vigência estruturada.
- Correção: `Regra.vigencia_inicio/fim/consultado_em` como datas, carregadas de um único arquivo; `vigencias.py` como única API; teste de completude de `REGRAS`; `avisos_janelas` cobrindo todas as regras com janela. Fazer antes de 31/12.

### MÉDIO

**B1. Pureza dos validadores só vale em parte.**
- Onde: validators.py:163-196 `alertas_cest` recebe `dados` e o altera (linhas 174, 191, 192: `pesquisa_cest`, `candidatos_cest`); é chamada em reviewer.py:305. Funções de icms.py, pmpf.py, fcp.py e diferimento.py devolvem dicts de evidência e o reviewer formata a frase (reviewer.py:212-262, 342-389), logo a mensagem de várias regras vive na orquestração, não no validador.
- Impacto: efeito colateral escondido em função que a regra do projeto define como pura; testes unitários da regra precisam montar um `dados`.
- Correção: `alertas_cest` devolve `(mensagens, evidencia)`; o reviewer aplica a evidência. Mover a formatação das frases para funções `mensagens_<regra>(evidencia)` ao lado de cada regra (casa com A1).

**B2. O motor depende da IA e a IA lê arquivo na importação.**
- Onde: reviewer.py:14 importa `Analisador, AnalisadorSimulado`; reviewer.py:78, 184-186 geram parecer dentro de `revisar()`; llm_analyzer.py:79-80 faz `read_text` de PARAMETROS_PARECER.md ao importar e concatena em `INSTRUCOES`; lotes_parecer.py:8 importa essas constantes; llm_analyzer.py tem 513 linhas com prompt, parse e validação do parecer (`_ler_parecer`, 209-330) e quatro provedores.
- Impacto: importar o motor (CLI, testes) carrega a pilha de IA; arquivo ausente derruba a importação; difícil trocar provedor ou testar o prompt isolado.
- Correção: `revisar()` não gera parecer (o parecer simulado vira função à parte); carregar PARAMETROS_PARECER.md sob demanda com SHA-256; dividir em `parecer/prompt.py`, `parecer/validacao.py`, `parecer/provedores.py`.

**B3. O resultado é um dict sem esquema nem versão de contrato.**
- Onde: `Resultado` (reviewer.py:37-60) vira `asdict` e painel.py:800-905 acrescenta chaves; historico.py:75-80 guarda tudo em `revisoes.resultado` (JSON texto); `VERSAO_ESQUEMA = 4` (banco.py:8) versiona o SQL, não o JSON; llm_analyzer.py:156-170 seleciona ~25 campos com `if campo in dados`; entrada.py, historico._chave_memoria (370-416) e o JS leem por chave.
- Impacto: renomear uma chave faz a IA perder contexto em silêncio (o filtro `if campo in dados` esconde a falta). Tem de haver teste que ligue produtor e consumidor.
- Correção: `TypedDict`/dataclass `RevisaoPersistida` com `versao_contrato`; teste que garante que todo campo pedido por `_preparar_contexto` existe no esquema; documentar o contrato no README.

**B4. Constantes e auxiliares duplicados, com risco de divergência entre motor e orientação de entrada.**
- Onde: `CFOP_ST` em validators.py:20 e entrada.py:34; `CST_ST`/`CSOSN_ST` em validators.py:153-154 e entrada.py:35-36; `_dec` em icms.py:43 e integridade.py:24; entrada.py:60 tem `_com_st` própria paralela a `validators.indica_st` (não li o corpo de `_com_st`).
- Impacto: o motor e o "o que conferir no Bluesoft" podem classificar o mesmo item como ST de modos diferentes. validators.py:19 mantém um TODO para ampliar `CFOP_ST`.
- Correção: `revisor_fiscal/constantes_fiscais.py` com fonte comentada; `entrada.py` importa daí.

**B5. Trabalho repetido por leitura e por item.**
- Onde: historico.py:339-362 `obter` chama `_sugestoes_memoria` em toda leitura (uma consulta por alerta pendente, conexão nova); alertas.js:338 faz GET de `/api/historico/{id}` num intervalo de 3 s durante a fila (setInterval de 3000 ms, alertas.js:~336-352); reviewer.py:162, 281, 293 chama `contexto.avaliar()` a cada item.
- Impacto: custo cresce com alertas pendentes e itens; mínimo para notas pequenas, notável com muitos itens.
- Correção: calcular sugestões no `salvar` e em `conferir` (guardadas no resultado) e não em `obter`; calcular `contexto.avaliar()` uma vez antes do laço.

**B6. Front-end em scripts clássicos com estado global.**
- Onde: web/js/*.js carregados em ordem e escopo global; `estadoPainel` (base.js:17), `limitesTolerancia` (tolerancias.js:10), `origemFocoDanfe` (danfe.js:278); alertas.js (431 linhas) mistura diálogo de decisão, polling de fila e catálogo de perguntas. O CHECKPOINT R4.2 já registra a migração para módulos como pendente.
- Impacto: dependência implícita de ordem de carga; difícil testar o catálogo de perguntas (A2) sem DOM.
- Correção: módulos ES um a um, começando por `perguntas.js` (puro, sem DOM) e depois consumo do catálogo vindo do servidor.

### BAIXO

**C1. Dois modos do motor (`demonstracao`) multiplicam caminhos.**
- Onde: reviewer.py:78, 109-113, 150, 153, 177-184 ramificam por `demonstracao`; o valor vaza para o JSON salvo (`modo_analise`) e para a memória (historico.py `operacao.modo_analise`).
- Impacto: cada nova regra precisa decidir em qual modo roda; o parâmetro explica por que `revisar()` ainda tem ~125 linhas após a decomposição R3.4.
- Correção: objeto de perfil (`PerfilDemonstracao`/`PerfilReal`) com os catálogos e quais etapas rodam, em vez de `if` espalhados.

## 3. Plano de refatoração (fases pequenas, cada uma mergeável)

Regra comum: saída do golden (540 combinações) e JSON do exemplo do README idênticos, salvo nas fases que mudam contrato (5 e 6), onde a mudança é aditiva e coberta por teste novo.

**Fase 0. Rede de segurança (sem mudança de comportamento).**
- Congelar: tests/test_golden.py, JSON de `python main.py --real --xml exemplo.xml`, resposta de `/api/revisar` via handler em memória (padrão já usado no teste de histórico).
- Novo teste: todo campo pedido por `_preparar_contexto` existe no resultado do exemplo.
- Risco: baixo. Saída: suíte verde e snapshots versionados.

**Fase 1. Vigência e constantes (A5, B4) — antes de 31/12/2026.**
- `constantes_fiscais.py` (CFOP/CST/CSOSN de ST) e uso em validators.py e entrada.py.
- `Regra.vigencia_inicio/fim/consultado_em` + `versao_criterio`; `vigencias.py` única API; reviewer.py:107 deriva a data da constante.
- Testes: toda regra de `REGRAS` tem URL, datas e limites; `avisos_janelas` cobre PMPF e cBenef; golden inalterado.
- Risco: médio (muda hash da regra: executar junto com a Fase 3 para não invalidar memória duas vezes).

**Fase 2. Mensagem com código (A1).**
- `Msg(str)`; migrar os 4 pontos de fluxo do reviewer (268, 276, 284, 292), depois `cesta.py`, `integridade.py`, `validators.py`; `classificar()` usa o atributo e mantém regex como fallback.
- Teste novo: reescrever uma frase não muda o código nem o fluxo do art. 39.
- Risco: baixo, golden é o oráculo.

**Fase 3. Memória estável (A3).**
- `versao_criterio` no lugar de `regra.__dict__`; UNIQUE + upsert em `memorias_decisoes`; apagar origem ao reabrir; migração aditiva com backup.
- Testes em test_memoria_decisoes.py: editar `Regra.pendente` mantém a sugestão; reabrir remove a sugestão; confirmar duas vezes não duplica.
- Risco: médio (migração de dados). Aplicar com backup automático já existente.

**Fase 4. Pureza e desacoplamento da IA (B1, B2).**
- `alertas_cest` sem efeito colateral; formatação das frases junto de cada regra; `revisar()` sem parecer; PARAMETROS_PARECER.md carregado sob demanda; dividir llm_analyzer.py em prompt, validação e provedores.
- Risco: médio no desmembramento de llm_analyzer.py (tests/test_llm.py, 372 linhas, protege). Fazer em PR separado do restante.

**Fase 5. Serviço de aplicação (A4).**
- Extrair `_post` em fatias, uma por PR: (a) perfis e parâmetros, (b) pós-processamento (operacao, documento, entrada, Bluesoft, base legal), (c) histórico e memória, (d) parecer. Painel e CLI chamam `servico.revisar_nota`. Roteador por tabela. `ReferenciasERP` injetado.
- Teste: snapshot da Fase 0 por fatia; teste novo comparando CLI e painel para o mesmo XML nos campos comuns.
- Risco: médio-alto; mitigar com fatias pequenas.

**Fase 6. Contrato de decisão (A2) — maior ganho contra repetição de perguntas.**
- `achado_id` em `Achado`; catálogo `PERGUNTAS` no servidor e no payload; endpoint de conferência aceita `{achado_ids, opcao_id, texto_livre}` e o formato antigo; coluna `opcao_id` em `conferencias` (migração aditiva); `_preparar_contexto` envia `opcao_id` e o texto da opção; `orientar_entrada` pode ler a opção quando o assunto for CFOP/crédito.
- Testes: decisão por grupo grava N linhas com um `opcao_id`; parecer recebe a opção; formato antigo continua funcionando.
- Risco: médio; depende das Fases 2 e 3.

**Fase 7. Contrato tipado e leitura barata (B3, B5).**
- `RevisaoPersistida` com `versao_contrato`; sugestões de memória calculadas na gravação/conferência e não em `obter`; `contexto.avaliar()` uma vez por nota.
- Teste: medir tempo de `obter` com 1.000 itens antes e depois (o test_desempenho.py existente é o ponto de partida).

**Fase 8. Front-end (B6) e perfis do motor (C1).**
- `perguntas.js` removido (vem do servidor) e módulos ES um por vez; teste de navegador já existente (tests/test_navegador.py, tests/ui_parecer.cjs) como regressão.
- Perfis de demonstração/real no motor, só se as fases anteriores mostrarem que o `if` ainda atrapalha.

### Ordem sugerida e dependências
0 -> 1 (urgente por data) -> 2 -> 3 -> 4 -> 5 -> 6 -> 7 -> 8. As fases 4 e 5 podem andar em paralelo se tocarem arquivos diferentes (llm_analyzer.py x painel.py). A fase 6 só começa depois de 2 e 3.

### Trade-off e decisão (ADR curto)
- Contexto: AGENTS.md exige validadores que retornam listas de mensagens.
- Decisão: `Msg(str)` com atributo `codigo`. Alternativas: dataclass de achado completo (quebra a regra do projeto e todos os testes que comparam strings) ou manter regex (status atual).
- Consequência: compatível com JSON e testes atuais; exige disciplina de criar o código no ponto da regra; a regex fica só para dados legados.

### Não verificado
- Corpo de `entrada._com_st`, `espelho_erp`, `espelho_bluesoft`, `referencias_erp` e `similaridade`; conteúdo de mapa-art39.json; comportamento da UI em navegador; quantidade exata de testes aprovados (a execução terminou sem falhas, o total não foi capturado).
