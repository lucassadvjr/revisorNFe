# Revisor fiscal de NF-e para SP, MG e GO

Revisa NF-e modelo 55 destinada a empresa em SP. Para destinatários em MG, oferece conferência documental parcial de operações internas e compras de SP para MG; Para destinatários em GO, a conferência documental parcial cobre operações internas e compras de SP para GO (cBenef GO, vICMSDeson, aviso de PROTEGE, alíquota interna GO e adicional de 2 p.p. em recorte de produtos, e alíquota interestadual SP→GO de 7%). Nenhuma das duas equivale a uma revisão fiscal estadual completa. O painel e o CLI compartilham o motor. O painel acrescenta histórico, conferência manual, consultas cadastrais e parecer por IA.


## Início rápido

1. Instale Python 3.11 ou superior e, na pasta do projeto, rode `python -m pip install -r requirements.txt` (só o pytest; o painel usa a biblioteca padrão).
2. Abra o painel com **Iniciar-Revisor.cmd** (ou `python painel.py`) e acesse http://127.0.0.1:8771.
3. Selecione o XML, informe o regime da loja e a finalidade da compra e clique em **Revisar NF-e**.
4. Leia a conclusão, decida os **Alertas pendentes**, confira a **Entrada no Bluesoft** e, se precisar, a **Memória de cálculo**.

Ao abrir um banco gravado por uma versão anterior, o painel cria antes uma cópia verificada ao lado dele (`piloto-antes-esquema2-AAAAMMDD-HHMMSS.sqlite3`) e só então atualiza as tabelas. Para uma cópia manual a qualquer momento: `python -m revisor_fiscal.backup piloto.sqlite3 copia.sqlite3`.

Para conferir a instalação: `pytest -q` e `python main.py --real --xml exemplo.xml`. A cada push, o GitHub Actions roda os testes em Linux e Windows com Python 3.11 e 3.13.

## Instalação e execução

Requer Python 3.11 ou superior. O CLI usa a biblioteca padrão. A instalação abaixo adiciona o pytest.

### Painel local

