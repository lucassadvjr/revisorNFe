"""Pergunta, motivo e opções de decisão que o painel apresenta ao analista para cada categoria de alerta.

Contrato com a interface: o front exibe estes textos; não os reconhece nem os redige. As opções são
declarações do revisor sobre documentação, nunca conclusões do motor. Categorias em `regras.categoria_de`.
"""
import re

PENDENTE = "Ainda não tenho documentação suficiente."
FONTE_ART39 = "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"

_OPCOES = {
    "art39": ["A ficha confirma a descrição prevista no inciso.",
              "A descrição da ficha difere da prevista no inciso.",
              "Há outro benefício fiscal a verificar para esta operação.", PENDENTE],
    "predbc": ["A carga efetiva corresponde ao benefício declarado; só o pRedBC está preenchido errado.",
               "A carga efetiva não corresponde ao benefício declarado.",
               "Solicitei ao fornecedor a correção ou a carta de correção.", PENDENTE],
    "origem": ["A FCI ou o cadastro confirma a origem declarada.",
               "A origem declarada não confere com a mercadoria.", PENDENTE],
    "st_entrada": ["A mercadoria não está sujeita à ST em SP nesta data.",
                   "A mercadoria está sujeita à ST; o recolhimento na entrada foi providenciado.",
                   "Havia acordo e pedi ao fornecedor a NF complementar com o ICMS-ST.", PENDENTE],
    "cest": ["Nenhuma das referências consultadas corresponde à mercadoria.", PENDENTE],
    "cbenef": ["O documento consultado sustenta o benefício declarado.",
               "O documento consultado indica tratamento diferente do declarado.", PENDENTE],
    "regime": ["Optante pelo Simples Nacional na emissão.", "MEI na emissão.", "Regime normal na emissão.", PENDENTE],
    "carga": ["O XML contém a alíquota e a redução. Solicito revisão da leitura.",
              "O XML não traz os dois percentuais necessários.", PENDENTE],
    "geral": ["Conferi a documentação e ela confirma o dado do XML.",
              "A documentação consultada diverge do XML.", PENDENTE],
}

_PERGUNTAS = {
    "predbc": ("A carga efetiva corresponde ao benefício que o fornecedor declarou?",
               "O ICMS destacado confere com vBC × pICMS, mas o pRedBC traz a base aplicada. "
               "A decisão é sobre a carga, não sobre o campo."),
    "origem": ("A origem declarada confere com a mercadoria e a FCI?",
               "A alíquota interestadual de 4% depende da origem (importado ou conteúdo de importação acima de 40%)."),
    "st_entrada": ("A mercadoria está sujeita à ST em SP na data da entrada?",
                   "O item tem CEST e veio de outra UF sem retenção. Com convênio ou protocolo, a retenção cabia ao "
                   "fornecedor (NF complementar); sem acordo, o recolhimento na entrada cabe à loja."),
    "cest": ("Qual descrição do catálogo de CEST corresponde à mercadoria?",
             "O Revisor compara o NCM e o CEST do XML. A descrição e o segmento distinguem os candidatos."),
    "cbenef": ("Qual dispositivo sustenta o código de benefício para este produto e esta operação?",
               "Localizar o código na tabela é uma etapa. A descrição do produto e as condições da operação decidem a aplicação."),
    "regime": ("Qual era o regime do estabelecimento na data de emissão?",
               "O regime usado na revisão pode alterar o resultado desta conferência."),
}


def orientacao_de(categoria: str, texto: str) -> dict:
    """Devolve {pergunta, motivo, fonte?, opcoes, incluir_candidatos_cest} para a categoria do alerta."""
    if categoria == "art39":
        inciso = re.search(r"inciso ([IVXL]+)\b", texto)
        pergunta = ("A descrição da ficha técnica corresponde à mercadoria prevista "
                    + (f"no inciso {inciso[1]}" if inciso else "no inciso indicado em cada item") + "?")
        motivo = ("O art. 39 trata de saídas internas de produtos alimentícios especificados. "
                  "O NCM e a carga de 12% são indícios para essa verificação.")
        return {"pergunta": pergunta, "motivo": motivo, "fonte": FONTE_ART39,
                "opcoes": list(_OPCOES["art39"]), "incluir_candidatos_cest": False}
    pergunta, motivo = _PERGUNTAS.get(categoria) or (
        "Qual dado permite esclarecer este apontamento?", re.split(r"https?:", texto)[0].strip())
    return {"pergunta": pergunta, "motivo": motivo,
            "opcoes": list(_OPCOES.get(categoria, _OPCOES["geral"])),
            "incluir_candidatos_cest": categoria == "cest"}
