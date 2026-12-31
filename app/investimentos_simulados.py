"""Dados fictícios para o login simulado. O "Banco Exemplo" está nos dois serviços de propósito."""
from . import datas

BANCOS = {"belvo": {"b1": "Banco Exemplo", "b2": "Corretora Exemplo"}, "pluggy": {"p1": "Banco Exemplo", "p2": "Banco Digital Modelo"}}
CDBS = [("CDB Banco Exemplo 100% do CDI", 1011230, "2028-06-15"), ("LCI Banco Exemplo", 500000, "2027-09-01")]
GRUPOS = {
    "belvo": {("b1", "FIXED_INCOME_BANKING"): CDBS, ("b2", "VARIABLE_INCOME"): [("EXEM11", 1050000, None), ("EXEM3", 842050, None)],
              ("b2", "TREASURY_BOND"): [("Tesouro Selic 2029", 927415, "2029-03-01")], ("b2", "INVESTMENT_FUND"): [("Fundo Exemplo Multimercado", 608940, None)]},
    "pluggy": {("p1", "FIXED_INCOME_BANKING"): CDBS, ("p2", "INVESTMENT_FUND"): [("Fundo Modelo Renda Fixa", 320000, None)]}}
CODIGOS = dict(client_id="exemplo-de-codigo", segredo="exemplo", itens=["exemplo-banco-1", "exemplo-banco-2"])


def dados(servico: str) -> tuple[dict, dict]:
    agora = datas._agora().isoformat()
    return ({c: dict(nome=n, estado="valida", quando=agora) for c, n in BANCOS[servico].items()},
            {chave: [dict(nome=n, valor=v, vencimento=q) for n, v, q in itens] for chave, itens in GRUPOS[servico].items()})
