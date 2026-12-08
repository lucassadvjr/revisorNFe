# Revisão Python do motor fiscal (python-reviewer + code-reviewer + tdd-guide)

Repositório: /home/claude/lucassadvjr/revisornfe (somente leitura). `python3 -m pytest -q`: 1161 passam (verificado). `mypy` nos 4 módulos centrais: 103 erros, quase todos por `dict[str, object]` (reviewer.py:315-382). `coverage` não está instalado, então a cobertura abaixo é por leitura e grep, não medida.
Evidência marcada como [verificado] foi reproduzida por execução. As demais vêm de leitura de código.

## Achados priorizados

### 1. [ALTO] Janelas de vigência do art. 3º e do art. 39 vencem em 31/12/2026
- vigencias.json:5-6 e 13-14 (`fim: 2026-12-31`); consumo em cesta.py:92 e cesta.py:137. test_vigencias.py:20 e :62 travam o comportamento.
- Impacto: a partir de 01/01/2027, toda nota com cBenef SP020030 ou SP020390 deixa de ter a regra avaliada. O analista recebe só "Sem vigência carregada... A regra não foi avaliada". Hoje é 03/12/2026, faltam 28 dias.
- Correção: carregar a edição 2027 ou abrir a janela (`fim: null`) com aviso de revalidação. Adicionar teste que falhe quando faltarem menos de 30 dias para o `fim`.
- Variante: validators.py:9-10 fixa INICIO_CBENEF_SP e FIM_SEM_C_BENEF no código, sem fonte nem vigência na constante (a fonte só aparece em regras.py:35).

### 2. [ALTO] Tolerâncias configuráveis não chegam a todas as regras
- reviewer.py:116 recebe `tolerancias`, mas reviewer.py:336, :354 e :379 chamam `conferir_pmpf`, `conferir_base_mva` e `conferir_fcp` sem ela.
- Valores fixos de R$ 0,01 em fcp.py:43 e icms.py:157. cesta.py:79 chama `conferir_carga(item)` com PADRAO, ignorando `carga_pontos_pct`. cesta.py:110/119 usam `0.01` fixo.
- Impacto: o parecer registra "Tolerância personalizada" (tolerancias.py:211, reviewer.py:180), mas FCP, base por MVA, PMPF, art. 39 e cesta continuam no padrão. A premissa gravada é falsa para essas regras.
- Correção: propagar `Tolerancias` a todos os conferidores e listar no snapshot quais regras a usam.

### 3. [ALTO] Comparação de carga inconsistente entre cesta e art. 39
- cesta.py:110 e :114 usam `abs(carga-7) <= 0.01` e `abs(carga-12) <= 0.01`. cesta.py:153 usa `carga.quantize(0.01) == 12`. cesta.py:119 usa `<= 0.01`.
- `carga_xml` (cesta.py:70) devolve Decimal sem arredondamento. Uma carga de 12,0149 "coincide" no art. 3º e "difere" no art. 39, e o inverso vale perto de 12,005.
- Impacto: o mesmo item recebe conclusões opostas sobre o benefício, o que confunde a decisão em "Alertas pendentes".
- Correção: uma função única `carga_coincide(carga, alvo, tol)`, com a tolerância vinda de `Tolerancias`. Testar nas bordas 11,995, 12,005 e 12,0149.

### 4. [MÉDIO-ALTO] Documentação das regras contradiz o código (IPI na base e fonte da RSF)
- regras.py:49-51 (BASE_ICMS) diz "Não considera IPI nem desoneração" e regras.py:52-54 (CARGA_EFETIVA) diz "base integral sem IPI". icms.py:51-64 e :176-190 somam vIPI quando indFinal=1.
- O texto exibido ao analista e enviado à IA descreve o oposto do que o motor faz.
- ALIQUOTA_INTERESTADUAL (regras.py:55-58 e icms.py:216-217) cita a RSF 22/1989 e a RSF 13/2012 com um único link (RSF13-2012). Falta fonte para a RSF 22/1989 e vigência explícita ("RSF 22/1989 e RSF 13/2012" não é uma janela).
- Correção: reescrever `limites`. Acrescentar teste que compare as chaves de `Regra.limites` com o comportamento documentado, ou ao menos revisão obrigatória quando icms.py mudar.

