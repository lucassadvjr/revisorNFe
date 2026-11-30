# Verificação manual da interface de reaproveitamento

O roteiro Playwright pode ser executado com `node tests/ui_reaproveitamento.cjs <pasta-das-capturas>`. Ele usa a instalação local de Playwright para Node. As variáveis opcionais `REVISOR_PLAYWRIGHT` e `REVISOR_CHROMIUM` permitem indicar o caminho do módulo e do executável Chromium ou Brave. O teste intercepta as requisições, mede a largura e captura sugestão, tabela e comparação nas seis combinações de largura e tema.

O roteiro manual abaixo cobre a verificação com o painel servido e o banco de teste. Os testes do projeto continuam em `pytest -v`.

## Preparar histórico sintético

Em PowerShell, escolha caminhos novos para não substituir nenhum banco existente:

```powershell
python tools/gerar_historico_ui.py --banco .\tests\saida\reaproveitamento-ui.sqlite3
```

O comando cria o banco e um XML ao lado dele. O histórico contém decisões anteriores corretas e divergentes para os mesmos fatos, além de uma ocorrência com cBenef diferente para o mesmo código de produto. Os dados e decisões são fictícios.

Inicie o painel com o banco gerado:

```powershell
python painel.py --banco .\tests\saida\reaproveitamento-ui.sqlite3
```

Abra o endereço local mostrado no terminal, importe o XML gerado e use os mesmos regimes indicados na nota.

## Conferir os fluxos

1. **Grupo misto:** no item 1, confirme que as sugestões correto e divergente aparecem separadas. Clique em Aplicar em uma delas, confira a justificativa editável e os itens selecionados, depois cancele. Nenhuma decisão deve ser gravada.
2. **Aplicação:** repita, confirme explicitamente e verifique que a contagem e o estado mudam. Em um ambiente com gravação recusada, confirme que o estado anterior volta e aparece o aviso de falha.
3. **Rejeição:** rejeite outra sugestão e verifique o estado Rejeitada na sessão. Recarregar a página deve seguir o comportamento de rejeição não persistida pelo contrato atual.
4. **Comparação:** abra a comparação do item 1 e a do item com cBenef diferente; confirme a diferença destacada, feche com Esc e confira retorno de foco ao controle acionador.
5. **Versão desatualizada:** envie um payload de fixture com `regra_atual_versao` diferente de `versao_decisao` e outro com divergência em `dados_versao`. Aplicar deve permanecer desabilitado e o aviso deve aparecer. O backend atual ainda não fornece esses campos, portanto essa verificação precisa usar payload sintético.
6. **Estado vazio e filtros:** em banco novo, confira a orientação de histórico vazio; depois teste cada filtro de casos e o filtro de itens com sugestão.
7. **Teclado:** deixe A/R/C desativados e confirme que as letras não executam ações. Ative a opção; com foco no cartão, A abre a conferência e R rejeita; com foco no grupo ou linha, C abre a comparação. Em campos editáveis, os atalhos não devem interferir.
8. **Responsividade/temas:** confira 1440, 1024 e 390 px em tema claro e escuro do sistema. Na largura móvel, a página não deve rolar horizontalmente; apenas tabelas de comparação podem rolar dentro do próprio contêiner.

## Limites desta verificação

O gerador usa `exemplo.xml` modificado com CNPJ e cProd sintéticos e chama o analisador local para montar os registros. Ele não valida XML de fornecedor real. A base não registra versão histórica de regra em coluna exposta ao painel; por isso, o estado desatualizado é exercitado com o payload opcional, não por essa base. Leitor de tela real, outros navegadores e impressão física seguem pendentes.
