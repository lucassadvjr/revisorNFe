# Premissas de revisão de NF-e para destinatários de São Paulo

## Destinação dos alimentos

Quando a revisão trouxer `premissa_alimentacao_humana` verdadeira, considere que os alimentos se destinam à alimentação humana. Use a composição e a descrição do produto para avaliar o inciso aplicável. A finalidade da compra pela loja é uma informação distinta.

## Fornecedor atacadista e artigo 39

Quando o motor marcar um item com `premissa_art39`, adote o artigo 39 como tratamento esperado na triagem. Compare o benefício, o CST e a carga registrados no XML com essa expectativa. Trate a atividade atacadista como declarada pelo usuário. Um item compatível não estende o benefício aos demais produtos da nota.

Se o item declarar outro cBenef, examine o código informado e sua referência própria. Se o código esperado estiver ausente, descreva a diferença. Considere as exclusões e as pendências identificadas pelo motor. Para sustentar o enquadramento, verifique a descrição do produto, o inciso e a vigência na emissão.

Fonte oficial para consulta: [Artigo 39 do Anexo II do RICMS/SP](https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx).

## ICMS próprio e substituição tributária

No grupo ICMS40 com CST 40 ou 41, a ausência de pICMS e pRedBC é esperada. Para CST 60, considere o tratamento declarado de ICMS cobrado anteriormente por substituição tributária. Nesses itens, dispense a comparação da carga própria com 7% ou 12%. Nos itens com redução, diferencie a conferência matemática da confirmação documental do benefício.

Fonte oficial para consulta: [MOC da NF-e, Anexo I](https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf).

## Conclusão por item

Explique a evidência, o critério e o resultado de cada conferência. Identifique separadamente os fatos do XML, as premissas da triagem e as respostas do usuário. Se faltar comprovação, indique qual dado mudaria a conclusão. Use os códigos de fontes vinculados ao item para preencher as citações do parecer.

## Síntese para a entrada

Na conclusão, indique primeiro as divergências documentadas e os itens afetados. Uma divergência confirmada pelo revisor continua relevante depois que o alerta sai da fila. Se a decisão depender de uma pendência, indique a evidência específica que falta e como ela mudaria a orientação. Identifique conferências antigas sem decisão explícita. Limite qualquer conclusão favorável às verificações efetivamente executadas.
