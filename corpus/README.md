# Corpus de legislação do RAG

Formato e ingestão: `docs/rag-qdrant.md`. Validação local, sem enviar nada:

```bash
python -m revisor_fiscal.rag.ingestao --pasta corpus/ricms-sp --versao 1 --validar
```

## ricms-sp/

| Arquivo | Conteúdo | Trechos |
|---|---|---|
| `anexo_I.txt` | RICMS/SP (Decreto 45.490/2000), Anexo I — Isenções | 221 |
| `anexo_II.txt` | Anexo II — Reduções de base de cálculo | 96 |
| `anexo_III.txt` | Anexo III — Créditos outorgados | 57 |

- **Origem:** texto consolidado do LegisWeb (`legisweb.com.br/legislacao/?id=166962`), baixado em
  14/12/2026, com alterações até o Decreto 70.842/2026. O site da Sefaz-SP
  (`legislacao.fazenda.sp.gov.br`) recusa conexões do ambiente de desenvolvimento.
  O texto de lei não tem proteção autoral (Lei 9.610/1998, art. 8º, IV).
- **Limpeza:** removidas as notas editoriais "Nota LegisWeb" e as redações anteriores que elas
  reproduziam. As anotações de alteração ("Redação dada pelo Decreto…", "Revogado pelo…") foram mantidas.
- **Fonte oficial:** a citação aponta para a página do LegisWeb; confira o texto vigente no site da
  Sefaz-SP antes de aplicar.

## portarias-sp/

| Arquivo | Conteúdo | Vigência |
|---|---|---|
| `portaria_sre_52_2026.txt` | Portaria SRE 52/2026: revoga itens dos Anexos XVI e XXII e todo o Anexo XVII da Portaria CAT 68/19 (exclusão da ST) | a partir de 01/02/2027 |

- **Origem:** PDF do Diário Oficial de SP (edição de 29/10/2026), reproduzido pelo Sincomavi-Alerta;
  autenticidade verificável em doe.sp.gov.br pelo código 2026.10.28.1.1.28.3.214.2241631.

## Pendências

- Corpo do RICMS/SP com a ST (arts. 262 a 313-Z) e o Anexo VI: as páginas do LegisWeb para os Livros I e
  II responderam "Falha de Acesso" (provável conteúdo para assinantes). Baixar na máquina local, pelo site
  da Sefaz, e salvar como `.txt` com `.meta.json`.
- A vigência de cada trecho é a do decreto inteiro (desde 01/12/2000). Prazos próprios de um artigo
  ("vigorará até 31/12/2026") ficam no texto, não no filtro.
- Portaria SRE 32/2026, Portaria CAT 10/2026 e Protocolo ICMS 8/2026: COAD bloqueia acesso automatizado,
  AFISCOM falha na conexão segura e o Normas Legais não achou pela busca. Baixar na máquina local.
- Artigos revogados continuam no texto com a anotação de revogação.
