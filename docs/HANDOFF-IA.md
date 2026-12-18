# Checkpoint para outra IA: processamento de dados fiscais

Estado em 16/12/2026, branch `claude/blissful-heisenberg-xsb3sz`.
Testes: 3048 passaram e 1 foi pulado. `python main.py --real --xml exemplo.xml` deve dar status `revisada`.

## Divisão de trabalho

| Quem | Faz |
|---|---|
| **IA de dados (mais barata)** | Extrai tabelas de portarias e PDFs para os JSON de dados, seguindo o formato abaixo à risca. Não mexe em código Python. |
| **Claude (lapidação)** | Revisa os JSON entregues, escreve os testes (RED/GREEN), integra no código, ajusta regras e confere notas reais. |

Entregue cada lote como **um arquivo JSON e um relatório curto**, com contagem de linhas, itens revogados ou alterados que foram tratados e as dúvidas.

## Regras obrigatórias (valem para qualquer IA)

1. **Vigência:** use só atos vigentes entre a data de uso menos 2 meses e hoje. Ato revogado não entra; peça o vigente.
2. **Fonte:** toda tabela leva `ato`, `fonte` (URL oficial da SEFAZ-SP) e `_pendente` (o que ficou de fora).
3. **Alterações:** "(Redação dada por…)" substitui a linha antiga; "(Revogado…)" remove a linha; "(Acrescentado…)" recebe `inicio` = data de vigência da alteração.
4. **Formato:** datas em ISO (`2026-07-01`); valores como texto decimal com ponto (`"4.60"`); CEST e NCM só com dígitos e zeros à esquerda (`"0302103"`).
5. **Sigilo:** XML de nota real nunca vai para o repositório nem para outra IA sem anonimizar (`tools/anonimizar_xml.py`). Chaves de API ficam só em variáveis de ambiente.
6. **PDF:** extraia com `pdfplumber` (tabelas). `pdftotext -layout` quebra células de várias linhas. Confira a contagem contra o PDF.
7. **Gravação:** grave com `json.dumps(dados, ensure_ascii=False, indent=2) + "\n"` para o diff ficar legível.

## Arquivos de dados e formatos

### `precos-bebidas-sp.json` (Portaria SRE 27/2026: preço final da ST)
```json
{"_fonte": "...", "_pendente": "...", "ato": "Portaria SRE 27/2026", "inicio": "2026-07-01", "fim": "2026-12-31",
 "fonte": "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-27-de-2026.aspx",
 "iva_st": {"I": {"saida_industria_atacado": {"refrigerantes": "66"}, "varejista_de_outro_estado": {}, "trecho": "..."}},
 "itens": [{"anexo": "III", "tabela": "Tabela 1 (AMBEV)", "item": "1.47", "cest": "0302103", "marca": "BOHEMIA",
            "embalagem": "LATA", "tamanho": "DE 311 A 360 ML", "preco": "4.60", "inicio": "2026-07-01"}]}
```
- `embalagem` como na portaria: `LATA`, `PET`, `PET RETORNÁVEL`, `GARRAFA DE VIDRO RETORNÁVEL`, `GARRAFA DE VIDRO NÃO RETORNÁVEL`.
- `tamanho` como na portaria: `ATÉ 310 ML`, `DE 311 A 360 ML`, `ACIMA DE 2500 ML`, `IGUAL OU ACIMA DE 600 ML`.
- `marca` como na portaria, com as notas entre parênteses, por exemplo `GUARANÁ ANTARCTICA (11)`.
- **Próximo lote:** a portaria de 2027, quando for publicada. Crie um arquivo novo com o mesmo formato, sem apagar o atual.

### `iva-st-sp.json` (IVA-ST oficial por portaria)
```json
{"_fonte": "...", "_pendente": "...", "portarias": [{"ato": "Portaria SRE 12/2026", "inicio": "2026-05-01", "fim": "2027-03-31",
  "descricao": "...", "fonte": "URL", "itens": [{"item": "21", "cest": "1702300", "ncm": "0406", "iva_st": "71.11", "fim": "2027-01-31"}]}]}
```
- O `fim` de um item só aparece quando difere do fim da portaria (alterado por outro ato).
- Hoje há SRE 12/2026 (alimentícios, 69 itens) e SRE 32/2026 (eletrônicos, 97 itens).
- **Faltam:** fumo, cimento, veículos e a CAT 10/2026.

