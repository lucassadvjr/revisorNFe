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
