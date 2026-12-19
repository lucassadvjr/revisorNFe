# RAG de legislação no Qdrant

Levantamento e plano (14/12/2026). Objetivo: dar à IA do parecer trechos de legislação recuperados por
similaridade, com citação controlada, sem mover as regras determinísticas para fora do código.

## Princípios

- As regras exatas continuam no código (`validators`, tabelas versionadas). O RAG só fornece fundamentação
  textual; um trecho recuperado nunca muda o estado de uma regra.
- O índice guarda **somente legislação pública**. Nenhum dado de NF-e é gravado no Qdrant; só o texto da
  consulta (descrição, NCM, CEST, CFOP do item) é vetorizado pelo Gemini e enviado na busca.
- Fonte única na nuvem (Qdrant Cloud) para uso em casa e na empresa; cópia local automática como reserva.
- Sem dependência nova: Qdrant e Gemini são acessados por REST com `http.client`.
- Se o Qdrant falhar, a revisão segue normalmente, só sem os trechos (aviso no resultado).

## O que já existia e é reaproveitado

| Peça | Onde | Uso no RAG |
|---|---|---|
| Catálogo de fontes | `base_legal.py` (`FonteLegal`) | Mesmo formato de metadados dos trechos |
| Citação controlada | `llm_analyzer._formato` (enum de códigos de `fontes_legais`) | Trechos entram em `fontes_legais`; a IA não cita fonte fora da lista |
| Ponto de integração | `painel.py`, após `base_legal.buscar(nota)` | Soma os trechos do Qdrant às fontes da busca exata |
| Embeddings | `embeddings.py` | Novo `EmbeddingsGemini`; `EmbeddingsOllama` fica como alternativa local |
| Chave protegida | `credenciais.py` (DPAPI) | Futuro: guardar URL e chave de leitura do Qdrant |

## Etapas

1. **Corpus** (manual, o mais demorado): RICMS/SP (ST, Anexos I, II), Portarias CAT de ST/MVA,
   Conv. ICMS 142/2018 e protocolos de ST de SP, Conv. 52/2017, Ajuste SINIEF 07/2005, NTs da NF-e,
   tabela cBenef; depois RICMS/MG e LC 214/2025. A rede de desenvolvimento bloqueia `*.gov.br`: os textos
   são baixados à mão e colocados numa pasta.
2. **Chunking por dispositivo** (artigo/parágrafo/item), não por tamanho fixo — `rag/ingestao.py`.
3. **Embeddings Gemini** (`gemini-embedding-001`, 768 dimensões) — o nome do modelo vai em cada ponto e a
   busca filtra por ele, para nunca misturar vetores de modelos diferentes.
4. **Cliente Qdrant REST** — `rag/qdrant.py`: coleção versionada (`legislacao_vN`) e alias `legislacao`
   apontando a versão ativa; troca e reversão atômicas.
5. **Recuperador** — `rag/recuperador.py`: filtro exato por UF de destino, vigência na data de emissão e
   modelo; a similaridade só ordena. 3 a 5 trechos por item, nota mínima, sem duplicar a base exata.
6. **Cópia local de reserva** — SQLite em `%LOCALAPPDATA%\RevisorFiscalSP\rag\`, baixada quando a versão
   do alias muda (endpoint `scroll`). *Feito na fase 2.*
7. **Prompt/parecer** — trechos entram em `fontes_legais` com `origem: "rag"`, texto limitado; as
   instruções já tratam fontes como "referências candidatas".
8. **Configuração** — variáveis de ambiente ou tela no painel com chave protegida pelo DPAPI. *Feito na fase 2.*
9. **Avaliação** — 30 a 50 perguntas com dispositivo esperado; métrica: acerto entre os 5 primeiros.
   *Pendente (depende do corpus).*
10. **Documentação** — README e lista do que já foi ingerido / falta ingerir.

## Fase 1 (implementada)

- `revisor_fiscal/embeddings.py`: `EmbeddingsGemini` (lotes de 100, `taskType` de documento/consulta).
- `revisor_fiscal/rag/qdrant.py`: cliente REST mínimo (coleção, índices, upsert, busca em lote, alias).
- `revisor_fiscal/rag/ingestao.py`: leitura do corpus, divisão por artigo, validação e CLI.
- `revisor_fiscal/rag/recuperador.py`: consulta por item e conversão para `fontes_legais`.
- `painel.py`: ativa o RAG quando `QDRANT_URL` e `QDRANT_CHAVE_LEITURA` existem e o Gemini está ativo.

### Configuração (fase 1)

| Variável | Onde | Uso |
|---|---|---|
| `QDRANT_URL` | painel e ingestão | ex.: `https://xxxx.cloud.qdrant.io` |
| `QDRANT_CHAVE_LEITURA` | painel | chave somente leitura (busca) |
| `QDRANT_CHAVE_ESCRITA` | só na ingestão | cria coleção e grava trechos |
| `GEMINI_API_KEY` | só na ingestão | gera os vetores dos trechos |

