# NF-e sintéticas de teste

Os arquivos `cst_*.xml` e `csosn_*.xml` são montados sem dados de fornecedores reais para cobrir todos os códigos de ICMS e CSOSN da etapa D. Eles exercitam leitura pelo parser, não validam contra XSD nem representam uma operação fiscal real.

`tributos_especiais.xml` reúne campos de importação (`orig=1`), ICMS-ST, desoneração, FCP e diferimento. A leitura atual verifica os campos que já fazem parte de `Item`; FCP e `pDif`/`vICMSDif` permanecem registrados no XML até a implementação própria, condicionada a fonte oficial na etapa E.
