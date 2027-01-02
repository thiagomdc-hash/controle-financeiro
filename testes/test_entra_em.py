"""A receita diz a conta e o tipo em que o dinheiro entrou. Tudo fictício, com hoje em 18/03/2027."""
import pytest

from app import historico, regras, rendimento
from app.regras import Recusa
from testes.test_tipos import NOVA, mover, planilha, por_tipo  # noqa: F401


def origem(con, u, nome="Salário"):
    return next(c["id"] for c in regras.listar_categorias(con, u) if c["nome"] == nome)


def receber(con, u, entra, valor=2850000, de="Salário", data="2027-03-10", pedido="pedido-da-receita", **mais):
    return historico.receber(con, u, dict(tipo="receita", valor=valor, data=data, descricao="", conta_id=None, destino_id=None, categoria_id=origem(con, u, de), previsto=False, pedido=pedido, entra=entra) | mais)


saldos = lambda con, u: {t: c["saldo"] for t, c in por_tipo(con, u).items()}


def test_entra_no_tipo_escolhido_e_conta_como_receita(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)["corrente"]["id"]
    for _ in range(2):  # tocar duas vezes grava uma só
        l = receber(con, ana, dict(conta_id=c, tipo="poupanca"), 1000)
    assert (l["tipo"], saldos(con, ana)) == ("receita", dict(corrente=200000, poupanca=1000, investimento=500000))
    assert [x["valor"] for x in regras.listar_lancamentos(con, ana, "2027-03")["itens"] if x["tipo"] == "receita"] == [1000]


def test_tipo_que_a_conta_nao_tinha_nasce_com_o_dinheiro(con, ana):
    regras.criar_cadastro(con, ana, NOVA | dict(tipos=[dict(tipo="corrente", saldo=200000)]))
    receber(con, ana, dict(conta_id=por_tipo(con, ana)["corrente"]["id"], tipo="investimento"), 7000, data="2027-03-18")
    assert saldos(con, ana) == dict(corrente=200000, investimento=7000)


def test_recusa_nao_deixa_conta_pela_metade(con, ana):
    regras.criar_cadastro(con, ana, NOVA | dict(tipos=[dict(tipo="corrente", saldo=200000)]))
    with pytest.raises(Recusa):
        receber(con, ana, dict(conta_id=por_tipo(con, ana)["corrente"]["id"], tipo="investimento"), 0)
    assert set(por_tipo(con, ana)) == {"corrente"}


def test_banco_da_planilha_recebe_e_o_total_sobe_so_o_valor(con, ana, planilha):
    antes = historico.resumo(con, ana, "2027-03")["saldo_total"]
    receber(con, ana, dict(banco="Azul", parte="investimento"), 5000)
    assert historico.resumo(con, ana, "2027-03")["saldo_total"] == antes + 5000
    assert por_tipo(con, ana)["investimento"]["saldo"] == 905000


def test_corrigir_o_tipo_leva_o_dinheiro_junto(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)["corrente"]["id"]
    l = receber(con, ana, dict(conta_id=c), 1000)
    historico.corrigir(con, ana, l["id"], dict(valor=1500, data="2027-03-10", descricao="", conta_id=None, destino_id=None, categoria_id=l["categoria_id"], entra=dict(conta_id=c, tipo="investimento")))
    assert saldos(con, ana) == dict(corrente=200000, poupanca=0, investimento=501500)


def test_salario_no_investimento_e_aporte_e_dividendo_e_rendimento(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    i = por_tipo(con, ana)["investimento"]["id"]
    receber(con, ana, dict(conta_id=i), 100000)
    receber(con, ana, dict(conta_id=i), 700, "Juros e dividendos", pedido="pedido-dividendo")
    r = rendimento.informar(con, ana, "2027-03", [dict(conta_id=i, banco=None, saldo=601000)])
    assert (r["total"]["aportes"], r["total"]["aplicado"], r["total"]["rendeu"]) == (100000, 600000, 1000)
    assert r["total"]["medio"] == round(500000 + 100000 * 22 / 31)  # do dia 10 ao 31
    assert [l["valor"] for l in r["lancamentos"]] == [100000]
    assert historico.resumo(con, ana, "2027-03")["aportes"] == 100000


def test_categoria_diz_se_e_rendimento(con, ana):
    regras.criar_categoria(con, ana, dict(nome="Proventos de FII", cor="#60a2d8", tipo="receita"))
    assert {c["nome"] for c in regras.listar_categorias(con, ana) if c["rende"]} == {"Juros e dividendos", "Proventos de FII"}


def test_conta_de_outra_pessoa_nao_recebe(con, ana, bia):
    regras.criar_cadastro(con, bia, NOVA)
    with pytest.raises(Recusa):
        receber(con, ana, dict(conta_id=por_tipo(con, bia)["corrente"]["id"], tipo="investimento"))


def test_so_receita_usa_entra(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    with pytest.raises(Recusa):
        receber(con, ana, dict(conta_id=por_tipo(con, ana)["corrente"]["id"]), tipo="gasto")
