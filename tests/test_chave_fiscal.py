"""Auditoria A22: decisões, fontes e fundamentos não podem migrar entre itens de mesmo NCM e perfil fiscal distinto."""
import json
import subprocess
from pathlib import Path

import pytest

from revisor_fiscal.llm_analyzer import ParecerInconsistente, _ler_parecer
from revisor_fiscal.lotes_parecer import grupos
from revisor_fiscal.pesquisa_ia import _ancoras, _menciona_item
from revisor_fiscal.pesquisa_web import fonte_especifica

RAIZ = Path(__file__).resolve().parents[1]
BISCOITO = {"numero": 1, "descricao": "BISCOITO RECHEADO", "ncm": "19059090", "cest": "1704600", "cst": "60",
            "cfop": "5405", "origem": "0", "cbenef": None}
SALGADINHO = {**BISCOITO, "numero": 2, "descricao": "SALGADINHO EXTRUSADO", "cest": "1705300", "cst": "00",
              "cfop": "5102", "origem": "2"}


def test_chave_fiscal_separa_perfis_e_ignora_numero_e_descricao():
    from revisor_fiscal.chave_fiscal import chave_fiscal
    assert chave_fiscal(BISCOITO) != chave_fiscal(SALGADINHO)
    assert chave_fiscal(BISCOITO) == chave_fiscal({**BISCOITO, "numero": 9, "descricao": "OUTRO NOME"})
    assert chave_fiscal(BISCOITO, {"uf_emitente": "SP"}) != chave_fiscal(BISCOITO, {"uf_emitente": "GO"})
    assert chave_fiscal({**BISCOITO, "cest": "17.046.00"}) == chave_fiscal(BISCOITO)


def test_codigos_citados_reconhecem_cest_pontuado_e_cbenef():
    from revisor_fiscal.chave_fiscal import cbenefs_citados, cests_citados
    assert cests_citados("Item 17.046.00 e CEST 1705300; NCM 1905.90.90; Lei 13.918/2009") == {"1704600", "1705300"}
    assert cbenefs_citados("cBenef sp020390 e GO821019; processo SP123") == {"SP020390", "GO821019"}


def test_excerto_de_outro_cest_nao_ancora_o_item():
    excerto = "Item 17.046.00 - Biscoitos e bolachas derivados de farinha de trigo, NCM 1905.90.90, exceto salgadinhos"
    assert _menciona_item(excerto, _ancoras(BISCOITO))
    assert not _menciona_item(excerto, _ancoras(SALGADINHO))
    assert _menciona_item(excerto, _ancoras({**BISCOITO, "cest": None}))      # sem CEST declarado, o NCM ancora
    outro_cbenef = "Código SP020390: redução prevista no art. 39 do Anexo II, NCM 1905.90.90"
    assert not _menciona_item(outro_cbenef, _ancoras({**BISCOITO, "cest": None, "cbenef": "SP020410"}))


FONTE_CEST = {"codigo": "cest-17046-1905", "dispositivo": "Conv. ICMS 142/2018, Anexo II (17.046.00)",
              "resumo": "Biscoitos 17.046.00", "ncm": "19059090", "regra": "NCM_CEST", "itens": [1, 2]}


def test_fonte_de_cest_vinculada_por_ncm_nao_vale_para_outro_cest():
    assert fonte_especifica(FONTE_CEST, "NCM_CEST", BISCOITO)
    assert not fonte_especifica(FONTE_CEST, "NCM_CEST", SALGADINHO)
    sem_cest_no_texto = {**FONTE_CEST, "dispositivo": "Conv. ICMS 142/2018, Anexo II", "resumo": "Biscoitos"}
    assert not fonte_especifica(sem_cest_no_texto, "NCM_CEST", SALGADINHO)
    assert fonte_especifica(FONTE_CEST, "NCM_CEST", {**SALGADINHO, "cest": None})  # sem CEST: segue o NCM


def _dados(fundamento_2: dict) -> tuple[str, dict]:
    fonte = {**FONTE_CEST, "geral": False, "dispositivo": "Conv. ICMS 142/2018, Anexo XVII"}
    itens = [{**BISCOITO, "cobertura": {"CEST": "localizado"}}, {**SALGADINHO, "cobertura": {"CEST": "localizado"}}]
    base = {"regra": "CEST", "evidencia": "NCM 1905.90.90 declarado.", "interpretacao": "Produto do segmento 17.",
            "conclusao": "Compatível nas verificações executadas.", "certeza": "comprovado", "para_concluir": "",
            "fontes": ["cest-17046-1905"], "cenarios": []}
    um = {**base, "item": 1, "criterio": "Conv. ICMS 142/2018, Anexo XVII, CEST 17.046.00 (biscoitos)."}
    resposta = json.dumps({"parecer": "ok", "fontes_citadas": ["cest-17046-1905"],
                           "fundamentos": [um, {**base, "item": 2, **fundamento_2}]})
    return resposta, {"itens": itens, "fontes_legais": [fonte], "erros": [], "alertas": []}