No painel, os vetores da consulta usam a chave do Gemini já ativa.

### Formato do corpus

Uma pasta com arquivos `.json` (lista de trechos prontos) e/ou pares `.txt` + `.meta.json`:

```json
{"prefixo": "RICMS-SP", "titulo": "RICMS/SP (Decreto 45.490/2000)",
 "url": "https://legislacao.fazenda.sp.gov.br/...", "inicio": "2000-12-01", "fim": null,
 "uf_destinatario": "SP", "regra": null}
```

O `.txt` é dividido em cada linha que começa com `Artigo N` ou `Art. N`; o código vira
`RICMS-SP-art313-A`. Trechos `.json` levam: `codigo, dispositivo, url, texto, inicio, fim,
uf_destinatario` e opcionais `ncm`, `cest`, `regra`.

Ingestão:

```bash
python -m revisor_fiscal.rag.ingestao --pasta corpus/ --versao 1
```

## Fase 2 (implementada)

- `revisor_fiscal/rag/cache.py`: `CacheLocal` (SQLite; troca atômica da cópia; busca local com o mesmo filtro do
  Qdrant e cosseno) e `ClienteComReserva` (remoto primeiro; em falha, cópia local, com `usou_reserva`).
- `ClienteQdrant.colecao_do_alias` e `percorrer` (endpoint `scroll`, paginado).
- `credenciais.salvar_qdrant` / `carregar_qdrant`: URL em claro, chave de leitura protegida pelo DPAPI
  (`%LOCALAPPDATA%\RevisorFiscalSP\qdrant.json`).
- Painel: `GET/POST /api/configuracao-qdrant` (testa o alias antes de salvar; nunca devolve a chave), seção
  "Base de legislação (Qdrant)" em Configurações, sincronização da cópia local em segundo plano ao abrir o painel e
  ao salvar, aviso `aviso_rag` quando a revisão usou a cópia local. Variáveis de ambiente têm prioridade.
- Cópia local fora do Windows: `~/.cache/revisor-fiscal/rag/legislacao.sqlite3`.
- Evidência TDD: `docs/tdd/rag-fase-2.tdd.md`.

## Pendências

- Corpus: Anexos I a III do RICMS/SP já em `corpus/ricms-sp/` (374 trechos, ver `corpus/README.md`).
  Faltam o corpo da ST (arts. 262 a 313-Z), o Anexo VI, as portarias CAT e os convênios.
- Conjunto de avaliação (etapa 9).
- Teste contra um cluster real: a rede desta sessão de desenvolvimento não alcança `cloud.qdrant.io`;
  os testes usam respostas HTTP simuladas.

## Etapa 9 — avaliação (feita em 14/12/2026)

`revisor_fiscal/rag/avaliacao.py` mede a busca com 264 perguntas tiradas da Tabela cBenef SP (descrição → artigo
indicado no campo dispositivo). Linha de base lexical offline: pass@1 60,2%, pass@5 83,0%, MRR@5 0,686. Definição,
comandos para o motor Gemini/Qdrant e falhas em `.claude/evals/rag-legislacao.md`; histórico em
`.claude/evals/rag-legislacao.log`. Pendente: rodar com Gemini (meta pass@5 ≥ 90%) e criar perguntas a partir de itens reais.

## E2d — nova publicação segura (18/12/2026)

O comando de ingestão mudou: **prepara uma coleção nova sem mudar o alias**.
A ativação é separada e confere exatamente a contagem, os IDs e metadados
da candidata; se o acervo anterior contiver código que não está no novo
corpus, ou modelo diferente, recusa a troca. A coleção anterior permanece
para rollback. Não executar dois publicadores simultaneamente (a API de
alias não oferece compare-and-swap; há uma segunda leitura antes da troca,
não um bloqueio distribuído).