Execute `python painel.py` e abra [http://127.0.0.1:8771](http://127.0.0.1:8771). Selecione um arquivo ou cole o conteúdo em **Ou cole o conteúdo do XML**. O limite é de 5 MiB. Informe os regimes e clique em **Revisar NF-e**, ou use **Testar com XML de exemplo**. O painel mostra os itens e permite baixar o JSON da revisão. O XML enviado é analisado em memória pelo servidor local. Para usar outra porta, execute `python painel.py --porta 8772`. Encerre com Ctrl+C.

Quando o XML declara pauta ou preço tabelado para o ICMS-ST (`modBCST` 5 ou 0), a tabela mostra a base declarada e a data da emissão. No modo real, o recorte inicial de PMPF cobre os itens 1.43 e 1.44 da Tabela 1 do Anexo I da Portaria SRE 27/2026, com emissões entre 01/07 e 31/12/2026. A comparação exige saída interna normal, CFOP 5401 ou 5403, NCM e CEST correspondentes, identificação exata da apresentação após normalização do texto e quantidades comercial e tributável coerentes. A diferença é calculada como base XML menos preço por pack vezes packs declarados, com tolerância local de R$ 0,01. [Portaria SRE 27/2026](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-27-de-2026.aspx)

A conferência de PMPF fica inconclusiva com valor da operação a partir de 90% da referência do item (art. 2º, III), com MVA, redução, descontos ou encargos declarados ou quando a identificação é insuficiente. Outros produtos continuam com pesquisa por NCM e CEST na legislação paulista. O resultado guarda a referência e os operandos no JSON e no histórico. Confirme a incidência, a apresentação do produto e as exceções do art. 2º antes de decidir. A pesquisa externa é aberta pelo usuário.

Na tabela do painel, busque por descrição sem precisar digitar os acentos, ou informe um código fiscal. Os links de item nas divergências e nos alertas levam à linha correspondente. Se a busca esconder essa linha, o painel limpa o filtro ao navegar.

### Organização do projeto

| Componente | Responsabilidade |
|---|---|
| `main.py`, `painel.py`, `web/` | CLI, servidor HTTP local e interface do navegador (`web/js/`: scripts por área, carregados em ordem) |
| `revisor_fiscal/models.py`, `parser.py` | Modelo da nota e leitura do XML |
| `reviewer.py`, `validators.py`, `icms.py`, `cesta.py`, `fichas.py` no pacote | Orquestração, regras por item e declarações de composição |
| `cbenef.py`, `cest.py`, `base_legal.py` no pacote | Catálogos e consulta de fundamentos |
| `historico.py`, `similaridade.py`, `embeddings.py`, `llm_analyzer.py` no pacote | Persistência, recuperação de casos e geração de parecer |
| `tests/` | Testes de regras, leitura de documentos e integração |

### Linha de comando e testes

Use `python main.py --real --xml exemplo.xml` para executar o motor com os catálogos do painel. O emitente vem do CRT e o destinatário fica a confirmar quando omitido. O JSON identifica o modo de análise. O modo real do CLI funciona também sem conexão e deixa o parecer de IA para o painel. Sem `--real`, o CLI mantém a demonstração.

Para um piloto com XML real, inicie o painel com `python painel.py --banco piloto.sqlite3 --base-legal-json exemplo-base-legal.json`. Se houver catálogos preparados para as datas do piloto, acrescente `--cbenef-json caminho.json`. Selecione o XML modelo 55, informe os regimes efetivos e compare as pendências com a legislação e com a tabela correspondente. Os catálogos incluídos têm cobertura parcial.

### Conferência documental da alíquota interna de GO

Para vendas internas GO→GO de 01/01/2026 a 18/12/2026, emitente CRT 3,
origem 0, CST 00 (CFOP 5101/5102) ou próprio ICMS do CST 10 (CFOP 5401/5403),
sem redução, desoneração, diferimento ou cBenef declarado, o motor compara
NCM e descrição com um recorte de mercadorias de 12%, 19% e 25%.
Carcaças bovinas e suínas identificadas pelos códigos de carcaça/meia-carcaça
e espécie coerente, além dos itens de higiene/limpeza do art. 27, II, h
(incluindo papel higiênico), têm referência nominal de 12%, sem adicional.
Cachaça/aguardente de cana identificada no NCM 2208.40.00 tem referência de
25% + 2 p.p. Sem dispensar o exame de benefícios próprios do fornecedor.
Aos produtos
identificados no Anexo XIV soma 2 pontos percentuais. Não usa a alíquota
geral de 19% para concluir sobre mercadoria não identificada. A ausência
do grupo de FCP próprio não é erro por si só: o Decreto 9.290/2018 autoriza
incluir o adicional no pICMS e vICMS. Quando declarado à parte, compara
pICMS e pFCP separadamente, com o FCP aritmeticamente coerente na mesma base.
Não compara a alíquota da ST nem seu FCP. O alerta é indício, não uma
irregularidade comprovada. Confirme classificação, benefícios e regimes especiais.

Fontes oficiais (consulta 18/12/2026): [CTE art. 27](https://appasp.economia.go.gov.br/Legislacao/arquivos/Cte/CTE.htm),
[RCTE art. 20](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/RCTE.htm),
[Anexo I](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_01_Aliquota_de_25.htm),
[Anexo XIV](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_14_MERCADORIAS_SUJEITAS_AO_ADICIONAL_DE_2_POR_CENTO_OPERACOES_INTERNAS.htm),
[Decreto 9.290/2018](https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_09290.htm)
e [ADI 7371](https://portal.stf.jus.br/processos/listarProcessos.asp?classe=ADI&numeroProcesso=7371).
Demais mercadorias, períodos, alíquotas e DIFAL de GO aguardam ampliação
e validação; a contribuição por fruição de benefício do Anexo IX é outra regra.

### Conferência documental por PMPF de GO

`pmpf-go.json` contém quatro linhas do Anexo I da
[IN 128/2026-SIF](https://appasp.economia.go.gov.br/Legislacao/arquivos/Superintendencia/SIF/IN/IN_128_2026.htm),
com efeitos de 01/11/2026, consultadas em 18/12/2026. Compara apenas
GO→GO, CRT 3, CST 10, CFOP 5401/5403, modalidade 5, unidade comercial e
tributável UN, quantidades inteiras iguais e GTINs iguais ao código
unitário oficial; exige descrição exata (ignorando caixa, acentos e
espaços), NCM e CEST compatíveis. O cálculo é quantidade × PMPF unitário,
com tolerância de R$ 0,01 e prova presumida. Não usa MVA nem pauta de SP.
Na falta de concordância, não calcula; não demonstra incidência.
Packs, descontos/encargos, outras modalidades e regimes especiais ficam
fora. A [IN 001/2019-SIF, art. 1º](https://appasp.economia.go.gov.br/legislacao/arquivos/superintendencia/sif/in/IN_001_2019.htm)
disciplina PMPF unitário, packs e a prevalência da descrição em caso de
conflito; o recorte não tenta resolver esses conflitos.

### Conferência documental da ST por MVA de GO

O catálogo `mva-st-go.json` conserva cada linha legal com CEST, NCM
(posição/subposição/item sem expansão), descrição, ato, dispositivo, fonte,
data inicial, fim legal (nulo se não fixado), data de consulta e margens
interna/4%/7%/12%. A seleção exige uma única linha compatível na data da
nota, até a data da consulta; catálogo ausente, inválido ou sobreposto
impede o uso das referências e gera aviso de cobertura.

Recorte ativo GO→GO, CRT 3, CST 10, CFOP 5401/5403, revenda a contribuinte,
modBCST 4 e emissão de 21/10/2025 até a consulta em 18/12/2026:

| CEST | NCM | MVA interna de referência | Aplicação |
|---|---|---:|---|
| 20.064.00 | 8212.10.20 / 8212.20.10 | 30% | Aparelhos e lâminas de barbear |
| 09.005.00 | 8539.52.00 | 63,67% | Lâmpadas LED |

É necessário NCM, CEST e descrição coerentes. Compara a margem legal e,
separadamente, recompõe a base usando a MVA declarada e vProd, frete,
seguro, outros e IPI, ao centavo. Exclui redução, descontos, desoneração,
outras modalidades e menção de regime especial. O grau é presumido:
o XML não demonstra ausência de preço tabelado/sugerido, encargos
adicionais nem aplicabilidade integral da norma. Não presume incidência
nem calcula MVA ajustada para outras UFs; as colunas interestaduais
são apenas transcrição da tabela legal.

As duas linhas de sorvetes (23.001.00, MVA 70%) e preparados em máquina
(23.002.00, MVA 328%) foram documentadas, mas **não são comparadas
automaticamente**. O art. 40, § 12, II, prevê a hipótese de MVA quando
a operação própria alcança 80% do preço sugerido; não se deduz
essa condição a partir da declaração de modBCST.

Fontes (consulta 18/12/2026):
[Decreto 10.799/2025, Anexo Único, VIII, IX e XVIII](https://appasp.economia.go.gov.br/legislacao/arquivos/Decretos/D_10799.htm);
[RCTE, Anexo VIII, arts. 39 e 40](https://appasp.economia.go.gov.br/legislacao/arquivos/Rcte/Anexos/ANEXO_08_Substituicao_Tributaria.htm).
Pendente ampliar tabelas e modalidades, obter preço sugerido de sorvetes,
validar pauta do Apêndice I, incidência, acordo e alíquota de ST.

### Tolerâncias aritméticas

As conferências de arredondamento usam limites que podem ser ajustados com `--tolerancias-json arquivo.json` no CLI (`revisor_fiscal/tolerancias.py`). Campos aceitos, todos decimais com ponto ou vírgula: `valor_reais` (ICMS próprio e ICMS-ST, padrão R$ 0,01), `base_relativa_pct` (parcela proporcional à base integral somada ao `valor_reais` na base do ICMS, padrão 0,01%), `totais_reais` (ICMSTot e vNF, padrão R$ 0,01), `produto_reais` (qCom × vUnCom, padrão R$ 0,01) e `carga_pontos_pct` (carga efetiva × nominal, padrão 0,02 ponto percentual). Há tetos de segurança por campo; valor fora do teto, negativo, com expoente ou desconhecido recusa a execução. A revisão registra os limites usados em `tolerancias` (com `personalizada`) e a memória de cálculo mostra o limite de cada conta. São conveniências de triagem, sem alcance legal: valores acima do padrão devem ser validados com o contador. FCP, diferimento, IBS/CBS e PMPF continuam comparando ao centavo.

### Consulta NCM × CEST

Na coluna NCM, clique em **Pesquisar base legal** para abrir uma busca no Google restrita aos domínios da legislação paulista e do CONFAZ. A consulta inclui NCM e, quando disponível, CEST, com e sem pontuação. Confira a descrição e a vigência do dispositivo em relação à emissão da nota. A abertura da busca é manual.

O painel usa `cest-confaz.json`, um snapshot local com 1.475 registros numéricos dos Anexos II a XXVI do Convênio ICMS 142/18. A revisão consulta somente esse arquivo e não acessa a rede. O hash SHA-256 do conteúdo normalizado e a data conhecida da consulta ficam no JSON da revisão. O snapshot de 29/11/2026 registra o hash da fonte e 123 linhas fora da extração. Algumas referências têm anexo não identificado. Para atualizar, execute `python -m revisor_fiscal.atualizar_cest`. O comando baixa a página oficial, registra o hash do HTML e informa as linhas normalizadas e não extraídas. A validade padrão é de 90 dias e pode ser alterada com `--validade-cest-dias` no painel ou no CLI real. Snapshot ausente, sem data, fora da validade ou com lacunas de extração gera alerta. Cada registro guarda `vigencia_inicio` e `vigencia_fim` quando a fonte os fornecer; a página consolidada consultada não os expõe em formato estruturado, então ficam nulos e a quantidade é mostrada no alerta do snapshot. A tabela informa anexo e item quando disponíveis. Confira descrição, segmento e redação aplicável à data da nota. A incidência de ST segue para conferência. [Convênio ICMS 142/18](https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18)

### Observações do rodapé da nota

O revisor lê os textos livres do grupo Z da NF-e: informações complementares (`infCpl`), informações ao fisco (`infAdFisco`) e os campos `obsCont` e `obsFisco`. Neles o emitente costuma declarar o embasamento do faturamento. O módulo `revisor_fiscal/observacoes.py` reconhece essas declarações e confronta cada uma com os campos do XML:

| Declaração no texto | Campo conferido no XML |
|---|---|
| ICMS retido ou recolhido por substituição tributária (ou "não sujeito à ST") | CST 10/30/60/70, CSOSN 201/202/203/500, vICMSST ou vICMSSTRet |
| Optante (ou não optante) pelo Simples Nacional, ME ou EPP | CRT |
| Crédito de ICMS do Simples "no valor de R$ … alíquota de …%" | Soma de vCredICMSSN e pCredSN dos itens |
| Isenção, suspensão, diferimento, redução da base de cálculo | CST/CSOSN do ICMS (ou pRedBC), CST do IPI ou do PIS/COFINS conforme o tributo citado mais perto |
| Alíquota zero e incidência monofásica | CST do PIS/COFINS (ou do IPI, se citado) |
| Chave de NF-e citada | refNFe |
| Pedido de compra citado | xPed dos itens |

Cada declaração recebe um estado: **confirmado**, **divergente**, **a verificar** ou **informado**. Uma divergência vira alerta com o código `OBSERVACAO_DIVERGE`, classificado como indício. Chave fora de refNFe vira alerta `OBSERVACAO_CHAVE`, e pedido diferente do xPed vira `OBSERVACAO_PEDIDO`. O painel mostra a seção **Observações da nota** na conclusão, com o trecho de cada declaração e o texto integral. O JSON traz a conferência em `observacoes_nota`, e os atos citados no `infAdFisco` entram também em `referencias_declaradas`.

A regra é simplificada. O reconhecimento usa expressões usuais, e redação fora do padrão passa sem ser lida. A declaração vale para a nota inteira: basta um item compatível para confirmar. A negação só é tratada para ST e Simples, e o mérito do dispositivo citado não é avaliado. Leia o texto integral antes de decidir. Trabalho pendente: validar as expressões e os códigos esperados com o contador e ampliar para DIFAL, FCP e imunidade. Fontes: [MOC 7.0, Anexo I, grupo Z](https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf) e [LC 123/2006, art. 23](https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm).

### ICMS-ST sem retenção, acordos entre UFs e NF complementar

Item com CEST recebido de outra UF sem ICMS-ST retido é classificado pela tabela local `acordos-st-sp.json` (`revisor_fiscal/acordos_st.py`):

- **Com acordo** (convênio ou protocolo vigente com SP para o segmento ou CEST): a retenção cabia ao fornecedor. O alerta `ST_ENTRADA_RETENCAO_OMITIDA`, classificado como indício, pede a NF complementar com o ICMS-ST (a carta de correção não corrige valor de imposto) e avisa que a loja pode responder pelo imposto enquanto ela não vier.
- **Sem acordo** (UF listada em `ufs_mapeadas`, sem linha para o item): se a mercadoria estiver na ST em SP, o recolhimento cabe à loja na entrada (RICMS/SP, art. 426-A). O alerta continua `ST_ENTRADA_SEM_RETENCAO`.
- **Não mapeado**: a tabela não cobre a UF; o alerta explica as duas hipóteses.

Numa nota com acordo para alguns itens e não para outros, cada item recebe a sua leitura. A tabela é entregue **vazia**: preencha com o contador cada acordo (`ato`, `ufs`, `segmentos` de dois dígitos ou `cest`, `inicio`, `fim`, `fonte` https) e a lista `ufs_mapeadas`, e registre `consultado_em`. Os atos citados não foram conferidos nesta implementação.

O prazo do recolhimento na entrada também vem da tabela (`prazos.entrada_426a`: `dia_mes_seguinte` e `fonte`). Configurado, a orientação de entrada mostra o vencimento; sem ele, avisa que o prazo não está configurado. Nenhum prazo é presumido.

**NF complementar (finNFe 2).** O painel busca no histórico a revisão das NF-e referenciadas (refNFe) e confere o emitente e o ICMS-ST complementado contra a ST a menor apurada na original (diferenças negativas da conferência do ICMS-ST e ST estimada na entrada para itens sem retenção), com tolerância de R$ 0,01 por item. Códigos: `COMPLEMENTAR_SEM_REFERENCIA`, `COMPLEMENTAR_EMITENTE`, `COMPLEMENTAR_ST_DIVERGE` e `COMPLEMENTAR_ST_SEM_BASE`. Sem a original no histórico, a conta não é refeita. Multa e juros não aparecem no XML e não são conferidos. O resultado fica em `complementar_st` no JSON.

### Parecer com Gemini

Provedores externos vêm desativados. No painel, marque **Autorizo o envio de contexto fiscal ao provedor selecionado nesta execução** ao aplicar a configuração. Credenciais no ambiente, no `.env` ou no perfil Windows ficam disponíveis para autenticação. A ativação no terminal exige `--autorizar-ia-externa` com o nome do provedor. Uma reserva entre Gemini e FreeLLMAPI exige também `--reserva-ia-externa` com o segundo provedor. Aplicar uma configuração pelo painel substitui a configuração anterior, incluindo a reserva.

Com a IA externa ativa, o contexto de parecer, sugestões e pesquisa pode incluir descrições, valores, instruções livres e os trechos reconhecidos nas observações do rodapé (não o texto integral). O transporte suprime padrões reconhecíveis de CPF, CNPJ, chave de NF-e e e-mail. Evite nomes, endereços e outros dados pessoais em campos livres, pois essa supressão tem alcance limitado. O fluxo determinístico continua disponível sem IA externa.

Ao enviar um XML pelo formulário, o painel roda a revisão real. Por padrão, usa o catálogo cBenef da SEFAZ-SP, edição 20260901, com 315 códigos convertidos da planilha oficial, e a referência inicial à Portaria SRE 70/2025. A versão do catálogo cobre notas a partir de setembro de 2026 neste projeto. Para datas anteriores, importe a edição correspondente com `--cbenef-json`. A compatibilidade de códigos é uma parte da revisão. O enquadramento do produto e da operação requer conferência. [Tabela oficial cBenef SP](https://portal.fazenda.sp.gov.br/servicos/nfe/Paginas/cBenef.aspx)

No painel, abra **Configuração de IA**, selecione **Google Gemini**, digite a chave no campo **Chave da API Gemini** e clique em **Aplicar configuração**. Deixe o modelo em branco para usar o padrão. A escolha vale para as próximas revisões e fica em memória até encerrar o servidor. Se quiser usar o Ollama, selecione **Ollama local** e informe o nome do modelo e a porta.

Se o parecer falhar por tempo de espera ou limite de chamadas, a revisão real fica salva com o parecer pendente e o motivo da falha. Depois de aguardar a liberação da cota ou trocar de provedor, abra a revisão e clique em **Tentar parecer novamente**. A tentativa reaproveita o contexto salvo e atualiza a mesma revisão. Para aproveitar a base atualizada em uma revisão antiga, reenvie o XML. O botão de XML de exemplo usa dados de demonstração e fica fora do histórico.

Crie uma chave no [Google AI Studio](https://aistudio.google.com/apikey). No PowerShell, use os comandos abaixo. O primeiro solicita a chave com entrada oculta e a disponibiliza somente nesta sessão e nos processos que ela iniciar.

```powershell
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "Chave Gemini" -AsSecureString)).Password
python painel.py --banco piloto.sqlite3 --base-legal-json exemplo-base-legal.json --autorizar-ia-externa gemini
```

Nesse comando, o painel seleciona `gemini-3.5-flash-lite`. Use `--modelo-gemini` para informar outro modelo compatível. Para usar apenas um modelo local, inicie com `--modelo-ollama` e o identificador do modelo. O Gemini recebe o contexto fiscal estruturado, os achados e as referências. O XML bruto fica no servidor que executa o Revisor. A chave vai no cabeçalho HTTPS e fica fora do histórico. Se a API recusar a chamada, atingir seu limite ou devolver uma resposta inválida, o painel preserva a revisão e mostra o motivo.

### Parecer com IA local

Para habilitar embeddings no histórico, acrescente `--modelo-embeddings nome-do-modelo`, usando um modelo de embeddings listado por `ollama list`. A opção funciona com ou sem parecer por IA. O painel envia ao Ollama local somente as descrições dos itens para vetorização e grava os vetores por modelo no SQLite. A busca compara candidatos com os mesmos filtros fiscais. Para itens sem candidatos vetorizados no mesmo modelo, ou se o serviço falhar, usa o índice lexical. As revisões já salvas mantêm seus índices existentes. Para obter vetores semânticos para um XML antigo, faça uma nova revisão com o modelo habilitado.

Os limiares iniciais de cosseno são 0,65 para embeddings e 0,35 na busca lexical. Cada candidato usa embeddings do mesmo modelo e dimensão quando disponíveis, ou comparação lexical. Essa opção indexa casos do histórico. A busca de referências legais continua pelos filtros estruturados de vigência, UF, NCM e CFOP.

Com um modelo de texto instalado no Ollama, use o modo local. No PowerShell, inicie o servidor com `$env:OLLAMA_NO_CLOUD = "1"` e depois `ollama serve`. Se o Ollama já estiver em execução, reinicie o servidor com essa configuração. Consulte os modelos com `ollama list`. [Configuração local do Ollama](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

Em outro terminal, execute o comando abaixo, ajustando o nome conforme o modelo instalado.

```powershell
python painel.py --banco piloto.sqlite3 --base-legal-json exemplo-base-legal.json --modelo-ollama qwen3.5:4b
```

O painel encaminha ao Ollama em loopback os códigos fiscais, os achados e as referências recuperadas. A solicitação inclui as descrições dos produtos. O XML bruto permanece local. O histórico registra o texto, a origem do parecer, o modelo e os identificadores de fontes aceitos. As referências citadas devem constar da base recuperada, e a interpretação e a aplicabilidade exigem conferência. Se o serviço estiver indisponível ou devolver um parecer incompleto ou inválido, o painel preserva o parecer simulado e exibe o motivo.

O piloto registra a revisão no SQLite e indexa descrições por item. A busca exige mesmo modo de análise, UF do emitente, regimes e CFOP, e exclui o mesmo hash do XML. Seleciona até 100 candidatos, priorizando NCM idêntico e depois os mais recentes. Para códigos distintos com os mesmos seis primeiros dígitos, exige cosseno mínimo de 0,80. Exibe até três casos por item, priorizando NCM exato. O parecer recebe as referências às revisões e as decisões de conferência por alerta do item anterior. Registros sem modo identificado ficam fora da recuperação. Os limites são heurísticas iniciais. Casos anteriores precisam ser reavaliados para a operação e a data atuais.

Para povoar a base legal local, inicie com `python painel.py --base-legal-json exemplo-base-legal.json`. O exemplo contém a Portaria SRE 70/2025 (aplicação a partir de 06/04/2026), os arts. 3º e 39 do Anexo II do RICMS/SP (vinculados pelo campo opcional `cbenef` aos itens que declaram SP020030 ou SP020390, na janela de vigencias.json) e o Convênio ICMS 142/18 (`uf_emitente: "*"` e `uf_destinatario: "*"`, norma nacional). Use códigos distintos por edição do dispositivo. A reimportação atualiza o registro com o mesmo código. Opcionalmente, informe NCM ou CFOP para limitar a recuperação a itens correspondentes. O campo regra vincula uma referência ao identificador em regras.py. Para dispensar uma consulta específica, associe a regra ao NCM ou ao cBenef correspondente. Cadastros anteriores com cBenef continuam servindo à pesquisa desse código. `uf_destinatario` define a UF cuja legislação se aplica; quando omitida, mantém o escopo legado de destino SP. Use `"*"` explicitamente para norma nacional. Para cadastrar regra de MG aplicável também a compras de outras UFs, use `uf_emitente: "*"` e `uf_destinatario: "MG"`. O painel filtra referências por emitente, destinatário, data e item. Os resultados indicam dispositivos candidatos à conferência e são registrados no histórico junto da revisão. A consulta usa filtros exatos em SQLite.

O painel salva cada revisão concluída por envio de XML em `historico.sqlite3`, com data de emissão, UF do emitente, itens, achados, parecer e referência ao catálogo usado quando disponível. O **Histórico de revisões** lista as 50 mais recentes e permite reabrir o resultado original. O banco guarda os dados extraídos da revisão. O XML bruto, o botão de exemplo e as notas ignoradas ficam fora do histórico. Use `python painel.py --banco caminho.sqlite3` para escolher outro banco.

Para usar um catálogo de cBenef versionado, acrescente `--cbenef-json arquivo.json` ao comando do painel ou do terminal. O [exemplo-cbenef.json](exemplo-cbenef.json) demonstra o formato com um código da tabela de SP. Faça a transcrição das linhas da edição oficial para `codigos`, preservando o CST com dois dígitos, o indicador do Simples e o dispositivo. Mantenha os intervalos de aplicação inclusivos, sem sobreposição, com `fim: null` para um intervalo em aberto. As datas são definidas por quem prepara o catálogo a partir dos atos aplicáveis. A versão publicada e a data de início são campos independentes.

Se nenhuma edição importada cobrir a data de emissão, o painel indica a lacuna. As checagens gerais continuam e os códigos ficam sem confronto com uma edição. O exemplo é um recorte para demonstrar a importação. A tabela completa pode ser obtida no [portal da SEFAZ-SP](https://portal.fazenda.sp.gov.br/servicos/nfe/Paginas/cBenef.aspx).

O teste `tests/test_golden.py` compara o comportamento do motor nas fixtures (códigos por item, coberturas, cargas e CFOP de entrada) com `tests/golden/fixtures.json`. Se a mudança for intencional, regrave com `python tools/atualizar_golden.py` e revise o diff.

```powershell
python -m pip install -r requirements.txt
pytest -v
python main.py --xml exemplo.xml --regime-emitente lucro_presumido --regime-destinatario simples_nacional
```

Regimes aceitos: `simples_nacional`, `lucro_presumido`, `lucro_real` e `mei`. O exemplo fictício aponta falta de cBenef e de CEST no item 2. O código de saída é `0` para uma análise concluída ou nota ignorada e `2` para falha de leitura ou configuração. Para integrações, use `status`, `erros` e `alertas` do JSON. Os limites da própria revisão (janelas do recorte, snapshot CEST, catálogos fora de cobertura) ficam em `avisos_cobertura` e não exigem decisão; os `achados` correspondentes têm severidade `cobertura`. No modo real, `--finalidade revenda|uso_consumo|industrializacao|ativo` acrescenta `orientacao_entrada`. O campo `achados` acrescenta a rastreabilidade de cada mensagem: `codigo`, `regra`, `item`, `severidade`, `mensagem`, `fonte` e `vigencia`. Revisões antigas podem não conter esse campo; consumidores devem tratá-lo como lista vazia.

## Como o parecer é montado

O motor gera evidências, critérios e conclusões para verificações mecânicas (valores do ICMS, base, ICMS-ST, CFOP, grupo ICMS, totais, quantidade/preço, chave, CNPJ e protocolo). Essas conferências não confirmam sozinhas o enquadramento em benefício fiscal; consulte os limites no parecer e em `regras.py`. A IA recebe somente os itens e apontamentos interpretativos ou documentais restantes, como cBenef, art. 39, CEST e respostas do usuário. Os grupos da IA têm até dois itens e podem ser subdivididos. Sem pendências interpretativas, o parecer é gerado localmente sem chamada ao modelo.

## Regras e fontes

- **Escopo de MG.** O Revisor ignora compras destinadas a MG oriundas de outras UFs, exceto SP. Para operações internas em MG e compras de SP para MG, o motor executa as verificações mecânicas comuns e compara a alíquota interestadual geral da rota; na operação interna, há um recorte de 12% para arroz, feijão, fubá, farinha de milho e farinha de mandioca. A comparação exige código de origem 0, CST 00, NCM e descrição compatíveis e CFOP 5101/5102. Nas três rotas de MG/SP, conflitos entre UF, CFOP e idDest informado deixam a comparação de alíquota inconclusiva. Fonte do recorte: [RICMS/MG, Anexo I, Parte 1, subitem 4.2](https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexoi2023_2.html). Para a rota interestadual, fontes: [RSF 22/1989](https://legis.senado.leg.br/norma/586152/publicacao) e [RSF 13/2012](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/congresso/rsf-13-2012.htm). Pendências: ampliar e versionar alíquotas e benefícios por mercadoria/operação; validar origem, exceções da alíquota interestadual e autenticidade da FCI; modelar incidência, responsabilidade e MVA legal de ST, DIFAL, crédito e orientação de entrada conforme a legislação mineira. A ausência da FCI é sinalizada também em SP→MG. Com um provedor configurado, o painel gera parecer documental de MG na mesma fila e preserva as verificações do motor se o provedor falhar. Para MG→MG e SP→MG, a base por MVA declarada é recomposta no recorte de revenda com retenção, sem concluir se o percentual ou a própria incidência de ST são devidos. O [Anexo VII do RICMS/MG](https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexovii2023_1.html) e o CEST, isoladamente, não bastam para concluir incidência de ST. A consulta de base legal aceita fontes por UF de destino, e o exemplo inclui referências mineiras para alíquotas e ST.
- **NCM/CEST.** A amostra de pares cobre apenas o NCM 16010000 e é usada somente na demonstração. A revisão real não usa essa amostra; para validar pares, informe um catálogo do usuário com `--ncm-cest-csv` junto de `--real`. Sem o CSV, o motor real não afirma compatibilidade/incompatibilidade por esse recorte; ainda apresenta as referências do snapshot CEST local e suas limitações. A classificação também depende da descrição oficial da mercadoria. [Convênio ICMS 142/18](https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18)
- **cBenef.** A checagem paulista roda para emitente de SP a partir de 06/04/2026. Usa uma amostra da tabela de 01/09/2026 e indica casos fora de cobertura. No destino SP, ausência e compatibilidade são pontos de conferência; no fluxo SP→MG, somente um código declarado é confrontado com o catálogo, sem confirmar sua aplicação interestadual ou na entrada mineira. Para CSOSN 103 e 400, a ausência vira alerta para confirmar a natureza da operação. A tabela indica aplicabilidade ao Simples de forma geral. A confirmação do direito ao benefício depende do dispositivo e das condições aplicáveis. A amostra também carece de histórico de vigência por código. [Portaria SRE 70/2025](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-70-de-2025.aspx) · [Tabela de cBenef SP](https://portal.fazenda.sp.gov.br/servicos/nfe/Paginas/cBenef.aspx)
- **Regime.** Confere a coerência do CRT com o regime informado e o uso de CST ou CSOSN. Para Simples com CRT 2, espera CST. [NT 2024.001](https://www.nfe.fazenda.gov.br/Portal/exibirArquivo.aspx?conteudo=6luq3tpmg08%3D)
- **Carga efetiva.** Para CST 00 e 20, compara a carga efetiva (vICMS ÷ base integral) com a declarada (pICMS × (1 − pRedBC)). Quando vBC ÷ base integral coincide com o próprio pRedBC, o campo foi preenchido com a base aplicada: o motor emite um único achado `PREDBC_INVERTIDO` (em vez de base e carga divergentes) e usa a carga efetiva nas comparações da cesta (7%) e do art. 39 (12%). Se a carga efetiva do item com SP020030 é 7%, a hipótese alternativa do art. 39 não é aberta. Tolerância de 0,02 p.p. [MOC, Anexo I](https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf)
- **CEST.** Um apontamento por item. O documento fiscal com mercadoria dos Anexos II a XXVI do Convênio ICMS 142/18 deve conter o CEST mesmo sem ST; sem ST e sem candidato no snapshot, não há alerta. Com ST (CFOP 54xx/64xx, CST 10/30/60/70, CSOSN 201/202/203/500 ou valores de ST), a ausência gera `CEST_AUSENTE_ST`.
- **Alíquota interestadual.** Para destino SP e na rota SP→MG, espera 12% (RSF 22/1989) ou 4% para origem 1, 2, 3 ou 8 (RSF 13/2012). Exceções da RSF 13/2012 e a FCI não são verificadas. Item com CEST vindo de outra UF sem ST retido gera ponto de conferência sobre a ST na entrada paulista, sem afirmar que ela é devida.
- **ST.** Confere a presença de CEST em CFOPs selecionados. A revisão de incidência, MVA, bases, valores e protocolos exige regras adicionais.
- **Bluesoft na tela.** "Referências do Bluesoft" importa a lista de figuras, as regras de uma figura e o cadastro de produtos (colando o texto ou escolhendo o arquivo), guarda o ramo da loja e diagnostica o cadastro (NCM suspeito, GTIN inválido ou repetido, CEST que não combina com o NCM), com "Manter: está correto" para registrar o que o fiscal validou. Na entrada, o bloco "No Bluesoft" mostra, por item, produto, figura e regra esperados no ERP e o rascunho de cadastro quando o produto não existe. A página /blueajuda traz tutoriais do Bluesoft.
- **Ferramentas de conferência.** "Ver trecho do XML" no diálogo de conferência (só com o mesmo arquivo da revisão, conferido por SHA-256); "Pesquisar pendências com a IA" nos alertas (ação explícita; as decisões ficam marcadas como da IA); "Tolerâncias das contas" (padrão R$ 0,01; valores maiores aparecem nas premissas do parecer); DANFE de conferência a partir do XML selecionado, para imprimir ou salvar em PDF.
- **Leis de fundamentação.** Em "Parâmetros do parecer", a lista de leis de fundamentação geral (padrão com 12 normas) orienta a IA sobre onde procurar o fundamento; instruções, pesquisa na web, domínios, leis e a opção de a IA decidir pendências ficam num só lugar.
- **Memória do parecer entre revisões.** Com histórico e modo real, o parecer de cada item é guardado com uma assinatura do contexto completo (instruções, regras, provedor, modelo, produto pelo código do fornecedor ou GTIN, destinatário e tudo o que vai à IA). Uma revisão posterior com a mesma assinatura reaproveita o texto, citando a revisão de origem, sem nova chamada; qualquer diferença gera nova chamada (`revisor_fiscal/memoria_parecer.py`).
- **IA decidindo pendências (opcional).** Em "Parâmetros do parecer", a opção "Deixar a IA decidir pendências de enquadramento" (desligada por padrão) permite que a IA registre decisões antes do parecer; elas aparecem com o selo "Decidido pela IA" e podem ser reabertas.
- **Gabarito do contador (taxa de acerto).** `python tools/gabarito.py gerar --xml-dir notas/ --finalidade revenda --regime-destinatario lucro_real --saida gabarito.csv` cria uma planilha (Excel, `;`) com uma linha por item: arquivo, SHA-256 do XML, CFOP do fornecedor, CST, e a sugestão do motor (CFOP de entrada, crédito de ICMS sim/não/confirmar e valor, códigos das pendências). O contador preenche `contador_cfop_entrada`, `contador_credito_icms`, `contador_credito_valor`, `contador_divergencia` e `contador_observacao`. `python tools/gabarito.py avaliar --gabarito gabarito.csv --xml-dir notas/` reexecuta o motor, mede a taxa de acerto por critério e lista as discordâncias; XML alterado depois do gabarito é recusado.
- **Tabela fiscal da loja.** Em "Parâmetros do parecer", importe um CSV (separador `;`) com `tipo;chave;aliquota_interna;carga_efetiva;st;iva_st;vigencia_inicio;vigencia_fim;observacao`, por NCM (vale o prefixo mais longo) ou CEST (tem precedência), e informe a fonte (cadastro do ERP, planilha do contador). Na linha de comando: `--tabela-loja tabela.csv --fonte-tabela-loja "contador"`. Com a tabela, o DIFAL usa a alíquota interna do produto em vez dos 18% presumidos; item de outra UF na ST sem retenção recebe o ICMS-ST na entrada calculado pelo art. 426-A (IA = VA × (1 + IVA-ST ajustado) × alíquota interna − IC, com o IVA-ST ajustado das portarias CAT quando a alíquota interna supera a interestadual) e CFOP 2.403; item fora da ST deixa de receber a orientação do 426-A; compra interna de item na ST sem retenção ganha aviso. O Revisor não valida o conteúdo da tabela contra a lei: cada cálculo cita a fonte, e o SHA-256 da tabela entra nas premissas do parecer. O arquivo `tabela-fiscal-loja.json` fica ao lado do banco, fora do Git.
- **Matriz de cenários.** `python tools/matriz_cenarios.py` passa 307 cenários fictícios pelo motor e pela orientação de entrada: regime do fornecedor (CST 00 a 90 e CSOSN 101 a 900), operação interna ou interestadual, finalidade (revenda, uso e consumo, ativo, industrialização), tipo de NF-e (normal, complementar, ajuste, devolução) e CFOPs especiais. Lacuna é exceção, grupo de ICMS sem cobertura, venda sem CFOP de entrada, devolução sem CFOP de devolução, crédito sem orientação ou CFOP diferente do esperado; `tests/test_matriz_cenarios.py` exige zero lacunas.
- **CFOPs especiais na entrada.** Devolução (x.201, x.202, x.410, x.411, com crédito limitado ao débito da venda), nota complementar (finNFe 2, sem estoque) e de ajuste (finNFe 3), entrega futura (x.116/x.117 e simples faturamento x.922), venda à ordem (x.118, x.120/x.121, remessa x.923), transferência entre estabelecimentos do mesmo titular (x.151, x.152, x.408, x.409, x.552, x.557; sem fato gerador desde 2024, LC 204/2023) e outras saídas do grupo 9 (comodato, bonificação, vasilhame, conserto, demonstração, x.949). Chaves referenciadas (refNFe) aparecem no documento.
- **Situações interestaduais adicionais.** Venda a não contribuinte para a loja (CFOP 6107/6108 ou indIEDest 9) e diferimento (CST 51) em operação interestadual geram alerta; DIFAL não é estimado para item isento ou não tributado na origem; ST retido de outra UF mostra a leitura do pMVAST como MVA original e como ajustada ([(1 + MVA) × (1 − ALQ inter) ÷ (1 − ALQ intra)] − 1).
- **IPI.** Confere vIPI = vBC × pIPI (ou qUnid × vUnid), o grupo contra o CST (IPITrib para 00, 49, 50 e 99; IPINT para 01 a 05 e 51 a 55) e se o CST é de saída na nota do fornecedor; a soma vai contra ICMSTot/vIPI. Alerta `IPI_*`; linha na memória de cálculo. Não confere a alíquota da TIPI nem o cEnq. No comércio, o IPI integra o custo, sem crédito.
- **Crédito do Simples (CSOSN 101, 201 e 900).** Confere vCredICMSSN = pCredSN × base, aceitando vProd ou o valor da operação (vProd + vFrete + vSeg + vOutro − vDesc), e alerta pCredSN acima de 4,79% (maior parcela nominal de ICMS nos Anexos I e II da LC 123/2006). Alertas `CREDITO_SIMPLES_*`; linha na memória de cálculo. Na entrada, crédito cuja conta não fecha deixa de aparecer como "permitido". Não confere a alíquota efetiva da faixa, que depende da receita do fornecedor.
- **ICMS-ST retido anteriormente (CST 60 e CSOSN 500).** Lê vICMSSubstituto e confere vICMSSTRet = vBCSTRet × pST − vICMSSubstituto (com e sem a dedução do vFCPSTRet, porque pST inclui o FCP). Divergência gera `ST_RETIDO_DIVERGE`; campo ausente deixa a conta "sem dados", sem bloquear a conclusão. Esses valores sustentam o ressarcimento e o complemento do ICMS-ST no varejo paulista (Portaria CAT 42/2018).
- **ICMS-ST do Simples (CSOSN 201, 202 e 203).** Sem presumir a regra de dedução, confere que o imposto próprio implícito (vBCST × pICMSST − vICMSST) não é negativo nem passa do imposto da operação à alíquota do ST. Fora disso, alerta `ST_SIMPLES_LIMITE`, que vai à pesquisa do Gemini com a pergunta sobre a dedução do optante substituto.
- **ICMS-ST e modalidade.** O ST devido é max(0, vBCST × pICMSST − ICMS próprio), com presumido, próprio e resultado bruto na memória: bruto negativo com ST zero não é divergência. Em bebidas SP→SP (NCM 2202.10.00/2203.00.00, CFOP 5401/5403) com modBCST 0 ou 5 sem linha na tabela local, operação (vProd + vOutro + IPI + frete + seguro) igual ou acima de 90% da base ST declarada gera `ST_MODALIDADE_INDICIO` para conferir o IVA-ST (Portaria SRE 27/2026, art. 2º, III). A base declarada não comprova o preço oficial. modBCST fora de 0 a 6 gera `MODBCST_INVALIDO`. O JSON traz `consolidacao`: achados agrupados por causa raiz e classe, sem marcar irregularidade comprovada automaticamente.
- **ICMS desonerado (limites).** Sem recalcular vICMSDeson (a fórmula varia por UF e benefício), confere o que vale para qualquer metodologia: desoneração só nos CST 20, 30, 40, 41, 50, 70 e 90; vICMSDeson e motDesICMS juntos; motDesICMS da tabela do leiaute; indDeduzDeson 0 ou 1; vICMSDeson entre zero e o valor da operação. ICMSTot/vICMSDeson é somado contra os itens. Fora disso, alerta `DESONERACAO_LIMITE`, que vai à pesquisa do Gemini com a pergunta sobre a regra da UF para o motivo informado. [MOC, Anexo I](https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf)
- **Fatura, duplicatas e pagamento.** Lê os grupos Y (cobr) e YA (pag) e confere vOrig − vDesc = vLiq, soma das duplicatas contra vLiq e contra o vNF, vencimento anterior à emissão e vPag − vTroco = vNF (tPag 90, sem pagamento, fica fora). Alertas da nota `FATURA_*`, `DUPLICATA*` e `PAGAMENTO_*`. Não confronta pedido de compra nem boleto.
- **Notas interestaduais (outra UF → SP).** Além da alíquota interestadual (12%, ou 4% para origens 1, 2, 3 e 8), o motor alerta item de origem 3, 5 ou 8 sem número da FCI (`FCI_AUSENTE`, Ajuste SINIEF 19/2012). Na entrada: uso e consumo ou ativo recebem a estimativa do DIFAL com base dupla (RICMS/SP, art. 117; (V − ICMS de origem) ÷ (1 − alíquota interna) × alíquota interna − ICMS de origem), e revenda de item com CEST sem ST retido recebe os operandos do art. 426-A (VA e IC, CFOP 2.403, GARE 063-2) para o cálculo com o IVA-ST do produto. A alíquota interna é presumida em 18% e precisa ser confirmada; dispensas do art. 426-A e benefícios da origem sem convênio (art. 426-C) ficam para o contador. A planilha CSV traz IPI, DIFAL e VA/IC.
- **Conclusões sugeridas pela IA (até 3).** Em "Alertas pendentes", cada grupo tem o botão "Sugerir conclusões (IA)". O painel envia à IA configurada (FreeLLMAPI, Gemini ou Ollama, com a reserva) o alerta, os itens afetados, o contexto da nota, as decisões já registradas, as instruções do revisor e as opções predefinidas de fundamento (`POST /api/cenarios`, módulo `revisor_fiscal/cenarios.py`). A resposta traz de 1 a 3 cenários mutuamente excludentes: premissa, decisão (correto, divergente ou pendente), fundamento escolhido entre as opções da tela, conclusão, efeito na entrada, dado que confirma e sustentação (evidência no XML, declaração do usuário ou hipótese sem evidência), além dos dados que eliminariam cenários. A validação recusa mais de 3 cenários, cenários repetidos, decisões fora da lista e valores ausentes dos dados. "Usar este cenário" só preenche o diálogo de conferência; nada é gravado sem confirmação, e as sugestões ficam apenas na sessão. No parecer, fundamentos pendentes ou inconclusivos também podem trazer até 3 cenários ("Cenário N (hipótese)"), sem probabilidade atribuída.
- **GTIN, embalagem e custo por unidade (entrada).** O GTIN (cEAN e cEANTrib) é conferido pelo dígito verificador da GS1; um código inválido gera o alerta `GTIN_INVALIDO`. Na entrada, cada item mostra o par de GTIN (o da caixa, GTIN-14, contém o da unidade?), o fator de unidades por embalagem e o custo pela nota. O fator vem do XML (qTrib ÷ qCom com unidade tributável unitária), da descrição ("12X500G", "CX C/12", "CAIXA COM 24") ou do conteúdo da unidade contra o peso tributável (5,4 KG ÷ 300G = 18, só com resultado inteiro e tolerância de 1%). O custo pela nota é vProd − desconto + frete + seguro + outras + IPI + ICMS-ST + FCP-ST, antes dos créditos, por embalagem e por unidade. A descrição é texto livre do fornecedor: o fator lido dela é indício a confirmar no cadastro. A planilha CSV traz essas colunas.
- **PIS e COFINS.** Lê os grupos do item (alíquota, quantidade, não tributado e outras operações) e confere valor = base × alíquota (ou quantidade × valor por unidade), grupos não tributados sem base nem valor, CST igual nas duas contribuições e soma contra ICMSTot/vPIS e vCOFINS. A composição da base é só descrita (igual ao valor do item, sem o ICMS destacado ou outra). Na entrada, orienta o crédito pela loja: sem crédito no Simples e no Lucro Presumido; no Lucro Real, sem crédito para CST 04 a 09 (Leis 10.637/2002 e 10.833/2003, art. 3º, § 2º, II) e, para CST 01 e 03 em revenda, estimativa a 1,65% e 7,6% sobre o valor do item sem o ICMS (art. 3º, I e § 2º, III, incluído pela Lei 14.592/2023). CST 02, insumo e ativo ficam para o contador confirmar. **CST × NCM:** o arquivo `mapa-pis-cofins-ncm.json` (recorte de supermercado, consultado em 07/12/2026) liga o NCM à norma: alíquota zero (Lei 10.865/2004, art. 28, III — hortícolas, frutas e ovos; Lei 10.925/2004, art. 1º — arroz, feijão, carnes, peixes, leite, queijos, massas, café, açúcar, óleos, manteiga, margarina, higiene bucal, papel higiênico) e incidência concentrada (Lei 10.147/2000 — higiene pessoal e farmacêuticos; Lei 13.097/2015 — águas, refrigerantes e cervejas). Vale o prefixo mais longo. Item tributado (CST 01 a 03) com NCM de alíquota zero ou concentrado vira alerta, e o crédito na entrada passa a "duvidoso"; tipos de leite e queijo e Ex TIPI viram conferência, não divergência; CST 04 a 09 sem norma no mapa aparece como "sem correspondência". Emitente do Simples e emissões após 31/12/2026 ficam fora. Limites: autopeças, combustíveis e outros regimes não mapeados; PIS e COFINS dão lugar à CBS a partir de 2027 (EC 132/2023, art. 126, II).
- **IBS/CBS (informativo em 2026).** Confere a aritmética do leiaute (NT 2025.002): cada parcela = base × alíquota, usando a alíquota efetiva quando há redução (`gRed/pAliqEfet`), vIBS = vIBSUF + vIBSMun e soma dos itens contra IBSCBSTot. A composição da base, cClassTrib, diferimento e crédito presumido não são avaliados.
- **PMPF fora da tabela local.** Itens com pauta ou preço tabelado sem linha na tabela local geram um único aviso de cobertura da nota, não alertas por item.
- **vNF e IPI.** Recompõe ICMSTot/vNF pela regra W16 do MOC (aceita as duas composições quando há vICMSDeson) e soma vIPI, vFrete e vDesc dos itens contra os totais. Com indFinal=1, o vIPI entra na base do ICMS (CF, art. 155, § 2º, XI).
- **Integridade da nota (modo real).** Confere o DV da chave e dos CNPJs, a consistência da chave com os campos lidos e o vínculo de `infProt/chNFe` com a NF-e quando o protocolo declara cStat 100 ou 150. Compara `qCom × vUnCom` com `vProd` e soma os itens contra `ICMSTot` (vProd, vBC, vICMS, vST). Somente itens com `indTot=1` compõem o total de produtos (W07-10). Sem um indicador válido, a soma de produtos fica inconclusiva. A consulta à SEFAZ, a assinatura e a recomposição de vNF seguem fora do recorte. [MOC, Anexo I](https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf)
- **CFOP × operação.** Confere o primeiro dígito do CFOP: 5 para emitente e destinatário na mesma UF, 6 para UFs diferentes. CFOP de entrada (1, 2, 3) e de exterior (7) geram apontamento. As combinações CFOP de ST × CST/CSOSN (5405 e 6404 com CST 60 ou CSOSN 500; 5401, 5403, 6401 e 6403 com CST 10, 30, 70 ou CSOSN 201, 202, 203) só geram alerta. Regra simplificada, pendente de validação contra a tabela de CFOP vigente e de parecer contábil sobre exceções.
- **Base do ICMS.** Para CST 00, 10, 20 e 70, compara vBC com a base integral (vProd + vFrete + vSeg + vOutro − vDesc), reduzida por pRedBC nos CST 20 e 70. Parcela opcional ausente vale zero. Parcela presente com formato inválido torna a conferência inconclusiva. A tolerância local é R$ 0,01 mais 0,01% da base. IPI, desoneração e enquadramento no benefício seguem para análise da operação. [MOC, Anexo I](https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf)
- **ICMS-ST destacado.** Para CST 10, 30 e 70, recalcula vBCST × pICMSST − ICMS próprio (zero no CST 30), com tolerância de R$ 0,01. A dedução do ICMS próprio no Simples (CSOSN 201, 202 e 203) e o enquadramento por protocolo ficam fora deste passo.
- **Base pela MVA declarada.** Para `modBCST=4` em saída interna normal com CFOP 5401 ou 5403 e grupo de ST atual, aplica a MVA do XML a vProd + vFrete + vSeg + vOutro + vIPI, aplica pRedBCST quando declarada e arredonda a base final para centavos. Desconto, desoneração e parcelas inválidas tornam a conferência inconclusiva. O cálculo usa tolerância local de R$ 0,01. [RICMS/SP, art. 41](https://legislacao.fazenda.sp.gov.br/Paginas/textoricms.aspx)
- **IVA-ST de referência.** Para os dois packs do recorte de PMPF, pode comparar o percentual declarado a 66% na hipótese do art. 2º, III. Exige identificação da embalagem, valor da operação a partir de 90% do PMPF, atividade declarada de fabricante ou atacadista e saída interna para revenda no recorte. A comparação permanece condicionada à aplicabilidade da portaria. [Portaria SRE 27/2026, art. 2º, III e Anexo I, Capítulo II, art. 1º, I, a](https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-SRE-27-de-2026.aspx)
- **Vigências do recorte.** As janelas do rol da cesta (art. 3º) e do art. 39 ficam em `vigencias.json`, com fonte e pendência por regra. Fora da janela, o painel emite o alerta "Sem vigência carregada para a emissão" e a regra não é avaliada, em vez de silenciar. As janelas atuais cobrem o recorte local e terminam em 31/12/2026: antes de 2027, confira o dispositivo vigente e atualize o arquivo.
- **Mapa do art. 39.** `mapa-art39.json` versiona os capítulos/posições NCM, os códigos exatos, as exclusões reproduzidas do mapa legado e a fonte oficial. A página da SEFAZ-SP indica no § 6º vigência até 31/12/2026. A correspondência por capítulo é somente triagem; descrição do produto, exclusões e condições legais precisam ser validadas com contador. O mapeamento foi preservado sem ampliar hipóteses. [Art. 39 do Anexo II do RICMS/SP](https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx)

O parser lê os campos usados pela revisão. A validação do XML contra XSD, a assinatura digital e a autorização ficam fora do escopo.

## Parâmetros do parecer e pesquisa web

Em **Parâmetros do parecer**, no painel, o revisor define orientações da empresa enviadas à IA em cada parecer (até 4.000 caracteres), liga a pesquisa web e ajusta os domínios aceitos como fonte. Os parâmetros ficam em `parametros-parecer.json`, ao lado do banco (fora do Git), e entram no SHA-256 das premissas registrado no parecer (`parametros_parecer.parametros_revisor`). As instruções não substituem as regras do Revisor: a IA continua obrigada a citar só fontes vinculadas e a indicar o dado que falta.

O roteiro em `PESQUISA_FISCAL.md` entra nas instruções de sistema do parecer e da busca. Ele orienta a pesquisa pela rota, data, finalidade, produto e regra pendente. O parecer registra se a consulta foi executada e usa páginas encontradas como referências candidatas. A data da consulta é registrada separadamente da vigência legal.

**Pesquisa web (Gemini).** Com a opção ligada e o Gemini configurado, antes do parecer o Revisor faz até 4 perguntas com Google Search, uma por pendência interpretativa (CEST, cBenef, cesta, art. 39, ST na entrada em MG ou SP e PMPF) quando faltar fundamento específico. Para uma pendência de ST, referências de benefício no item não dispensam a consulta. A busca roda sem saída JSON, porque o Gemini não combina de forma estável a ferramenta de pesquisa com resposta estruturada; o parecer em JSON vem depois. As URLs vêm dos metadados da busca, não do texto gerado, e cada endereço é seguido até o destino real. Só páginas dos domínios aceitos viram fonte citável, marcada como **Pesquisa web**, com resumo identificado como gerado por IA; as demais são descartadas e contadas. FreeLLMAPI e Ollama não fazem pesquisa web.

**Fundamentação geral do RICMS/SP.** A base legal de exemplo inclui os arts. 37 a 51 (base de cálculo), 52 a 56-C (alíquotas), 59 e 60 (não cumulatividade) e 261 a 267 (disciplina comum da ST), marcados com `"geral": true`. Eles fundamentam regras gerais, mas não bastam para concluir CEST ou cBenef de um produto: para isso o parecer exige fonte específica ou decisão registrada pelo revisor.

### Pauta de bebidas em tempo real

Com a pesquisa web ligada e o Gemini configurado, o item de cerveja ou refrigerante sem linha no recorte local (`pmpf.py`) é pesquisado na portaria SRE vigente antes do parecer (`revisor_fiscal/pmpf_pesquisa.py`). A IA recebe só descrição, NCM, CEST, embalagem, volume e data, nunca a base nem as quantidades da nota. A linha só é aceita com página de `legislacao.fazenda.sp.gov.br` na busca, CEST, embalagem e volume compatíveis, vigência cobrindo a emissão e nenhuma alteração posterior que a revogue. Se o preço achado, multiplicado pelas unidades do XML, fecha a base no centavo, a base fica verificada (origem "pesquisa da IA") e o CEST é confirmado pela linha. Se não fecha, o item fica para conferência com o valor encontrado.

## Memória de cálculo

Em revisões reais, a seção **Memória de cálculo** mostra, por item e para a nota, cada conta feita pelo motor com os valores do XML: base integral e redução, ICMS próprio, carga declarada × efetiva, alíquota interestadual, ICMS-ST, base por MVA ou PMPF, FCP, ICMS-ST retido anteriormente, crédito do Simples, diferimento, IBS/CBS, soma dos itens contra ICMSTot e recomposição do vNF. Cada linha traz o valor do XML, o calculado, a diferença, o resultado (confere, diverge ou inconclusivo) e a fonte. O filtro **Mostrar só o que não confere** reduz a lista às contas com problema. O JSON da revisão traz o mesmo conteúdo em `memoria_calculo`, e a impressão inclui as contas de cada item. A memória apresenta as conferências já feitas; não recalcula regras nem conclui o enquadramento fiscal.

## Entrada no Bluesoft e reaproveitamento

Informe a **finalidade da compra** no painel (revenda, uso e consumo, industrialização ou ativo). A seção **Entrada no Bluesoft** mostra, por item: o que o fornecedor declarou, o CFOP de entrada e o crédito sugeridos para a loja (pela finalidade, pelo regime e pela ST) e o que confrontar com o pedido (xPed/nItemPed, unidades comercial × tributável, carga efetiva). É orientação de conferência; CFOPs especiais, ressarcimento de ST e regras próprias da loja no ERP não são avaliados. Fontes: Tabela de CFOP e LC 87/1996, arts. 20 e 33.

O botão **Baixar planilha da entrada (CSV)** gera uma linha por item (valores, carga efetiva, CFOP de entrada, crédito, pedido e pendências) no formato do Excel em português, para conferir o pedido no ERP.

O painel guarda, por CNPJ, o último regime e a finalidade declarados para a loja destinatária e o CNAE e a atividade declarados para o fornecedor. Na próxima nota, esses campos são preenchidos com a origem visível ("revisão #N, data"); o valor do formulário sempre prevalece. A memória de decisões vale para o mesmo produto do mesmo fornecedor (código, GTIN, NCM, CEST, CST, cBenef, CFOP, origem e percentuais), independentemente de quantidade e valor; regras aritméticas (base, ICMS, ST, totais) não geram sugestão. Sugestões continuam exigindo confirmação.

## Parâmetros do parecer

Em "Parâmetros do parecer" você escreve instruções para a IA (por exemplo, pesquisar o artigo do RICMS/SP quando faltar um tributo), edita a lista de leis de fundamentação geral e liga a pesquisa na web. Os parâmetros valem para os próximos pareceres e entram na identificação SHA-256 das premissas. A pesquisa na web exige Gemini; ela aproveita só páginas `.gov.br` e o parecer a cita como "pesquisa na web", não como fonte legal. As instruções orientam o foco e não substituem evidência.

## Pesquisa da IA nas pendências

Com um provedor de IA configurado, a análise passa pela IA automaticamente ao revisar: ela decide as pendências de enquadramento e o parecer já sai com essas decisões e a fundamentação usada, sem etapa manual. O motor continua responsável pelas contas (base × alíquota, totais, chave, CNPJ). Quando a IA considera correto algo que o motor marcou como erro, o alerta fica como conflito para você decidir. O botão abaixo só repete a pesquisa.

Em "Alertas pendentes", o botão "Pesquisar pendências com IA" pede ao provedor configurado que analise os alertas de enquadramento (CEST, cBenef, art. 39, ST) com o XML, o achado do motor e, no Gemini, páginas `.gov.br` da busca. A decisão fica marcada como "decidido pela IA", pode ser reaberta e não vira memória entre notas. "Correto" exige página oficial da busca; sem ela a IA só aponta divergência ou diz qual dado falta. Pendências que dependem de informação sua (regime do destinatário, protocolo na SEFAZ) continuam com você. A mesma pesquisa confirma o critério legal das contas de crédito do Simples (`CREDITO_SIMPLES_DIVERGE`, `CREDITO_SIMPLES_PERCENTUAL`) e de ST retido (`ST_RETIDO_DIVERGE`): o Gemini recebe uma pergunta sobre a norma (base do vCredICMSSN, teto do pCredSN, fórmula vBCSTRet × pST − vICMSSubstituto) e os campos da conta; a conta continua sendo do motor. A busca do Gemini ainda não foi testada com chave real.

## Ajuda do Bluesoft (`/blueajuda`)

Tutoriais curtos de como conferir a entrada no Bluesoft, em `http://127.0.0.1:8771/blueajuda`. O conteúdo vem de `revisor_fiscal/blueajuda_conteudo.json` (fontes e grau de confiança por passo). Com IA configurada, o botão "Simplificar com IA" reescreve o tema em linguagem simples e a caixa de pergunta responde só com base no material; sem IA, o conteúdo curado aparece igual. Para corrigir um passo, edite o JSON: o hash muda e tutoriais antigos deixam de valer. A ajuda orienta; não lança nada no ERP.

## Legislação por RAG (Qdrant)

Opcional. Quando o painel tem um Gemini ativo e o Qdrant está configurado (em Configurações → Base de legislação, com a chave de leitura guardada no perfil Windows, ou pelas variáveis `QDRANT_URL` e `QDRANT_CHAVE_LEITURA`, que têm prioridade), cada revisão busca no Qdrant trechos de legislação próximos de cada item. A busca filtra por UF de origem e destino, vigência na data de emissão, horizonte de consulta (quando disponível) e modelo de embeddings. Os trechos entram em `fontes_legais` com o selo "Trecho recuperado (Qdrant)". A IA só pode citá-los como referência candidata; eles não alteram nenhuma regra. A consulta envia descrição, NCM, CEST, CFOP e CST/CSOSN/cBenef com formato válido, sem CNPJ, chave ou valores. Quando houver cBenef declarado, uma busca adicional com o mesmo vetor pode recuperar uma menção literal, sem comprovar que o benefício é aplicável. O limite de 20 fontes favorece itens ainda sem referência. O painel mantém uma cópia local do índice, atualizada em segundo plano quando a versão publicada muda; se o Qdrant falhar, a revisão usa a cópia e avisa. Sem cópia, a revisão segue sem os trechos. Para preparar a coleção candidata NVIDIA, use `python -m revisor_fiscal.rag.ingestao --pasta corpus/ --versao N --motor nvidia --reutilizar-ativos`, com `QDRANT_URL`, `QDRANT_CHAVE_ESCRITA` e `NVIDIA_API_KEY` no ambiente; `--validar` só confere os arquivos. Homologue a candidata antes de ativar separadamente com `--ativar`. Sem dependência nova: Qdrant e Gemini são acessados por REST. Formato do corpus, arquitetura e pendências (cópia local, tela de configuração, avaliação) estão em `docs/rag-qdrant.md`.

**Embeddings da NVIDIA (recomendado sem faturamento no Google):** o índice publicado em 15/12/2026 usa `nvidia/nemotron-3.5-embed-1b` (1024 dimensões). Na máquina que consulta, defina `RAG_EMBEDDINGS=nvidia` e `NVIDIA_API_KEY` (ou ative o provedor NVIDIA no painel) e autorize um provedor externo no painel; sem isso, nenhuma consulta sai da máquina. Para regravar:

```
python -m revisor_fiscal.rag.ingestao --pasta corpus/ricms-sp corpus/portarias-sp corpus/protocolos-icms --versao 2 --motor nvidia --cache-vetores rag-vetores-nvidia.jsonl
```

O índice e as consultas precisam do mesmo modelo: um índice NVIDIA não responde a consultas do Gemini, e vice-versa. A URL do Qdrant Cloud pode ir sem porta (usa 443, que passa por firewalls corporativos).

**Chave gratuita do Gemini:** o limite é de 1000 textos de embedding por dia, e o corpus tem 1241 trechos. Grave em duas rodadas, em dias diferentes, guardando os vetores já gerados:

```
python -m revisor_fiscal.rag.ingestao --pasta corpus/ricms-sp corpus/portarias-sp corpus/protocolos-icms --versao 1 --lote 20 --cache-vetores rag-vetores.jsonl
```

Se a cota acabar no meio, rode o mesmo comando no dia seguinte: só os trechos que faltam são enviados ao Gemini. O arquivo `rag-vetores.jsonl` guarda só hashes e vetores e fica fora do Git. Com faturamento ativado no Google AI Studio, o corpus inteiro cabe numa rodada.

## Como trocar as tabelas e o parecer

1. Extraia dos anexos vigentes do Convênio ICMS 142/18 os pares aplicáveis ao seu recorte. Transforme a fonte em CSV UTF-8 com cabeçalho `ncm,cest`, uma linha por par e códigos com oito e sete dígitos, respectivamente. Preserve zeros à esquerda e expanda prefixos dos anexos para NCMs completos.
2. Passe `--ncm-cest-csv caminho.csv` ao comando para fornecer pares explícitos. Na revisão real, combine com `--real`; essa amostra não é carregada por padrão. Um adaptador pode fornecer o mapeamento em `revisar(..., ncm_cest=...)`. Para substituir a amostra do cBenef, use o argumento `beneficios`.
3. Implemente `Analisador.gerar(erros, alertas)` para OpenAI, Gemini ou modelo local e passe a instância em `revisar(..., analisador=...)`. O adaptador recebe os achados da validação. Configure credenciais por variáveis de ambiente ao implementar a integração.

`main.py` chama `parser.py` e `reviewer.py`. O orquestrador usa `validators.py`, `catalogs.py` e `llm_analyzer.py`.

No painel, selecione o XML e abra **Enquadramento do emitente na emissão**. A consulta automática à BrasilAPI envia apenas o CNPJ numérico do emitente e preenche o CNAE principal atual. Confirme os dados históricos e informe atividade efetiva, finalidade da compra, exercício e participação ajustada do varejo. Para os NCMs de alho e cebola cobertos pelo recorte, abra Análise aprofundada dos produtos para incluir as fichas individuais. A revisão inicial dispensa o preenchimento dessas fichas. O resultado e o histórico registram os dados declarados.

Na lista de alertas pendentes, use **Conferir**, marque os itens verificados e confirme. Alertas confirmados podem ser reabertos. Com histórico SQLite, a conferência acompanha a revisão salva. A tabela agrupa itens com os mesmos dados extraídos e mantém os números originais da NF-e.

Na conferência, escolha **Os dados do XML estão corretos neste ponto** ou **Há divergência no XML neste ponto**. Sair sem alterar conserva a pendência. As decisões ficam em grupos separados e podem ser reabertas. Registros anteriores sem decisão explícita têm seu próprio grupo. Na triagem real de operações internas, o art. 39 pode ser pesquisado por NCM mesmo com cBenef ausente ou divergente, considerando a atividade informada e as condições da operação. A comparação usa a carga calculada após redução da base.

Se a consulta cadastral falhar, o painel mostra o erro e oferece **Consultar este CNPJ no CNPJ.ws**. Ao clicar, apenas o CNPJ do emitente é enviado ao provedor alternativo. O resultado identifica a fonte do CNAE.

Ao selecionar a NF-e, o painel usa o CRT do emitente quando disponível. CRT 3 aparece como regime normal. Selecione o regime do destinatário conforme a situação na emissão ou mantenha **A confirmar** para revisar os demais dados e registrar essa pendência. Para manter o painel disponível, deixe aberta a janela do PowerShell que executa painel.py.

Em Configuração de IA, marque **Salvar chave e modelo no meu perfil Windows** ao cadastrar a chave (ou ao reaplicar a configuração ativa, sem redigitá-la). A proteção usa a DPAPI do Windows diretamente (crypt32, sem PowerShell, que costuma estar restrito em máquinas corporativas). Salvar exige a autorização de envio externo; por isso, ao abrir o painel sem opções de IA (por exemplo, pelo `Iniciar-Revisor.cmd`), o Gemini salvo é reativado automaticamente. Se a chave salva não puder ser lida, o terminal avisa e o painel abre sem IA. A variável GEMINI_API_KEY tem prioridade sobre a chave salva.

No Windows, abra **Iniciar-Revisor.cmd** com dois cliques e mantenha a janela aberta. Acesse http://127.0.0.1:8771/. O iniciador usa o banco piloto.sqlite3 ao lado de painel.py e reutiliza o painel caso já esteja ativo.

Na tabela de produtos, **Mostrar apenas itens com alertas pendentes** pode ser combinado com a busca. Os números exibidos acompanham as conferências e reaberturas. Alertas da nota inteira continuam na seção de alertas.

Em revisões reais, abra **Conferências e evidências** na descrição do item. O cálculo do ICMS próprio cobre CST 00, 10, 20 e 70 em NF-e normal (finNFe 1). Ele multiplica vBC por pICMS/100, arredonda para centavos e compara com vICMS com tolerância de R$ 0,01. O campo diferença é o destacado menos o calculado. A tabela detalha a cobertura dos catálogos e do cálculo por item. Pareceres de revisões com cobertura exigem fundamentos com número do item, regra e referências associadas, quando citadas. A verificação de vínculos não comprova a interpretação jurídica do texto gerado.

Em notas com tributação mista, o revisor verifica por item o grupo XML e o CST ou CSOSN. A conferência reconhece os dez CSOSN, grupos compartilhados, CST monofásicos e os grupos ICMSPart e ICMSST. Em Conferências e evidências, o painel apresenta os valores declarados de crédito do Simples, ST atual e ST retida separadamente. A validação da estrutura não atesta direito ao crédito nem recalcula ST.

Antes do primeiro parecer real, em Configuração de IA, aplique o modelo e clique em **Testar modelo aplicado com item fictício**. Esse teste faz uma geração no provedor ativo e valida o formato do parecer por item. A revisão de uma NF-e real envia o contexto fiscal ao provedor configurado.

Quando o snapshot local não encontra correspondência para o CEST, o modo real registra a limitação e não consulta o CONFAZ durante a revisão. Atualize o snapshot pelo comando explícito e reenvie o XML para usar os dados atualizados. Candidatos locais dependem da descrição, do segmento e da vigência na emissão.

O CEST preenchido no XML é o único código considerado na pesquisa daquele item. Candidatos por NCM aparecem apenas quando o emitente omite o CEST.
Após revisar um XML ou abrir uma revisão no histórico, clique em **Imprimir conferência**. Na janela de impressão, escolha a impressora ou Salvar como PDF. O espelho inclui todos os itens, inclusive os ocultos por filtros no painel, e as decisões registradas até a impressão.
O painel exibe a revisão salva e solicita o parecer em outra requisição. A IA recebe grupos de até dois itens, reduzidos conforme o tamanho do contexto. Os grupos concluídos ficam no SQLite durante a recuperação. O hash e a data do snapshot CEST local acompanham a revisão. Casos semelhantes exibem as diferenças entre campos fiscais disponíveis.
Quando a IA interrompe uma revisão, a seção Parecer informa o modelo, quantos itens foram concluídos e os números pendentes. Reabra a revisão pelo histórico para retomar com os grupos já gravados.
Nos pareceres com cobertura por item, o texto exibido é composto pelos fundamentos validados. Para as regras de CEST e correspondência de cBenef, a falta de citação vinculada ao item produz uma pendência documental. A pertinência jurídica de uma fonte citada ainda exige conferência.
O parecer executa até dois grupos simultaneamente no provedor configurado. Cada grupo concluído é gravado individualmente. Ao detectar falha ou limite da API, o painel suspende novos envios e aguarda os grupos já iniciados. O parecer final segue a ordem original dos grupos no XML.
Em uma interrupção, o painel identifica os grupos que receberam erro do provedor e o motivo. Os demais itens podem estar pendentes porque ainda aguardavam envio. A retomada consulta os resultados parciais da revisão.

### Homologar uma revisão por item

No PowerShell, execute o piloto aritmético da NF-e 8973:

```powershell
$nota = (Get-ChildItem .\xml -Filter '*8973*.xml' | Select-Object -First 1).FullName
python main.py --real --xml "$nota" --gabarito gabarito-8973.json
```

O bloco `homologacao` compara apenas os critérios declarados. O código de saída é 0 quando todos coincidem, 1 quando há diferenças e 2 em caso de entrada inválida. Para outra nota, registre o SHA-256 do arquivo (PowerShell: `(Get-FileHash $nota).Hash.ToLowerInvariant()`) e os resultados esperados pelo conferente. Além de `carga_nominal_xml`, use `cobertura.<nome da regra>` para um estado textual ou `alerta` / `erro` com `trecho` e `esperado` booleano para verificar presença ou ausência de um apontamento no item. Mudanças de redação exigem revisar os trechos. O gabarito de exemplo verifica somente três cálculos de carga.
No painel, registre a decisão para ao menos um alerta de item em uma revisão real salva. Abra **Preparar gabarito de conferência** e escolha explicitamente se a próxima versão deve emitir cada alerta. Mesmo um XML correto pode justificar um alerta documental. O arquivo baixado é aceito por --real --gabarito ao processar o mesmo XML e contexto de revisão.
Os novos gabaritos exportados pelo painel incluem os regimes usados, o contexto declarado da operação e as fichas por item. O CLI reproduz esses parâmetros com --real --gabarito e informa erro se um regime fornecido manualmente divergir. Gabaritos antigos continuam aceitando os parâmetros usuais.

### Fila local e recuperação

Ao revisar pelo painel com histórico e IA configurados, o pedido de parecer é salvo com a revisão. O painel inicia um processo Python para consumir o pedido, mesmo com o navegador fechado. Após reiniciar o painel, use o mesmo banco, provedor e modelo. Uma reserva abandonada pode levar cinco minutos para expirar. Cada grupo salvo é reutilizado. O JSON final registra em `respostas_ia_parecer` os itens de cada grupo, o provedor que devolveu a resposta aceita, o modelo usado na solicitação e se houve reserva ou reaproveitamento. Respostas legadas sem esse registro ficam com origem indeterminada. Em roteadores externos, a origem corresponde ao serviço que respondeu ao Revisor. Se o computador cair entre a resposta da API e a gravação, aquele grupo pode consumir cota novamente.

A fila processa até dois grupos de itens simultaneamente por revisão. Use `--concorrencia-ia 1` para limitar o uso a uma chamada por vez. A fila faz até quatro tentativas por ciclo para timeout, HTTP 429, 408, 500, 502, 503 e 504. A espera inicial é de dois minutos para HTTP 429 e de trinta segundos para as demais falhas temporárias, dobrando a cada tentativa. Credencial recusada ou resposta inválida interrompe o pedido para conferência. Após corrigir a configuração, retome a revisão pelo histórico.

Para criar uma cópia íntegra no Windows em volume NTFS, execute `python -m revisor_fiscal.backup piloto.sqlite3 piloto-backup.sqlite3`. Para restaurar em outro arquivo, use `python -m revisor_fiscal.backup piloto-backup.sqlite3 piloto-restaurado.sqlite3`. Inicie o painel com `--banco piloto-restaurado.sqlite3` e confira uma revisão conhecida. O destino deve ser novo. Feche a instância original antes de retomar pedidos no banco restaurado. A credencial do provedor deve estar disponível na máquina de recuperação.
Ao reabrir um pedido com outro modelo ativo, consulte o aviso na seção Parecer e reaplique o provedor e o modelo indicados. Para um pedido interrompido, clique em Retomar após corrigir a configuração.

### Parecer com FreeLLMAPI

O serviço FreeLLMAPI é externo a este repositório: o arquivo `freellmapi-main.zip` não é versionado. Obtenha o serviço por conta própria (ou mantenha o ZIP ao lado de `painel.py`) e execute-o conforme o README dele e abra `http://127.0.0.1:31415`. Em **Keys**, configure um provedor e obtenha a chave unificada do roteador. Os dados selecionados para o parecer serão enviados ao provedor escolhido pelo roteador.

Na raiz do projeto, crie um arquivo `.env` em UTF-8 com a linha abaixo e substitua o exemplo pela chave unificada:

```dotenv
FREELLM_API_KEY=sua-chave-unificada
```

O painel procura o arquivo ao lado de `painel.py`, inclusive quando iniciado de outra pasta. A entrada no arquivo tem prioridade sobre a variável de ambiente. Inicie com `--autorizar-ia-externa freellm` ou autorize o envio em **Configuração de IA**. Use **Testar modelo aplicado com item fictício** para verificar a configuração. O modelo padrão é `auto`. Para instalações em outra porta, defina a variável de ambiente `FREELLM_PORT` antes de iniciar o painel. O adaptador usa a biblioteca padrão Python.

### Consistência do parecer

Gemini e FreeLLM usam `temperature` 0, como o Ollama. Nos pareceres com cobertura por item, todo número com parte decimal citado em `evidencia` precisa constar dos dados do item ou de seus apontamentos. Caso contrário o parecer é recusado como inconsistente e segue o fluxo normal de nova tentativa.

### Premissas do parecer

Edite `PARAMETROS_PARECER.md` na raiz do projeto e reinicie o painel para aplicar as alterações. Na seção **Parecer**, abra **Premissas usadas neste parecer** para consultar o texto enviado e sua identificação SHA-256. O registro acompanha o resultado no histórico e no JSON exportado. Pareceres anteriores à inclusão desse registro não possuem versão identificada.

## Memória de conferências

Ao confirmar um alerta classificado, o painel pode sugerir a decisão em outra revisão quando coincidirem o fornecedor, os fatos fiscais do item, o contexto da operação e as edições consultadas. A sugestão exibe a revisão e a data de origem e exige confirmação explícita. Decisões salvas com a assinatura antiga continuam consultáveis nas revisões de origem. Uma nova confirmação registra a assinatura atual para sugestões futuras.


## XMLs sintéticos de homologação

`tests/fixtures/xml_sinteticos/` contém amostras sem dados reais para os 12 CSTs e 10 CSOSNs cobertos, além de um XML com ICMS-ST, desoneração, importação, FCP e diferimento. Esses arquivos testam a leitura do parser e não substituem validação de XSD. Os campos de FCP e diferimento estão no XML de referência, mas ainda não são interpretados pelo motor; dependem da etapa E e de fundamento oficial.


A bateria também testa as janelas de emissão em 31/12/2026, 01/01/2027 e 01/06/2027; quando a janela termina, a regra deve emitir aviso explícito.


## Homologação por códigos

O exemplo de homologação confere nove critérios por código estável do achado e estado da cobertura, vinculado ao SHA-256 exato do `exemplo.xml`:

```powershell
python main.py --xml exemplo.xml --real --gabarito tests/gabaritos/gabarito-exemplo.json
```

Ao alterar o XML, recalcule o hash e revise as expectativas do gabarito. A homologação compara apenas os critérios declarados; ela não substitui a validação fiscal do caso.

Na revisão real, o painel e o CLI avisam quando faltam menos de 60 dias para o fim de uma janela local e quando ela já venceu. A data de emissão continua determinando quais regras podem ser avaliadas.

O painel aceita apenas `127.0.0.1:<porta>`. A busca de CNAE usa o CNPJ do emitente do XML e o envia à BrasilAPI ou ao CNPJ.ws, conforme o serviço consultado. Consultas bem-sucedidas ficam no SQLite por fornecedor e serviço e podem ser reutilizadas por 30 dias.

### Eventos operacionais

O painel emite na saída de erro linhas JSON com `versao_evento` e data em UTC. Use `revisao_id` e `xml_hash` para cruzar os eventos com o histórico. `revisao_processada` registra modo fiscal, regras com achados, contagens e situação da gravação. `parecer_processado` registra duração, resultado da tentativa e os provedores e modelos das respostas aceitas, inclusive reserva e reaproveitamento. O campo `categoria_falha` contém a classe da falha ou o identificador de recuperação (`TempoSemProgresso` ou `ProcessoEncerrado`). Em eventos de recuperação, a duração é `null` porque a fila não dispõe de uma medição completa da tentativa. Os eventos omitem XML, CNPJ, texto do parecer, dados dos itens, instruções e credenciais. O hash identifica o documento, então aplique aos registros o mesmo controle de acesso usado no histórico.

### Retenção do histórico local

Se o banco indicar um esquema mais novo que o suportado, use uma versão compatível do Revisor. A inicialização recusa o arquivo antes de aplicar mudanças no esquema.

O banco contém CNPJs, dados da NF-e, decisões e resultados de análises. Liste revisões antigas com `python -m revisor_fiscal.retencao --dias 90` e use `--banco` para apontar para o arquivo escolhido no painel. Acrescente `--aplicar` para remover as revisões listadas e seus registros vinculados. A operação exclui trabalhos ativos da fila e gera um backup verificado antes da remoção. Proteja o backup, pois ele ainda contém os dados removidos do banco ativo.

A retenção remove perfis por CNPJ vinculados a uma revisão excluída e limpa perfis órfãos de execuções anteriores. A prévia informa quantos perfis serão afetados, inclusive quando nenhuma revisão estiver elegível. Perfis sem revisão vinculada ou com origem preservada permanecem disponíveis.

O modo real confere a aritmética de FCP próprio, FCP-ST e FCP-ST retido quando declarados. Usa tolerância local de R$ 0,01. No CST 00 usa vBC e no FCP-ST desconta o FCP próprio, conforme MOC Anexo I. A incidência e a alíquota legal seguem para conferência. FCP diferido fica inconclusivo.

### NVIDIA (integrate.api.nvidia.com)

Em **Configuração de IA**, escolha **NVIDIA** e informe a chave `nvapi-…` emitida em build.nvidia.com (com ou sem o prefixo `Bearer`). O modelo padrão é `qwen/qwen4-35b-a3b`; o campo aceita outro identificador do catálogo NVIDIA. Para iniciar já autorizado, use `--autorizar-ia-externa nvidia` e defina `NVIDIA_API_KEY` e, opcionalmente, `NVIDIA_MODEL` no ambiente ou no `.env`. O raciocínio do modelo (`chat_template_kwargs.enable_thinking`) vem ligado; defina `NVIDIA_THINKING=0` para respostas mais rápidas. O pedido é feito sem streaming, porque o parecer só é validado com o JSON completo, e o bloco `<think>` é descartado. Biblioteca padrão Python, sem dependência nova. A chave digitada fica só na memória do processo.

### DeepSeek via EazyData

Em **Configuração de IA**, escolha **DeepSeek via EazyData** e informe a chave emitida pela EazyData. O campo modelo aceita o identificador habilitado na sua conta e sugere `deepseek-v4-1-flash`. Clique em **Aplicar configuração** e em **Testar modelo aplicado com item fictício** antes de revisar notas reais. A chave digitada fica na memória do processo. Para iniciar com o provedor autorizado, use `--autorizar-ia-externa eazydata` e defina `EAZYDATA_API_KEY` e, opcionalmente, `EAZYDATA_MODEL` no ambiente ou no arquivo local `.env`. O parecer envia o contexto fiscal selecionado ao endpoint HTTPS da EazyData.

## Controle de acesso

O painel oferece um único nível de acesso. Na execução local, o painel escuta em loopback e pode ser usado pelos processos da máquina. O acesso direto ao banco segue as permissões do sistema de arquivos. No Render, a senha compartilhada do operador dá acesso ao painel por sessão do navegador ou autenticação Basic.

| Operação | Quem pode executar |
| --- | --- |
| Consultar o histórico e abrir uma revisão salva | Quem tem acesso ao painel local ou se autenticou no Render |
| Registrar decisões, solicitar parecer e alterar configurações ou a tabela fiscal | O operador do painel |
| Excluir revisões pela retenção e restaurar backups | Quem pode executar os comandos e tem permissão para acessar os arquivos do banco |

A senha do Render identifica o acesso ao serviço. As decisões do painel ficam vinculadas à revisão. Reavalie esse modelo antes de compartilhar o serviço se a operação exigir identidade individual, permissões distintas ou atribuição de cada alteração a uma pessoa.

## Memória de produto compartilhada (Turso)

As decisões do contador por produto e tema (confirmar ou rejeitar uma presunção de CEST, art. 39, cesta e outros)
ficam no histórico local e valem para todas as notas seguintes com o mesmo produto (GTIN ou código do fornecedor).
Para compartilhar essas decisões entre máquinas, crie um banco no Turso e defina, antes de iniciar o painel:

    TURSO_DATABASE_URL=libsql://<banco>-<organizacao>.turso.io
    TURSO_AUTH_TOKEN=<token de `turso db tokens create <banco>`>

O painel cria a tabela `confirmacoes_produto` no Turso na primeira chamada, envia cada decisão nova e baixa as
decisões das outras máquinas antes de revisar. Sem rede, ele usa a cópia local e guarda as decisões novas numa
fila, reenviada na próxima sincronização. Não há dependência nova: o acesso usa a API HTTP do Turso pela
biblioteca padrão (revisor_fiscal/turso.py).

## Painel na rede (Radmin VPN)

Uma máquina roda o painel e as outras usam pelo navegador, dentro da rede do Radmin VPN. O banco fica só na
máquina que roda o painel: não compartilhe o arquivo SQLite por pasta de rede (o modo WAL não é seguro em disco
de rede e pode corromper o banco).

Na máquina que roda o painel (uma vez):

    setx REVISOR_SENHA_REDE "senha-com-10-ou-mais-caracteres"
    netsh advfirewall firewall add rule name="Revisor fiscal" dir=in action=allow protocol=TCP localport=8771 remoteip=26.0.0.0/8

O segundo comando (prompt de administrador) libera a porta só para endereços do Radmin. Depois, abra
`Iniciar-Revisor-Rede.cmd`: ele encontra o IP 26.x.x.x da máquina e inicia `painel.py --rede <IP>`. Nas outras
máquinas, abra `http://<IP>:8771/` e entre com a senha. A sessão dura oito horas.

Limites: o painel escuta só no IP do Radmin, aceita apenas esse endereço no cabeçalho Host e usa HTTP; a
criptografia vem do próprio Radmin. A senha é única e compartilhada, sem identidade individual por pessoa.

### Contingência: Radmin fora do ar

| Situação | O que fazer | O que acontece com os dados |
|---|---|---|
| Radmin caiu, mas há rede no escritório | Defina `setx REVISOR_IP_REDE "<IP da máquina na rede local>"`, libere a porta para essa rede no firewall e abra `Iniciar-Revisor-Rede.cmd` | Igual ao modo Radmin: o banco continua na máquina do painel |
| Sem Radmin e sem rede local | Abra `Iniciar-Revisor-Rede.cmd` (ou `Iniciar-Revisor.cmd`) em cada máquina: sem o IP do Radmin, ele abre o painel só nela | Cada máquina grava as revisões no próprio banco. As decisões por produto seguem pelo Turso |
| Também sem internet | Mesmo procedimento | As decisões por produto ficam numa fila local e sobem ao Turso quando a internet volta (`Historico.sincronizar_remoto`) |
| Máquina do painel indisponível | Outra máquina abre `Iniciar-Revisor.cmd` localmente | As revisões feitas antes ficam na máquina parada; as decisões por produto já estão no Turso |

As revisões gravadas em modo local ficam no banco daquela máquina. Pendente: juntar esses históricos no banco
principal quando a rede voltar. Até lá, guarde o arquivo `piloto.sqlite3` de cada máquina.

## Hospedagem no Render

Em um Web Service vinculado à branch main, use o comando de início python painel.py.
Quando a plataforma fornece RENDER_EXTERNAL_HOSTNAME, o painel escuta em 0.0.0.0 na porta PORT.
Configure REVISOR_RENDER_PASSWORD como segredo do serviço e use a senha na tela de entrada pelo endereço HTTPS.
A sessão do navegador dura oito horas. Clientes HTTP podem enviar a autenticação Basic com o usuário revisor.
Sem esse segredo, somente a verificação de saúde funciona. Configure o caminho de saúde como /healthz.
A resposta registra o commit informado pela plataforma. Para manter o histórico entre deploys,
use --banco com um caminho em disco persistente. A execução local continua em 127.0.0.1.

Easter egg (uso privado): o painel procura os arquivos do emulador e as ROMs na pasta `jogo/` ou no caminho de
`REVISOR_PASTA_JOGO`. No Render, use uma pasta no disco persistente (ex.: `/var/data/jogo`) e envie os arquivos pelo
shell do serviço. Nenhuma ROM, BIOS ou núcleo vai para o repositório. A página `/jogo` fica atrás da mesma senha do painel. O EmulatorJS e o núcleo FBNeo vêm do CDN oficial (`cdn.emulatorjs.org/stable`); o pacote só precisa das ROMs e, para Neo Geo, do `neogeo.zip`. Com `REVISOR_EMULADOR_LOCAL=1`, usa a pasta `data/` do pacote.

Plano gratuito (sem disco): compacte a pasta `jogo` inteira num único `jogo.zip`, envie-o a uma pasta privada do
seu Google Drive e defina no Render `REVISOR_DRIVE_JOGO_ID` (ID do arquivo) e `REVISOR_DRIVE_CONTA_SERVICO` (JSON
da chave de uma conta de serviço com quem o arquivo foi compartilhado). Alternativa: `REVISOR_DRIVE_CLIENT_ID`,
`REVISOR_DRIVE_CLIENT_SECRET` e `REVISOR_DRIVE_REFRESH_TOKEN` (OAuth `drive.readonly`, exige app publicado). O painel baixa e
extrai o pacote numa pasta temporária a cada início; enquanto baixa, `/jogo` mostra o progresso.
