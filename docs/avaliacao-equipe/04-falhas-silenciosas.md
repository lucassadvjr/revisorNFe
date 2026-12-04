# Revisor Fiscal: caça a falhas silenciosas (silent-failure-hunter)

Repositório lido em modo somente leitura: /home/claude/lucassadvjr/revisornfe (HEAD 7f6022a).
Definição de papel: /home/claude/affaan-m/ecc/agents/silent-failure-hunter.md (local, severidade, problema, impacto, correção).

Execuções feitas:
- `python3 main.py --real --xml exemplo.xml`: JSON válido, `status=revisada`, 2 itens, 12 alertas, 2 erros, exit 0.
- `pytest -q`: 1161 passaram (12 s). Nenhum teste cobre os cenários abaixo, que ficam verdes.
- Todas as fixtures em tests/fixtures rodadas em modo real, mais variantes mutadas das fixtures. Scripts de prova (scratchpad): probe.py, probe2.py, probe3.py, fix.py.

Legenda: VERIFICADO = reproduzi com execução. LEITURA = li o código e o caminho é inequívoco, sem execução. SUPOSIÇÃO = não provado.

---

## 1. [ALTA] VERIFICADO. A trava "parecer declara conformidade apesar de erro" aceita a frase que o próprio prompt manda usar

- Onde: revisor_fiscal/llm_analyzer.py:242-256 (regex `conclusao_positiva`); a frase obrigatória está em INSTRUCOES, llm_analyzer.py:66 ("compatível nas verificações executadas").
- Cenário: o motor registra um erro no item 1 ("ICMS destacado R$ 5.00, calculado R$ 18.00"). O modelo conclui "Compatível nas verificações executadas.". O regex só reconhece "item/nota está apto|regular|correto", "sem divergência" e "item aprovado", então `_ler_parecer` aceita.
- Prova (probe.py): "Compatível nas verificações executadas." aceito com erro do motor. "O item está regular." e "Sem divergência." rejeitados. O mesmo "Compatível..." também foi aceito numa regra cuja cobertura é `inconclusivo` (a trava só olha `erros`, nunca `alertas` nem o estado da cobertura).
- Efeito: item com divergência real, ou regra que não rodou, sai no parecer como compatível, e a fila marca o parecer como `consistente`.
- Correção: validar contra o estado da cobertura (`divergente` ou `inconclusivo` proíbe conclusão positiva). Ou lista fechada de rótulos de conclusão por estado, em vez de regex de frases livres.

## 2. [ALTA] VERIFICADO. `Historico.atualizar` sobrescreve o JSON inteiro sem controle de versão (perda de atualização no caminho síncrono)

- Onde: revisor_fiscal/historico.py:482-486. Chamadores: painel.py:642-644 (`salvar_grupo`), 648, 700, 897. A fila (fila_ia.py:70-83) tem o guarda `versao_conferencias`; este caminho não tem.
- Cenário: parecer gerado sem fila (sem `parecer=posterior`). Durante a geração, o analista registra uma decisão em outra aba, e `conferir()` marca `desatualizado` e incrementa a versão. Ao terminar, `_gerar_parecer` grava `consistente` sobre o objeto lido antes.
- Prova (probe2.py): depois de `conferir`, `versao_conferencias=1` e estado `desatualizado`. Depois de `atualizar`, `versao_conferencias=None` e `estado=consistente`, com o parecer novo sem a decisão.
- Efeito: parecer que ignora a decisão do analista aparece como válido e atual. Alerta de "desatualizado" perdido.
- Correção: `UPDATE ... WHERE` com versão, como em fila_ia.salvar. Ou unificar o caminho síncrono na fila.

## 3. [ALTA] VERIFICADO. Nota sem grupo `ICMSTot`, ou sem campo de total, não gera nenhum alerta; `revisada` com zero apontamentos

- Onde: revisor_fiscal/integridade.py:111-112 (`if not nota.totais: return []`), :121-123 (`if total is None: continue`) e :149-151 (vNF ausente devolve `[]`). `reviewer.py:113-117` só chama essas conferências em modo real; o modo padrão da CLI é "demonstração" (main.py:29).
- Prova: exemplo.xml tem `totais={}`, e `conferir_totais` e `conferir_vnf` devolvem `[]`. Variante da fixture limpa nfe_sp_facas_cst00.xml sem `<total>`: `revisada`, 0 erros, 0 alertas.
- Efeito: o analista lê "sem alertas" quando soma de itens, vNF e vProd nunca foram conferidos. É uma regra que não rodou apresentada como compatível. A memória de cálculo (memoria_calculo.py:155-157) também omite o passo sem avisar.
- Correção: alerta "totais ausentes; conferência de totais não executada" e entrada de cobertura `inconclusivo`.

## 4. [ALTA] VERIFICADO. A orientação de entrada no Bluesoft informa crédito de ICMS sem consultar erros, alertas, decisões nem divergências do item

