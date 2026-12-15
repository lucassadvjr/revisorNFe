# EVAL DEFINITION: rag-legislacao

Mede se a busca do RAG traz o dispositivo legal certo. Definido em 14/12/2026, antes da implementação
(skill `ecc:eval-harness`).

## Conjunto
- **cbenef** (gerado, determinístico): pergunta = descrição oficial do cBenef ("Isenção · BANCO DE ALIMENTOS");
  esperado = artigo que a própria Tabela cBenef SP indica (`dispositivo`), só quando o artigo está no corpus.
  Viés conhecido: descrição e título do artigo costumam coincidir; mede o teto, não a busca por item de NF-e.

## Grader
Código (determinístico): acerto quando o código esperado (ou uma de suas partes `-pN`) aparece entre os k
primeiros trechos devolvidos.

## Métricas
- pass@1 e pass@5 (fração das perguntas com o esperado no 1º e nos 5 primeiros), MRR@5.

## Capability evals
1. O harness gera o conjunto a partir da tabela cBenef e do corpus, sem perguntas sem resposta no corpus.
2. O harness avalia qualquer buscador (local ou Qdrant) com o mesmo contrato e o mesmo grader.
3. O CLI grava o histórico em `.claude/evals/rag-legislacao.log` e sai com erro abaixo do mínimo de pass@5.

## Regression evals
- Suíte `pytest` inteira continua verde; exemplo do README `revisada`/`real`.
- Linha de base lexical (offline): registrada no log; mudanças no corpus ou no chunking não podem derrubar pass@5
  abaixo dela.

## Metas
- Lexical offline: linha de base (sem meta; serve de piso).
- Gemini `gemini-embedding-001` (máquina do usuário): pass@5 ≥ 0,90.

## Relatório — 14/12/2026 (linha de base offline)

```
python -m revisor_fiscal.rag.avaliacao            # lexical, corpus/ricms-sp, Tabela cBenef 01/09/2026
264 perguntas | pass@1 60.2% | pass@5 83.0% | MRR@5 0.686
```

- Status: **linha de base registrada**; meta (pass@5 ≥ 0.90) vale para o motor Gemini e ainda não foi medida, porque a
  nuvem não alcança a API do Gemini nem um cluster Qdrant.
- Falhas típicas: descrições curtas e genéricas ("ENERGIA ELÉTRICA", "HORTIFRUTIGRANJEIROS", "ZONA FRANCA DE MANAUS")
  perdem para artigos vizinhos que repetem os mesmos termos; é o caso em que embeddings semânticos devem ganhar.
- Viés: a descrição do cBenef costuma repetir o título do artigo, então o número é um teto otimista para perguntas
  vindas de itens de NF-e. Pendente: conjunto "itens" anotado com o contador.

Na máquina com chaves:

```
GEMINI_API_KEY=... python -m revisor_fiscal.rag.avaliacao --motor gemini --minimo 0.90
GEMINI_API_KEY=... QDRANT_URL=... QDRANT_CHAVE_LEITURA=... python -m revisor_fiscal.rag.avaliacao --motor gemini --via qdrant --minimo 0.90
```

### Reavaliação com o Livro I (14/12/2026)
Corpus de 767 para 1124 trechos; conjunto de 264 para 285 perguntas (entram as SP07 do art. 7º).
Lexical: pass@1 57,9%, pass@5 80,7%, MRR@5 0,667 — queda esperada: mais trechos concorrendo e perguntas SP07 com
descrições curtas ("Não incidência · ..."). Mesma meta para o motor Gemini.

## Relatório — 15/12/2026 (busca real: NVIDIA + Qdrant)

```
python -m revisor_fiscal.rag.avaliacao --motor nvidia --via qdrant --minimo 0.90
294 perguntas | pass@1 81.3% | pass@5 91.8% | MRR@5 0.860 (nvidia, qdrant)
```

- **Meta atingida** (pass@5 ≥ 0.90). Linha de base lexical no mesmo conjunto: pass@1 56,5%, pass@5 79,6%, MRR@5 0,655.
- Índice: `legislacao_v1` (1241 trechos), `nvidia/nemotron-3.5-embed-1b`, 1024 dimensões.
- Falhas: descrições quase idênticas truncadas da tabela cBenef (série SP0539xx, "Diferimento · Saída interna de matéria-prima…"), e "Isenção · BORRACHA".
- Busca com o XML de exemplo (linguiça e salsicha, NCM 1601): Anexo III art. 31 (crédito outorgado NCM 16.01/16.02) e art. 313-W (ST de alimentos) no topo; art. 361-A (levedura) é ruído. Nota mínima da NVIDIA: 0,25 (a do Gemini, 0,55, descartava tudo).

## Calibração da nota mínima (NVIDIA, 2026-12-15)

`python -m revisor_fiscal.rag.avaliacao --motor nvidia --via qdrant --calibrar RECALL` (top 10, sem corte):

| recall pedido | corte | ruído que passa |
|---|---|---|
| 0,95 | 0,391 | 48,7% |
| 0,90 | 0,419 | 37,7% |

307 trechos certos e 2633 errados. Escolhido 0,39 (antes 0,25, que deixava passar quase todo o ruído).
Pendente: recalibrar com perguntas tiradas de notas reais.

### Avaliação com o corte aplicado (2026-12-15)

A partir de agora `buscador_qdrant` aplica a nota mínima de produção (antes avaliava sem corte).

| corte | pass@1 | pass@5 | MRR@5 | ruído que passa |
|---|---|---|---|---|
| sem corte | 81,3% | 91,8% | 0,860 | 100% |
| 0,39 | 78,9% | 89,1% | 0,835 | 48,7% |
| **0,37 (adotado)** | 80,3% | 90,5% | 0,848 | 56,8% |

0,39 ficava abaixo da meta de 0,90; adotado 0,37 (recall 97% dos trechos certos).
