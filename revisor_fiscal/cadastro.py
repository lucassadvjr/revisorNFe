"""Dados complementares para a triagem do art. 39 do Anexo II."""
from dataclasses import dataclass
import json
import re
from urllib.request import urlopen


def consultar_cadastro(cnpj: str, fonte: str = "BrasilAPI") -> dict:
    """Consulta apenas o estabelecimento solicitado e filtra os campos públicos."""
    if not re.fullmatch(r"[0-9A-Z]{12}[0-9]{2}", cnpj):
        raise ValueError("A consulta exige CNPJ de 14 posições.")
    endpoints = {"BrasilAPI": "https://brasilapi.com.br/api/cnpj/v1/", "CNPJ.ws": "https://publica.cnpj.ws/cnpj/"}
    with urlopen(endpoints[fonte] + cnpj, timeout=8) as resposta:
        dados = json.loads(resposta.read(512_000))
    if fonte == "CNPJ.ws":
        estabelecimento = dados.get("estabelecimento") if isinstance(dados, dict) else None
        if not isinstance(estabelecimento, dict) or not isinstance(estabelecimento.get("atividade_principal"), dict):
            raise ValueError("Estabelecimento ausente.")
        principal = estabelecimento["atividade_principal"]
        dados = {"cnpj": estabelecimento.get("cnpj"), "cnae_fiscal": principal.get("id"),
                 "cnae_fiscal_descricao": principal.get("descricao"),
                 "cnaes_secundarios": estabelecimento.get("atividades_secundarias")}
    if not isinstance(dados, dict) or str(dados.get("cnpj")) != cnpj:
        raise ValueError("Cadastro divergente.")
    codigo = str(dados.get("cnae_fiscal", ""))
    if re.fullmatch(r"[0-9]{6}", codigo):
        codigo = codigo.zfill(7)
    if not re.fullmatch(r"[0-9]{7}", codigo):
        raise ValueError("CNAE principal indisponível.")
    secundarios = dados.get("cnaes_secundarios") or []
    if not isinstance(secundarios, list):
        raise ValueError("Lista de atividades secundárias inválida.")
    return {"fonte": fonte, "codigo": codigo, "descricao": dados.get("cnae_fiscal_descricao"),
            "secundarios": [str(c.get("descricao") or c.get("codigo")) for c in
                            secundarios if isinstance(c, dict) and (c.get("descricao") or c.get("codigo"))]}


@dataclass(frozen=True)
class Contexto:
    cnae: str = ""
    atividade: str = ""

    def __post_init__(self) -> None:
        if self.cnae and not re.fullmatch(r"[0-9]{7}", self.cnae):
            raise ValueError("Informe sete dígitos para o CNAE principal.")
        if self.atividade not in ("", "atacadista", "fabricante", "varejista", "outra"):
            raise ValueError("Opção inválida nos dados da operação.")

    def avaliar(self) -> list[str]:
        """Descreve a atividade e a premissa de triagem adotada."""
        achados = []
        if self.cnae:
            perfil = {"46": "comércio atacadista", "47": "comércio varejista"}.get(self.cnae[:2], "outra divisão; conferir subclasse")
            achados.append(f"CNAE principal informado {self.cnae}: {perfil}. Confirmar o cadastro na emissão.")
        if self.atividade:
            achados.append(f"Atividade efetiva declarada: {self.atividade}.")
        if self.atividade in ("varejista", "outra"):
            achados.append("A atividade declarada não demonstra a condição de fabricante ou atacadista.")
        if self.atividade == "atacadista":
            achados.append("Perfil atacadista considerado apto por premissa da triagem.")
        return achados
