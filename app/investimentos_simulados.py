"""Dados fictícios para o login simulado. O "Banco Exemplo" está nos dois serviços de propósito."""
from datetime import timedelta

from . import datas

BANCOS = {"belvo": {"b1": "Banco Exemplo", "b2": "Corretora Exemplo"}, "pluggy": {"p1": "Banco Exemplo", "p2": "Banco Digital Modelo"}}
CDBS = [("CDB Banco Exemplo 100% do CDI", 1011230, "2028-06-15"), ("LCI Banco Exemplo", 500000, "2027-09-01")]
GRUPOS = {
    "belvo": {("b1", "FIXED_INCOME_BANKING"): CDBS, ("b2", "VARIABLE_INCOME"): [("EXEM11", 1050000, None), ("EXEM3", 842050, None)],
              ("b2", "TREASURY_BOND"): [("Tesouro Selic 2029", 927415, "2029-03-01")], ("b2", "INVESTMENT_FUND"): [("Fundo Exemplo Multimercado", 608940, None)]},
    "pluggy": {("p2", "VARIABLE_INCOME"): [("PARC11", 784000, None), ("MUIT11", 366100, None), ("VEND4", 268800, None), ("DUAS11", 105000, None), ("NADA3", 45300, None)],
               ("p1", "FIXED_INCOME_BANKING"): CDBS, ("p2", "INVESTMENT_FUND"): [("Fundo Modelo Renda Fixa", 320000, None)]}}
# quantidade, cotação e compras: dia, quantidade (negativa é venda) e preço
MENSAIS = [(f"{2025 + (9 + n) // 12}-{(9 + n) % 12 + 1:02}-10", 5, 4980 + n * 19) for n in range(14)]
DETALHES = {"EXEM11": ("1000", 1050, 987), "EXEM3": ("550", 1531, None),
            "DUAS11": ("100", 1050, [("2026-03-12", 60, 1000), ("2026-08-05", 40, 1020)]), "VEND4": ("120", 2240, [("2026-02-03", 100, 2000), ("2026-05-19", 50, 2300), ("2026-10-07", -30, 2410)]),
            "PARC11": ("80", 9800, [("2026-09-14", 30, 9550)]), "MUIT11": ("70", 5230, MENSAIS), "NADA3": ("25", 1812, [])}
CODIGOS = dict(client_id="exemplo-de-codigo", segredo="exemplo", itens=["exemplo-banco-1", "exemplo-banco-2"])


def _detalhe(servico: str, nome: str) -> dict:
    if nome not in DETALHES:
        return {}
    quantidade, cotacao, resto = DETALHES[nome]
    d = dict(quantidade=quantidade, cotacao=cotacao, cotacao_em=datas.hoje().isoformat())
    return {"detalhe": d | (dict(pago=resto) if servico == "belvo" else
                            dict(compras=[dict(data=dia, venda=q < 0, quantidade=str(abs(q)), preco=p, total=abs(q) * p) for dia, q, p in resto]))}


def _posicao(nome: str) -> dict:
    """Um fundo com posição parada há 20 dias, para o aviso aparecer."""
    return dict(posicao=(datas.hoje() - timedelta(days=20)).isoformat()) if nome == "Fundo Exemplo Multimercado" else {}


def dados(servico: str) -> tuple[dict, dict]:
    agora = datas._agora().isoformat()
    return ({c: dict(nome=n, estado="valida", quando=agora) for c, n in BANCOS[servico].items()},
            {chave: [dict(nome=n, valor=v, vencimento=q) | _detalhe(servico, n) | _posicao(n) for n, v, q in itens] for chave, itens in GRUPOS[servico].items()})
