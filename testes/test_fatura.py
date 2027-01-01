"""A fatura com valor informado: as compras ficam dentro dela, e nada conta duas vezes. Tudo fictício, com hoje em 18/03/2027."""
from datetime import date

import pytest

from app import cartoes, exportar, painel, regras
from app.regras import Recusa
from testes.test_cartoes import azul, cartao, comprar, faturas  # noqa: F401
from testes.test_exportar_e_backup import ler_csv
from testes.test_regras import saldo


@pytest.fixture
def roxo(con, ana, azul):
    """Vence dia 25, melhor dia 19: o que se compra até 18/03 vence em 25/03."""
    return cartao(con, ana, azul, vence=25, melhor=19)


def cat(con, u, nome):
    return next(c["id"] for c in regras.listar_categorias(con, u) if c["nome"] == nome)


def por_nome(p):
    return {c["nome"]: (c["valor"], c["previsto"]) for c in p["categorias"]}


def pagar(con, u, k, conta, mes="2027-03", data="2027-03-18", pedido="pagar-fatura"):
    return cartoes.pagar(con, u, k, mes, dict(conta_id=conta, data=data, pedido=pedido))


def fatura(con, u, k, mes="2027-03"):
    return next(f for f in faturas(con, u, k) if f["mes"] == mes)


def exemplo(con, ana, roxo):
    """A fatura de 10 mil com 2 mil de moradia, 3 mil de mercado e mil de lazer."""
    cartoes.informar(con, ana, roxo, "2027-03", 1000000)
    for valor, nome in ((200000, "Moradia"), (300000, "Mercado"), (100000, "Lazer")):
        comprar(con, ana, roxo, valor, data="2027-03-10", categoria_id=cat(con, ana, nome))


def test_compras_ficam_dentro_da_fatura_informada(con, ana, bia, azul, roxo):
    exemplo(con, ana, roxo)
    f = fatura(con, ana, roxo)
    assert (f["total"], f["resto"], f["informada"], f["detalhado"], f["falta"], f["passou"]) == (1000000, 1000000, 1000000, 600000, 400000, 0)
    p = painel.ver(con, ana)
    assert (p["gastos"], p["gastos_previstos"]) == (0, 1000000)
    assert por_nome(p) == {"Mercado": (0, 300000), "Moradia": (0, 200000), "Lazer": (0, 100000), "Cartão sem detalhe": (0, 400000)}
    assert p["categorias"][-1]["nome"] == "Cartão sem detalhe"
    assert [(c["valor"], c["saldo_apos"]) for c in p["compromissos"]] == [(-1000000, 0)]
    assert p["previsto"] == 0 and saldo(con, ana, azul) == 1000000
    assert painel.ver(con, bia)["gastos_previstos"] == 0


def test_pagar_vira_pago_sem_mudar_o_total(con, ana, azul, roxo):
    exemplo(con, ana, roxo)
    pagar(con, ana, roxo, azul)
    p = painel.ver(con, ana)
    assert (p["gastos"], p["gastos_previstos"], p["saldo"], p["previsto"]) == (1000000, 0, 0, 0)
    assert por_nome(p)["Cartão sem detalhe"] == (400000, 0) and por_nome(p)["Moradia"] == (200000, 0)
    assert regras.resumo(con, ana, "2027-03")["no_cartao"] == 1000000
    # detalhar depois de pagar só muda de lugar: o total e o que falta pagar não mudam
    comprar(con, ana, roxo, 150000, data="2027-03-11", categoria_id=cat(con, ana, "Mercado"))
    p = painel.ver(con, ana)
    assert p["gastos"] == 1000000 and por_nome(p)["Mercado"] == (450000, 0) and por_nome(p)["Cartão sem detalhe"] == (250000, 0)
    assert fatura(con, ana, roxo)["resto"] == 0


def test_pagamento_agendado_continua_previsto(con, ana, azul, roxo):
    exemplo(con, ana, roxo)
    l = pagar(con, ana, roxo, azul, data="2027-03-25")
    p = painel.ver(con, ana)
    assert (p["gastos"], p["gastos_previstos"], p["previsto"]) == (0, 1000000, 0) and fatura(con, ana, roxo)["agendado"] == 1000000
    regras.confirmar_lancamento(con, ana, l["id"])
    assert painel.ver(con, ana)["gastos"] == 1000000 and fatura(con, ana, roxo)["agendado"] == 0


