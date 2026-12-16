# Auditoria de lacunas do Revisor fiscal (16/12/2026)

Base da auditoria: branch `main` (commit `8cb7570`), 3056 testes passando e o lote real da loja 1. O lote tem 651 NF-e de entrada e 5636 itens, e a loja é do Lucro Real.

No lote, o revisor gerou 14 erros, 3844 alertas e 1997 avisos de cobertura. 93 notas têm indício real de erro do fornecedor. **A maior parte dos alertas restantes não é erro: é falta de dado ou de validação.** As tarefas abaixo atacam essas faltas.

Cada tarefa traz tipo, prioridade, entrada, saída e critério de aceite. Regras gerais: `AGENTS.md` e `docs/HANDOFF-IA.md` (vigência dos últimos 2 meses, fonte oficial, nada de XML real no repositório, sem segredos).

Tipos:
- **D** = extração de dados (pode ir para outra IA);
- **C** = código, com TDD (RED → GREEN);
- **V** = validação com o contador.

---

## P0: urgente (vence em 31/12/2026)

### G1. Edições de 2027 que substituem tabelas que vencem em 31/12 (D)
Todas as notas do lote recebem o aviso `VIGENCIA_A_VENCER`: as janelas locais do art. 39 e do art. 3º do Anexo II terminam em 31/12/2026. A Portaria SRE 27/2026 (bebidas) também.
- **Entrada:**
  - decreto ou alteração do RICMS que prorrogue ou mude o art. 39 e o art. 3º do Anexo II a partir de 01/01/2027;
  - a portaria de bebidas de 2027, que substitui a SRE 27/2026.
- **Saída:**
  - `vigencias.json` atualizado;
  - um novo `precos-bebidas-sp-2027.json` no formato de `precos-bebidas-sp.json` (ver `docs/HANDOFF-IA.md`);
  - texto para o `corpus/`.
- **Aceite:** nota emitida em janeiro de 2027 deixa de cair em "sem cobertura" no PMPF, no art. 39 e na cesta.
- **Se o ato ainda não saiu:** registrar "não publicado" e a data da consulta.

---

## P1: maior volume de ruído no lote

### G2. PIS/COFINS por NCM: 1128 alertas em 101 notas (D + C)
`PIS_COFINS_NCM_CONDICAO`: o NCM *pode* ter alíquota zero ou monofásica, e o revisor não sabe qual hipótese vale. Os grupos mais comuns: bebidas frias (536), lácteos (285), pré-misturas e pão (101).
- **D:** tabela NCM → hipótese (monofásico, alíquota zero ou tributado), com condição, lei, artigo e vigência. Use as Leis 10.147/00, 10.485/02, 10.833/03 e 10.925/04 e a legislação de bebidas frias (Lei 13.097/15, arts. 14 a 36). Formato: o de `mapa-pis-cofins-ncm.json`. Também o texto das leis para o `corpus/`.
- **C:** quando o NCM tem uma única hipótese sem condição, decidir em vez de alertar.
- **Aceite:** menos da metade dos alertas atuais no lote, sem novo falso "verificado".

### G3. CEST: 413 alertas de CEST ausente com candidatos, 112 sem correspondência, 97 ausentes em item com ST (D + C)
O snapshot `cest-confaz.json` tem 123 registros fora da extração e 1475 sem vigência individual. Por isso aparecem os avisos `CEST_SNAPSHOT_PENDENTE` e `CEST_CATALOGO_PARCIAL` em todas as notas.
- **D:** extrair do Convênio ICMS 142/2018 (Anexos II a XXVI) e das alterações a tabela completa CEST × NCM × descrição × vigência. O texto já está em `corpus/legislacao-complementar/conv-icms-142-2018.json`, mas os anexos foram cortados.
- **C:** usar a vigência por registro e reduzir os candidatos pela descrição do produto.
- **Aceite:** os avisos de snapshot somem e `CEST_AUSENTE_CANDIDATOS` cai para menos da metade.

