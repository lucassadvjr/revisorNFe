# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A: achados no JSON/histórico e painel com fonte/vigência; abertura de revisões legadas preservada.
- Etapa B: snapshot CEST local com hash e atualização explícita; cobertura e vigência por registro; mapa do art. 39 versionado; amostra NCM/CEST isolada da revisão real.
- Etapa C1: fundamentos aritméticos/estruturais no motor; IA limitada a apontamentos interpretativos/documentais; grupos de até dois; parcial mecânico visível se a IA falha. Commit `24c1b32`.
- Etapa C2: memória por fornecedor com chave fiscal exata e SHA-256 da regra; sugestões rastreáveis e confirmação explícita. Commit `d51aaf7`.
- Etapa D1: fixtures sintéticos para 12 CSTs, 10 CSOSNs e campos especiais; teste do parser. FCP e diferimento permanecem presentes no fixture, sem interpretação pelo motor.
- Fase 3 já aplicada; não reaplicar `revisornfe-melhori1.patch`.
- Commits anteriores: `ca42c40`, `2071869`, `8abc261`, `d88aeaa`, `2515d19`, `4d537f5`, `24c1b32`, `d51aaf7`; D1 será commitada antes de D2.
- Testes depois de C1/C2: 201 passed. Depois de D1: `pytest -v` 224 passed em 5.26s (Python 3.13.2). Exemplo README: status `revisada`, 2 erros e 2 achados.

## Etapa em curso
- Etapa D2: teste de relógio nas datas 2026-12-31, 2027-01-01 e 2027-06-01.

## Decisões
- Revisão não acessa CONFAZ; atualizar snapshot por `python -m revisor_fiscal.atualizar_cest`.
- Vigência por registro indisponível estruturadamente fica nula; não inferir datas. Snapshot legado sem hash de origem/perdas gera alerta.
- O mapa art. 39 preserva a triagem existente, sem comprovar enquadramento; validar com contador e revalidar antes de 2027.
- Memória só sugere em combinação fiscal exata e regra com SHA-256 idêntico; não aplica decisões automaticamente. SQLite usa tabela aditiva.
- Nenhuma dependência de runtime adicionada.

## Pendências
- D2: testes de relógio e nenhum silenciamento de regras fora de janela.
- D3: gabaritos ampliados com novos códigos de achado.
- E: decompor `revisar()` com equivalência; FCP/diferimento/desoneração fundamentados; grupos IBS/CBS/IS vigentes; limite de cálculo ST.
- Validar com contador as simplificações tributárias ainda pendentes.
