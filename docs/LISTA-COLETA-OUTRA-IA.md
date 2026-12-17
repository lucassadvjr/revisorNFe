# Lista de coleta para a outra IA (16/12/2026)

A lista foi tirada dos alertas reais do lote da loja 1: 651 notas e 5636 itens, em Lucro Real, sobre a main 28da296.
Cada linha diz o que baixar, o motivo (o alerta e quantos itens ele afeta) e o formato de entrega.
Regras de coleta: as de `docs/HANDOFF-IA.md`. Use a fonte oficial e guarde a data de coleta. Mantenha a redação vigente e
registre o início dos efeitos (não a data da publicação). Nada pode vir de memória.

Atenção: nas páginas da Sefaz e do Confaz, a redação vigente vem **antes** das revogadas.

## P1. PIS/COFINS por NCM (G2): 1155 alertas

O sistema já sabe o NCM. Faltam o texto legal e a **condição** que separa alíquota zero, monofásico e tributado.

| # | Baixar | Dispositivos | Alertas |
|---|---|---|---|
| 1 | Lei 13.097/2015 (planalto.gov.br) | arts. 14 a 36 (bebidas frias: incidência concentrada, revenda) | 626 |
| 2 | Decreto 8.442/2015 | integral, com anexos de alíquotas | apoio do item 1 |
| 3 | Lei 10.925/2004 | art. 1º, incisos V, IX, XI, XII, XVI, XVIII e XX, com §§ | 517 |
| 4 | Lei 10.865/2004 | art. 28, III, com §§ | 12 |
| 5 | IN RFB 2.121/2022 | capítulos de alíquota zero e de bebidas frias | condições |

Entregue os textos 1 a 5 como `.txt` com `.meta.json`, e também uma tabela `NCM → regra`.
A tabela traz: NCM (8 dígitos ou posição), lei e inciso, efeito (zero / concentrado / revenda zero), condição em texto
(por exemplo "só leite fluido pasteurizado ou UHT") e as palavras da descrição que a confirmam. Siga o formato de `mapa-pis-cofins-ncm.json`.
Parte dos alertas só fecha com a ficha do produto. A tabela deve separar o NCM com condição do NCM incondicional.

## P2. CEST (G3, Convênio ICMS 142/2018): 622 alertas

Os candidatos citados nos alertas estão nestes anexos, com o número de alertas de cada um:

| Anexo | Alertas | Anexo | Alertas |
|---|---|---|---|
| XVII | 284 | XXVI | 7 |
| IV | 137 | III | 6 |
| XXII | 101 | VII | 6 |
| XII | 30 | XIX, XVIII | 5 cada |
| XI | 20 | XV, XIV, XX, XIII | 1 a 4 |

Fonte: Confaz, `CV142_18`, com todas as alterações até dezembro de 2026.
Entregue por item: CEST, NCM/SH, descrição, item do anexo, **início e fim de vigência**, e convênio que alterou.
Prioridade: XVII, IV e XXII (88% dos alertas).

CESTs informados pelos fornecedores que não estão no recorte local: confira se existem e qual a vigência de cada um.
São eles: 17.087.01, 17.089.00, 17.011.00, 17.049.01, 17.020.00, 17.049.00, 17.088.00, 17.033.00, 14.011.00, 17.107.00, 28.063.00, 06.006.05, 28.044.00 e 13.010.00.

## P3. ST interestadual com PR e MG (G12): 134 alertas

Hoje o sistema responde "não mapeia PR/MG" porque a tabela `acordos-st-sp.json` ainda não declara essas UFs como completas.
CESTs afetados:

| CEST | UF | Itens |
|---|---|---|
| 17.087.00 | PR | 103 |
| 17.088.00 | PR | 2 |
| 17.089.00, 17.089.01 | MG | 12 |
| 17.112.00 | MG | 7 |
| 17.088.00 | MG | 5 |
| 17.115.00 | MG | 3 |
| 17.024.00, 17.029.00 | MG | 2 |

Itens a baixar:
1. Protocolo ICMS 108/2013 (SP–PR), na redação do Protocolo ICMS 10/2026, com o anexo de CESTs incluídos e excluídos.
2. Protocolo ICMS 28/2009 (SP–MG), na redação do Protocolo ICMS 8/2026, com o anexo.
3. **Lista completa de protocolos e convênios de ST vigentes entre SP e PR e entre SP e MG**, por segmento, para declarar as duas UFs como mapeadas.
   A fonte é a tabela do RICMS/SP, Anexo VI, mais o site do Confaz.
