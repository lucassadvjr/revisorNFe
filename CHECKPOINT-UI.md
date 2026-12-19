# Rodada visual do Revisor Fiscal

Base local: bb1f6b2. Trabalhar sobre este checkout para manter achados e memória por fornecedor.

| Etapa | Estado | Entrega |
|---|---|---|
| 1 | Em curso | Capturas iniciais, tokens, temas, contraste e teclado |
| 2 | Pendente | Resumo da nota, navegação e orientação de entrada |
| 3 | Pendente | Alertas agrupados, decisão em lote e desfazer |
| 4 | Pendente | Tabela responsiva, cobertura por item e filtros |
| 5 | Pendente | Parecer, referências e histórico pesquisável |
| 6 | Pendente | Configuração, importação, impressão e acabamento |

Conservar HTML, CSS e JS locais, IDs e ordem das decisões. Usar texto junto às cores de estado.
Em cada etapa comparar exemplo e nota sintética longa em 1440, 1024, 768 e 390 px nos dois temas; registrar rede, teclado, contraste e pytest antes do commit.
Chrome via Playwright funcionou. Oito capturas iniciais do exemplo em ui-capturas/antes. Primeiros ajustes locais: salto ao resultado, foco visível, rótulos dos diálogos e movimento reduzido. Pendente: nota longa, temas, contraste e verificação completa da etapa 1.
Tema Sistema/Claro/Escuro implementado. Chromium: selecao gravada apos recarga, primeiro Tab no atalho, exemplo sem overflow nem chamadas externas em oito combinacoes. Capturas em ui-capturas/depois. 228 testes passaram. Ainda faltam contraste, nota longa e auditoria completa de teclado.

## Contraste dos tokens
- tema-tinta / tema-papel, claro 14.02:1, escuro 12.95:1.
- tema-suave / tema-papel, claro 6.88:1, escuro 8.59:1.
- tema-ok / tema-ok-fundo, claro 6.17:1, escuro 8.90:1.
- tema-erro-texto / tema-erro-fundo, claro 7.17:1, escuro 8.57:1.
- tema-aviso / tema-aviso-fundo, claro 6.99:1, escuro 9.24:1.
- linha-controle / tema-campo, claro 4.32:1, escuro 5.07:1.
- foco / tema-papel, claro 7.03:1, escuro 10.05:1.
228 testes passaram. CLI do README retornou revisada. Pendente verificar nota longa e roteiro completo por teclado no Chromium.

Nota sintética de 40 itens importada no Chromium em 1440, 1024, 768 e 390 px nos temas claro e escuro. As oito combinações ficaram sem rolagem horizontal da página. Capturas em ui-capturas/depois. Pendente comparar com o estado inicial da nota longa e completar o roteiro por teclado.
A fila do parecer ganhou recuperação por ausência de progresso fora do roteiro visual. A suíte passou com 229 testes.

## Redesenho editorial (19/12/2026)

- Maquete aprovada: `.claude/previews/painel-revisao.html`.
- `web/estilo.css`: paleta editorial (papel quente, tinta, vermelhão só para divergência), serifa nos títulos, mono em rótulos e números; camada final "Redesenho editorial" repete os tokens (blocos anteriores redefiniam a paleta em `@media screen`) e redesenha topo, abertura, área do XML, conclusão (selo + frase), números grandes, listas de achados, tabelas e diálogos. Sem fontes externas (CSP 'self').
- `web/index.html`: marca "Revisor Fiscal · NF-E 55", navegação numerada (`<sup aria-hidden>`), título em três linhas com `aria-label`, Goiás na cobertura. IDs e classes usados pelo JS mantidos (`.atalhos [data-rota]`, `.intro`, `#tema-painel`).
- Verificado com Playwright no painel real (exemplo): desktop claro e escuro, celular 390 px, Histórico e Configurações; sem erros de JS.
- Pendentes: telas internas (Guia de entrada, Fila de produtos, DANFE, ajuda do Bluesoft) só herdaram os tokens; fontes próprias (ex.: Fraunces/Inter em web/fonts) se quiser acabamento além das fontes do sistema.
