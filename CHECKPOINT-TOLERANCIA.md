# Tolerância ajustável e memória de cálculo

## Etapa 1

Implementada na branch `tolerancias-fiscais`, criada a partir de `daeb661`. O objeto `Tolerancias` é imutável e trafega por parâmetro do painel e do revisor até os validadores. Os valores e limites são `Decimal`. ICMS próprio, ICMS-ST, base, totais, produto e carga nominal usam o parâmetro. R$ 0,03 de diferença passa de divergente para verificado com margem de R$ 0,05 nos cálculos de ICMS próprio, ICMS-ST e base.

O cálculo mantém o arredondamento monetário que já usava. Na base, a parcela percentual continua arredondada ao centavo antes de somar a parcela fixa. No art. 39, o padrão conserva a comparação da carga arredondada a duas casas com 12%. Um limite personalizado usa a distância em pontos percentuais da carga calculada. Os limites servem à triagem. Valores acima do padrão devem ser validados com o contador.

Os três validadores de ICMS tiveram a versão incrementada e os snapshots registram o código novo. A versão de regras entra na impressão fiscal existente. O formato do JSON padrão permanece o mesmo.

## Verificação

- JSON antes e depois, usando a árvore de `daeb661` como referência: 24 XMLs, 48 pares comparados e zero diferenças. Foram usados `exemplo.xml` e os 23 XMLs de `tests/fixtures/xml_sinteticos` da cópia `.publish-worktree`. Cada entrada rodou em modo real e demonstrativo.
- `python main.py --real --xml exemplo.xml` retornou `revisada`, 2 itens e 13 alertas.
- Testes de tolerância e snapshot: 13 aprovados.
- Suíte completa: 193 aprovados e 23 falhas HTTP de loopback com `WinError 10013`. As mesmas 23 falhas já ocorriam na base `daeb661`, com 181 testes aprovados antes desta etapa.

## Etapa 2

- O SQLite ganhou a tabela aditiva `preferencias`. A API local `GET/POST /api/configuracao-tolerancias` lê, grava e restaura o padrão. Preserva o valor anterior, valida Host/Origin nas escritas e limita o corpo JSON a 4 KiB.
- `--tolerancias-json` reproduz uma configuração pelo CLI. No servidor a opção fixa os limites do processo. Se omitida, cada revisão lê as preferências do banco uma vez. Homologação usa o padrão, salvo configuração em `parametros.tolerancias` do gabarito.
- Cada resultado novo grava os cinco limites e `personalizada`. Resultados antigos são interpretados com o padrão. O hash do XML mantém sua função original. A assinatura fiscal distingue os limites personalizados e preserva a versão de dados padrão. O contexto da IA e a premissa com seu SHA-256 usam os limites gravados na revisão.
- A comparação de 24 XMLs nos modos real e demonstrativo contra a etapa 1 encontrou somente o campo aditivo `tolerancias` nos 48 pares. O exemplo do README passou com e sem o arquivo de tolerâncias.
- Testes direcionados passaram, incluindo persistência, restauração, proteção HTTP, revisão reaberta e assinatura do parecer. A suíte completa teve 195 aprovados e as mesmas 23 falhas de loopback com `WinError 10013`.

## Etapa 3

- ICMS próprio, base do ICMS, ICMS-ST, valor do produto e totais expõem um bloco `evidencia` com fórmula, operandos e origem no XML, esperado, observado, diferença com sinal, percentual da base quando aplicável, limite, unidade e indicadores booleanos.
- A diferença é o valor observado menos o esperado. Resultado indisponível fica nulo. O campo `estado` mantém o vocabulário anterior e os indicadores permitem exibir a diferença aceita sem criar outro estado do motor.
- A revisão inclui `conferencia_produto` por item e `conferencias_totais` por total existente no XML. As funções legadas continuam retornando as mesmas listas de alertas.
- Comparação com `6d10a33`: 24 XMLs, 48 pares, somente os campos aditivos acima. O exemplo do README retornou `revisada`, 2 itens e 13 alertas. A suíte teve 197 aprovados e as mesmas 23 falhas de loopback com `WinError 10013`.

## Pendências

- O clone de publicação contém a interface de reaproveitamento. Os módulos de FCP, diferimento e fundamentos determinísticos pertencem à outra linha Git, presente na cópia `.publish-worktree`. A integração dessas linhas precisa preservar os validadores e o histórico de cada uma.
- A próxima etapa é destacar as divergências na interface. Depois vêm a visualização da memória de cálculo, as configurações e a medição de desempenho. As três primeiras etapas tiveram mudanças no backend, sem captura de interface.
- A validação HTTP da suíte completa permanece bloqueada neste ambiente.
