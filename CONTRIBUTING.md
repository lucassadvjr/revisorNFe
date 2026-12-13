# Fluxo de trabalho

A `main` é a versão de uso do projeto: tudo o que foi aprovado está nela, e é dela que o painel deve ser
executado (`python painel.py`).

## Mudanças

1. Crie uma branch curta a partir da `main` atualizada (`git switch -c nome-da-rodada origin/main`).
2. Abra a PR **contra a `main`**. Não empilhe PRs: se uma rodada depender de outra ainda aberta, espere a
   integração ou junte as duas.
3. Antes de pedir revisão:
   - `pytest -v` (inclui a matriz de cenários e o retrato de regressão);
   - `python main.py --real --xml exemplo.xml` deve imprimir JSON válido com `status=revisada`;
   - `python tools/matriz_cenarios.py` deve terminar com `0 com lacuna`;
   - se a mudança altera resultados de propósito, regrave o retrato com `python tools/atualizar_golden.py`
     e explique a diferença na PR.
4. Integre com **merge commit** depois do CI verde e apague a branch em seguida (ou ative, no GitHub,
   Settings → General → "Automatically delete head branches").
5. Registre a rodada no `CHECKPOINT.md` (o que foi feito, o que ficou pendente e o motivo).

Os fluxos de navegador têm um job separado no CI, que exige Chromium e falha se algum teste for ignorado.
Para reproduzir localmente, instale `playwright==1.65.2`, rode `python -m playwright install chromium`
e depois `python -m pytest tests/test_navegador.py`. A variável `REVISOR_CHROMIUM` permite usar
um Chrome ou Chromium instalado. Cada job publica um relatório JUnit.

## Regras do código

O CI instala as dependências transitivas de `ci/pytest.txt`, `ci/chromium.txt` e `ci/seguranca.txt`
com verificação de hashes. Para atualizar um lock, edite o arquivo `.in` correspondente e execute
com uv 0.13.14 o comando registrado no cabeçalho do `.txt`. Gere primeiro o lock do pytest, que
também fornece as versões de teste usadas pelo Chromium. As Actions são fixadas por SHA.

O job de segurança bloqueia vulnerabilidades conhecidas encontradas pelo pip-audit e achados de
severidade alta ou erros de análise no Bandit. O CI disponibiliza os relatórios JSON para investigação.

- Validadores puros, retornando listas de mensagens; cada regra simplificada indica a fonte oficial, a
  vigência e o limite (veja `AGENTS.md`).
- Alerta novo precisa de código estável em `revisor_fiscal/regras.py`.
- Nenhuma NF-e real no repositório: use fixtures fictícias em `tests/fixtures`.
- Segredos, parâmetros da empresa e a tabela fiscal da loja ficam fora do Git
  (`parametros-parecer.json`, `tabela-fiscal-loja.json`).

## Decisão de arquitetura do painel

O painel usa HTML, CSS e JavaScript nativos, servidos diretamente por `painel.py`. Uma página compartilhada atende `/revisao`, `/historico` e `/configuracoes`; `web/js/rotas.js` usa o histórico do navegador para preservar em memória o XML importado e a revisão aberta enquanto o usuário muda de tela. A distribuição local roda com Python, sem etapa de compilação do frontend.

A API e o motor determinam o resultado fiscal. O frontend apresenta a revisão completa para compras destinadas a SP e a conferência documental parcial para as rotas cobertas de MG de acordo com a resposta recebida. Ao alterar a navegação, preserve o estado da revisão, o foco no título ao mudar de tela e a indicação da rota ativa. Os fluxos do Chromium cobrem essas transições.

Reavalie essa decisão quando surgir uma interface com ciclo de publicação independente do painel, ou quando testes demonstrarem regressões recorrentes de estado ou foco entre telas mesmo após isolar o código responsável. Compare primeiro os recursos nativos disponíveis, como módulos JavaScript, com o custo de introduzir um framework e uma etapa de build.

## Homologação com o contador

`tools/gabarito.py gerar` monta uma planilha por item com a sugestão do motor; o contador preenche as
colunas `contador_*`; `tools/gabarito.py avaliar` mede a taxa de acerto e lista as discordâncias. Regra nova
que contraria o gabarito não deve ser integrada sem nova validação.
