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
| `livro_I.txt` | Livro I, arts. 1 a 259 — incidência, não incidência (art. 7º), base de cálculo, alíquotas, crédito, obrigações | 357 |
| `anexo_XVII.txt` | Anexo XVII — empresas de comunicações | 15 artigos |
| `anexo_XXI.txt` | Anexo XXI — artesão e produto de artesanato | 4 artigos |
| `livro_III.txt` | Livro III, arts. 433 a 489 — diversas atividades e regimes especiais (inclui arts. 447 e 448) | 77 artigos |
| `livro_II.txt` | Livro II, arts. 260 a 432 — ST (inclui 313-A a 313-Z20), suspensão, diferimento, pagamento antecipado (426-A) | 393 |

- **Origem:** texto consolidado do LegisWeb (Anexos: `?id=166962`; Livro I: `?id=166957`; Livro III: `?id=166959`; Livro II: `?id=166958`), baixado em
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

## legislacao-complementar/

Trechos `.json` gerados por `python tools/importar_pdfs_corpus.py <txt> corpus/legislacao-complementar` a partir de PDFs
enviados pelo usuário em 16/12/2026 (texto extraído com `pdftotext`). Total: 847 trechos.

| Arquivo | Conteúdo | Trechos |
|---|---|---|
| `lc-214-2025.json` | LC 214/2025 (IBS, CBS, Imposto Seletivo) | 628 |
| `lc-224-2025.json` | LC 224/2025 (redução de benefícios federais) | 18 |
| `lei-10147-2000.json` | Lei 10.147/2000 (PIS/COFINS monofásico) | 9 |
| `conv-icms-142-2018.json` | Convênio ICMS 142/2018, sem os anexos de segmentos (o CEST está em `cest-confaz.json`) | 35 |
| `ricms-sp-anexovi.json` | RICMS/SP, Anexo VI (acordos de ST interestaduais), um trecho por tabela e parte | 97 |
| `decreto-sp-*.json` | Decretos 46.082/01, 51.597/07 e 63.208/18 | 20 |
| `dn-sre-1-2022.json` | DN SRE 1/2022 (pão de alho) | 1 |
| `portaria-*.json` | CAT 28/20; CAT 68/19, SRE 12, 27 e 32/26 (só os artigos; as tabelas estão nos JSON de dados); SRE 9, 19, 20, 34 e 54/26 | 39 |

- Repetições de dispositivo (redações antigas mostradas pelo Planalto e pela Alesp): vale a última.
- Pendente: conferir as URLs das portarias e da DN, que seguem o padrão do portal da Sefaz. O PDF do Decreto 63.208/18
  não traz o art. 1º-A, por isso o SP058830 segue sem vínculo. Faltam as Leis 10.485/02 e 10.833/03 de PIS/COFINS.

## Vínculo cBenef → artigo (`base-legal-cbenef-sp.json`)

Gerado por `python -m revisor_fiscal.rag.vincular_cbenef`: cada código é ligado ao artigo que a **própria Tabela
cBenef SP** (v20260901) indica no campo `dispositivo` ("Artigo 9 do Anexo I do RICMS", "Artigo 313-Z20 do RICMS"),
desde que o artigo esteja no corpus. Resultado: **311 de 315**, com decretos estaduais, convênios e protocolos ICMS, que apontam para o art. 1º (ou a cláusula primeira) quando citados inteiros. Faltam só os 4 genéricos SP099xxx, que não têm dispositivo próprio (decisão judicial, remessa entre estabelecimentos, Nota Fiscal Fácil, NF sem destaque por exigência legal). Pendente: SP029000 cita o Decreto 51.624/07 inteiro e cai no art. 1º, mas a redução de base está no art. 1º-A; os vínculos não carregam a vigência (51.624, 62.647 e 63.208 vigoram até 31/12/2026). Conferência: os
142 vínculos feitos antes pelo título do artigo coincidem todos com o dispositivo da tabela. O painel importa o
arquivo na base legal exata ao iniciar; o item que declara o cBenef recebe o artigo.

Sem vínculo (51): 19 SP07 (não incidência, art. 7º, Livro I, fora do corpus); 23 SP05 e 5 SP01/SP02 cujo
dispositivo é decreto avulso ou artigo fora do corpus; 2 SP04 (decreto); 4 SP09 (sem dispositivo).

## Pendências

- Livro I do RICMS/SP (arts. 1 a 259: incidência, não incidência do art. 7º, base de cálculo, alíquotas, crédito)
  e Anexo VI: o LegisWeb responde "Falha de Acesso" para essas páginas (o Livro II abriu numa segunda tentativa;
  o bloqueio parece ser limite de acessos). Baixar na máquina local e salvar como `.txt` com `.meta.json`.
- A vigência de cada trecho é a do decreto inteiro (desde 01/12/2000). Prazos próprios de um artigo
  ("vigorará até 31/12/2026") ficam no texto, não no filtro.
- Portaria SRE 32/2026 e Portaria CAT 10/2026: COAD bloqueia acesso automatizado,
  AFISCOM falha na conexão segura e o Normas Legais não achou pela busca. Baixar na máquina local.
- Artigos revogados continuam no texto com a anotação de revogação.

## legislacao-go/ — consolidação E2d (18/12/2026)

40 trechos de 12 arquivos, de fontes oficiais previamente coletadas (HTML),
com reconsulta em 18/12 quando disponível: cBenef e atos alteradores,
vICMSDeson, PMPF, base ST, PROTEGE e recortes de alíquota própria/FCP.
Os textos do Anexo VIII/IX são recortes identificados do HTML de 17/12,
não artigos integrais; não foram extrapolados para 18/12 quando não foi
possível confirmar a fonte. A janela de consulta não é término legal.
Proveniência e hashes: [docs/rag-fontes-go.md](../docs/rag-fontes-go.md).

Os preços/MVA não são vetorizados na forma de grandes tabelas: continuam
nos catálogos determinísticos. Os trechos de GO exigem `uf_emitente=GO`;
ST interna/PMPF também `uf_destinatario=GO`. cBenef/desoneração da origem
podem ser recuperados para GO→SP. Não confundir hipótese com incidência.

Validação recursiva de todo o corpus (evita publicar só uma pasta):
`python -m revisor_fiscal.rag.ingestao --pasta corpus --versao N --motor nvidia --validar`.
Em 18/12/2026: 3.497 trechos (1.219 RICMS-SP, 6 portarias-SP,
19 protocolos, 2.213 legislação complementar, 40 legislação-GO).
A contagem é do repositório, não do Qdrant publicado.
