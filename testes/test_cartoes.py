"""Cartão de crédito: em que fatura a compra entra, parcelas, pagamento e o que conta no mês. Tudo fictício, com hoje em 18/03/2027."""
from datetime import date

import pytest

from app import cartoes, historico, painel, regras
from app.regras import Recusa
from testes.test_regras import categoria, conta, lancar, saldo


def cartao(con, u, conta_id, nome="Roxo", vence=10, melhor=3, **mais):
    return cartoes.criar(con, u, dict(nome=nome, vence=vence, melhor=melhor, conta_id=conta_id) | mais)["id"]


def comprar(con, u, cartao_id, valor=10000, vezes=1, data="2027-03-18", **mais):
    return cartoes.comprar(con, u, dict(cartao_id=cartao_id, valor=valor, vezes=vezes, data=data, descricao="", categoria_id=None, pedido=None) | mais)


def faturas(con, u, cartao_id):
    return next(c for c in cartoes.listar(con, u) if c["id"] == cartao_id)["faturas"]


@pytest.fixture
def azul(con, ana):
    return conta(con, ana, "Azul", 1000000, desde="2026-01-01")


@pytest.mark.parametrize("vence,melhor,data,fatura", [
    (10, 3, "2027-01-02", "2027-01-10"), (10, 3, "2027-01-03", "2027-02-10"),       # véspera e o próprio melhor dia
    (5, 28, "2027-01-27", "2027-02-05"), (5, 28, "2027-01-28", "2027-03-05"),       # o melhor dia cai no mês anterior ao vencimento
    (31, 20, "2027-02-10", "2027-02-28"), (31, 20, "2028-02-10", "2028-02-29"),     # dia 31 em fevereiro, também no bissexto
    (10, 31, "2027-02-27", "2027-03-10"), (10, 31, "2027-02-28", "2027-04-10"),
    (5, 28, "2026-12-29", "2027-02-05"), (10, 10, "2027-01-09", "2027-02-10"),      # virada do ano, e os dois dias iguais
])
def test_em_que_fatura_a_compra_entra(vence, melhor, data, fatura):
    mes = cartoes.fatura_da_compra(vence, melhor, data)
    assert cartoes.vencimento(mes, vence) == fatura


def test_parcelas_somam_o_valor_e_os_centavos_vao_na_primeira():
    ps = cartoes.parcelar(10, 3, 10000, 3, "2027-01-31")
    assert [p["valor"] for p in ps] == [3334, 3333, 3333]
    assert [p["fatura"] for p in ps] == ["2027-02", "2027-03", "2027-04"]
    assert [p["data"] for p in ps] == ["2027-01-31", "2027-02-01", "2027-03-01"]  # a primeira no dia da compra, as outras uma por mês
    for valor, vezes in ((100, 24), (99999, 7), (24, 24), (1, 1)):
        assert sum(p["valor"] for p in cartoes.parcelar(5, 28, valor, vezes, "2027-03-18")) == valor


def test_compra_nao_muda_o_saldo_e_so_conta_no_vencimento(con, ana, azul, relogio):
    c = cartao(con, ana, azul)
    lancar(con, ana, azul, 5000)
    comprar(con, ana, c, 10000, 3, categoria_id=categoria(con, ana))
    assert saldo(con, ana, azul) == 995000
    r = regras.resumo(con, ana, "2027-03")
    assert (r["gastos"], r["no_cartao"]) == (5000, 0)
    assert (painel.ver(con, ana)["gastos"], painel.ver(con, ana)["gastos_previstos"]) == (5000, 0)
    relogio["dia"] = date(2027, 4, 1)
    assert (painel.ver(con, ana)["gastos"], painel.ver(con, ana)["gastos_previstos"]) == (0, 3334)


def test_pagar_a_fatura_baixa_o_saldo_e_nao_e_gasto_de_novo(con, ana, azul):
    c = cartao(con, ana, azul)
    comprar(con, ana, c, 10000)
    comprar(con, ana, c, 6000, 2)
    fs = faturas(con, ana, c)
    assert [(f["mes"], f["vence"], f["total"], f["resto"]) for f in fs] == [("2027-04", "2027-04-10", 13000, 13000), ("2027-05", "2027-05-10", 3000, 3000)]
    l = cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido="pagar-01"))
    assert l["situacao"] == "realizado" and l["fatura"] == "2027-04" and l["cartao"] == "Roxo"
    assert saldo(con, ana, azul) == 1000000 - 13000
    assert (regras.resumo(con, ana, "2027-03")["gastos"], regras.resumo(con, ana, "2027-04")["gastos"]) == (0, 13000)  # conta no mês em que vence
    assert [f["resto"] for f in faturas(con, ana, c)] == [0, 3000]
    with pytest.raises(Recusa, match="não tem nada em aberto"):
        cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido="pagar-02"))
    assert cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido="pagar-01"))["id"] == l["id"]  # tocar duas vezes não paga duas vezes
    regras.excluir_lancamento(con, ana, l["id"])
    assert saldo(con, ana, azul) == 1000000 and faturas(con, ana, c)[0]["resto"] == 13000
    regras.restaurar_lancamento(con, ana, l["id"])
    assert faturas(con, ana, c)[0]["resto"] == 0