### 5. [MÉDIO-ALTO] Alíquota interestadual com recorte estreito e lacuna de teste
- icms.py:221-237. Ignora finNFe e o tipo de CFOP: um 6.2xx de devolução ou um 6.9xx de remessa é tratado como venda. Usa igualdade exata (`declarada == esperada`), sem tolerância.
- As origens 3 e 8 recebem 4% sem a FCI. A origem 5 (CI até 40%) e as origens 3, 5 e 7 não têm teste: test_totais_interestadual.py:47-50 cobre só as origens 0, 1, 2, 6 e 8. [verificado por leitura da parametrização]
- Impacto: falso positivo ou falso negativo em devolução e remessa. O analista pode lançar com alíquota errada ou perder tempo investigando.
- Correção: restringir ao CFOP de venda (6101, 6102, 6107 etc., com lista documentada) e a finNFe=1. Cobrir as origens 3, 5 e 7 e a devolução.

### 6. [MÉDIO] Validadores "puros" que mutam argumentos ou levantam exceção
- validators.py:174 e :191-192 (`alertas_cest`) gravam em `dados`. AGENTS.md exige validadores puros que retornam listas de mensagens. reviewer.py:340-380 também muta `t.dados`; ali é orquestração, então é menos grave.
- validators.py:40: `validar_crt(Regime.A_CONFIRMAR, "3")` levanta `KeyError`. [verificado] reviewer.py:98 protege, mas outro chamador (painel, testes) pode não proteger.
- Impacto: efeito colateral oculto e queda do painel com a exceção.
- Correção: `alertas_cest` retorna `(mensagens, evidencias)`. `CRT_POR_REGIME.get(regime, frozenset())` ou mensagem "regime a confirmar".

### 7. [MÉDIO] CST 51: toda nota sem diferimento declarado gera alerta de "inconclusivo"
- parser.py:65-67 cria o dict com as quatro chaves (valor None) sempre que `CST == "51"`. reviewer.py:369 testa `if item.diferimento`, e o dict nunca é vazio.
- A fixture tests/fixtures/xml_sinteticos/cst_51.xml tem `{'vICMSOp': None, 'pDif': None, 'vICMSDif': None, 'vICMS': '18.00'}`. [verificado] Esse caso dispara "Diferimento do ICMS inconclusivo".
- diferimento.py:21 compara `devido == esperado_icms` por igualdade exata, enquanto o diferido usa ±0,01. diferimento.py:12 exige duas casas decimais, e icms.py aceita 1 ou 2. reviewer.py:373 transforma formato inválido em ERRO, não em alerta.
- test_diferimento.py cobre só pDif=50 com vICMSOp. Falta diferimento total (pDif=100, vICMS ausente ou zero), CST 51 sem diferimento e tolerância de centavo no vICMS.
- Correção: só avaliar quando ao menos um campo de diferimento aparecer no XML, ou rotular "diferimento não declarado". Aplicar a mesma tolerância aos dois campos.

### 8. [MÉDIO] CFOP de ST definido em dois módulos com conteúdos diferentes
- validators.py:19-20: `CFOP_ST` inclui 5402/6402, tem TODO aberto e não tem fonte. integridade.py:19-21 define SUBSTITUIDO/SUBSTITUTO/SEM_ST sem 5402/6402.
- `indica_st` (validators.py:157-160, usada em modo real) usa a primeira lista. `alertas_cfop_cst` usa a segunda. O 5402 conta como ST para exigir CEST e não gera conferência de CST.
- Impacto: alerta de CEST em itens que o outro módulo não trata como ST, e conclusões inconsistentes sobre a ST.
- Correção: um único módulo `cfop.py` com tabela, fonte (Ajuste SINIEF/CONFAZ) e vigência. Testes por CFOP × CST/CSOSN.

