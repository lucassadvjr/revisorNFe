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

## protocolos-icms/

| Arquivo | Conteúdo |
|---|---|
| `despacho_confaz_10_2026.json` | 19 protocolos ICMS de 23/02/2026 assinados por SP (DOU de 24/02/2026): os nº 8 a 14, 26 e 27 alteram protocolos de ST; os nº 15 a 21 e 23 a 25 **revogam** os Protocolos ICMS 7/08, 10/08, 12/07, 36/09, 55/11, 95/08, 104/12, 164/10, 215/12 e 98/09 a partir de 01/04/2026 |

- **Origem:** transcrição integral do Despacho CONFAZ 10/2026 no Normas Legais. O protocolo nº 22 não
  envolve SP e ficou de fora. Vigência de cada trecho: a data de efeitos da sua cláusula final.

## Pendências

- Corpo do RICMS/SP com a ST (arts. 262 a 313-Z) e o Anexo VI: as páginas do LegisWeb para os Livros I e
  II responderam "Falha de Acesso" (provável conteúdo para assinantes). Baixar na máquina local, pelo site
  da Sefaz, e salvar como `.txt` com `.meta.json`.
- A vigência de cada trecho é a do decreto inteiro (desde 01/12/2000). Prazos próprios de um artigo
  ("vigorará até 31/12/2026") ficam no texto, não no filtro.
- Portaria SRE 32/2026 e Portaria CAT 10/2026: COAD bloqueia acesso automatizado,
  AFISCOM falha na conexão segura e o Normas Legais não achou pela busca. Baixar na máquina local.
- Artigos revogados continuam no texto com a anotação de revogação.