- Onde: revisor_fiscal/entrada.py:94-125 (`_credito`) e :148-163. O módulo não referencia `erros`, `alertas` nem `decisoes` (grep vazio).
- Prova: predbc_invertido.xml (Base e Carga `divergente` nos 3 itens) devolve "Crédito do ICMS destacado: R$ 21,67 (carga efetiva 7,00%)". cst_90.xml, com erro "cBenef ausente para CST 90", devolve "Crédito do ICMS destacado: R$ 18,00." sem ressalva.
- Efeito: o analista copia um valor de crédito que depende de benefício, base ou cBenef ainda em divergência ou pendente. O texto "crédito" parece conclusão.
- Correção: condicionar o crédito ao estado do item. Se houver erro ou `divergente` na regra, escrever "crédito condicionado à resolução de: ...".

## 5. [MÉDIA-ALTA] VERIFICADO. A retomada repete trabalho validado e apaga o parecer anterior no enfileiramento

- Onde: llm_analyzer.py:175-185 (`conferencias_registradas_pelo_revisor` usa TODAS as decisões da nota em cada grupo), lotes_parecer.py:90-91 (a chave do grupo é o hash do contexto) e historico.py:128-130 (`solicitar_conclusao` apaga `pareceres_parciais` e `parecer`).
- Prova (probe3.py): 4 itens em 2 grupos. Uma decisão no item 4 muda o hash do grupo (1,2) de `4ae1d854` para `d93d7cef`.
- Efeito: qualquer nova decisão invalida todos os grupos já validados, que voltam a consumir cota do provedor. A promessa "preserve o trabalho já validado" não vale. O parecer antigo some ao enfileirar. Se a nova geração falhar, o analista fica só com o texto determinístico `inconsistente`.
- Correção: incluir no contexto de cada grupo só as decisões e respostas dos itens do grupo. Manter o parecer anterior até o novo estar validado.

## 6. [MÉDIA] VERIFICADO (leitura do fluxo). A causa da falha na fila vira texto genérico, e provedores tratam o mesmo erro de formas diferentes

- Onde: fila_ia.py:81-103 (`processar` só captura `ParecerIndisponivel`), fila_ia.py:150 (mensagem fixa em `_recuperar_processo`), llm_analyzer.py:379-381 e :429-430 (Ollama e Gemini: `except (...ValueError...) -> ParecerIndisponivel("...indisponível ou a resposta é inválida")`, com `from None` no Gemini). FreeLLM (:486-487) classifica o mesmo caso como `ParecerInconsistente`.
- Efeito:
  - Exceção inesperada no processo filho (KeyError, `database is locked`) só vai ao terminal. O painel mostra "O processo do parecer foi encerrado." e, após 4 tentativas, "Limite de tentativas atingido." sem causa.
  - JSON inválido ou campo faltando no Gemini ou Ollama é rotulado "indisponível", não é dividido em grupos menores nem reenfileirado (sem `espera`, vai direto a `interrompido`). O mesmo defeito no FreeLLM é tratado por subdivisão. Erro de formato do modelo é reportado como queda de rede.
- Correção: gravar `repr` e tipo da exceção em `aviso_parecer`. Mapear JSON e esquema inválidos para `ParecerInconsistente` em todos os provedores.

## 7. [MÉDIA] VERIFICADO (leitura). A interface engole erros de polling e de gravação

- Onde: web/js/alertas.js:346-352. O `catch` do acompanhamento da fila reagenda para sempre a cada 3 s, sem backoff nem mensagem. 404 ou 500 do GET ficam parecendo "executando". Em :132, o `catch` mostra "Falha ao salvar. Tente novamente." e descarta o `mensagem` do servidor (400 "Alerta ausente nesta revisão" e 503 viram o mesmo texto). Em :110, sem `id_historico` a decisão fica só em memória e é aplicada localmente como se registrada. Ela se perde ao recarregar e não chega à IA, apesar de o rodapé dizer "válida nesta revisão aberta" (:58).
- Nota: a gravação de conferência é pessimista (espera o fetch), então não há atualização otimista sem rollback aqui. O CHECKPOINT-UI.md descreve rollback, mas o código lido não tem esse caminho para a conferência.
- Correção: contador de falhas com aviso visível. Propagar `mensagem` do servidor.

## 8. [MÉDIA] VERIFICADO. Regras que "não rodaram" somem da cobertura em vez de virarem `inconclusivo`

- Onde:
  - icms.py:228-232 (`conferir_aliquota_interestadual` devolve None se `orig` está ausente ou `pICMS` é inválido).
  - icms.py:187-196 (`conferir_carga` devolve None).
  - integridade.py:171-172 (`conferir_produto` devolve `[]` se qCom, vUnCom ou vProd faltam).
  - validators.py:108-109 (cBenef desconhecido devolve `[]`; só `alertas_item` cobre).
- Prova: nfe_mg_eletro_4pct_iest.xml tem "Alíquota interestadual: verificado" nos itens 1 e 2. Removendo `<orig>`, essa chave desaparece da cobertura e nenhum alerta aparece (variantes d e e).
- Efeito: o parecer e o painel listam só o que rodou. O analista não vê "alíquota interestadual não conferida por falta de orig". Mesma classe do achado 3.
- Correção: devolver `{"estado": "inconclusivo", "motivo": ...}` e gerar alerta.