4. Confirmação de que os CESTs acima estão de fato **excluídos** do acordo. Se estiverem, o recolhimento cabe ao destinatário paulista na entrada (RICMS, art. 426-A, que já está no corpus).

Entregue um JSON no formato de `acordos-st-sp.json`: ato, ufs, segmentos, cest, excecoes, inicio, fim e fonte, mais a lista `ufs_mapeadas`.

## P4. IBS/CBS, mérito por NCM (G4): 398 alertas (PRIORIDADE ATUAL)

O revisor já confere o percentual declarado contra o cClassTrib. O que falta é saber se **o produto** (NCM + descrição) cabe no anexo que dá a alíquota zero ou a redução. Hoje sai "IBS/CBS: enquadramento não concluído… Confira o enquadramento do produto… art. 125 e Anexo I da LC 214/2025" (cClassTrib 200003 e hipótese de cesta básica).

### Baixar (fonte oficial: Planalto, `www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm`, redação vigente com as alterações da LC 224/2025)

| # | Anexo da LC 214/2025 | Benefício | Artigo |
|---|---|---|---|
| 1 | Anexo I: Cesta Básica Nacional de Alimentos | alíquota zero | art. 125 |
| 2 | Anexo VII: alimentos destinados ao consumo humano | redução de 60% | art. 135 |
| 3 | Anexo VIII: higiene pessoal e limpeza | redução de 60% | art. 136 |
| 4 | Anexo XV: hortícolas, frutas e ovos | alíquota zero | art. 148 |

Confira a numeração no texto do Planalto; se divergir, use a numeração do texto e avise.

### Entregar: `lc214-anexos.json`, neste formato exato

```json
{
  "fonte": "LC 214/2025, redação vigente em <data da consulta>, URL",
  "anexos": [
    {
      "anexo": "I",
      "artigo": "125",
      "beneficio": "aliquota_zero",
      "cclasstrib": ["200003"],
      "itens": [
        {"item": "1", "ncm": ["0401.10.10", "0401.10.90"], "descricao": "texto literal da linha", "condicao": "texto literal da condição/exclusão, ou null"}
      ]
    }
  ]
}
```

Regras:
- **Texto literal** da lei em `descricao` e `condicao`. Não resuma nem interprete.
- NCM como aparece na lei (posição de 4 dígitos, subposição, item); não expanda para 8 dígitos.
- Linha com "exceto" ou "desde que": a ressalva vai em `condicao`.
- `cclasstrib`: os códigos que a tabela oficial (calculadora da Receita/Serpro) associa ao anexo. Se não achar a correlação oficial, deixe `[]`; não deduza.
- Inclua também o PDF ou HTML baixado, para eu conferir.

## P5. Art. 39 e art. 3º do Anexo II do RICMS (G1/G5): 651 avisos de vigência e cerca de 400 alertas por inciso

1. Ato que prorrogue ou altere o art. 39 e o art. 3º do Anexo II para 2027, **quando publicado**. Hoje as janelas terminam em 31/12/2026.
2. Para cada inciso do art. 3º (cesta, 7%) e do art. 39 (12%), uma tabela com: inciso, NCM, descrição exigida e exclusões (por exemplo "sem adição de frutas"). Base: Sefaz, `an2art003.aspx` e `an2art039.aspx`.

## Também falta: ato de cBenef

- Protocolo ICMS 35/2018 (Confaz `PT035_18`). Vincula o SP058826 e leva a cobertura a 311 de 315.

## Fora do escopo da coleta (não é lei faltando)

- Pescado (60): falta o CNAE do emitente, que é um dado cadastral.
- IPI CST de entrada (185), observações divergentes, pagamentos e pedidos: são erros do fornecedor, já conclusivos.
- PMPF fora do recorte (3 notas: HNK, Ambev e Spal): a portaria de bebidas está completa. O problema está no casamento entre descrição e linha da tabela, e é melhoria minha.
- Avisos de snapshot e catálogo CEST (651 + 651): somem quando o P2 for entregue.
