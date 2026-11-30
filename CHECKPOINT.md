# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A — `achados` no JSON e no SQLite, painel com rastreabilidade recolhível, compatibilidade para revisões antigas sem esse campo. `erros` e `alertas` preservados.
- Etapa B — CEST offline por snapshot local com hashes, atualização explícita e validade configurável; campos de vigência por registro e contagens de extração; mapa art. 39 versionado; amostra NCM/CEST limitada à demonstração. Revisão real não carrega a amostra por padrão, pode receber CSV explícito.
- Fase 3 já aplicada; não reaplicar `revisornfe-melhori1.patch`.
- Commits: `ca42c40`, `2071869`, `8abc261`, `d88aeaa`, `2515d19`; commit B4 será criado agora.
- Testes após B4: `pytest -v` — 189 passed em Python 3.13.2. Exemplo README — `revisada`, 2 itens, 2 erros, 0 alertas, 2 achados (`CBENEF_AUSENTE`, `CEST_AUSENTE_CFOP_ST`), catálogo marcado `amostra_demonstrativa`.

## Etapa em curso
- Etapa C2 - persistência indexada para reaproveitamento conservador; manter C1 em andamento na lista de pendências.

## Decisões tomadas
- A revisão nunca acessa o CONFAZ. Atualização manual via `python -m revisor_fiscal.atualizar_cest`.
- `snapshot_sha256` cobre metadados e registros normalizados; `fonte_sha256` cobre HTML baixado. Snapshot legado com data 2026-11-27, sem hash de origem nem contagem de perdas gera alerta.
- A página consolidada não fornece datas estruturadas por linha. Campos de vigência ficam nulos; não inferir datas.
- Mapa art. 39 preserva o mapeamento existente, a triagem por capítulo/posição não prova enquadramento, e a fonte consultada indica fim em 31/12/2026. Validar com contador e revalidar antes de 2027.
- Sem novas dependências de runtime ou mudanças de schema SQLite nesta parte.

## Pendências
- C1: fundamentos determinísticos e agrupamento IA menores.
- C2: medir em histórico sintético de 150 mil itens; estender a proteção de versões para as demais regras.
- D: XMLs sintéticos para cada CST/CSOSN e condições especiais, relógio 2026/2027, gabaritos por códigos.
- E: decompor `revisar()` com equivalência de saída; FCP/diferimento/desoneração com fonte; grupos IBS/CBS/IS vigentes; limite de cálculo ST.
- Validar com contador simplificações tributárias pendentes antes de apresentar conclusão como definitiva.

## Parecer com alertas omitidos pela IA
Correção concluída. Cada alerta omitido aparece no relatório com o texto do motor e a decisão registrada ou a indicação de pendência. Item inteiro sem fundamento continua bloqueando o parecer. Testes locais aprovados. Pendente de validação com chamada real ao Gemini.

## Memória de parecer e entrada por XML colado
Etapa em curso: primeira versão concluída. O parser lê cProd, GTIN comercial/tributável e unidades. O painel aceita colar XML no fluxo atual. Memória local por assinatura indexada de regra/contexto, vinculada à revisão de origem, prioriza CNPJ+cProd e aceita GTIN válido entre fornecedores. Reaproveitamento desativado fora do modo real. Fundamentos pendentes não entram na memória. Testes: 190 raiz e 254 publicação anteriormente; teste focado da memória passou nos dois. Pendente: validar Chromium ponta a ponta e UX/medição com notas maiores. Nenhuma dependência nova.

## Retomada da etapa C1 - 2026-11-30
- `conferir_base_icms()` agora marca como inconclusiva a base quando vFrete, vSeg, vOutro ou vDesc estão presentes mas inválidos; valida `pRedBC` entre 0 e 100 e recusa valores negativos nos adicionais/desconto ou desconto maior que a base.
- Incluído caso explícito: base integral de R$ 100,00 com redução XML de 38,89% resulta em vBC de R$ 61,11. A checagem é aritmética e não confirma direito ao benefício fiscal.
- Verificação focada: `tests/test_icms.py` - 21 passed.
- Verificação completa: `pytest -v` coletou 194 testes; 171 passaram e 23 testes do servidor HTTP falharam porque o ambiente bloqueou a abertura de sockets locais (WinError 10013). Não foi possível validar a integração HTTP neste ambiente.
- Exemplo CLI do README: JSON válido, modo `real`, 2 itens, 2 erros, 13 alertas e 15 achados.
- C1 permanece em andamento: continuar os fundamentos determinísticos e reduzir o trabalho da IA sem substituir a confirmação legal/documental.

## Retomada da etapa C2 - 2026-11-30
- Criado `revisor_fiscal/reuso.py` com impressão SHA-256 de produto e impressão fiscal. A impressão fiscal inclui NCM, CEST, CFOP, origem, CST/CSOSN, cBenef, pICMS, pRedBC, emissão, UFs, regimes, modo, versões de regra e hash dos dados (cBenef, CEST, mapa art. 39 e vigencias.json).
- Migração aditiva em `revisoes`: regimes, modo, hash XML, chave de acesso e CNPJ do emitente passam a colunas. `itens_analisados` guarda uma linha por item, impressões, campos fiscais e resumo. Registros anteriores são preenchidos a partir do JSON sem reescrevê-lo.
- `semelhantes()` consulta as colunas e índices em vez de `json_extract` no filtro ou `json_each` para recuperar o item. Impressão fiscal idêntica pode mostrar decisão anterior para confirmação; produto igual com contexto fiscal diferente só mostra diferenças. A busca lexical/embedding permanece como último nível aproximado.
- `Regra.versao` foi adicionada. Teste de snapshot bloqueia alterações sem bump nas três regras aritméticas ICMS; falta expandir a proteção para as demais regras.
- Testes direcionados do histórico/reuso: 63 passaram; após FTS5, BLOB float32 e migrações versionadas, 15 passaram na suíte focada.
- FTS5 com tokenizer `unicode61 remove_diacritics 2` pré-seleciona até 20 candidatos lexicais; quando não há correspondências usa o filtro indexado NCM/CFOP. Novos embeddings são gravados em BLOB float32 e registros JSON antigos são copiados para a tabela nova; cópia legada fica preservada.
- `pytest -v`: 203 testes; 180 passaram e 23 testes HTTP falharam com `WinError 10013` ao tentar abrir sockets locais bloqueados pelo ambiente.
- FTS5 e BLOB float32 foram implementados. Pendentes: medir em histórico sintético de 150 mil itens e estender a proteção de versões para regras não aritméticas.
- Medição exploratória com 150 mil itens repetidos: a primeira consulta levou ~10,3 s para 50 itens, acima da meta. Ajustei a ordem de junção do FTS com CTE materializada e CROSS JOIN para reduzir o trabalho ao conjunto estruturado; a nova execução excedeu 50 s durante a preparação sintética, foi interrompida e não produziu medida comparável. O tempo final permanece pendente.
