# Evidência TDD — RAG fase 2 (cópia local de reserva e configuração do Qdrant no painel)

Fluxo: skill `ecc:tdd-workflow` (plugin ECC), 14/12/2026. Sem plano `*.plan.md`; jornadas definidas nesta rodada a
partir de `docs/rag-qdrant.md` (etapas 6 e 8). Executor: `pytest`.

## Jornadas
1. Como revisor, quero que a fundamentação de legislação continue disponível quando o Qdrant cair ou a rede da
   empresa bloquear o acesso, usando uma cópia no meu computador.
2. Como mantenedor do índice, quero que a cópia local só seja baixada de novo quando a versão publicada mudar.
3. Como revisor no Windows, quero configurar URL e chave de leitura do Qdrant pelo painel, com a chave protegida no
   meu perfil, sem variáveis de ambiente.

## Checkpoints
| Etapa | Commit | Evidência |
|---|---|---|
| RED 1 | `57014ac` | `pytest tests/test_rag_reserva.py` → `ModuleNotFoundError: No module named 'revisor_fiscal.rag.cache'` |
| GREEN 1 | `1a6a4f0` | `pytest tests/test_rag_reserva.py` → `8 passed` |
| RED 2 | `6065947` | `pytest tests/test_rag_configuracao.py` → `9 failed` (AttributeError: `salvar_qdrant`, `carregar_qdrant`, `_configuracao_qdrant` ausentes; `KeyError: 'aviso_rag'`) |
| GREEN 2 | `45dae3e` | suíte completa → `2898 passed, 1 skipped`; exemplo do README `revisada real` |
| Refatoração/UI | (este commit) | suíte completa → `2899 passed, 1 skipped`; Chromium sem erro de JavaScript |

Ajuste registrado: os testes de erro da API esperavam o campo `erro`; o painel usa `mensagem` em todas as rotas.
Os testes foram alinhados à convenção antes do GREEN 2. A mensagem legível para erro de DNS/conexão recusada
(`test_erros_de_rede_do_qdrant_viram_mensagem_legivel`) foi escrita junto com a correção, sem RED separado.

## Garantias
| # | O que está garantido | Teste | Tipo | Resultado |
|---|---|---|---|---|
| 1 | Cópia só é baixada quando o alias aponta para outra coleção | `test_rag_reserva.py::test_sincroniza_so_quando_a_versao_do_alias_muda` | unidade | PASS |
| 2 | Falha no meio do download mantém a cópia anterior | `::test_falha_na_sincronizacao_preserva_a_copia_anterior` | unidade | PASS |
| 3 | Busca local aplica UF, modelo e vigência e ordena por cosseno com nota mínima | `::test_busca_local_aplica_filtros_e_ordena_por_cosseno` | unidade | PASS |
| 4 | Sem cópia local, a busca local avisa | `::test_busca_local_sem_copia_avisa` | unidade | PASS |
| 5 | Remoto primeiro; em falha, cópia local com `usou_reserva` | `::test_cliente_com_reserva_usa_remoto_e_cai_para_copia_local` | unidade | PASS |
| 6 | Sem cópia, o erro do remoto é repassado | `::test_cliente_com_reserva_sem_copia_repassa_o_erro_do_remoto` | unidade | PASS |
| 7 | Sincronizar com o remoto fora não apaga a cópia | `::test_sincronizar_com_remoto_fora_mantem_a_copia` | unidade | PASS |
| 8 | Alias resolvido e `scroll` paginado com vetor e payload | `::test_cliente_rest_resolve_alias_e_percorre_paginas` | unidade | PASS |
| 9 | Erro de DNS/conexão recusada vira mensagem legível | `::test_erros_de_rede_do_qdrant_viram_mensagem_legivel` | unidade | PASS |
| 10 | Chave do Qdrant protegida (DPAPI simulado); URL em claro | `test_rag_configuracao.py::test_credenciais_qdrant_protegem_so_a_chave` | unidade | PASS |
| 11 | Fora do Windows não salva e não carrega | `::test_credenciais_qdrant_fora_do_windows` | unidade | PASS |
| 12 | Variáveis de ambiente têm prioridade sobre o perfil | `::test_variavel_de_ambiente_tem_prioridade_sobre_o_perfil` | unidade | PASS |
| 13 | Painel monta remoto + cópia local no caminho esperado | `::test_recuperador_usa_remoto_com_copia_local` | integração | PASS |
| 14 | Revisão com Qdrant fora traz trechos da cópia e avisa a versão | `::test_revisao_com_qdrant_fora_usa_copia_local_e_avisa` | integração HTTP | PASS |
| 15 | API testa o alias, salva, sincroniza e nunca devolve a chave | `::test_api_configuracao_qdrant_testa_salva_e_nunca_devolve_a_chave` | integração HTTP | PASS |
| 16 | URL sem HTTPS ou sem chave → 400 sem salvar | `::test_api_configuracao_qdrant_recusa_dados_invalidos` | integração HTTP | PASS |
| 17 | Conexão recusada pelo Qdrant → 400 sem salvar | `::test_api_configuracao_qdrant_nao_salva_se_a_conexao_falha` | integração HTTP | PASS |
| 18 | Tela: estado inicial, erro de HTTPS e erro de rede exibidos, sem erro de JavaScript | script Playwright avulso contra `painel.py --porta 8791` | E2E manual | PASS |

## Cobertura
`coverage run --include="revisor_fiscal/rag/*,revisor_fiscal/credenciais.py" -m pytest tests/test_rag*.py` →
**89%** no total (`cache.py` 98%, `recuperador.py` 100%, `qdrant.py` 83%, `ingestao.py` 91%,
`vincular_cbenef.py` 98%). `credenciais.py` 63% nesta medição: as linhas descobertas são a chamada real ao
`crypt32` (só Windows) e as funções do Gemini, testadas em `tests/test_painel.py`. `coverage` foi instalado só no
ambiente de desenvolvimento; não é dependência do projeto.

## Lacunas conhecidas
- Nenhum teste contra um cluster Qdrant real (rede da sessão não alcança `cloud.qdrant.io`).
- DPAPI real não executado (Linux); simulado por inversão de bytes.
- A busca local é Python puro: adequada para alguns milhares de trechos (corpus atual: 789).
- O teste E2E da tela não é automatizado na suíte (só o fluxo de erro foi exercitado; não há Qdrant acessível).
