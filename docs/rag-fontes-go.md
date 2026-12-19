# Fontes GO incorporadas ao RAG (18/12/2026)

Cada arquivo contém artigos/excertos legais, não preços nem margens. SHA-256 refere-se ao HTML oficial arquivado nas coletas 17/12 (TinyFish ou HTTP, conforme o manifesto original). A origem GO é exigida; normas de ST interna também exigem destino GO. Datas de consulta de 18/12 somente para páginas reabertas na pesquisa desta sprint.

| Arquivo | Trechos | URL | SHA-256 do HTML de origem | Delimitação |
|---|---:|---|---|---|
| in-1518-2022.json | 2 | https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1518_2022.htm | `1861c9bc62289923e93f53f06e40b35e90e0fbebaa33c96564e4305a96edf355` | Redação consolidada com alteração da IN 1.523/2022; art. 2º anterior descartado (sem vigência). Tabela cBenef fica no catálogo exato. |
| in-1523-2022.json | 3 | https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1523_2022.htm | `05aec0550ff029aea3239c5f68101826da5e55fbe3de5026c73a2e0ee2e4e54c` | Apenas artigos; tabelas cBenef fora. IN 1566: art. 2º extenso de escrituração omitido até conferir consolidação da IN 1400/2018. |
| in-1563-2023.json | 9 | https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1563_2023.htm | `df9ea063bbcd8cd143c4bd67ac6a0093f6f124de2f3ea4abaf9e0c9c59340735` | Apenas artigos; tabelas cBenef fora. IN 1566: art. 2º extenso de escrituração omitido até conferir consolidação da IN 1400/2018. |
| in-1566-2023.json | 3 | https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1566_2023.htm | `f5dce6b158ae9d6cee4a5448d15e2ee3678597e41d905fb99ccd13a7cdf1c950` | Apenas artigos; tabelas cBenef fora. IN 1566: art. 2º extenso de escrituração omitido até conferir consolidação da IN 1400/2018. |
| in-1590-2024.json | 2 | https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1590_2024.htm | `adc5e02676e13154323e486f28079b84bf28adfcafd33092de2abecb793bb723` | Apenas artigos; tabelas cBenef fora. IN 1566: art. 2º extenso de escrituração omitido até conferir consolidação da IN 1400/2018. |
| in-1615-2025.json | 2 | https://appasp.economia.go.gov.br/legislacao/arquivos/Secretario/IN/IN_1615_2025.htm | `13809748b9a58138e5e8da937da34bc135f17500778e8633fd1ab07eb1752457` | Apenas artigos; tabelas cBenef fora. IN 1566: art. 2º extenso de escrituração omitido até conferir consolidação da IN 1400/2018. |
| in-001-2019.json | 2 | https://appasp.economia.go.gov.br/Legislacao/arquivos/superintendencia/SIF/IN/IN_001_2019.htm | `b634e7e125a1af34c6bb13e50ccc0e6b1e8b08bf3ebace27854b2a5802577b08` | Artigos integrais; preços e GTIN permanecem em pmpf-go.json; escopo conservador GO→GO. |
| in-128-2026.json | 3 | https://appasp.economia.go.gov.br/legislacao/arquivos/Superintendencia/SIF/IN/IN_128_2026.htm | `8ca39c5c74eef7c01a4f00433307f0de85b1831b1076a9e7418db5cb9fba98da` | Artigos integrais; preços e GTIN permanecem em pmpf-go.json; escopo conservador GO→GO. |
| rcte-anexo-viii-st.json | 6 | https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_08_Substituicao_Tributaria.htm | `e09d619f7fe5bdd79058e4246f6a0dac5aa108906ee95b06622982584833d96a` | Recortes da consolidação oficial coletada em 17/12. O horizonte não foi prorrogado: página grande não abriu na consulta web em 18/12. Não inclui inciso III do art. 39, fórmula achatada, ou § 11 revogado. |
| rcte-anexo-ix-protege.json | 4 | https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_09_Beneficio_Fiscal.htm | `25f39b439734d945a217be339f360867147f388ce5b182fd46a8a392dada2749` | § 3º caput apenas; a tabela temporal de percentuais no motor não é substituída. § 3º-A tem duas versões disjuntas. Não se conclui benefício por descrição. |
| cte-art27-recortes.json | 2 | https://appasp.economia.go.gov.br/Legislacao/arquivos/Cte/CTE.htm | `58ff210e2b7ac1894eff03a86a1ebed44598916fe2c18dae5183943551b4317b` | Recortes alíquota geral e alimentos. Outras alíneas da extração não foram consideradas integrais, não ingeridas. |
| decreto-9290-2018.json | 2 | https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_09290.htm | `8de206eeeff68d4900debc3cd3795297dafbae3496a5e4b7ff87278e5e4041b5` | Dispensa do preenchimento separado dos campos adicionais do FCP no recorte GO→GO. |

Total: 40 trechos.

Pendentes: Anexo IX por inciso e vigência, DIFAL, RCTE completo, atos de ST interestadual, tabela completa de preços, versões adicionais. Não usar os recortes como transcrição integral ou prova de incidência.

Em E2e, foram adicionados rótulos editoriais `contexto_busca` aos 40
trechos acima, sem mudar a transcrição ou os metadados de vigência.
O campo não constitui texto de lei. Confira a fonte do próprio trecho;
a vigência da IN 1518 e a revogação da IN 1566 também foram consultadas
no portal oficial em 18/12/2026. As datas de consulta originais dos
trechos permanecem preservadas.