### `st-exclusoes-sp.json` (itens que saíram da ST)
Cada entrada traz CEST ou segmento, o ato, o dispositivo e a data `inicio` em que o item deixa a ST. Siga o formato das entradas existentes (SRE 54/2026 e SRE 9/2026).

### `mva-st-go.json` (MVA de Goiás — recorte inicial)

Cada entrada é uma linha legal do Apêndice II do Anexo VIII. Campos:
`cest` de 7 dígitos, `ncm` (lista de códigos da linha sem pontos e sem
expansão), `descricao`, `ato`, `dispositivo`, `fonte`, `inicio`,
`fim` (nulo se não houver prazo legal), `consultado_em`,
`mva_interna`, `mva_4`, `mva_7`, `mva_12` (textos decimais)
e `condicao`. Não equiparar fim da janela consultada a revogação.
Não sobrepor períodos para o mesmo CEST e NCM.

Condições admitidas no recorte: `art39_sem_preco` (art. 40, II, com
precedência do art. 39) e `art40_par12_preco_sugerido` (sorvetes).
A segunda é somente referência documental; não ativa alertas. As
margens interestaduais transcritas não autorizam reter a ST sem
verificar a rota e o acordo. Não inventar alíquota interna ou adicional.
O motor exige ainda identidade de mercadoria em `st_go.py`; adicionar
linhas de catálogo não habilita automaticamente produtos.

### `pmpf-go.json` (PMPF unitário de Goiás — recorte inicial)

Uma linha por GTIN unitário e período, com PCMS, fabricante, descrição
literal, preço decimal em reais, ato, dispositivo, fonte oficial, início,
fim legal e data de consulta. CEST/NCM são filtros de enquadramento do
Apêndice II do Anexo VIII, não códigos transcritos da IN de PMPF.
Não sobrepor períodos do mesmo GTIN, não inferir códigos ausentes, não
extrapolar para packs nem ignorar divergência de descrição. O motor
exige compatibilidade de todas as identidades e modalidade 5.
A IN 001/2019-SIF, art. 1º, §§ 1º a 4º, disciplina a unidade da pauta
e a prevalência da descrição; conflitos devem ficar inconclusivos.
O fim da janela consultada não significa revogação.

### Outros (formato no próprio arquivo e no módulo do mesmo nome)
- `aliquotas-internas-sp.json`
- `cbenef-sp-*.json`
- `base-legal-cbenef-sp.json`
- `cest-confaz.json`
- `mapa-art39.json`
- `mapa-pis-cofins-ncm.json`
- `acordos-st-sp.json`
- `vigencias.json`

## Onde cada dado é usado (para quem integra)

| Dado | Módulo | Uso |
|---|---|---|
| Preços de bebidas | `revisor_fiscal/precos_bebidas.py` → `pmpf.py` | Base da ST por preço final; IVA de referência pelo art. 2º, III |
| IVA-ST | `iva_st_sp.py` → `entrada.py` | Antecipação na entrada (art. 426-A) quando a tabela da loja não traz o IVA |
| Exclusões | `st_exclusoes.py` | Afastar a ST a partir da data de exclusão |
| Achados | `regras.py` (`PADROES`, `classe_de`) | Mensagem → código, severidade e classe |

## Pendências priorizadas

1. **Dados (IA barata):** IVA-ST de fumo, cimento e veículos; CAT 10/2026; tabela de bebidas de 2027.
2. **Dados (IA barata):** notas de rodapé de sabores e variantes da SRE 27/2026, no formato `{"anexo","tabela","nota","texto"}`.
3. **Código (Claude):** conferir energéticos (NCM 2106.90.10 e 2202.99), IVA do varejista de outro estado, conferência das notas de rodapé.
4. **Validação:** gabarito conferido pelo contador (`tools/gabarito.py`).

## Como validar uma entrega

```bash
python -m json.tool precos-bebidas-sp.json > /dev/null
```
```bash
pytest -q
```
```bash
python main.py --real --xml exemplo.xml
```

Na entrega, informe:
- a contagem de linhas por anexo e tabela;
- 5 linhas sorteadas, para o Claude conferir contra o PDF.

## Histórico detalhado
Veja `CHECKPOINT.md`: decisões, fontes e pendências de cada etapa.

## Lacunas do RAG
Prompt pronto para o ChatGPT auditar o corpus: `docs/PROMPT-GPT-LACUNAS-RAG.md`.

## Auditoria de lacunas
Lista priorizada de tarefas (dados, código, contador): `docs/AUDITORIA-GAPS.md`. Lista exata do que baixar: `docs/LISTA-COLETA-OUTRA-IA.md`.
