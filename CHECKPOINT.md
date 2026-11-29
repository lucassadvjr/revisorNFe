# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A — `achados` no JSON e no SQLite, painel com rastreabilidade recolhível, compatibilidade para revisões antigas sem esse campo. `erros` e `alertas` preservados.
- Etapa B1 — revisão CEST somente por snapshot local, SHA-256, comando explícito de atualização, data e validade configurável (`--validade-cest-dias`, padrão 90), alerta para ausência/idade/hash/falhas de extração.
- Etapa B2 — vigência individual no schema CEST; campos nulos quando a fonte não oferece a data em estrutura recuperável; contagens de extraídos, fora de extração e sem vigência expostas.
- Etapa B3 — mapa do art. 39 transferido para `mapa-art39.json`; motor preserva capítulos, posições e exclusões anteriores, expõe versão/fonte/pendência no resultado. Artigo oficial consultado indica fim de vigência em 31/12/2026; revalidar antes de 2027.
- Commits A: `ca42c40`, `2071869`; B1 `8abc261`; B2 `d88aeaa`. Commits B3 e B4 ainda serão criados.
- Testes após B3: `pytest -v` — 187 passed em Python 3.13.2. Exemplo README — 2 itens, 2 erros, 0 alertas e 2 achados classificados.

## Etapa em curso
- Etapa B4 — separar a amostra NCM_CEST de demonstração para que não seja usada na revisão real, exceto quando o usuário fornecer um catálogo explicitamente.

## Decisões tomadas
- A revisão nunca acessa o CONFAZ; apenas o comando explícito atualiza a fonte oficial do Convênio ICMS 142/18.
- `snapshot_sha256` cobre metadados e registros normalizados; `fonte_sha256` cobre HTML baixado. O snapshot legado tem data 2026-11-27, sem hash de origem nem contagem de perdas.
- A página consolidada consultada não contém vigência estruturada por linha. Não inferir datas; registrar campos nulos e manter alerta para conferência.
- O mapa art. 39 é aproximação por NCM e não confirma descrição, exclusões ou condições do contribuinte. Tudo que não foi confirmado deve permanecer pendente e ser validado com contador.
- Nenhuma dependência de runtime adicionada; SQLite sem mudanças nesta etapa.

## Pendências
- B4: modo real não deve consultar a amostra de demonstração `NCM_CEST`.
- C: fundamentos determinísticos no parecer, grupos menores e memória de decisão proposta por fornecedor, sem reaplicação automática.
- D: XMLs sintéticos CST/CSOSN e cenários complementares, relógio de vigência, gabaritos por código e README completo.
- E: decompor `revisar()` preservando saída; FCP/diferimento/desoneração com fonte; apurar grupos IBS/CBS/IS vigentes; documentar limite de base ST.
- Revisar conteúdo legal e regras simplificadas com contador antes de tratar conclusões como definitivas.
