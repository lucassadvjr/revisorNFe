# Checkpoint do Revisor Fiscal

## Etapas concluídas
- Etapa A — `achados` no JSON e no SQLite, painel com rastreabilidade recolhível, compatibilidade para revisões antigas sem esse campo. `erros` e `alertas` preservados.
- Etapa B1 — revisão CEST offline via snapshot local, hash SHA-256 verificável, comando explícito de atualização, data e validade configurável com `--validade-cest-dias` (padrão 90), e alerta de snapshot ausente, vencido, sem hash da fonte ou com perdas não contabilizadas.
- Fase 3 já aplicada no commit `ca42c40`; `revisornfe-melhori1.patch` não reaplicar. Etapa A completada no commit `2071869`.
- Testes após B1: `pytest -v` — 186 passed em Python 3.13.2. Comando de exemplo do README — status revisada, 2 itens, 2 erros, 0 alertas, 2 achados classificados (`CBENEF_AUSENTE`, `CEST_AUSENTE_CFOP_ST`).

## Etapa em curso
- Etapa B2 — vigência por registro no catálogo CEST quando a fonte permitir, e contagem/exposição de registros não normalizados. O snapshot legado ainda não conserva HTML de origem, hash original ou quantidade de linhas descartadas; alerta isso até atualização explícita.

## Decisões tomadas
- A revisão nunca faz chamada ao CONFAZ. Somente `python -m revisor_fiscal.atualizar_cest` baixa a página oficial do Convênio ICMS 142/18 e substitui o snapshot atomicamente.
- `snapshot_sha256` cobre todos os metadados e registros normalizados, sem se incluir no próprio cálculo. `fonte_sha256` cobre o HTML baixado na atualização. No snapshot legado, a data conhecida é 2026-11-27, mas `fonte_sha256` e a contagem de perdas permanecem nulos.
- O limite de idade é configurável por `--validade-cest-dias`, entre 1 e 3650 dias. Fora da validade o motor alerta e não silencia a pendência.
- A extração só normaliza padrão CEST/NCM explícito. Linhas que não normalizam são contadas como não extraídas pelo comando; esse contador não comprova cobertura total do documento.
- Nenhuma dependência de runtime foi adicionada. `pytest` continua como dependência de desenvolvimento já declarada; foi instalado em pasta local temporária/de apoio para execução.

## Pendências
- B2: propagar período de vigência por registro se publicado e exibir perdas da extração na cobertura. Não inferir vigência.
- B3: versionar mapa do art. 39 com fonte, exclusões e marca de validação contábil; não mudar o mapeamento sem fonte.
- B4: separar amostra `NCM_CEST` da revisão real.
- C: fundamentos determinísticos no parecer, grupos menores e memória de decisão proposta por fornecedor, sem reaplicar automaticamente.
- D: XMLs sintéticos CST/CSOSN e cenários complementares, relógio de vigência, gabaritos por código e README completo.
- E: decompor `revisar()` preservando saída; FCP/diferimento/desoneração com fonte; apurar grupos IBS/CBS/IS vigentes; documentar limite do cálculo de base ST.
- Validação com contador continua necessária para simplificações e regras legais sem confirmação oficial.