### 9. [MÉDIO] Classificação de mensagens por regex frágil, com padrão morto
- regras.py:126 (`CEST_SEM_CANDIDATOS_LOCAL`, "Nenhum candidato CEST localizado") não tem emissor no código. [verificado por grep] A mensagem real (validators.py:194) cai em `CEST_AUSENTE_ST`, que se confunde com o caso com candidatos.
- regras.py:132-160 depende do texto da mensagem. Reescrever uma frase muda o código estável ou cai em `NAO_CLASSIFICADO`/ESCOPO. test_codigos_estaveis.py só prova que há código para as fixtures, não que o código esteja certo.
- Impacto: decisões memorizadas e gabaritos ficam atrelados a texto. Uma mudança de redação invalida decisões salvas sem aviso.
- Correção: os validadores retornam `(codigo, mensagem)` ou um dataclass. O regex vira legado. Teste que garanta que todo `_p(...)` tem pelo menos uma amostra que o ativa.

### 10. [MÉDIO] CLI e API usam modo demonstração como padrão
- reviewer.py:69 (`demonstracao=True`) e main.py:90 (`demonstracao=not args.real`). No modo demonstração (reviewer.py:113-117, :150, :153) não há conferência de chave, CNPJ, totais nem aritmética do ICMS, e o parecer é simulado.
- main.py:93 grava `modo_analise: "demonstracao"`, mas o `status` continua "revisada".
- Impacto: rodar `python main.py --xml nota.xml` sem `--real` produz uma revisão que parece completa e passa por tudo.
- Correção: inverter o padrão (`--demo` para o modo demonstrativo) ou emitir um aviso de cobertura de destaque.

### 11. [MÉDIO] Testes que não provam o que dizem
- test_nfes_reais_anonimizadas.py:48: `main(...) != 0 or ...["status"] == "erro"` aceita dois comportamentos distintos e nunca falha de forma útil.
- test_golden.py (snapshot regravável por tools/atualizar_golden.py) prova estabilidade, não correção fiscal. Um erro legal gravado no retrato passa.
- test_gabaritos.py: o gabarito deriva de exemplo.xml e a verificação é circular. `len(criterios) > 3` é arbitrário.
- test_desempenho.py:~25 mede tempo de relógio (15 s), o que é sujeito a flakiness em CI.
- test_icms.py (`test_icms_proprio_desde_xml`) parametriza CST 00/10/20/70, mas só afirma o caso divergente 12,00 × 12,03. Não há o caso verificado nos CST 10/70.
- Correção: testes de propriedade e de borda com valores calculados à mão. Separar "snapshot" de "regra".

### 12. [BAIXO-MÉDIO] Lacunas de cenários fiscais sem teste
Verificado por grep nos testes:
- CST 90 e CSOSN 900: conferir_icms ignora o CST 90 (test_icms.py:43 só afirma "fora do recorte").
- Arredondamento no empate (`ROUND_HALF_UP`) só em um caso (test_icms.py: "0.25"→"0.05"); nenhum em MVA, FCP ou diferimento.
- Valores negativos aceitos: `_dec` (icms.py:43) usa `-?`. conferir_icms_st aceita vBCST negativo e dá "divergente" em vez de inconclusivo. [verificado]
- vDesc e vICMSDeson em CST 20/70 com benefício; origens 3, 5 e 7; devolução e remessa interestadual.
- Fronteira de emissão por fuso: parser.py:180 usa `datetime.fromisoformat(...).date()` (data local do dhEmi). Não há teste com dhEmi em T23:30 e T00:30 em 05/04, 06/04 e 01/07/2026.
- Pontos já cobertos (não são lacuna): 2026-04-05/06 e 2026-07-01 em test_revisor.py:108-120; vigência de 2027 em test_vigencias.py.

## Observações gerais
- Pontos fortes: aritmética em Decimal, `ROUND_HALF_UP` explícito, parser sem DTD, limite de 5 MiB no painel (painel.py:45), `Tolerancias` com `__post_init__`, e fontes/pendências por regra em `Regra`.
- Não encontrei `float` nos módulos de cálculo (grep em icms, fcp, diferimento, integridade, cesta, pmpf, ibscbs).
- Não verifiquei: SQL em historico.py/painel.py (fora do recorte pedido), conteúdo legal de mapa-art39.json e tabelas CEST, fórmula do FCP-ST (fcp.py:41-43 desconta vFCP; não confirmei no MOC).
