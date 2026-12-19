# Revisor fiscal

Revisão de NF-e modelo 55 para empresas destinatárias de SP.

- Use Python 3.11+, type hints e docstrings nas funções públicas.
- Mantenha os validadores puros e retornando listas de mensagens.
- Leia XML com ElementTree. Documente qualquer mudança de dependência.
- Mantenha segredos fora do código. Use variáveis de ambiente em futuros adaptadores.
- Indique a fonte oficial e o trabalho pendente junto de cada regra simplificada.
- Antes de concluir, rode `pytest -v` e verifique o JSON do comando de exemplo no README.
- Ao mudar regras, meça um lote real (fora do repositório) com `python tools/medir_lote.py LOTE --base BASE.json`: a taxa "sem conclusão" não pode subir mais de 0,5 p.p. sem justificativa no CHECKPOINT.md.
