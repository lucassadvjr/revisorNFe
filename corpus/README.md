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

## Vínculo cBenef → artigo (`base-legal-cbenef-sp.json`)

Gerado por `python -m revisor_fiscal.rag.vincular_cbenef` a partir da Tabela cBenef SP (v20260901) e dos
Anexos I e II. Um vínculo só é gravado quando o título do cBenef é igual ao título do artigo **e** o número do
artigo é o dos dígitos 5 a 7 do código (SP020390 → Anexo II, art. 39). Resultado: 142 de 161 códigos SP01/SP02.
O painel importa o arquivo na base legal exata ao iniciar; o item que declara o cBenef recebe o artigo.

Sem vínculo automático (conferir à mão): SP010340, SP010520, SP010750, SP010910, SP011090, SP011130, SP011400,
SP011520, SP011590, SP011830, SP018000, SP019010, SP019090, SP020100, SP020300, SP020650, SP020710, SP028000,
SP029000 — na maioria benefícios que vigoraram até 30/04/2026 ou com título diferente no RICMS.
Diferimento, suspensão e não incidência (SP05, SP07) dependem do corpo do RICMS, ainda fora do corpus.

## Pendências

- Corpo do RICMS/SP com a ST (arts. 262 a 313-Z) e o Anexo VI: as páginas do LegisWeb para os Livros I e
  II responderam "Falha de Acesso" (provável conteúdo para assinantes). Baixar na máquina local, pelo site
  da Sefaz, e salvar como `.txt` com `.meta.json`.
- A vigência de cada trecho é a do decreto inteiro (desde 01/12/2000). Prazos próprios de um artigo
  ("vigorará até 31/12/2026") ficam no texto, não no filtro.
- Portaria SRE 32/2026 e Portaria CAT 10/2026: COAD bloqueia acesso automatizado,
  AFISCOM falha na conexão segura e o Normas Legais não achou pela busca. Baixar na máquina local.
- Artigos revogados continuam no texto com a anotação de revogação.
