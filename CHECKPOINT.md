# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A — `achados` no JSON e no SQLite, painel com rastreabilidade recolhível, compatibilidade para revisões antigas sem esse campo. `erros` e `alertas` preservados.
- Etapa B1 — revisão CEST somente por snapshot local, SHA-256 verificável, comando `python -m revisor_fiscal.atualizar_cest`, data e validade configurável (`--validade-cest-dias`, padrão 90), alerta para ausência, idade excessiva, falta de hash da fonte e lacunas de extração.
- Etapa B2 — registros agora carregam campos `vigencia_inicio`/`vigencia_fim`; a extração declara nulos quando não há vigência estruturada, e o alerta/resultados expõem registros extraídos, descartados e sem vigência individual.
- Etapa B1 commit `8abc261`; etapa A commits `ca42c40` e `2071869`. A fase 3 já está aplicada; não reaplicar `revisornfe-melhori1.patch`.
- Testes após B2: `pytest -v` — 186 passed em Python 3.13.2. Exemplo README — `revisada`, 2 itens, 2 erros, 0 alertas, 2 achados classificados.

## Etapa em curso
- Etapa B3 — transformar o mapa de incisos do art. 39 em dado versionado. Preservar exatamente o mapeamento atual até confirmar a fonte e rotular pendências jurídicas como validar com contador.

## Decisões tomadas
- A revisão nunca acessa o CONFAZ; apenas o comando explícito atualiza a fonte oficial do Convênio ICMS 142/18.
- `snapshot_sha256` cobre os metadados e registros normalizados; `fonte_sha256` cobre o HTML baixado. O snapshot legado tem data conhecida 2026-11-27, sem hash de origem ou contagem de perdas.
- A página consolidada consultada não contém datas estruturadas por linha. Não inferir vigências; exibir pendência e preservar os campos nulos.
- Nenhuma dependência de runtime foi adicionada. SQLite permanece sem mudanças nesta fase.

## Pendências
- B3: versionar mapa art. 39 com fonte, exclusões, intervalo e marca explícita validar com contador sem ampliar hipóteses.
- B4: separar amostra `NCM_CEST` da revisão real.
- C: fundamentos determinísticos no parecer, grupos menores e memória de decisão proposta por fornecedor, sem reaplicação automática.
- D: XMLs sintéticos CST/CSOSN e cenários complementares, relógio de vigência, gabaritos por código e documentação.
- E: decompor `revisar()` preservando saída; FCP/diferimento/desoneração com fonte; apurar grupos IBS/CBS/IS vigentes; documentar limite do cálculo de base ST.
- Validar com contador regras fiscais ainda simplificadas ou sem confirmação oficial.