def test_fundamento_com_cest_de_outro_item_e_recusado():
    resposta, dados = _dados({"criterio": "Conv. ICMS 142/2018, Anexo XVII, CEST 17.046.00 (biscoitos)."})
    with pytest.raises(ParecerInconsistente, match="outro item"):
        _ler_parecer(resposta, dados)
    resposta, dados = _dados({"criterio": "Conv. ICMS 142/2018, Anexo XVII, CEST 17.053.00 (salgadinhos)."})
    assert _ler_parecer(resposta, dados)


def test_grupos_mantem_juntos_itens_de_mesma_chave_fiscal():
    def it(n, cest, cst, cfop, cbenef, origem):
        return {"numero": n, "descricao": f"PRODUTO {n}", "ncm": "19059090", "cest": cest, "cst": cst, "cfop": cfop,
                "cbenef": cbenef, "origem": origem, "cobertura": {"CEST": "inconclusivo"}}
    itens = [it(1, "1704600", "60", "5405", None, "0"), it(2, None, "20", "5102", "SP020390", "2"),
             it(3, "1704600", "60", "5405", None, "0"), it(4, None, "20", "5102", "SP020390", "2")]
    dados = {"itens": itens, "erros": [], "alertas": [f"Item {n}: alerta" for n in range(1, 5)],
             "fontes_legais": [{"codigo": "cest-1905", "ncm": "19059090", "regra": "NCM_CEST", "itens": [1, 2, 3, 4]}]}
    partes = [sorted(i["numero"] for i in g["itens"]) for g in grupos(dados)]
    assert sorted(partes) == [[1, 3], [2, 4]]


def test_painel_nao_funde_incisos_distintos_do_art39():
    script = r"""
import {readFileSync} from "node:fs";
const fonte = readFileSync(process.argv[1], "utf8");
const pegar = nome => { const i = fonte.indexOf("function " + nome); let d = 0;
  for (let k = fonte.indexOf("{", i); k < fonte.length; k++) { if (fonte[k] === "{") d++;
    else if (fonte[k] === "}" && --d === 0) return fonte.slice(i, k + 1); } };
const codigo = ["indexarAchados", "numeroDoApontamento", "agruparMensagens"].map(pegar).join("\n");
const agrupar = new Function("estadoPainel", codigo + "; return agruparMensagens;")({resultado: null});
const sufixo = " (carga de 12%). Confirmar a descrição exigida pelo inciso.";
const m = n => `Item ${n}: Hipótese SP020390, art. 39, inciso ${["I", "XIII", "I"][n - 1]}` + sufixo;
const resultado = {achados: [1, 2, 3].map(n => ({mensagem: m(n), item: n, codigo: "ART39_HIPOTESE", severidade: "alerta"}))};
console.log(JSON.stringify([...agrupar([m(1), m(2), m(3)], resultado)].map(g => g.ocorrencias.map(o => o.numero))));
"""
    try:
        saida = subprocess.run(["node", "--input-type=module", "-e", script, str(RAIZ / "web/js/alertas.js")],
                               capture_output=True, text=True, timeout=30, check=True).stdout
    except FileNotFoundError:
        pytest.skip("node indisponível")
    assert sorted(json.loads(saida)) == [["1", "3"], ["2"]]


# --- Autocrítica do Sprint 2 ---
def test_grupos_nao_partem_uma_chave_quando_ha_fronteira():
    def it(n, cest):
        return {"numero": n, "descricao": f"P{n}", "ncm": "19059090", "cest": cest, "cst": "60", "cfop": "5405",
                "cbenef": None, "origem": "0", "cobertura": {"CEST": "inconclusivo"}}
    itens = [it(1, "1704600"), it(2, "1704600"), it(3, "1704600"), it(4, "1705300")]
    dados = {"itens": itens, "erros": [], "alertas": [], "fontes_legais": []}
    assert sorted(sorted(i["numero"] for i in g["itens"]) for g in grupos(dados, limite=3)) == [[1, 2, 3], [4]]


def test_cbenef_citado_so_com_prefixo_de_uf():
    from revisor_fiscal.chave_fiscal import cbenefs_citados
    assert cbenefs_citados("Processo AB123456 e protocolo XX000001; cBenef PR123456") == {"PR123456"}


def test_fundamento_com_cest_alheio_sem_pontos_tambem_e_recusado():
    for grafia in ("1704600", "17 046 00", "17.046-00"):
        resposta, dados = _dados({"criterio": f"Conv. ICMS 142/2018, Anexo XVII, segmento {grafia} (biscoitos)."})
        with pytest.raises(ParecerInconsistente, match="outro item"):
            _ler_parecer(resposta, dados)


def test_fundamento_que_compara_com_o_outro_item_nomeado_e_aceito():
    resposta, dados = _dados({"criterio": "Conv. ICMS 142/2018, Anexo XVII, CEST 17.053.00; difere do item 1 "
                                          "(CEST 17.046.00, biscoitos)."})
    assert _ler_parecer(resposta, dados)
