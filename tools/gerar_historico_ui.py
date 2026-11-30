"""Gera um banco local descartavel para verificar o reaproveitamento no painel."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

RAIZ = Path(__file__).resolve().parents[1]
NAMESPACE = "http://www.portalfiscal.inf.br/nfe"
CNPJ_FORNECEDOR = "12345678000190"


def criar_xml_fixture(origem: Path, destino: Path) -> None:
    """Copia o XML de exemplo e inclui CNPJ/cProd fixos para indexar produtos."""
    ET.register_namespace("", NAMESPACE)
    arvore = ET.parse(origem)
    emitir = arvore.find(f".//{{{NAMESPACE}}}emit")
    if emitir is None:
        raise ValueError("O XML de exemplo não contém emitente.")
    cnpj = emitir.find(f"{{{NAMESPACE}}}CNPJ")
    if cnpj is None:
        cnpj = ET.Element(f"{{{NAMESPACE}}}CNPJ")
        emitir.insert(0, cnpj)
    cnpj.text = CNPJ_FORNECEDOR
    for numero, detalhe in enumerate(arvore.findall(f".//{{{NAMESPACE}}}det"), start=1):
        produto = detalhe.find(f"{{{NAMESPACE}}}prod")
        if produto is None:
            continue
        codigo = produto.find(f"{{{NAMESPACE}}}cProd")
        if codigo is None:
            codigo = ET.Element(f"{{{NAMESPACE}}}cProd")
            produto.insert(0, codigo)
        codigo.text = f"UI-PROD-{numero:03d}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    arvore.write(destino, encoding="utf-8", xml_declaration=True)


def obter_resultado(xml: Path) -> dict[str, object]:
    """Executa a análise local de demonstração e retorna o JSON emitido."""
    processo = subprocess.run(
        [sys.executable, str(RAIZ / "main.py"), "--real", "--xml", str(xml)],
        cwd=RAIZ, check=True, capture_output=True, text=True, encoding="utf-8",
    )
    resultado = json.loads(processo.stdout)
    if resultado.get("status") != "revisada":
        raise RuntimeError(f"A análise do XML não foi concluída: {resultado.get('status')}.")
    return resultado


def popular_banco(banco: Path, xml: Path) -> list[int]:
    """Cria revisões com decisão igual, conflitante e contexto fiscal divergente."""
    sys.path.insert(0, str(RAIZ))
    from revisor_fiscal.historico import Historico
    from revisor_fiscal.parser import ler_nfe

    nota = ler_nfe(xml)
    if not nota.emissao:
        raise ValueError("O XML precisa informar a data de emissão.")
    resultado_base = obter_resultado(xml)
    resultado_base.update({
        "cnpj_emitente": nota.cnpj_emitente,
        "emissao": nota.emissao.isoformat(),
        "uf_emitente": nota.uf_emitente,
        "uf_destinatario": nota.uf_destinatario,
        "regime_emitente": str(nota.regime_emitente_xml()),
        "regime_destinatario": "a_confirmar",
        "modo_analise": "real",
        "itens": [asdict(item) for item in nota.itens],
    })
    alertas = resultado_base.get("alertas", [])
    alertas_por_item = {
        item.numero: next((a for a in alertas if a.startswith(f"Item {item.numero}:")), None)
        for item in nota.itens
    }
    if not alertas_por_item.get(1) or not alertas_por_item.get(2):
        raise ValueError("O XML de exemplo precisa gerar alertas para os itens 1 e 2.")

    historico = Historico(banco)
    revisoes: list[int] = []
    cenarios = [
        ("mesmos fatos - correto", 1, "correto", None),
        ("mesmos fatos - divergente", 1, "divergente", None),
        ("fiscal diferente - divergente", 1, "divergente", "SP000000"),
    ]
    for indice, (rotulo, numero, decisao, cbenef_alterado) in enumerate(cenarios, start=1):
        resultado = json.loads(json.dumps(resultado_base, ensure_ascii=False))
        resultado["hash_xml"] = hashlib.sha256(f"fixture-historico-ui-{indice}".encode()).hexdigest()
        resultado["alertas"] = [alertas_por_item[numero]]
        resultado["casos_semelhantes"] = []
        if cbenef_alterado:
            for item in resultado["itens"]:
                if item["numero"] == numero:
                    item["cbenef"] = cbenef_alterado
        identificador = historico.salvar(resultado, nota.emissao.isoformat(), nota.uf_emitente, nota=nota)
        historico.conferir(
            identificador, [alertas_por_item[numero]], True, decisao,
            f"Decisão sintética do cenário: {rotulo}.",
        )
        revisoes.append(identificador)
    return revisoes


def main(argumentos: Sequence[str] | None = None) -> int:
    """Gera um banco e um XML fixture em caminhos que ainda não existem."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", type=Path, required=True, help="Caminho novo do banco SQLite sintético.")
    parser.add_argument("--xml", type=Path, help="Caminho novo para o XML de importação.")
    opcoes = parser.parse_args(argumentos)
    banco = opcoes.banco.resolve()
    xml = (opcoes.xml or banco.with_suffix(".xml")).resolve()
    if banco.exists() or xml.exists():
        parser.error("Os caminhos do banco e do XML precisam estar livres; nenhum arquivo foi sobrescrito.")
    banco.parent.mkdir(parents=True, exist_ok=True)
    criar_xml_fixture(RAIZ / "exemplo.xml", xml)
    try:
        revisoes = popular_banco(banco, xml)
    except Exception:
        if xml.exists():
            xml.unlink()
        if banco.exists():
            banco.unlink()
        raise
    print(json.dumps({"banco": str(banco), "xml": str(xml), "revisoes": revisoes}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
