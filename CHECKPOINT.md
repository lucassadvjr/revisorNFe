# Checkpoint do Revisor Fiscal

## Etapa concluída
- Etapa A — rastreabilidade dos achados no JSON, histórico salvo e painel. Cada achado contém código, regra, item, severidade, mensagem, fonte e vigência.
- Compatibilidade mantida: `erros` e `alertas` continuam no formato anterior; registros SQLite antigos sem `achados` reabrem sem alteração.
- Fase 3 já aplicada. O patch disponível chama-se `revisornfe-melhori1.patch` e falha em `git apply --check` porque seus arquivos já estão incorporados; não reaplicar por `git am`.
- Verificação: `pytest -v` — 184 passed em Python 3.13.2. Exemplo README — status `revisada`, 2 itens, 2 erros, 0 alertas, 2 achados, todos classificados.
- Commit da fase 3/exposição: `ca42c40`. Commit complementar de testes/documentação da Etapa A ainda será criado.

## Etapa em curso
- Etapa B — catálogos versionados e revisão sem dependência de rede. Começar removendo a consulta ao CONFAZ dentro de `reviewer.py` e implementando snapshot local CEST com hash e atualização explícita.

## Decisões tomadas
- Não alterar nem inferir regra legal sem fonte oficial. Regras simplificadas devem declarar vigência, limites e pendência; itens sem validação legal permanecem alertas para conferência com contador.
- Migrações SQLite somente aditivas. Achados antigos ausentes são aceitos pelo painel como lista vazia, sem reescrever registros.
- Dependências do produto permanecem inalteradas. `pytest` foi instalado somente em pasta temporária para executar a suíte.
- A revisão real deverá funcionar offline; a atualização de dados será comando explícito.

## Pendências
- B: snapshot CEST, hash/data, idade configurável, perdas da extração, vigência por registro, mapa art. 39 versionado e separar amostra demonstrativa.
- C: fundamentos determinísticos no parecer, reduzir grupos de IA, memória proposta por fornecedor sem aplicação automática e atualizar premissas/hash.
- D: XMLs sintéticos CST/CSOSN e cenários complementares, relógio 2026/2027, gabaritos por código e documentação.
- E: decompor `revisar()` preservando saída, FCP/diferimento/desoneração com fonte, apurar grupos IBS/CBS/IS vigentes e documentar limites de ST.
- Confirmar fontes oficiais e vigências antes de tornar qualquer validação fiscal conclusiva.
