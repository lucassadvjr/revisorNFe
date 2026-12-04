# Avaliação da equipe de agentes (03/12/2026)

Cinco agentes, cada um com o papel de um agente do ECC (arquitetura, revisão Python, segurança, falhas silenciosas, front-end e acessibilidade), avaliaram o projeto só para leitura. Os relatórios completos, com arquivo:linha, estão em `docs/avaliacao-equipe/`. Aqui está o consolidado, com o estado de cada achado depois desta rodada.

## Corrigido nesta rodada (com teste que falha sem a correção)

| Achado | Onde | Correção |
|---|---|---|
| Parecer concluía "Compatível nas verificações executadas" em regra que o motor marcou divergente ou inconclusiva | `llm_analyzer.py` | O parecer é recusado como inconsistente nesses estados |
| Parecer gerado fora da fila apagava a decisão registrada em outra aba e voltava a `consistente` | `historico.atualizar` | Preserva a versão do banco e marca o parecer como `desatualizado` |
| Nota sem `ICMSTot` saía `revisada` com 0 alertas de integridade | `integridade.py` | Alerta `TOTAL_AUSENTE` (e `TOTAL_VNF_AUSENTE`) |
| Orientação de entrada informava crédito de ICMS mesmo com divergência no item | `entrada.py` | Ressalva no texto do crédito |
| `validar_crt` com regime "a confirmar" levantava `KeyError` | `validators.py` | Devolve lista vazia |
| Porta do Ollama aceitava qualquer valor (22, 80...) | `painel.py` | Faixa 1024 a 65535 |
| Arquivo SQLite e `-wal`/`-shm` com permissão 0644 | `banco.py` | Restringe a 0600 (no Windows vale a ACL da pasta) |
| Conexão HTTP parada prendia a thread | `painel.py` | `timeout = 60` |

Efeito visível: o `exemplo.xml` passou de 12 para 13 alertas, porque não tem `ICMSTot`. O retrato `tests/golden/fixtures.json` mudou só por adição de `TOTAL_AUSENTE`.

## Descartado

- **Token de sessão no painel.** Um processo local lê a página e obtém o token, então não protege contra o cenário descrito. A defesa contra navegador (Host e Origin, CSP) já existe e foi verificada pelo agente de segurança.

## Pendente, por prioridade

**Exige decisão fiscal ou sua (não alterei):**
1. Vigência: `vigencias.json` expira em 31/12/2026. Depois disso, art. 3º e art. 39 deixam de ser avaliados. Precisa de decisão do contador.
2. Dados fiscais e texto livre do analista vão a FreeLLMAPI e Gemini sem consentimento nem mascaramento. Precisa de política de privacidade e confirmação do plano do provedor.
3. Art. 3º compara carga com `abs() <= 0.01` e art. 39 com `quantize == 12`: o mesmo item pode ter conclusões opostas.
4. Documentação diz que o IPI fica fora da base (`regras.py`), mas `icms.py` o soma quando `indFinal=1`.

**Engenharia (próximas fases):**
5. Regra identificada pelo texto da mensagem (`codigo_de`); decisão do usuário amarrada ao texto do alerta.
6. Versão da regra calculada sobre o dataclass inteiro: corrigir uma vírgula invalida decisões já dadas.
7. Tolerâncias personalizadas não chegam a FCP, MVA, PMPF e cesta.
8. `alertas_cest` altera o dicionário recebido (validador impuro).
9. Modo demonstração é o padrão sem `--real`.
10. `painel.py` com cerca de 1000 linhas; `main.py` duplica parte do caso de uso.
11. Regras que não rodaram somem da cobertura (sem `orig`, sem `qCom × vUnCom`).
12. Valor inválido no item vira zero na soma dos totais.
13. SQLite em texto claro; consulta de CNPJ expõe relações comerciais; CI sem actions fixadas por SHA.

**Front-end:** ver `docs/avaliacao-equipe/05-frontend.md`. A reconstrução está em 4 fases (correções de foco, contraste e ordem; módulos ES; alertas estruturados por produto; cartões, `<dialog>` e teste ponta a ponta).

## Limites

Cobertura de testes não foi medida (`coverage` não instalado). Leitor de tela, Firefox/Safari, DPAPI e ACL no Windows e a retenção de dados nos provedores não foram verificados.
