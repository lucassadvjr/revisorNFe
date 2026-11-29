"""Validação das informações de composição declaradas pelo revisor."""
from .models import Nota


def validar_fichas(nota: Nota, fichas: dict[str, str]) -> None:
    """Confere as respostas permitidas por item e NCM."""
    if not isinstance(fichas, dict):
        raise ValueError("Fichas inválidas.")
    opcoes = {"07032090": ("Somente alho", "Com ingredientes adicionados"),
              "07122000": ("Secagem natural", "Secagem mecânica", "Fresca")}
    permitidas = {str(item.numero): opcoes.get(item.ncm, ()) for item in nota.itens}
    if any(valor not in permitidas.get(numero, ()) for numero, valor in fichas.items()):
        raise ValueError("Ficha incompatível com o item.")


def aplicar_ficha(item: dict[str, object], ficha: str) -> str:
    """Registra a declaração e produz o alerta referente ao item."""
    item["ficha_declarada"] = ficha
    mensagem = {"Com ingredientes adicionados": "Verificar se a composição afasta a redução para alho.",
                "Fresca": "Conferir divergência com o NCM declarado de cebola seca.",
                "Secagem mecânica": "Conferir a restrição à isenção para cebola seca mecanicamente."}.get(ficha, "Conferir documentação do produto na emissão.")
    return f"Item {item['numero']}: ficha declarada: {ficha}. {mensagem}"
