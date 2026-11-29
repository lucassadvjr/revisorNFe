"""Homologação por item contra expectativas explícitas e vinculadas ao XML."""
import re

from .reviewer import Resultado


def comparar(resultado: Resultado, gabarito: dict, hash_xml: str) -> dict:
    """Compara somente critérios registrados, preservando o resultado da revisão."""
    if not isinstance(gabarito, dict) or gabarito.get("sha256_xml") != hash_xml:
        raise ValueError("O gabarito deve identificar exatamente o XML por SHA-256.")
    criterios = gabarito.get("criterios")
    if not isinstance(criterios, list) or not criterios or resultado.status != "revisada":
        raise ValueError("A homologação exige uma nota revisada e critérios preenchidos.")
    itens = {i["numero"]: i for i in resultado.itens}
    verificacoes = []
    vistos = set()
    for criterio in criterios:
        if not isinstance(criterio, dict):
            raise ValueError("Critério inválido.")
        numero = criterio.get("item")
        campo = criterio.get("campo")
        esperado = criterio.get("esperado")
        if type(numero) is not int or numero not in itens or not isinstance(campo, str):
            raise ValueError("Item ou campo de homologação inválido.")
        item = itens[numero]
        trecho = criterio.get("trecho")
        if campo in ("alerta", "erro"):
            if type(esperado) is not bool or not isinstance(trecho, str) or not trecho.strip():
                raise ValueError("Alerta e erro exigem trecho e valor esperado booleano.")
            prefixo = f"Item {numero}: "
            mensagens = resultado.alertas if campo == "alerta" else resultado.erros
            observado = any(m.startswith(prefixo) and trecho in m[len(prefixo):] for m in mensagens)
        else:
            if not isinstance(esperado, str) or not esperado or trecho is not None:
                raise ValueError("Informe o valor textual esperado para o campo.")
            if campo == "carga_nominal_xml":
                if not re.fullmatch(r"[0-9]{1,3}\.\d{2}", esperado):
                    raise ValueError("Informe a carga percentual com duas casas decimais.")
                observado = item.get(campo)
            elif campo.startswith("cobertura.") and campo[10:] in item.get("cobertura", {}):
                observado = item["cobertura"][campo[10:]]
            else:
                raise ValueError(f"Campo de homologação desconhecido: {campo}")
        identificador = (numero, campo, trecho)
        if identificador in vistos:
            raise ValueError("Critério duplicado no gabarito.")
        vistos.add(identificador)
        verificacoes.append({**criterio, "observado": observado, "conforme": esperado == observado})
    divergencias = sum(not v["conforme"] for v in verificacoes)
    return {"criterios": verificacoes, "total": len(verificacoes), "divergencias": divergencias}
