# 05 — Front-end do Revisor Fiscal (a11y, UX, manutenção, reconstrução)

Escopo: web/index.html (331 linhas), web/estilo.css (659), web/js/*.js (2.636 linhas, 10 arquivos). Repositório somente leitura, commit 7f6022a.
Verificação real: painel na porta 8799, Playwright/Chromium, exemplo.xml e fixtures (MG eletro, SP degustação), 1440 e 390 px, claro e escuro.
Capturas e dados: scratchpad/equipe/shots/ (ex-1440-light-full.png, ex-390-light-full.png, dialog-1440.png, crop-*.png) e res.json; roteiro em run_front.py.
Medições: sem overflow horizontal em 390 px; zero botões/links sem nome acessível; zero IDs duplicados; contraste de texto >= 5,0:1 nos dois temas.
Não verificado: leitor de tela real, Firefox/Safari, zoom 400 %, impressão, fluxo com parecer de IA (provedor "simulado"). Os fixtures reais com 502 (BrasilAPI offline) e 409 (mesmo XML reenviado) limitaram as capturas escuras/móveis às do exemplo.xml.

## 1. Acessibilidade (WCAG 2.2 AA)

**A1. Foco perdido e decisão não anunciada ao registrar (2.4.3, 4.1.3) — verificado.**
alertas.js:103-134: ao salvar, `mostrarAlertas` (alertas.js:128 -> :256 `replaceChildren`) destrói o botão "Conferir" que abriu o diálogo e depois `dialogo.close()` (:131) não tem para onde devolver o foco. Medido: `document.activeElement` = BODY após salvar (Esc devolve foco ao botão; salvar não). O usuário de teclado recomeça do topo da página (15 Tabs até o primeiro "Conferir"). Nenhuma mensagem é anunciada: `#estado-conferencias` (index.html:247) fica vazio e o contador `#total-alertas` (index.html:200) não é região viva. Correção: após re-render, focar o próximo alerta (ou o título "Alertas pendentes") e escrever "Decisão registrada: n pendentes restantes" numa única região `role=status` global.

**A2. Contraste não textual dos campos no tema escuro (1.4.11) — medido.**
estilo.css:37 `--linha-forte` escuro #5d6066 sobre papel #1c1e21 = 2,65:1 (mínimo 3:1) nas bordas de select/input/textarea (estilo.css:176-180). No claro 3,33:1 passa. Bordas dos cartões de alerta têm 1,3-1,4:1 (estilo.css:383); aceitável só porque o marcador !/× e o texto identificam o estado. Texto: todos os pares medidos passam (menor 5,0:1 em `.etapa span`/`.example` claro).

**A3. Alvos de toque/clique abaixo de 24 px (2.5.8) — medido.**
Checkboxes 19x19 px (estilo.css:188); os de alerta são criados sem `<label>` envolvente (alertas.js:206-211, só `aria-label`), logo o alvo é só a caixa. Links de bloco 20 px de altura nos itens: "Convênio ICMS 142/18", "MOC N17-20", "Ver as contas deste item", candidatos de CEST (estilo.css:433 `.dispositivo`, :436 `#itens td > a`; a regra de 24 px em :617-618 cobre só `#alertas a`, `.links-entrada`, `#fontes-legais`). Correção: `min-block-size: 24px` global em `a, summary` e rótulo clicável nos checkboxes (padrão 44 px no móvel).

**A4. Semântica de tabela removida e modal DANFE falso (1.3.1, 2.1.2, 4.1.2).**
Os container queries trocam `display` de table/tr/td por block/grid (estilo.css:367-375 entrada; :451-458 itens; :607-613 memória); Chrome/Safari removem os papéis table/row/cell, e os rótulos viram `::before content: attr(data-rotulo)`, que leitores tratam de forma desigual. O DANFE é `div role=dialog aria-modal` (index.html:319) com armadilha de Tab manual de 3 alvos (danfe.js:322-330), sem `inert` no resto da página; já o diálogo de conferência usa `<dialog>` corretamente. Correção: `<dialog>` também no DANFE; em telas estreitas usar cartões `<ul>/<dl>` reais em vez de reescrever `<table>` por CSS.

**A5. O selo do veredito vive em CSS (1.3.1, 4.1.3).**
"DIVERGENTE/PENDENTE/CONFERIDO" é `::after content` (estilo.css:304-308). Não é texto selecionável nem confiável em leitores; a frase em `#conclusao-nota` (conclusao.js:172) cobre o significado, mas o veredito curto não está no DOM. Além disso, ao concluir a revisão o foco não vai ao resultado e `#estado` (index.html:181) anuncia só "Revisão real · exemplo.xml", não o veredito. Há ~15 `role=status` estáticos (index.html:57,69,93,104,134,136,155,157,181,188,223,236,247,251,263,285,288,296,313,322), com `.scanner-texto role=status` dentro de blocos `hidden`. Correção: veredito como `<strong>` real dentro de `#conclusao-nota`, o selo vira decoração `aria-hidden`; `h2#resultado` recebe foco ao terminar (já tem `tabindex=-1`, index.html:175) e uma única região viva.

Pontos que já passam (manter): `lang=pt-BR`, link de salto (index.html:22), `:focus-visible` 3 px (estilo.css:94), `prefers-reduced-motion` e `prefers-contrast` (estilo.css:564-570), `[hidden]` forçado, tabelas com `role=region`+nome, diálogo com `aria-labelledby/describedby`.

## 2. UX contra a pergunta central

**U1. Em 5 segundos o desktop acerta; o celular não (verificado).**
Desktop 1440: veredito em y=500, contadores em y=718 (ex-1440-light-full.png): bom. Móvel 390: o formulário vem primeiro (index.html:114-173; estilo.css:546-549 empilha em uma coluna) e o veredito só aparece em y=2260 de 11.677 px. O link de salto só aparece com foco (estilo.css:115-117). Os contadores (index.html:197-202) não são links: "Alertas pendentes 12" não leva a lugar nenhum. A frase "2 divergência(s) do motor" não diz quais.
Correção: após o resultado, no móvel recolher o formulário em `<details>` "Dados desta revisão" e rolar ao veredito; transformar cada contador em âncora para a seção.

**U2. A ordem da informação enterra a decisão (verificado).**
Ordem atual no DOM (index.html:191-308): conclusão -> contadores -> limites -> **Entrada no Bluesoft** (y=934) -> Divergências (y=1742) -> **Alertas pendentes** (y=2014; no móvel y=4746) -> rastreabilidade -> itens (y=3951) -> memória -> parecer. A tabela de entrada vem antes do que deve ser resolvido e já afirma "Resolva as divergências..." (conclusao.js:63-67). Ordem proposta, que responde à pergunta: **O que está correto** (selo + n itens sem pendência) -> **Divergências** -> **Alertas pendentes por produto** -> **Entrada no Bluesoft** (liberada quando não houver pendência) -> itens -> memória -> parecer -> histórico.

**U3. O painel pergunta de novo o que já perguntou (3.3.7) — verificado.**
O formulário pede regime do destinatário e finalidade (index.html:137-153). Com "A confirmar", o resultado repete a pergunta como alerta ("Regime do destinatário pendente", dialog-1440.png) e como faixa na entrada ("Informe a finalidade da compra", conclusao.js:63-73). A resposta no diálogo só grava uma decisão (alertas.js:110-116: POST de `confirmar/alertas/resposta/decisao`); não atualiza o contexto da revisão. Reenviar o mesmo XML com o contexto corrigido retornou 409 "revisão existente" (observado em 3 execuções; acoes.js:44-54). Resultado: o analista responde na nota e de novo no alerta, e a faixa da entrada continua pedindo a mesma coisa. Correção: alerta de contexto vira um controle inline (regime, finalidade) que reexecuta a revisão no mesmo registro e propaga para todos os alertas dependentes.

**U4. Diálogo: a pergunta não combina com os controles; muitos passos por alerta (verificado).**
Para o alerta de regime, o título pergunta "Qual era o regime do estabelecimento na data de emissão?" (alertas.js:100, :403) e os controles são "Resultado da conferência: XML correto / divergência" e depois "Fundamento (opcional)" com as opções de regime (index.html:249-250; alertas.js:426). A resposta real está no segundo select e é opcional; o primeiro não faz sentido para o regime. Cada decisão custa abrir -> escolher resultado -> escolher fundamento -> confirmar, com o texto do alerta repetido. A lista é plana: 12 cartões sem agrupar por produto, sem descrição do item (só chip "Item 1", alertas.js:215-224), sem ordem de gravidade e com dois mecanismos paralelos (checkbox em lote + botão por cartão). A regra do produto ("opções predefinidas, aplicar ao grupo ou a produtos específicos") exige: opções como botões de rádio dentro do cartão, sem diálogo para o caso simples; diálogo só para "selecionar produtos". Erros de validação (alertas.js:105-107) saem em `role=status` sem `aria-invalid` (3.3.1/3.3.3). Neste checkout as sugestões de memória são só um `<small>` (alertas.js:226-234); os cartões de sugestão do CHECKPOINT-UI.md não estão neste código.

**U5. Densidade e desperdício de largura.**
Com 2 itens e 12 alertas a página mede 6.611 px (desktop) e 11.677 px (móvel). Acima da ferramenta há três `<details>` de ajustes e um `h1` de 64 px (y=170-357, index.html:109-112) que empurram a tela de trabalho. A coluna do formulário (25 rem, estilo.css:156) fica fixa depois da revisão; só o botão manual "Ampliar relatório" (base.js:22-27) a esconde. Há texto auxiliar repetido: index.html:219, :222, :241, :242, :277. Ver também a observação de que o "Limites desta revisão" (index.html:203-206) separa o contador do que importa.

## 3. Manutenção do JS

**M1. Dez scripts, um escopo global e ordem implícita.**
Carregados com `defer` em ordem fixa (index.html:10-19). base.js:21-41 declara ~15 constantes globais (`estado`, `erro`, `baixar`, `buscaItens`, `linhasItens`, `tentarParecer`...) e `estado`/`erro` são sombreadas por locais homônimos (alertas.js:141, conclusao.js:62, :170, :174). Dependências cruzadas sem declaração: `historicoEstado`/`historicoLista` nascem em base.js:143-144 e são usados em formulario.js:6; `descreverPerfil` (formulario.js:127) é usado em conclusao.js:162; `avisosDaRevisao` (tolerancias.js:35) em acoes.js:214; `pesquisaPrecoSt`/`conferenciaMvaSt` (itens.js) em acoes.js:198-201; `criar` (bluesoft.js:5) existe só nesse arquivo enquanto os outros repetem `createElement`. Trocar a ordem das tags quebra o painel; não há `type=module` possível sem mudar nada de CSP (módulos 'self' são permitidos).

**M2. Orquestrador monolítico, estado mutado e DOM como armazenamento.**
`exibirResultado` (itens.js:113-402) tem ~290 linhas: monta tabela de itens (itens.js:183-367), casos semelhantes, parecer, fila de IA e cabeçalhos. O diálogo altera o payload do servidor no lugar (alertas.js:117-130: `alertas_confirmados`, `decisoes_alertas`, `sugestoes_memoria`, `estado_validacao_parecer`) e há merge manual ao fim da fila (alertas.js:346-348). A seleção vive no DOM: `caixa.grupo = grupo` (alertas.js:208) e a seleção é relida de `input:checked` (alertas.js:199, :169). A invalidação de corridas é um contador manual `estadoPainel.operacao` espalhado por 6 lugares.

**M3. Regra de negócio por regex sobre texto de mensagem.**
`/^Item (\d+):/` está duplicada em alertas.js:14, :32, conclusao.js:37, :41, acoes.js:101; `categoriaAlerta` cai para regex de texto (alertas.js:376-381); `separarParecer`/`estadoFundamento` (conclusao.js:181-245) fazem parsing de texto livre do parecer da IA com ~20 padrões. Os achados já trazem `codigo`, `item`, `severidade` (alertas.js:276-292): a API deveria devolver alertas estruturados `{id, codigo, item, categoria, opcoes}` e o parecer em blocos JSON; o front só renderiza.

**M4. Eventos e HTML.**
Mistura de `.onclick =` (alertas.js:49, :99, :103, :222, :243; acoes.js:49, :109-110, :127, :228) e `addEventListener`. `salvar.onclick` e `opcoes.onchange` são reatribuídos a cada abertura do diálogo e capturam `resultado` antigo (alertas.js:99-103); cada cartão cria seus próprios closures em vez de delegação. `innerHTML` aparece uma única vez, com constante (conclusao.js:349): seguro, mas inconsistente com a política declarada em danfe.js:8. CSS: ~60 seletores por ID (`#alertas > li`, estilo.css:320-405), `!important` (:475-477), aliases "legados usados por trechos gerados no JS" (:59-76).

## 4. Proposta de reconstrução em 4 fases pequenas

**Manter (aprovado):** paleta grafite e laranja (tokens `:root`, estilo.css:26-77, com `light-dark()`), selo de veredito, scanner, DANFE (gerador e CSS próprios), fontes autohospedadas em /fontes, CSP `'self'`, sem build externo (ES modules nativos), medidas de contraste de texto já corretas, `<dialog>` nativo, link de salto, preferências de movimento/contraste.
**Refazer:** ordem das seções, fluxo de decisão, modelo de estado, renderização por componentes de função, tabelas responsivas, mensagens vivas, contrato de alertas estruturados.

**Fase 1 — Correções a11y e ordem (1-2 dias, sem mudar estrutura de JS).**
Devolver foco e anunciar decisão (A1); `--linha-forte` escuro >= 3:1 (A2); alvos 24 px (A3); veredito em texto real e foco no resultado (A5); mover Entrada para depois de Divergências/Alertas (U2); contadores viram âncoras (U1); no móvel formulário recolhido após o resultado. Aceite: Playwright verifica foco pós-decisão, `activeElement`, 3:1, 24 px, e posição do veredito < 600 px em 390 px.

**Fase 2 — Núcleo de estado e módulos (2-3 dias).**
`type=module` por arquivo; `store.js` com estado imutável (`resultado`, `decisoes`, `selecao`, `operacao`) e `emit/subscribe`; `api.js` (todos os fetch); `dom.js` (`el`, `criar`, `texto`). Remover globais e a ordem implícita (M1); extrair `exibirResultado` em `renderItens`, `renderAlertas`, `renderEntrada`, `renderParecer` chamadas por assinatura (M2). Delegação de eventos em contêiner único (M4). Aceite: nenhum `const` global fora de módulos; teste de carga com 500 itens sem regressão.

**Fase 3 — "Alertas pendentes" como tela de decisão (3-4 dias; precisa do backend).**
Contrato aditivo `alertas_estruturados[{id, codigo, categoria, itens:[n], opcoes:[{valor, rotulo}], contexto}]`. Agrupar por produto e por regra; cartão com opções predefinidas inline, "aplicar a todos os itens do grupo" ou "escolher produtos" (seleção em diálogo só nesse caso); alertas de regime/finalidade viram controle de contexto que reexecuta a revisão no mesmo registro e some das perguntas repetidas (U3, U4); fim do regex de mensagem (M3); validação com `aria-invalid`. Aceite: uma decisão de grupo em <= 2 interações; zero pergunta repetida entre formulário, alerta e entrada.

**Fase 4 — Tabelas, parecer e acabamento (2-3 dias).**
Cartões reais (`<ul>`/`<dl>`) no lugar de reescrever `<table>` por container query (A4); DANFE em `<dialog>`; parecer por produto/regra a partir de blocos estruturados em vez de `separarParecer`; reduzir texto auxiliar repetido e o `h1` gigante (U5); CSS por classe (BEM leve), eliminar aliases legados e `!important`; roteiro Playwright como teste de regressão visual nos 4 cenários (1440/390 x claro/escuro). Aceite: Playwright de ponta a ponta (importar XML -> decidir -> parecer) e teste de leitor de tela manual registrado.

## 5. Resumo dos achados (12)

| # | Tipo | Achado | Local |
|---|------|--------|-------|
| 1 | a11y | Foco perdido (BODY) e sem anúncio após registrar | alertas.js:128-131; index.html:247 |
| 2 | a11y | Borda de campos 2,65:1 no escuro | estilo.css:37,176-180 |
| 3 | a11y | Checkbox 19 px e links 20 px | estilo.css:188,433,436,617; alertas.js:206 |
| 4 | a11y | Tabela virando block; DANFE modal falso | estilo.css:367-375,451-458; danfe.js:322-330 |
| 5 | a11y | Selo em ::after, ~15 `role=status`, sem foco no resultado | estilo.css:304-308; index.html:181 |
| 6 | UX | Veredito a 2.260 px no móvel; contadores sem link | index.html:114-202; estilo.css:546 |
| 7 | UX | Decisão a 2.000 px (desktop) / 4.746 px (móvel), após Entrada | index.html:207-246 |
| 8 | UX | Regime/finalidade perguntados 3x; reenvio dá 409 | index.html:137-153; alertas.js:110-116; acoes.js:44 |
| 9 | UX | Pergunta x controles incompatíveis; lista plana; 4+ passos | alertas.js:100,215; index.html:248-250 |
| 10 | manut. | Escopo global e ordem implícita entre 10 scripts | base.js:21-41,143; formulario.js:127; tolerancias.js:35 |
| 11 | manut. | `exibirResultado` 290 linhas; payload mutado; DOM como store; regex em texto | itens.js:113-402; alertas.js:117,208; conclusao.js:181 |
| 12 | manut. | `.onclick` reatribuído, sem delegação; innerHTML isolado; CSS por ID | alertas.js:99-103; conclusao.js:349; estilo.css:320-405 |