def test_restaurar_pagamento_nao_paga_duas_vezes(con, ana, azul):
    c = cartao(con, ana, azul)
    comprar(con, ana, c)
    pagar = lambda p: cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido=p))["id"]
    velho = pagar("pagar-01")
    regras.excluir_lancamento(con, ana, velho)
    pagar("pagar-02")
    with pytest.raises(Recusa, match="já foi paga"):
        regras.restaurar_lancamento(con, ana, velho)


def test_pagamento_agendado_so_mexe_no_saldo_quando_confirmado(con, ana, azul):
    c = cartao(con, ana, azul)
    comprar(con, ana, c)
    l = cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=azul, data="2027-04-10", pedido="pagar-01"))
    assert l["situacao"] == "previsto" and saldo(con, ana, azul) == 1000000
    assert faturas(con, ana, c)[0]["resto"] == 0
    regras.confirmar_lancamento(con, ana, l["id"])
    assert saldo(con, ana, azul) == 990000
    assert regras.voltar_a_previsto(con, ana, l["id"], "2027-04-10")["situacao"] == "previsto"


def test_paga_antes_de_usar_o_app_nao_mexe_no_saldo(con, ana, azul):
    c = cartao(con, ana, azul)
    comprar(con, ana, c, 30000, 3, "2027-01-15")
    assert [f["mes"] for f in faturas(con, ana, c)] == ["2027-02", "2027-03", "2027-04"]
    cartoes.quitar(con, ana, c, "2027-02")
    assert [f["resto"] for f in faturas(con, ana, c)] == [0, 10000, 10000] and saldo(con, ana, azul) == 1000000
    cartoes.reabrir(con, ana, c, "2027-02")
    assert faturas(con, ana, c)[0]["resto"] == 10000


def test_compra_em_fatura_paga_nao_muda_de_valor(con, ana, azul):
    c = cartao(con, ana, azul)
    x = comprar(con, ana, c, 10000)["compra_id"]
    l = cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido="pagar-01"))
    novo = dict(cartao_id=c, valor=10000, vezes=1, data="2027-03-18", descricao="Livro", categoria_id=None)
    assert cartoes.editar_compra(con, ana, x, novo)["descricao"] == "Livro"  # nome e categoria podem mudar
    for acao in (lambda: cartoes.editar_compra(con, ana, x, novo | dict(valor=9000)), lambda: cartoes.excluir_compra(con, ana, x)):
        with pytest.raises(Recusa, match="fatura de abril.*já foi paga"):
            acao()
    regras.excluir_lancamento(con, ana, l["id"])
    cartoes.editar_compra(con, ana, x, novo | dict(valor=9000, vezes=2))
    assert [f["total"] for f in faturas(con, ana, c)] == [4500, 4500]


def test_compra_que_chega_depois_reabre_so_a_diferenca(con, ana, azul):
    c = cartao(con, ana, azul)
    comprar(con, ana, c, 10000)
    cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido="pagar-01"))
    comprar(con, ana, c, 2500)
    f = faturas(con, ana, c)[0]
    assert (f["total"], f["pago"], f["resto"]) == (12500, 10000, 2500)


def test_excluir_e_restaurar_compra(con, ana, azul):
    c = cartao(con, ana, azul)
    x = comprar(con, ana, c, 10000, 2)["compra_id"]
    cartoes.excluir_compra(con, ana, x)
    assert faturas(con, ana, c) == [] and regras.resumo(con, ana, "2027-03")["gastos"] == 0
    cartoes.restaurar_compra(con, ana, x)
    assert len(faturas(con, ana, c)) == 2


def test_mudar_o_cartao(con, ana, azul):
    c = cartao(con, ana, azul)
    comprar(con, ana, c, 10000)
    cartoes.editar(con, ana, c, dict(nome="Roxo", vence=15, melhor=20, conta_id=azul))
    assert [(f["mes"], f["vence"]) for f in faturas(con, ana, c)] == [("2027-04", "2027-04-15")]  # a compra segue na mesma fatura, com o novo vencimento
    comprar(con, ana, c, 700)  # 18/03 é antes do dia 20: o melhor dia novo vale para as próximas
    assert [f["total"] for f in faturas(con, ana, c)] == [10700]


@pytest.mark.parametrize("erro,muda", [
    ("nome", dict(nome=" ")), ("dia", dict(vence=0)), ("dia", dict(melhor=32)), ("número do cartão", dict(nome="Visa 4111 1111 1111 1111")),
])
def test_cartao_invalido(con, ana, azul, erro, muda):
    with pytest.raises(Recusa, match=erro):
        cartao(con, ana, azul, **muda)