A leitura de `--pasta corpus` é recursiva; códigos duplicados entre
pastas, corpus vazio, vetores de quantidade/dimensão incompatíveis,
NaN/Inf e vetores nulos são recusados. Novo payload opcional:
`uf_emitente` (padrão `*`), `consultado_em` (ISO ou nulo) e
`consultado_dia` (ordinal ou nulo); jamais transformar data de consulta
em revogação. Busca e reserva SQLite aplicam a mesma lógica de rota,
vigência, horizonte e modelo; pontos legados sem campos novos permanecem
compatíveis. Consultas de itens idênticos reaproveitam embedding e busca,
mantendo todos os números de itens; buscas por lotes de até 64.

Modelo de produção: NVIDIA `nvidia/nemotron-3.5-embed-1b`. Com as
variáveis de ambiente já disponíveis por meio seguro e versão N livre:

```bash
python -m revisor_fiscal.rag.ingestao --pasta corpus --versao N --motor nvidia --validar
python -m revisor_fiscal.rag.ingestao --pasta corpus --versao N --motor nvidia --cache-vetores rag-vetores-nvidia.jsonl
# Homologar a candidata e confirmar inventário; só então ativar:
python -m revisor_fiscal.rag.ingestao --pasta corpus --versao N --motor nvidia --ativar
```

A ativação não gera embeddings. O comando de preparação requer
QDRANT_URL, QDRANT_CHAVE_ESCRITA e NVIDIA_API_KEY; ativação requer somente
as duas variáveis de Qdrant. Não enviar chaves pelo chat nem commitar o
cache de vetores. Qdrant real não acessado na sessão sem credenciais.

### Eficiência e avaliação da candidata

`--reutilizar-ativos` lê os vetores do alias ativo e só reutiliza aqueles
com o mesmo código, texto, dispositivo e modelo, dimensão válida e sem
ambiguidade; alterações de conteúdo são novas chamadas. Como a coleção
usa similaridade cosseno, o vetor armazenado normalizado é reutilizável.
O cache JSONL continua útil para a retomada em caso de limite/rede.

```bash
python -m revisor_fiscal.rag.ingestao --pasta corpus --versao N --motor nvidia --reutilizar-ativos --cache-vetores rag-vetores-nvidia.jsonl
python -m revisor_fiscal.rag.avaliacao --corpus corpus --perguntas docs/rag-perguntas-go.json --motor nvidia --via qdrant --colecao legislacao_vN --k 5 --minimo 0.90
python -m revisor_fiscal.rag.avaliacao --corpus corpus --motor nvidia --via qdrant --colecao legislacao_vN --k 5 --minimo 0.90
```

A primeira avaliação tem 30 perguntas sintéticas anotadas em GO com
emissão, rota e dispositivo esperado. A segunda mede o conjunto cBenef
SP tradicional. Não ativar se qualquer uma ficar abaixo da meta; investigar
falhas de ranking, chunking e fontes antes de calibrar. A linha de base
lexical de 30 perguntas no corpus completo, sem reserva por origem,
foi pass@1 43,3%, pass@5 56,7%, MRR@5 0,492. Não é recall da NVIDIA
nem uma taxa de acerto fiscal nas NF-e.

### Reserva de recuperação por origem GO

Cada consulta única de uma nota com emitente GO faz duas buscas no mesmo
lote: ranking global elegível e ranking adicional com `uf_emitente=GO`.
Mantém a primeira fonte global, reserva até duas posições para as melhores
fontes específicas da origem e completa com as demais, sem duplicar.
O vetor é o mesmo e os filtros de vigência, modelo, destino e nota mínima
não são relaxados. Se não houver fontes da origem, mantém o ranking global.
O limite geral de 20 fontes por nota continua; em notas grandes a seleção
global por similaridade ainda pode reduzir a cobertura por item.

No conjunto congelado de 30 perguntas contextuais, corpus inteiro e
vetorizador lexical, após reserva: pass@1 43,3%, pass@5 **86,7%** (26/30,
antes 17/30), MRR@5 0,633. Quatro falhas: vigência IN 1518 art. 2º,
revogação GO890002, precedência PMPF bebidas e alíquota interna geral.
Meta de 90% ainda não atingida nesse baseline; não equivale ao teste
NVIDIA/Qdrant. O teste da candidata não foi realizado nesta sessão.

