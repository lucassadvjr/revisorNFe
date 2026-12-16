# Prompt para o ChatGPT: lacunas de legislação no RAG

Cole o texto abaixo no ChatGPT. Ele precisa ter acesso ao repositório `lucassadvjr/revisorNFe`, pelo conector do GitHub ou por arquivos enviados. Não envie chaves de API nem XML de nota real.

---

Você vai auditar o corpus de legislação do RAG do projeto **revisorNFe**, no repositório GitHub `lucassadvjr/revisorNFe`, branch `main`.

O projeto revisa NF-e modelo 55 recebidas por empresas de São Paulo: ICMS, ICMS-ST, cBenef, cesta básica, PIS/COFINS e IBS/CBS. O RAG busca trechos de legislação no Qdrant, com embeddings NVIDIA `nemotron-3.5-embed-1b`, e esses trechos fundamentam o parecer da IA.

**Seu objetivo:** descobrir quais textos legais faltam no corpus e preparar esses textos no formato do projeto, para que eu gere os embeddings depois. **Você não gera embeddings nem acessa o Qdrant.** Sua entrega são arquivos de texto para a pasta `corpus/`.

## 1. Leia primeiro

- `corpus/README.md`: o que já está no corpus (RICMS/SP Livros I a III, Anexos I, II, III, XVII e XXI, Portaria SRE 52/2026, Despacho CONFAZ 10/2026) e as pendências conhecidas.
- `docs/rag-qdrant.md`, seção "Formato do corpus": formato obrigatório.
- `CHECKPOINT.md`: decisões e pendências. Busque "Pendente", "Faltam" e "Restam".
- `docs/HANDOFF-IA.md`: regras de vigência, fonte e sigilo.
- `base-legal-cbenef-sp.json` e `cbenef-sp-*.json`: códigos cBenef sem artigo vinculado.
- `revisor_fiscal/regras.py` (`PADROES`) e os módulos `cesta.py`, `pmpf.py`, `iva_st_sp.py`, `st_exclusoes.py`, `acordos_st.py`, `pis_cofins.py`, `ibscbs.py`, `diferimento.py`, `desoneracao.py`: cada regra cita um dispositivo. Liste os dispositivos citados que **não** estão no corpus.

## 2. Monte o mapa de lacunas

Faça uma tabela com estas colunas: dispositivo/ato | onde o código usa ou cita | já está no corpus? (sim/não/parcial) | prioridade (alta/média/baixa) | fonte oficial (URL) | vigente? (sim/não/verificar).

Prioridade alta para o que aparece em alertas de notas reais:
- ST e Portaria CAT 68/2019 com suas alterações SRE de 2026;
- Portarias SRE 12, 27, 32 e 54 de 2026;
- Anexo VI do RICMS;
- art. 3º do Anexo II (cesta básica) e DN SRE-01/22;
- Decretos 63.208/18, 51.597/07 e 46.082/01, que são o motivo dos 21 cBenef sem vínculo;
- convênios e protocolos ICMS de ST com SP;
- Lei Complementar 214/2025 (IBS/CBS);
- legislação de PIS/COFINS monofásico e alíquota zero usada em `mapa-pis-cofins-ncm.json`.

**Vigência:** considere só atos vigentes nos 2 meses antes de hoje. Ato revogado não entra; indique qual ato o substituiu.

## 3. Prepare os arquivos do corpus

Para cada lacuna de prioridade alta, entregue um par de arquivos:
- `corpus/<pasta>/<nome>.txt`: texto integral e limpo. Cada artigo começa numa linha própria com `Artigo N` ou `Art. N`. Mantenha as anotações "Redação dada por…" e "Revogado por…". Remova propaganda e notas editoriais de sites.
- `corpus/<pasta>/<nome>.meta.json`, neste formato:
  ```json
  {"prefixo": "PORT-SRE-27-2026", "titulo": "Portaria SRE 27/2026", "url": "URL oficial",
   "inicio": "2026-07-01", "fim": "2026-12-31", "uf_destinatario": "SP", "regra": null}
  ```
- Tabelas grandes de preço ou IVA **não** entram no corpus; elas vão para os JSON de dados (veja `docs/HANDOFF-IA.md`). No corpus entram só os artigos com as regras.
- Fonte: prefira `legislacao.fazenda.sp.gov.br`, `planalto.gov.br`, `confaz.fazenda.gov.br` ou o DOE. Se usar um site secundário (LegisWeb, Normas Legais), diga isso no relatório.
- Texto de lei não tem proteção autoral (Lei 9.610/1998, art. 8º, IV).

## 4. Proponha perguntas de avaliação

Para cada arquivo novo, escreva 3 perguntas que um fiscal faria, cada uma com o dispositivo esperado. Exemplo: "Qual o IVA-ST da cerveja na saída do fabricante em SP?" → `PORT-SRE-27-2026-art2`. Elas entram em `revisor_fiscal/rag/avaliacao.py` para medir o acerto entre os 5 primeiros resultados.

## 5. Formato da sua resposta

1. A tabela de lacunas, ordenada por prioridade.
2. A lista dos arquivos gerados, com a contagem de artigos de cada um.
3. As perguntas de avaliação.
4. Dúvidas e o que não foi possível obter, com o motivo.

Não altere código Python e não invente texto legal. Se não achar o texto oficial, marque como "não obtido".

---

## Depois da entrega (passos do Claude)

1. Revisar os arquivos e validar:
   ```bash
   python -m revisor_fiscal.rag.ingestao --pasta corpus/ --versao 2 --validar
   ```
2. Ingerir com versão nova e trocar o alias `legislacao`.
3. Reavaliar com `--motor nvidia --via qdrant` (meta: acerto de 90% entre os 5 primeiros) e atualizar `corpus/README.md` e o `CHECKPOINT.md`.
