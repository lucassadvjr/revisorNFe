# Acompanhamento da auditoria (A01–A30)

Estados: Pendente | Em andamento | Implementado | Validado | Bloqueado.
"Implementado" = testes técnicos verdes. "Validado" exige homologação jurídica ou medição em lote real autorizado; testes não substituem homologação.

Base: main `b315d51` (o checkpoint `revisao/e2f-rag-local`/`8fad6cc` e os relatórios AUDITORIA-ECC-20261219, auditoria-h01-cbenef-go e rag-homologacao.tdd não estão no GitHub; critérios de aceite tirados do plano do usuário de 19/12/2026).

| Item | Sprint | Descrição | Estado | Evidência |
|---|---|---|---|---|
| A01 | 2 | cBenef Goiás: vigência da tabela × obrigatoriedade (Decreto 10.226/2023) | Implementado | eae5965 / bf30aaa — data de 01/07/2023 de fonte secundária; gabaritos GO-03/H-01 bloqueados (texto oficial 403) |
| A02 | 2 | Vigência legislativa do RAG por dispositivo e redação | Implementado | 6780622 / a4371dd + autocrítica — reindexação com redação por data pendente de autorização |
| A03 | 1 | Validação de evidências da IA | Implementado | d2f1678 (RED), acc24b6 (GREEN): citação por item validada; 12 testes. Pendente: conferir excerto contra a página. |
| A04 | 1 | Contradições nos pareceres | Implementado | e4f4b95 (RED), fa81e7b (GREEN): estados, erro/alerta citados, valores, base legal sem fonte, caminho legado; 25 testes. Pendente: revalidar texto da MemoriaParecer. |
| A05 | 3 | Alíquotas IBS/CBS por data, regime e operação | Implementado | bfca3c1 / 6d90cbe — CBS 2027+ e IBS 2029+ sem número oficial; Simples 2026 pendente |
| A06 | 3 | Reduções IBS/CBS e campos por CST/cClassTrib | Implementado | 782b27d / 840d477 — lote +0,1 p.p. (620 sem gIBSCBSMono) |
| A07 | 3 | Benefícios fiscais não declarados | Implementado | 845003d / 83820cb — indício não bloqueante; termos por inciso do art. 39 pendentes |
| A08 | 3 | cClassTrib: existência, vigência e compatibilidade | Implementado | 782b27d / 840d477 — indícios de condição de uso não bloqueantes (gravidade a decidir); listas de NCM por classe pendentes |
| A09 | 4 | CEST e PMPF: coincidência matemática não valida enquadramento | Pendente |  |
| A10 | 4 | ICMS-ST e Simples Nacional na entrada | Pendente |  |
| A11 | 4 | Crédito do Simples Nacional | Pendente |  |
| A12 | 4 | Crédito PIS/COFINS: CST, condições e vigência | Pendente |  |
| A13 | 3 | Diferimento e devolução nos cálculos IBS/CBS | Implementado | bfca3c1 / 6d90cbe — vDevTrib fica inconclusivo até a NT 2025.002 estar no corpus |
| A14 | 5 | Validações estruturais de PIS, COFINS e IPI | Pendente |  |
| A15 | 5 | Totais obrigatórios de ICMS ausentes ou inválidos | Pendente |  |
| A16 | 5 | Quantidade comercial e tributável | Pendente |  |
| A17 | 5 | Campos XML duplicados e contraditórios | Pendente |  |
| A18 | 5 | CFOP × tpNF, finalidade e natureza da operação | Pendente |  |
| A19 | 4 | Validação jurídica do ICMS-ST do Simples | Pendente |  |
| A20 | 4 | SP099999: estrutural × jurídico, preservando a opção do usuário | Pendente |  |
| A21 | 1 | Validação rigorosa do JSON da IA | Implementado | 215a8a4 (RED), 2f0c532 (GREEN): `json_ia.ler_json_ia` em 5 leitores; 52 testes. Pendente: envelopes HTTP e conferência pelo esquema. |
| A22 | 2 | Agrupamento indevido de produtos com fundamentos distintos | Implementado | 487ce37 / 4d94460 + autocrítica — confirmacoes.py (GTIN × tema) pendente de migração |
| A23 | 1 | Anonimização de identificadores e dados sensíveis | Implementado | 656c542 (RED), 118338a (GREEN): `anonimizacao.py` e anonimizador de XML; 19 testes. Bloqueado por autorização: texto dos embeddings. |
| A24 | 6 | Identificação da UF na interface | Pendente |  |
| A25 | 6 | Consultas legislativas nas fontes da UF correta | Pendente |  |
| A26 | 6 | Indícios não bloqueantes × pendências obrigatórias | Em andamento | Backend: indício de CEST e IPI_CST_SENTIDO não bloqueiam (b79ca07, medido no lote 1: sem conclusão 27,0% → 18,0%); falta a interface |
| A27 | 7 | Avaliação do RAG nas condições reais de produção | Pendente |  |
| A28 | 2 | Procedência, versionamento e vigência das fontes | Implementado | 0b34ca6 / 1d25a6e — avisos fora da revisão; URLs oficiais e vigências da base cBenef SP pendentes de autorização |
| A29 | 6 | Desempenho com notas grandes e histórico | Pendente |  |
| A30 | 7 | Avaliação fiscal independente com gabaritos revisados | Pendente |  |