def test_compras_acima_do_informado(con, ana, roxo):
    cartoes.informar(con, ana, roxo, "2027-03", 50000)
    comprar(con, ana, roxo, 60000, data="2027-03-10")
    f = fatura(con, ana, roxo)
    assert (f["total"], f["falta"], f["passou"]) == (60000, 0, 10000)
    assert painel.ver(con, ana)["gastos_previstos"] == 60000


def test_sem_valor_informado_vale_a_soma_das_compras(con, ana, roxo):
    comprar(con, ana, roxo, 60000, data="2027-03-10", categoria_id=cat(con, ana, "Mercado"))
    f = fatura(con, ana, roxo)
    assert (f["total"], f["informada"], f["falta"], f["passou"]) == (60000, None, 0, 0)
    assert por_nome(painel.ver(con, ana)) == {"Mercado": (0, 60000)}


def test_conta_no_mes_em_que_a_fatura_vence(con, ana, azul, relogio):
    k = cartao(con, ana, azul, vence=10, melhor=3)
    comprar(con, ana, k, 30000, 3, "2027-03-18", categoria_id=cat(con, ana, "Lazer"))  # vence em abril, maio e junho
    assert painel.ver(con, ana)["gastos_previstos"] == 0
    for mes in (4, 5, 6):
        relogio["dia"] = date(2027, mes, 1)
        pagar(con, ana, k, azul, f"2027-0{mes}", f"2027-0{mes}-01", f"pagar-{mes}")
        assert painel.ver(con, ana)["gastos"] == 10000
        assert regras.do_mes(con, ana, f"2027-0{mes}")["gastos"] == 10000


def test_pagar_antes_do_mes_nao_muda_o_mes_do_gasto(con, ana, azul):
    k = cartao(con, ana, azul, vence=10, melhor=3)
    comprar(con, ana, k, 30000)
    pagar(con, ana, k, azul, "2027-04")
    assert painel.ver(con, ana)["gastos"] == 0 and regras.do_mes(con, ana, "2027-04")["gastos"] == 30000


def test_pagamento_em_parte_cobre_as_compras_mais_antigas(con, ana, azul, roxo):
    comprar(con, ana, roxo, 10000, data="2027-03-01", categoria_id=cat(con, ana, "Mercado"))
    pagar(con, ana, roxo, azul)
    comprar(con, ana, roxo, 2500, data="2027-03-05", categoria_id=cat(con, ana, "Lazer"))
    assert por_nome(painel.ver(con, ana)) == {"Mercado": (10000, 0), "Lazer": (0, 2500)}


def test_compara_so_a_fatura_que_ja_venceu_no_mes_anterior(con, ana, azul):
    for nome, vence in (("Cedo", 10), ("Tarde", 25)):  # hoje é dia 18
        k = cartao(con, ana, azul, nome, vence=vence, melhor=vence)
        cartoes.informar(con, ana, k, "2027-02", 7000)
        pagar(con, ana, k, azul, "2027-02", pedido=f"pagar-{nome}")
    comprar(con, ana, k, 100, data="2027-02-01")
    assert painel.ver(con, ana)["antes"]["gastos"] == 7000


def test_mudar_e_tirar_o_valor_informado(con, ana, azul, roxo):
    cartoes.informar(con, ana, roxo, "2027-03", 50000)
    cartoes.informar(con, ana, roxo, "2027-03", 70000)
    assert fatura(con, ana, roxo)["total"] == 70000
    pagar(con, ana, roxo, azul)
    for menor in (60000, None):
        with pytest.raises(Recusa, match="já foi pag"):
            cartoes.informar(con, ana, roxo, "2027-03", menor)
    cartoes.informar(con, ana, roxo, "2027-03", 80000)
    assert fatura(con, ana, roxo)["resto"] == 10000
    cartoes.informar(con, ana, roxo, "2027-04", 100)
    cartoes.informar(con, ana, roxo, "2027-04", None)
    assert [f["mes"] for f in faturas(con, ana, roxo)] == ["2027-03"]


def test_compra_em_fatura_paga_e_informada_pode_mudar(con, ana, azul, roxo):
    """O valor pago continua batendo com o informado. Sem valor informado, a compra fica presa."""
    exemplo(con, ana, roxo)
    x = comprar(con, ana, roxo, 5000, data="2027-03-12")["compra_id"]
    pagar(con, ana, roxo, azul)
    cartoes.excluir_compra(con, ana, x)
    assert (fatura(con, ana, roxo)["resto"], fatura(con, ana, roxo)["falta"]) == (0, 400000)