### G4. IBS/CBS: 398 alertas de mérito (C + V)
A tabela oficial de cClassTrib já está no projeto. O que sobra é saber se o produto está mesmo no Anexo I da LC 214 (200003, cesta básica nacional).
- **C:** criar um mapa NCM → anexo da LC 214 (I, VII, VIII, XV…) a partir do texto da lei, que já está no corpus. Conferir NCM × cClassTrib e alertar só quando não bater.
- **Aceite:** item com NCM listado no anexo da sua classe fica "verificado".

### G5. Art. 39 e cesta (art. 3º): 398 hipóteses, 281 sem correspondência e 127 compatíveis (D + V)
- **D:** tabela por inciso → NCMs e palavras exigidas na descrição. Ver `mapa-art39.json` e `revisor_fiscal/cesta.py`.
- **V:** o contador valida inciso a inciso; está pendente no código ("validar cada inciso com o contador").

---

## P2: lacunas de dados fiscais

| ID | Lacuna | Tipo | Saída |
|---|---|---|---|
| G6 | IVA-ST de fumo, cimento e veículos (Portaria CAT 68 e SREs desses segmentos) | D | `iva-st-sp.json` |
| G7 | CAT 10/2026, pedida e ainda não enviada | D | dados e corpus |
| G8 | Notas de rodapé de sabores e variantes da SRE 27/2026 | D | `{"anexo","tabela","nota","texto"}` |
| G9 | Energéticos e hidroeletrolíticos (NCM 2106.90 e 2202.99) fora do recorte do PMPF | C | `pmpf.py` aceita o Anexo II |
| G10 | IVA do varejista de outro estado (Capítulo II da SRE 27) | C | `pmpf.py` |
| G11 | 17 cBenef sem artigo: Decretos 62.647/17, 51.624/07, 51.608/07, 53.051/08, 54.904/09, 55.901/10, 58.977/13 e 59.302/13; art. 1º-A do Decreto 63.208/18; Convênio 36/16; Protocolo 35/18; Anexos VIII e XIX do RICMS | D | corpus; rodar `python -m revisor_fiscal.rag.vincular_cbenef` |
| G12 | Acordos de ST por UF (134 alertas `ST_ENTRADA_SEM_RETENCAO`; o Anexo VI já está no corpus) | D + C | `acordos-st-sp.json` completo a partir do Anexo VI |
| G13 | Pescado (60 alertas): natureza da saída | V | regra confirmada |
| G14 | Tabela de motivos de desoneração por CST | D | dados |

## P3: qualidade e operação

| ID | Lacuna | Tipo |
|---|---|---|
| G15 | **Gabarito do contador**: 20 a 30 notas reais com o resultado correto. Sem ele não há como medir acerto e falso positivo (`tools/gabarito.py`). O usuário disse que o lote da loja 1 tem notas erradas: pedir quais são. | V |
| G16 | Perguntas de avaliação do RAG para IBS/CBS, Anexo VI, Convênio 142, CAT 28 e SREs. Hoje só há perguntas de cBenef → RICMS, então o ganho da v2 não foi medido. Depois, recalibrar o corte de 0,37. | D + C |
| G17 | O painel ainda lista os alertas em texto corrido: exibir `consolidacao.causas`, com os grupos que pedem ação primeiro | C |
| G18 | URLs das portarias e da DN no corpus seguem o padrão do portal da Sefaz, mas não foram conferidas uma a uma | D |
| G19 | Taxa de pareceres aceitos com o modelo NVIDIA (a trava de valores rejeitou 2 de 2 no teste) | C |
| G20 | `ingestao.py` e `embeddings.py` abrem conexão HTTPS direta e não passam pelo proxy: na nuvem dependem de um script auxiliar | C |
| G21 | Regras que ainda pedem o contador: ST do Simples (ICMS próprio deduzido), ressarcimento e FCP-ST retido, multa e juros, alíquota efetiva por faixa | V |

---

## Ordem sugerida para a outra IA (só os tipos D)
1. G1, que é urgente.
2. G2 e G3, que são o maior volume.
3. G11, G12 e G6.
4. G8, G14 e G18.
5. G16, as perguntas.

Cada entrega: um arquivo JSON e um relatório (contagem, fonte, dúvidas, 5 linhas sorteadas para conferência). O Claude revisa, escreve os testes e integra.