## 9. [MÉDIA] VERIFICADO. Art. 39 e premissa de alimentação humana: silêncio para itens fora do mapa e premissa forçada

- Onde: cesta.py:131-136 (`conferir_art39` devolve `[]` para CFOP não 5xxx, NCM sem inciso mapeado ou emitente fora de SP). reviewer.py:177 (`premissa_alimentacao_humana = not demonstracao`). llm_analyzer.py:164-165 (reforça `True` para a IA).
- Prova: nfe_sp_batedeira (NCM 85094020, um eletrodoméstico) com `--atividade atacadista --cnae 4639701`: 0 alertas, e a atividade declarada nem é ecoada, porque as mensagens de `contexto.avaliar()` só entram dentro de `conferir_art39`. A revisão sai com `premissa_alimentacao_humana: True` para a batedeira.
- Efeito: o analista declara atacadista e não recebe nem "item sem inciso mapeado" nem "item fora da premissa alimentar". A IA é instruída por PARAMETROS_PARECER.md:5 a considerar alimento para consumo humano um item que não é alimento.
- Correção: alerta "NCM sem inciso no mapa art. 39" e premissa condicionada a NCM de alimentos (ou aviso explícito).

## 10. [MÉDIA] LEITURA. Provedor de reserva usado em silêncio, com metadado do principal

- Onde: painel.py:98-103 (`_com_reserva`, ativa só pela presença de variável de ambiente), llm_analyzer.py:162-174 e fila_ia.py:100-104 (`origem_parecer` e `modelo_parecer` vêm de `analisador.provedor` e `.modelo`, que são os do principal).
- Efeito:
  - Se FreeLLM falha, os dados da NF-e vão para Gemini sem consentimento no momento. O texto ganha o prefixo "Modelo de reserva (...)", mas o registro estruturado e o SHA/premissas dizem "freellm".
  - Se a reserva falha com erro não temporário (401, 400), a causa da falha do principal é perdida (:170-173 só captura `FalhaTemporaria`).
- Correção: registrar `provedor_efetivo` por grupo. Concatenar as duas causas.

## 11. [BAIXA-MÉDIA] VERIFICADO. Valor inválido no item vira zero nos totais e culpa o total

- Onde: integridade.py:131 (`_dec(v) or Decimal(0)`) e ibscbs.py:63.
- Prova: fixture facas com `vICMS` do item 1 trocado por "11,51" (vírgula): "Item 1: ICMS em reais inconclusivo" (certo) e também "ICMSTot/vICMS R$ 23.02 difere da soma dos itens R$ 11.51". A soma conta o item inválido como 0 e transforma um XML mal formado em divergência de total do fornecedor.
- Correção: se algum item for inválido, marcar o total `inconclusivo` com o item citado.

## 12. [BAIXA] LEITURA. Falhas de SQLite engolidas sem aviso

- Onde: painel.py:196-197 (perfis não carregados), :237-238 (perfis não gravados), :883-884 (sugestões de memória), :260-262 (cache cadastral). historico.py:191-199 devolve CNAE do cache com até 30 dias, sem indicar a idade ao analista. Um JSON corrompido no cache levanta `ValueError`, que o `except sqlite3.Error` não captura e vira "Falha interna" genérica (painel.py:296-300).
- Efeito: o analista é perguntado de novo (o oposto do objetivo "não repetir pergunta") sem saber por quê. CNAE velho alimenta a triagem do art. 39.

---

## Suposições (não provadas)
- fila_ia.py:25 `LIMITE_SEM_PROGRESSO=300 s`: o prazo só renova em `salvar` (fim de grupo). Uma cadeia principal (120 s) mais reserva (60 a 120 s), com 2 grupos em paralelo, pode se aproximar de 300 s. A reserva seria expirada com o provedor ainda trabalhando, e o grupo em voo e uma tentativa perdidos. Não medi.
- lotes_parecer.py:116-119: exceção inesperada (não `ParecerIndisponivel`) em `tarefa.result()` sai do `with` sem `salvar()`. Parciais das outras tarefas ativas ficam só em memória. Não reproduzi.
- llm_analyzer.py:260: a checagem de "números inventados" só vale para números com parte decimal e permite qualquer valor presente em qualquer parte do item. Inteiros e percentuais ("12") não são checados. Não testei.

## Pontos que verifiquei e estão corretos
- Erros do BrasilAPI e CNPJ.ws (painel.py:307-327): 403, 404, 429, timeout e rede viram mensagens distintas, com instrução de informar o CNAE manualmente.
- CRT ausente: erro duro (`status=erro`).
- Alertas omitidos pela IA são preservados com o rótulo "A IA não apresentou fundamento" (llm_analyzer.py:312-326).
- `historico.conferir` é transacional (BEGIN IMMEDIATE) e valida que o alerta pertence à revisão.