def test_recusas(con, ana, bia, azul):
    c = cartao(con, ana, azul)
    with pytest.raises(Recusa, match="Já existe"):
        cartao(con, ana, azul, "roxo")
    with pytest.raises(Recusa, match="investimento"):
        cartao(con, ana, conta(con, ana, "Fundo", 0, "investimento", False), "Outro")
    for muda, erro in ((dict(valor=2, vezes=3), "baixo demais"), (dict(vezes=25), "24"), (dict(vezes=0), "24"), (dict(valor=0), "maior que zero"), (dict(data="2027-03-19"), "futur"),
                       (dict(categoria_id=categoria(con, ana, "receita")), "não serve")):
        with pytest.raises(Recusa, match=erro):
            comprar(con, ana, c, **muda)
    for acao in (lambda: comprar(con, bia, c), lambda: cartoes.pagar(con, bia, c, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido=None)), lambda: cartoes.arquivar(con, bia, c, True)):
        with pytest.raises(Recusa) as e:
            acao()
        assert e.value.status == 404
    assert cartoes.listar(con, bia) == []


def test_pedido_repetido_nao_grava_duas_vezes(con, ana, azul):
    c = cartao(con, ana, azul)
    a, b = (comprar(con, ana, c, pedido="mesmo-pedido") for _ in range(2))
    assert a["compra_id"] == b["compra_id"] and faturas(con, ana, c)[0]["total"] == 10000


def test_arquivar_so_sem_fatura_em_aberto(con, ana, azul):
    c = cartao(con, ana, azul)
    comprar(con, ana, c)
    with pytest.raises(Recusa, match="em aberto"):
        cartoes.arquivar(con, ana, c, True)
    cartoes.quitar(con, ana, c, "2027-04")
    cartoes.arquivar(con, ana, c, True)
    with pytest.raises(Recusa, match="arquivado"):
        comprar(con, ana, c)
    assert cartoes.listar(con, ana)[0]["arquivado"]
    cartoes.arquivar(con, ana, c, False)
    comprar(con, ana, c)


def test_lista_de_lancamentos_mostra_as_parcelas_do_mes(con, ana, azul):
    c, k = cartao(con, ana, azul), categoria(con, ana)
    comprar(con, ana, c, 10000, 3, "2027-02-20", descricao="Geladeira", categoria_id=k)
    lancar(con, ana, azul, 500, descricao="Padaria")
    ver = lambda **f: regras.listar_lancamentos(con, ana, cartoes=True, **f)["itens"]
    marco = ver(mes="2027-03")
    assert [(l["descricao"], l["valor"], l["data"]) for l in marco] == [("Padaria", -500, "2027-03-18"), ("Geladeira", -3333, "2027-03-01")]
    g = marco[1]
    assert (g["tipo"], g["cartao"], g["parcela"], g["vezes"], g["vence"], g["data_da_compra"], g["valor_da_compra"], g["situacao"]) == ("gasto", "Roxo", 2, 3, "2027-04-10", "2027-02-20", 10000, "realizado")
    assert ver(mes="2027-04")[0]["situacao"] == "previsto"
    assert [l["descricao"] for l in ver(conta=azul)] == ["Padaria"]
    assert len(ver(cartao=c)) == len(ver(categoria=k)) == len(ver(busca="gelad")) == 3
    assert [l["descricao"] for l in regras.listar_lancamentos(con, ana)["itens"]] == ["Padaria"]  # quem calcula saldo de conta não vê cartão
    assert regras.listar_lancamentos(con, ana, cartoes=True, limite=2)["tem_mais"]


def test_hoje_mostra_a_fatura_como_compromisso(con, ana, azul):
    c = cartao(con, ana, azul, vence=25, melhor=19)
    comprar(con, ana, c, 10000, 6)
    p = painel.ver(con, ana)
    assert [(l["descricao"], l["data"], l["valor"]) for l in p["compromissos"]] == [("Fatura Roxo", "2027-03-25", -1670), ("Fatura Roxo", "2027-04-25", -1666)]
    assert p["previsto"] == p["compromissos"][0]["saldo_apos"] == 1000000 - 1670
    cartoes.pagar(con, ana, c, "2027-03", dict(conta_id=azul, data="2027-03-25", pedido=None))  # agendada: não conta duas vezes
    p = painel.ver(con, ana)
    assert p["previsto"] == 1000000 - 1670 and len(p["compromissos"]) == 2


def test_hoje_separa_o_que_saiu_da_conta(con, ana, azul):
    historico.gravar_mes(con, ana, "2027-03", [("Banco Azul", "corrente", 50000)])
    historico.ligar(con, ana, [dict(banco="Banco Azul", usar=True, conta_id=None)])
    ligada = next(c["id"] for c in regras.listar_contas(con, ana) if c["banco"])
    c = cartao(con, ana, ligada)
    comprar(con, ana, c, 10000)
    cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=ligada, data="2027-03-18", pedido=None))
    dia = historico.para_hoje(con, ana)["dia"]
    assert (dia["gastos"], dia["outros"]) == (0, -10000)


def test_sugestao_tambem_aprende_com_o_cartao(con, ana, azul):
    k = categoria(con, ana)
    comprar(con, ana, cartao(con, ana, azul), descricao="Padaria", categoria_id=k)
    assert regras.sugerir_categoria(con, ana, "gasto", "padaria") == k
