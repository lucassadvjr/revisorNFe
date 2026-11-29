# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A: achados no JSON/histórico e painel com fonte/vigência; abertura de revisões legadas preservada.
- Etapa B: snapshot CEST local com hash e atualização explícita; cobertura e vigência por registro; mapa do art. 39 versionado; amostra NCM/CEST isolada da revisão real.
- Etapa C1: fundamentos aritméticos/estruturais gerados pelo motor; IA limitada às pendências interpretativas/documentais; grupos de até dois itens; fundamento mecânico permanece visível quando a IA falha. Commit `24c1b32`.
- Etapa C2: memória por fornecedor em tabela SQLite aditiva, chave fiscal exata e versão SHA-256 da regra; sugestão apresenta origem/data e exige confirmação humana. Commit pendente.
- Fase 3 já aplicada; não reaplicar `revisornfe-melhori1.patch`.
- Commits anteriores: `ca42c40`, `2071869`, `8abc261`, `d88aeaa`, `2515d19`, `4d537f5`, `24c1b32`.
- Testes: C1 `pytest -v` 192 passed; C2 `pytest -v` 201 passed (Python 3.13.2). Exemplo README: `revisada`, 2 itens, 2 erros, 0 alertas, 2 achados.

## Etapa em curso
- Etapa D: XMLs sintéticos para CST/CSOSN e situações especiais, casos de vigência 2026/2027 e gabarito ampliado por código.

## Decisões
- Revisão não acessa o CONFAZ; atualizar snapshot com `python -m revisor_fiscal.atualizar_cest`.
- Sem vigência por registro estruturada na fonte, manter nulo; não inferir datas. Snapshot legado sem hash de origem/perdas gera alerta.
- Mapa do art. 39 preserva o mapeamento existente; triagem por capítulo/posição não prova enquadramento. Validar com contador e revalidar vigência antes de 2027.
- C1: as contas mecânicas não concluem enquadramento tributário; IA recebe somente conteúdo interpretativo/documental remanescente.
- C2: decisão só é sugerida com CNPJ válido, NCM, CFOP, CST, CSOSN, cBenef, código e hash da regra coincidentes. Sem decisão automática; banco antigo preservado por migração aditiva.
- Nenhuma dependência de runtime adicionada.

## Pendências
- D: famílias CST/CSOSN, ICMS-ST, desoneração, FCP, diferimento, importação, testes de relógio e gabarito.
- E: decompor `revisar()` com equivalência; FCP/diferimento/desoneração fundamentados; grupos IBS/CBS/IS vigentes; limite de cálculo ST.
- Validar com contador as simplificações tributárias ainda pendentes antes de tratar conclusões como definitivas.
