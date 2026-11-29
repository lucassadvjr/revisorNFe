"""Homologação por item contra expectativas explícitas e vinculadas ao XML."""
import re

from .regras import codigo_de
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
        codigo = criterio.get("codigo")
        if campo in ("alerta", "erro"):
            # O código estável é preferível: sobrevive a mudanças de redação. O trecho continua aceito.
            if type(esperado) is not bool or (trecho is None) == (codigo is None):
                raise ValueError("Alerta e erro exigem valor esperado booleano e exatamente um entre código e trecho.")
            if not isinstance(trecho or codigo, str) or not (trecho or codigo).strip():
                raise ValueError("Informe um código ou trecho não vazio.")
            prefixo = f"Item {numero}: "
            mensagens = resultado.alertas if campo == "alerta" else resultado.erros
            if codigo is not None:
                observado = any(m.startswith(prefixo) and codigo_de(m) == codigo for m in mensagens)
            else:
                observado = any(m.startswith(prefixo) and trecho in m[len(prefixo):] for m in mensagens)
        else:
            if not isinstance(esperado, str) or not esperado or trecho is not None or codigo is not None:
                raise ValueError("Informe o valor textual esperado para o campo.")
            if campo == "carga_nominal_xml":
                if not re.fullmatch(r"[0-9]{1,3}\.\d{2}", esperado):
                    raise ValueError("Informe a carga percentual com duas casas decimais.")
                observado = item.get(campo)
            elif campo.startswith("cobertura.") and campo[10:] in item.get("cobertura", {}):
                observado = item["cobertura"][campo[10:]]
            else:
                raise ValueError(f"Campo de homologação desconhecido: {campo}")
        identificador = (numero, campo, trecho, codigo)
        if identificador in vistos:
            raise ValueError("Critério duplicado no gabarito.")
        vistos.add(identificador)
        verificacoes.append({**criterio, "observado": observado, "conforme": esperado == observado})
    divergencias = sum(not v["conforme"] for v in verificacoes)
    return {"criterios": verificacoes, "total": len(verificacoes), "divergencias": divergencias}
