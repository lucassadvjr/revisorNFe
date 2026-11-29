# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A: achados no JSON/histórico e painel com fonte/vigência; compatibilidade com revisões legadas.
- Etapa B: snapshot CEST local e atualização explícita; cobertura/vigência por registro; mapa art. 39 versionado; amostra separada da revisão real.
- Etapa C1: fundamentos mecânicos no motor, IA somente interpretativa/documental, grupos de até dois e parcial mecânico em falha. Commit `24c1b32`.
- Etapa C2: memória por fornecedor com chave fiscal exata e SHA-256 da regra; sugestão com origem/data e confirmação manual. Commit `d51aaf7`.
- Etapa D1: 22 XMLs sintéticos por CST/CSOSN e um cenário tributário especial. Commit `ad35553`.
- Etapa D2: teste de janela em 31/12/2026, 01/01/2027 e 01/06/2027; regras expiradas geram aviso. Commit pendente.
- Fase 3 já aplicada; não reaplicar `revisornfe-melhori1.patch`.
- Histórico de commits: `ca42c40`, `2071869`, `8abc261`, `d88aeaa`, `2515d19`, `4d537f5`, `24c1b32`, `d51aaf7`, `ad35553`.
- Testes D1: 224 passed. Após D2: `pytest -v` 227 passed em 4.31s (Python 3.13.2). Exemplo README: revisada, 2 erros, 0 alertas, 2 achados.

## Etapa em curso
- Etapa D3: ampliar gabaritos de homologação com códigos de achado.

## Decisões
- A revisão não acessa CONFAZ; atualização por `python -m revisor_fiscal.atualizar_cest`.
- Vigências por registro não fornecidas estruturadamente ficam nulas; não inferir datas.
- Mapa art. 39 é triagem, não prova enquadramento; validar com contador e revalidar antes de 2027.
- Memória sugere somente com chave fiscal exata e versão da regra idêntica; nunca aplica automaticamente.
- O fixture especial registra FCP e diferimento; parser/validação desses campos aguardam fonte oficial na etapa E.
- Nenhuma dependência de runtime adicionada.

## Pendências
- D3: gabaritos ampliados por códigos e cenários sintéticos ligados a hashes XML.
- E: decompor `revisar()` com equivalência; FCP/diferimento/desoneração com fontes; grupos IBS/CBS/IS; limites de cálculo de ST.
- Validar com contador as simplificações tributárias pendentes.
