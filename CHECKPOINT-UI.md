# Checkpoint UI — reaproveitamento de análises

## Etapas concluídas nesta rodada

- Etapas 1–4: cartões de sugestão próximos aos alertas, comparação por item, filtros, indicador na tabela e contador no resumo. Nenhuma sugestão é gravada sem ação e confirmação explícitas.
- Etapa 5: casos históricos são hidratados ao abrir cada grupo; usa `DocumentFragment` e delegação de eventos. O índice de sugestões por alerta evita `.find` repetido. A conferência atualiza a interface de forma otimista e reverte o estado afetado se a gravação falhar.
- Etapa 6: atalhos opcionais A/R/C, avisos com `aria-live`, tema escuro do sistema, movimento reduzido, foco visível, roteiro manual e teste Playwright com capturas. O teste ponta a ponta por loopback segue pendente.

## Decisões de implementação

- Só `fiscal_igual` permite apresentar sugestão aplicável. Produto igual com contexto fiscal diferente mostra diferenças; sem produto igual, o caso é apenas contexto.
- Sugestões conflitantes ficam separadas por decisão. Aplicar abre o diálogo de conferência existente e requer confirmar os itens e a justificativa editável.
- A rejeição é visual e permanece apenas na sessão, porque o backend atual não oferece persistência para esse estado.
- Versões antigas são comparadas quando o payload inclui versões atuais. Sem versão no payload, a interface não inventa desatualização.
- Mantidos IDs existentes. A nova interface aceita o contrato atual e consome campos aditivos opcionais.

## Verificações e medições

- `node --check web/painel.js`, `python -m py_compile tools/gerar_historico_ui.py` e `git diff --check`: aprovados.
- Comando de exemplo do README (`python main.py --real --xml exemplo.xml`): JSON válido, `status=revisada`, 2 itens e 13 alertas.
- `pytest -v` via pytest local: 181 aprovados. Os 23 testes HTTP existentes falharam na conexão de loopback com `WinError 10013`. O novo teste importa XML no handler com transporte em memória, encontra decisões conflitantes na base pré-populada, confirma e reabre a decisão gravada no SQLite.
- Playwright com Brave em 1440, 1024 e 390 px, nos dois temas. Validou grupos mistos, desatualização, rejeição, justificativa histórica preservada, confirmação sem gravação antecipada, rollback simulado, contador, estado vazio, retorno de foco com Esc e estilos de impressão. As seis execuções tiveram zero requisições externas e passaram na verificação de largura da página. O roteiro gerou 18 capturas em `tests/saida/capturas-ui`.
- Chromium/Brave local, preview offline com fixture e `fetch` interceptado. A fixture confirma os estados de comparação, lazy hydration e indicadores na tabela. Não houve chamada externa nessa prévia, mas isso não substitui log de rede de uma sessão Playwright.
- Renderização sintética, incluindo agrupamento/resumo e primeiro cartão aberto, em milissegundos:

  | Itens | Todos os cartões (antes) | Sob demanda (depois) | Cartões iniciais |
  | ---: | ---: | ---: | ---: |
  | 50 | 48,9 ms | 31,2 ms | 1 |
  | 500 | 588,2 ms | 69,9 ms | 1 |
  | 2.000 | 730,2 ms | 370,7 ms | 1 |

  Medição de navegador local, uma passagem por tamanho; é comparativa, não um benchmark estatístico. O tempo inclui trabalho de montagem da lista e do resumo, não apenas criação de nós.

## Arquivos auxiliares

- `tools/gerar_historico_ui.py`: cria XML e banco SQLite de demonstração com dados fictícios e decisões corretas/divergentes. Recusa sobrescrever arquivos existentes.
- `tests/ui_reaproveitamento_manual.md`: roteiro de verificação dos fluxos, payload opcional desatualizado, filtros, teclado e temas.
- `tests/ui_reaproveitamento.cjs`: teste de navegador com rotas interceptadas e capturas.

## Contrato aditivo

- O histórico inclui `conferencias[].resposta` em casos encontrados por impressão quando há uma justificativa gravada. A origem continua preservada ao editar a justificativa da revisão atual. Nenhuma alteração no motor fiscal.
- O cartão separa sugestões com versões diferentes. Uma sugestão explícita tem precedência sobre a mesma origem no formato legado. O diálogo desabilita itens incompatíveis e o contador acompanha as decisões pendentes que podem ser aplicadas.

## Pendências e limites

- Ainda falta validar o fluxo completo servindo `painel.py` com a base pré-populada. Os testes HTTP não conseguem usar loopback neste ambiente.
- O Playwright foi executado pelo Node com o Brave. O acesso do navegador ao `painel.py` em loopback retornou `ERR_NETWORK_ACCESS_DENIED`. A validação por navegador usou API simulada e a persistência foi testada separadamente com o handler e SQLite. Faltam capturas do antes com o baseline solicitado e o fluxo único de importação até o parecer pelo navegador.
- O backend atual não envia versões históricas/atuais no payload; o estado desatualizado precisa de fixture opcional e ainda não foi verificado pelo fluxo real.
- Leitor de tela real, navegadores além de Chromium/Brave e impressão física não verificados.
- Publicação consolidada na branch `reaproveitamento-fiscal` do clone `revisorNFe-github`, com base na referência local `origin/main`. As etapas anteriores foram desenvolvidas na raiz sem histórico Git.
- Próximo passo: executar o roteiro manual em ambiente com loopback permitido, registrar capturas responsivas/temas e completar testes visuais e de persistência.
