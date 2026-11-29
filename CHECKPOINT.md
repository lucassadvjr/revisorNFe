# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A — `achados` no JSON e no SQLite, painel com rastreabilidade recolhível, compatibilidade para revisões antigas sem esse campo. `erros` e `alertas` preservados.
- Etapa B — CEST offline por snapshot local com hashes, atualização explícita e validade configurável; campos de vigência por registro e contagens de extração; mapa art. 39 versionado; amostra NCM/CEST limitada à demonstração. Revisão real não carrega a amostra por padrão, pode receber CSV explícito.
- Fase 3 já aplicada; não reaplicar `revisornfe-melhori1.patch`.
- Commits: `ca42c40`, `2071869`, `8abc261`, `d88aeaa`, `2515d19`, `4d537f5`; commit C1 será registrado antes de iniciar C2.
- Testes após B4: `pytest -v` — 189 passed em Python 3.13.2. Exemplo README — `revisada`, 2 itens, 2 erros, 0 alertas, 2 achados (`CBENEF_AUSENTE`, `CEST_AUSENTE_CFOP_ST`), catálogo marcado `amostra_demonstrativa`.

## Etapa em curso
- Etapa C1 — fundamentos determinísticos para checagens aritméticas/estruturais do parecer; reduzir chamadas de IA para interpretação tributária e documental.

## Decisões tomadas
- A revisão nunca acessa o CONFAZ. Atualização manual via `python -m revisor_fiscal.atualizar_cest`.
- `snapshot_sha256` cobre metadados e registros normalizados; `fonte_sha256` cobre HTML baixado. Snapshot legado com data 2026-11-27, sem hash de origem nem contagem de perdas gera alerta.
- A página consolidada não fornece datas estruturadas por linha. Campos de vigência ficam nulos; não inferir datas.
- Mapa art. 39 preserva o mapeamento existente, a triagem por capítulo/posição não prova enquadramento, e a fonte consultada indica fim em 31/12/2026. Validar com contador e revalidar antes de 2027.
- Sem novas dependências de runtime ou mudanças de schema SQLite nesta parte.

## Pendências
- C1: concluída; conferir em piloto a clareza das evidências geradas para cada família de CST/CSOSN.
- C2: memória por fornecedor com migração aditiva, proposta de reaplicação apenas após confirmação.
- D: XMLs sintéticos para cada CST/CSOSN e condições especiais, relógio 2026/2027, gabaritos por códigos.
- E: decompor `revisar()` com equivalência de saída; FCP/diferimento/desoneração com fonte; grupos IBS/CBS/IS vigentes; limite de cálculo ST.
- Validar com contador simplificações tributárias pendentes antes de apresentar conclusão como definitiva.
