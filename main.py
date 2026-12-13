"""Interface de linha de comando do revisor fiscal."""
import argparse
import csv
import hashlib
from io import BytesIO
import json

from revisor_fiscal.conclusao import concluir
from pathlib import Path

from revisor_fiscal import tabela_loja
from revisor_fiscal.catalogs import carregar_ncm_cest
from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.fichas import validar_fichas
from revisor_fiscal.cest import CatalogoCEST
from revisor_fiscal.entrada import FINALIDADES, orientar_entrada
from revisor_fiscal.cbenef import carregar_edicoes
from revisor_fiscal.homologacao import comparar
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.tolerancias import PADRAO, carregar_tolerancias


def main(argv: list[str] | None = None) -> int:
    """Lê os argumentos, imprime um JSON e retorna o código de saída."""
    cli = argparse.ArgumentParser(description="Revisa NF-e modelo 55 destinada a empresa de SP.")
    cli.add_argument("--xml", type=Path, required=True)
    cli.add_argument("--regime-emitente", type=Regime, choices=[r for r in Regime if r != Regime.A_CONFIRMAR])
    cli.add_argument("--regime-destinatario", type=Regime, choices=list(Regime))
    cli.add_argument("--real", action="store_true", help="Usa os catálogos do painel e as verificações reais.")
    cli.add_argument("--ncm-cest-csv", type=Path,
                     help="Substitui a amostra demonstrativa por um CSV UTF-8 com cabeçalho ncm,cest.")
    cli.add_argument("--cbenef-json", type=Path, help="Catálogo local de edições cBenef SP.")
    cli.add_argument("--validade-cest-dias", type=int, default=90,
                     help="Idade máxima do snapshot CEST em dias (padrão: 90).")
    cli.add_argument("--finalidade", choices=sorted(FINALIDADES),
                     help="Finalidade da compra pela loja; orienta o CFOP de entrada e o crédito.")
    cli.add_argument("--cnae", help="CNAE principal do fornecedor (7 dígitos), como no painel.")
    cli.add_argument("--atividade", choices=["atacadista", "fabricante", "varejista", "outra"],
                     help="Atividade efetiva do fornecedor, como no painel.")
    cli.add_argument("--gabarito", type=Path, help="Compara a revisão real com critérios por item em JSON.")
    cli.add_argument("--tabela-loja", type=Path, help="CSV da tabela fiscal da loja (alíquota interna, ST, IVA-ST).")
    cli.add_argument("--fonte-tabela-loja", default="tabela informada na linha de comando",
                     help="Fonte declarada da tabela fiscal da loja.")
    cli.add_argument("--tolerancias-json", type=Path,
                     help="JSON com os limites aritméticos da revisão (padrão: R$ 0,01). Valores maiores pedem validação do contador.")
    args = cli.parse_args(argv)

    try:
        if args.gabarito and not args.real:
            raise ValueError("Use --real para homologar uma revisão.")
        xml = args.xml.read_bytes() if args.gabarito else None
        nota = ler_nfe(BytesIO(xml) if xml is not None else args.xml)
        if args.tabela_loja:
            tabela_loja.usar(tabela_loja.ler_csv(args.tabela_loja.read_bytes(), args.fonte_tabela_loja))
        parametros = {}
        if args.gabarito:
            gabarito = json.loads(args.gabarito.read_text(encoding="utf-8-sig"))
            hash_xml = hashlib.sha256(xml).hexdigest()
            if not isinstance(gabarito, dict) or gabarito.get("sha256_xml") != hash_xml:
                raise ValueError("Gabarito incompatível com o XML.")
            parametros = gabarito.get("parametros", {})
            if not isinstance(parametros, dict) or parametros.keys() - {"regime_emitente", "regime_destinatario", "contexto", "fichas"}:
                raise ValueError("Parâmetros inválidos no gabarito.")
        declaracoes = dict(parametros.get("contexto", {}) or {})
        for campo in ("cnae", "atividade"):
            informado = getattr(args, campo)
            if informado:
                if declaracoes.get(campo) not in (None, "", informado):
                    raise ValueError(f"{campo} diverge do contexto registrado no gabarito.")
                declaracoes[campo] = informado
        if (not isinstance(declaracoes, dict) or declaracoes.keys() - Contexto.__dataclass_fields__.keys()
                or any(not isinstance(v, str) for v in declaracoes.values())):
            raise ValueError("Contexto de operação inválido no gabarito.")
        contexto = Contexto(**declaracoes)
        fichas = parametros.get("fichas", {})
        validar_fichas(nota, fichas)
        regimes = {}
        for nome in ("regime_emitente", "regime_destinatario"):
            escolhido = getattr(args, nome)
            if nome in parametros:
                registrado = Regime(parametros[nome])
                if escolhido and escolhido != registrado:
                    raise ValueError(f"{nome} diverge do regime registrado no gabarito.")
                escolhido = registrado
            regimes[nome] = escolhido
        catalogo = carregar_ncm_cest(args.ncm_cest_csv) if args.ncm_cest_csv and nota.em_escopo else None
        raiz = Path(__file__).resolve().parent
        caminho_cbenef = args.cbenef_json or (raiz / "cbenef-sp-20260901.json" if args.real else None)
        edicoes = carregar_edicoes(caminho_cbenef) if caminho_cbenef and nota.em_escopo else ()
        cest = CatalogoCEST.carregar(raiz / "cest-confaz.json", args.validade_cest_dias) if args.real and nota.em_escopo else None
        tolerancias = carregar_tolerancias(args.tolerancias_json) if args.tolerancias_json else PADRAO
        emitente = regimes["regime_emitente"] or (nota.regime_emitente_xml() if nota.em_escopo else Regime.A_CONFIRMAR)
        resultado = revisar(
            nota, emitente, regimes["regime_destinatario"] or Regime.A_CONFIRMAR, contexto=contexto, fichas=fichas,
            ncm_cest=catalogo, edicoes_cbenef=edicoes, demonstracao=not args.real, catalogo_cest=cest,
            tolerancias=tolerancias, finalidade_compra=args.finalidade or "",
        )
        saida = resultado.para_saida(nota, demonstracao=not args.real)
        if args.real and resultado.status == "revisada":
            saida.update(uf_emitente=nota.uf_emitente, uf_fornecedor=nota.uf_fornecedor, finalidade_compra=args.finalidade, finalidade_nfe=nota.finalidade_nfe,
                         documento={"numero": nota.numero_nota, "serie": nota.serie, "chave": nota.chave,
                                    "referencias": list(nota.referencias)},
                         operacao={"tipo": nota.tipo_operacao, "natureza": nota.natureza_operacao})
            saida["orientacao_entrada"] = orientar_entrada(saida)
        if args.gabarito:
            saida["homologacao"] = comparar(resultado, gabarito, hash_xml)
    except (ValueError, OSError, csv.Error) as exc:
        print(json.dumps({"status": "erro", "erros": [str(exc)], "parecer": None}, indent=2))
        return 2
    if isinstance(saida, dict) and "itens" in saida:
        saida["conclusao"] = concluir(saida)  # mesma conclusão do painel e do histórico
    print(json.dumps(saida, indent=2))
    return 1 if args.gabarito and saida["homologacao"]["divergencias"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
