"""Snapshot de implementação: mudanças em aritmética fiscal exigem nova versão."""
import hashlib
import inspect

from revisor_fiscal import icms
from revisor_fiscal.regras import REGRAS


# Chave: (código da regra, versão aprovada). Ao mudar a lógica, incremente a
# versão em REGRAS e registre aqui o novo hash; não substitua hashes anteriores.
LOGICA_APROVADA = {
    ("ICMS_PROPRIO", 1): "c31dbd56be60da2f426026bcdff385030bd79c650d3f083cdbe7aa46e28f3c17",
    ("BASE_ICMS", 1): "7605e69ce5ddbecf54542ca4549aca16db9f89f952033f4391434760bae313b9",
    ("ICMS_ST", 1): "c4f3b45b392240b2ef79c16658fe302fe0c2325f4396345b1d025d8d22b8df0b",
    ("ICMS_PROPRIO", 2): "a437ed9b4f36be6a3f8e262684fedce6c952c8abd5bfd47d58acf325ca827b73",
    ("BASE_ICMS", 2): "3f6e1f022954b805365e5145fa69f07161450719acc47872ddd35340eb165e65",
    ("ICMS_ST", 2): "89d3f018289534fcab59c026790a728f40514a9c356aff010fb98af7ee9edd5f",
    ("ICMS_PROPRIO", 3): "293dea625ad8ad443ef90ccf5282964b96148196028e800b20d81b0fe146eed5",
    ("BASE_ICMS", 3): "9a598a63bb7dbc6b7c8ecea7c74a9597b5c054046d91578d9dc0c6b4357355fe",
    ("ICMS_ST", 3): "738e83992ef5698e4f383246684d068318c66c0e583340aa6aaf39e4b1ca5d08",
}


def _hash_logica(*funcoes) -> str:
    codigo = "\n".join(inspect.getsource(funcao) for funcao in funcoes)
    return hashlib.sha256(codigo.encode("utf-8")).hexdigest()


def test_logica_aritmetica_exige_incremento_de_versao():
    implementacoes = {
        "ICMS_PROPRIO": (icms.conferir_icms, icms._dec),
        "BASE_ICMS": (icms.conferir_base_icms, icms._dec),
        "ICMS_ST": (icms.conferir_icms_st, icms._dec),
    }
    for codigo, funcoes in implementacoes.items():
        versao = REGRAS[codigo].versao
        assert (codigo, versao) in LOGICA_APROVADA, f"Registre a nova versão de {codigo}."
        assert _hash_logica(*funcoes) == LOGICA_APROVADA[(codigo, versao)], (
            f"A lógica de {codigo} mudou sem atualização controlada da versão."
        )
