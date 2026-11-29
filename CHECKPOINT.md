# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A: achados no JSON/histórico e painel com fonte/vigência; revisões legadas preservadas.
- Etapa B: snapshot CEST offline e atualização explícita; cobertura/vigência por registro; mapa art. 39 versionado; amostra isolada da revisão real.
- Etapa C1: fundamentos mecânicos no motor, IA somente interpretativa/documental, grupos de até dois e parcial mecânico em falha. Commit `24c1b32`.
- Etapa C2: memória por fornecedor com chave fiscal exata e SHA-256 da regra; sugestão com origem/data e confirmação manual. Commit `d51aaf7`.
- Etapa D1: XMLs sintéticos para os 12 CSTs, 10 CSOSNs e campos especiais. Commit `ad35553`.
- Etapa D2: teste de limites em 31/12/2026, 01/01/2027 e 01/06/2027; expiração gera aviso. Commit `6b43531`.
- Etapa D3: gabarito `gabarito-exemplo.json` com nove critérios por código/cobertura, vinculado ao hash do XML. Commit pendente.
- Histórico de commits anteriores: `ca42c40`, `2071869`, `8abc261`, `d88aeaa`, `2515d19`, `4d537f5`, `24c1b32`, `d51aaf7`, `ad35553`, `6b43531`.
- Testes etapa D: `pytest -v` 228 passed em 4.87s (Python 3.13.2). Exemplo README: `revisada`; homologação com 9 critérios e 0 divergências.

## Etapa em curso
- Etapa E1: dividir `revisar()` em pipeline de regras pequenas, preservando a saída do exemplo.

## Decisões
- Revisão não acessa CONFAZ; atualização por `python -m revisor_fiscal.atualizar_cest`.
- Vigências por registro que não existem estruturadas na fonte ficam nulas; não inferir datas.
- Mapa art. 39 é triagem, não prova enquadramento; validar com contador e revalidar antes de 2027.
- Memória sugere somente com chave exata e versão da regra idêntica; nunca aplica automaticamente.
- Fixture registra FCP/diferimento sem interpretar; aguarda fonte oficial.
- Nenhuma dependência de runtime adicionada.

## Pendências
- E1: decompor `revisar()` e provar equivalência da saída do exemplo.
- E2: FCP/diferimento/desoneração com fontes oficiais; grupos IBS/CBS/IS vigentes; limites do cálculo ST.
- Validar com contador simplificações tributárias ainda pendentes.

## Endurecimento
- Etapa 1 concluída: fontes oficiais consultadas em 29/11/2026; sem edição de 2027 confirmada. Avisos das janelas locais no resultado real. Snapshot CEST atualizado, 1.475 registros e 123 fora da extração; parte sem anexo identificado. 234 testes passaram; CLI revisada.
- Etapa 2 em curso: reproduzir Host inválido, proteger todas as rotas e verificar segurança no navegador.
- Pendentes: etapas 3 a 6 e escolha de licença.

- Etapa 2 concluída: Host/Origin centralizados, políticas HTTP, cache cadastral de 30 dias, logs sem URL, teste de chave e Chromium sem violação no exemplo. 241 testes passaram.
- Próxima etapa: conexões SQLite, retenção e duplicidade.

- Etapa 3 concluída: conexões SQLite com WAL, espera de 10 s e foreign_keys; retenção com modo de listagem, backup e exclusão transacional; duplicidade por chave com retorno da revisão existente. 244 testes passaram e CLI revisada.
- Etapa 4 em curso: consultar documentação oficial antes das validações de FCP, diferimento e demais campos.

- Etapa 4.1 concluída: leitura, evidência e códigos de FCP próprio, FCP-ST e FCP-ST retido. 249 testes passaram. Pendentes: diferimento CST 51 e demais campos da etapa 4; FCP diferido e incidência a validar com contador.

- Etapa 4.2 concluída: ICMS diferido CST 51 com evidência, classificação de divergência e distinção entre ausência e formato inválido. Próximo ponto: unidade tributável e GTIN.

## Parecer com alertas omitidos pela IA
Correção concluída. Cada alerta omitido aparece no relatório com o texto do motor e a decisão registrada ou a indicação de pendência. Item inteiro sem fundamento continua bloqueando o parecer. Testes locais aprovados. Pendente de validação com chamada real ao Gemini.