## E2e — contexto editorial dos trechos GO

`contexto_busca` (opcional, até 300 caracteres em uma linha) é um rótulo
editorial do tema ou da função do dispositivo, não uma redação legal.
Pode ser usado no JSON de trechos ou no metadado do texto. O vetor usa
dispositivo + contexto + texto original; a citação continua usando
somente `texto` e `url`. Nenhuma data, redação legal ou regra fiscal foi
alterada. Nos 40 trechos GO, o contexto foi anotado a partir dos
dispositivos e ementas oficiais já coletados (ver rag-fontes-go.md).
Como o texto indexado mudou, os vetores desses trechos devem ser gerados
novamente; reuso dos demais continua condicionado à identidade integral.
`--reutilizar-ativos` compara também o contexto; o cache em disco já
identifica o texto efetivamente vetorizado.

Medição lexical, corpus completo, mesmo ranking e sem corte de score:
30 perguntas originais: pass@1 43,3% → 86,7%, pass@5 86,7% → 96,7%,
MRR@5 0,633 → 0,917. Controle interno de 16 paráfrases congelado antes
da implementação (`docs/rag-perguntas-go-controle.json`): pass@1 37,5% →
56,2%, pass@5 68,8% → 93,8%, MRR 0,510 → 0,695. Não é validação
independente, teste de NF-e real ou medição NVIDIA. Falhas: GO-12 (código
GO811023) e H-01 (início da exigência cBenef). O conjunto original
ganhou os quatro dispositivos que faltavam, mas perdeu GO-12.

### Referência por cBenef literal e cobertura por item

Os pontos passam a receber `codigos_cbenef` quando o texto legal contém
uma ou mais ocorrências do padrão UF + seis dígitos. Não extrai códigos
do contexto editorial nem transforma menção em enquadramento. Por
exemplo, uma revogação é uma referência pertinente e **não** uma
autorização de uso do código. Para o cBenef do campo próprio da nota
(válido no formato), a consulta usa uma busca adicional com o mesmo
vetor, mesmos filtros de vigência/rota/modelo e MatchValue no array de
códigos. A melhor ocorrência literal pode aparecer mesmo abaixo do corte
semântico; essa fonte tem resumo próprio de referência candidata.
Sem ocorrência, mantém o ranking semântico. No avaliador contextual,
uma pergunta com exatamente um código usa a mesma busca literal;
perguntas com múltiplos códigos permanecem semânticas. A reserva SQLite
imita MatchValue/MatchAny em array (ver https://qdrant.tech/documentation/filtering/).
Pontos legados sem o campo não oferecem a via literal, mas continuam utilizáveis.

A consulta de NF-e inclui CST/CSOSN e cBenef válidos no formato, sem
inferir redução, retenção ou legalidade. Não envia valores, identificadores
do contribuinte ou chave de acesso. Consultas com campos tributários
diferentes podem deixar de ser deduplicadas; a busca adicional por código
não gera outro vetor. Pode aumentar a carga de busca, a medir no cluster.
Na seleção final, o orçamento de 20 fontes continua: escolhe
prioritariamente a maior cobertura marginal de itens, desempata por
similaridade e código, e preenche o restante por score. Não garante
todos os itens quando há mais fontes necessárias que vagas nem exige
uma fonte de cada assunto por item. Uma fonte literal ainda pode ficar
fora do orçamento final. Não muda grau de prova nem regras fiscais.

O corpus completo deve ser preparado em uma coleção candidata para
incluir os novos campos. Como o array de códigos é derivado do texto,
a sua adição não altera o vetor; somente os 40 contextos editoriais
novos exigem vetorização diferente se os pontos anteriores existirem.
Antes da ativação, rodar também:
```bash
python -m revisor_fiscal.rag.avaliacao --corpus corpus --perguntas docs/rag-perguntas-go-controle.json --motor nvidia --via qdrant --colecao legislacao_vN --k 5 --minimo 0.90
```
A reserva por código não substitui o índice semântico. Não ativar sem
homologar os três conjuntos (cBenef SP, GO original e GO controle).