def test_recusas_do_valor_informado(con, ana, bia, roxo):
    for valor, mes, erro in ((0, "2027-03", "maior que zero"), (100, "2027-13", "inválida")):
        with pytest.raises(Recusa, match=erro):
            cartoes.informar(con, ana, roxo, mes, valor)
    with pytest.raises(Recusa) as e:
        cartoes.informar(con, bia, roxo, "2027-03", 100)
    assert e.value.status == 404


# ---------- o gasto lançado na categoria Cartão vira o valor da fatura ----------

@pytest.fixture
def na_categoria(con, ana, azul):
    """Como era feito antes: a fatura inteira lançada como gasto na categoria Cartão."""
    k = regras.criar_categoria(con, ana, dict(nome="Cartão", cor="#123456", tipo="gasto"))["id"]
    return lambda **mais: regras.criar_lancamento(con, ana, dict(tipo="gasto", valor=874030, data="2027-03-25", descricao="", conta_id=azul, destino_id=None, categoria_id=k, pedido=None, previsto=True) | mais)["id"]


def test_acha_o_gasto_que_e_a_fatura(con, ana, bia, azul, roxo, na_categoria):
    l = na_categoria()
    na_categoria(categoria_id=cat(con, ana, "Mercado"))
    na_categoria(data="2027-02-10", previsto=False)  # mês passado fica como está
    assert cartoes.faturas_como_gasto(con, ana) == [dict(id=l, valor=874030, mes="2027-03", data="2027-03-25", cartao_id=roxo, situacao="previsto")]
    assert cartoes.faturas_como_gasto(con, bia) == []
    cartoes.informar(con, ana, roxo, "2027-03", 100)  # já tem valor: não pergunta mais
    assert cartoes.faturas_como_gasto(con, ana) == []


def test_sem_cartao_nao_pergunta(con, ana, na_categoria):
    na_categoria()
    assert cartoes.faturas_como_gasto(con, ana) == []


@pytest.mark.parametrize("mais, pago", [({}, 0), (dict(data="2027-03-15", previsto=False), 874030), (dict(agendado=True), 0)])
def test_gasto_vira_valor_da_fatura_sem_mudar_os_totais(con, ana, azul, roxo, na_categoria, mais, pago):
    l, antes = na_categoria(**mais), painel.ver(con, ana)
    r = cartoes.usar_gasto(con, ana, roxo, "2027-03", l)
    depois = painel.ver(con, ana)
    for o_que in ("saldo", "previsto", "gastos", "gastos_previstos"):
        assert depois[o_que] == antes[o_que], o_que
    assert por_nome(depois) == {"Cartão sem detalhe": (pago, 874030 - pago)}
    f = fatura(con, ana, roxo)
    assert (f["informada"], f["resto"], r["pagamento_id"] is None) == (874030, 0 if mais else 874030, not mais)
    cartoes.desfazer_gasto(con, ana, roxo, "2027-03", l, r["pagamento_id"])
    volta = painel.ver(con, ana)
    assert por_nome(volta) == por_nome(antes) and volta["saldo"] == antes["saldo"] and faturas(con, ana, roxo) == []


def test_usar_gasto_recusa_o_que_nao_serve(con, ana, bia, azul, roxo, na_categoria):
    l = na_categoria()
    receita = regras.criar_lancamento(con, ana, dict(tipo="receita", valor=100, data="2027-03-10", descricao="", conta_id=azul, destino_id=None, categoria_id=None, pedido=None, previsto=False))["id"]
    with pytest.raises(Recusa, match="gasto"):
        cartoes.usar_gasto(con, ana, roxo, "2027-03", receita)
    with pytest.raises(Recusa) as e:
        cartoes.usar_gasto(con, bia, roxo, "2027-03", l)
    assert e.value.status == 404
    cartoes.informar(con, ana, roxo, "2027-03", 100)
    with pytest.raises(Recusa, match="já tem um valor"):
        cartoes.usar_gasto(con, ana, roxo, "2027-03", l)
    assert not con.execute("SELECT excluido_em FROM lancamentos WHERE id = ?", (l,)).fetchone()[0]


def test_planilha_das_faturas(con, ana, azul, roxo):
    exemplo(con, ana, roxo)
    f = ler_csv(exportar.gerar_zip(con, ana), "faturas.csv")[0]
    assert (f["Cartão"], f["Mês"], f["Vence em"], f["Valor informado"], f["Compras lançadas"], f["Total"], f["Pago"]) == ("Roxo", "03/2027", "25/03/2027", "10000,00", "6000,00", "10000,00", "0,00")
