"""Os números do painel de Hoje. Tudo fictício, com hoje em 18/03/2027."""
from datetime import date

import pytest

from app import historico, painel, regras
from testes.test_cartoes import cartao, comprar
from testes.test_rendimento import lancar
from testes.test_tipos import mover, planilha  # noqa: F401


@pytest.fixture
def contas(con, ana):
    nova = lambda nome, tipo, dia, saldo: regras.criar_conta(con, ana, dict(nome=nome, tipo=tipo, dia_a_dia=dia, saldo_inicial=saldo, data_inicial="2027-01-01"))["id"]
    return dict(azul=nova("Azul", "corrente", True, 100000), bolso=nova("Bolso", "carteira", True, 5000), cofre=nova("Cofre", "poupanca", False, 900000))


def categoria(con, u, n):
    return [c for c in regras.listar_categorias(con, u) if c["tipo"] == "gasto"][n]


def previsto(con, u, conta, tipo, valor, data, **mais):
    return lancar(con, u, conta, tipo, valor, data, previsto=True, **mais)


def test_sem_nada_lancado(con, ana):
    p = painel.ver(con, ana)
    assert (p["saldo"], p["fim"], p["previsto"], p["entradas"], p["gastos"], p["resultado"]) == (0, "2027-03-31", 0, 0, 0, 0)
    assert (p["antes"], p["categorias"], p["compromissos"], p["patrimonio"]) == (None, [], [], None)


def test_resultado_e_categorias_do_mes(con, ana, bia, contas):
    a, b = categoria(con, ana, 0), categoria(con, ana, 1)
    lancar(con, ana, contas["azul"], "receita", 200000, "2027-03-05")
    lancar(con, ana, contas["azul"], "gasto", 30000, "2027-03-06", categoria_id=a["id"])
    lancar(con, ana, contas["azul"], "gasto", 10000, "2027-03-07", categoria_id=a["id"])
    lancar(con, ana, contas["azul"], "gasto", 50000, "2027-03-08", categoria_id=b["id"])
    lancar(con, ana, contas["bolso"], "gasto", 1000, "2027-03-09")
    lancar(con, ana, contas["azul"], "transferencia", 20000, "2027-03-10", destino_id=contas["cofre"])  # guardar não é gastar
    lancar(con, ana, contas["azul"], "gasto", 7000, "2027-02-27")  # outro mês
    previsto(con, ana, contas["azul"], "gasto", 9000, "2027-03-25", categoria_id=a["id"])  # ainda não aconteceu
    p = painel.ver(con, ana)
    assert (p["entradas"], p["gastos"], p["resultado"]) == (200000, 91000, 109000)
    assert [(c["nome"], c["valor"]) for c in p["categorias"]] == [(b["nome"], 50000), (a["nome"], 40000), ("Sem categoria", 1000)]
    assert painel.ver(con, bia)["gastos"] == 0


def test_muitas_categorias_viram_outras_e_a_soma_fecha(con, ana, contas):
    for n in range(11):
        lancar(con, ana, contas["azul"], "gasto", 1000 * (n + 1), "2027-03-06", categoria_id=nova(con, ana, n))
    p = painel.ver(con, ana)
    assert len(p["categorias"]) == 9 and p["categorias"][-1]["nome"] == "Outras"
    assert sum(c["valor"] for c in p["categorias"]) == p["gastos"] == 66000


def test_compara_com_o_mes_anterior_ate_o_mesmo_dia(con, ana, contas):
    a, b = categoria(con, ana, 0), categoria(con, ana, 1)
    lancar(con, ana, contas["azul"], "receita", 150000, "2027-02-05")
    lancar(con, ana, contas["azul"], "gasto", 20000, "2027-02-18", categoria_id=a["id"])
    lancar(con, ana, contas["azul"], "gasto", 99000, "2027-02-19", categoria_id=a["id"])  # depois do dia 18: fica de fora
    lancar(con, ana, contas["azul"], "gasto", 5000, "2027-02-10", categoria_id=b["id"])  # só no mês anterior
    lancar(con, ana, contas["azul"], "gasto", 30000, "2027-03-06", categoria_id=a["id"])
    p = painel.ver(con, ana)
    assert p["antes"] == dict(mes="2027-02", dia=18, entradas=150000, gastos=25000, resultado=125000)
    assert [(c["nome"], c["valor"], c["antes"]) for c in p["categorias"]] == [(a["nome"], 30000, 20000), (b["nome"], 0, 5000)]


@pytest.mark.parametrize("hoje, ultimo", [(date(2027, 2, 28), 31), (date(2027, 2, 27), 27), (date(2027, 3, 30), 28)])
def test_no_ultimo_dia_compara_com_o_mes_inteiro(con, ana, contas, relogio, hoje, ultimo):
    relogio["dia"] = hoje
    lancar(con, ana, contas["azul"], "gasto", 1000, "2027-01-02")
    lancar(con, ana, contas["azul"], "gasto", 1000, "2027-02-02")
    assert painel.ver(con, ana)["antes"]["dia"] == ultimo


def test_mes_anterior_lancado_pela_metade_nao_serve_de_comparacao(con, ana, contas):
    lancar(con, ana, contas["azul"], "gasto", 1000, "2027-02-15")
    assert painel.ver(con, ana)["antes"] is None
    lancar(con, ana, contas["azul"], "gasto", 1000, "2027-02-07")
    assert painel.ver(con, ana)["antes"]["gastos"] == 2000


def test_saldo_previsto_e_saldo_apos_cada_compromisso(con, ana, contas):
    previsto(con, ana, contas["azul"], "gasto", 10000, "2027-03-10", descricao="Atrasada")
    previsto(con, ana, contas["azul"], "receita", 40000, "2027-03-22", descricao="Projeto")
    previsto(con, ana, contas["azul"], "transferencia", 5000, "2027-03-23", destino_id=contas["bolso"])  # dentro do dia a dia: não muda
    previsto(con, ana, contas["azul"], "transferencia", 20000, "2027-03-24", destino_id=contas["cofre"])  # sai do dia a dia
    previsto(con, ana, contas["cofre"], "gasto", 3000, "2027-03-25")  # não é do dia a dia
    previsto(con, ana, contas["azul"], "gasto", 1000, "2027-04-02", descricao="Abril")
    p = painel.ver(con, ana)
    assert p["saldo"] == 105000
    assert [x["saldo_apos"] for x in p["compromissos"]] == [95000, 135000, 135000, 115000, 115000, 114000]
    assert p["previsto"] == 115000  # só até 31/03


def test_lista_curta_nao_muda_o_previsto(con, ana, contas):
    for dia in range(19, 29):
        previsto(con, ana, contas["azul"], "gasto", 1000, f"2027-03-{dia}")
    p = painel.ver(con, ana)
    assert (len(p["compromissos"]), p["tem_mais"], p["previsto"]) == (6, True, 95000)


def test_patrimonio_do_mes_que_passou(con, ana, planilha):
    """De uma abertura à outra, com os mesmos bancos e sem estimativa."""
    assert painel.ver(con, ana)["patrimonio"] == dict(mes="2027-02", antes=930000, depois=1000000)


@pytest.mark.parametrize("saldos", [
    {("Azul", "corrente", "2027-01"): 100, ("Azul", "corrente", "2027-02"): 200},  # falta a abertura deste mês
    {("Azul", "corrente", "2027-02"): 100, ("Verde", "corrente", "2027-02"): 50, ("Azul", "corrente", "2027-03"): 200},  # falta um banco
    {("Azul", "corrente", "2027-01"): 100, ("Azul", "corrente", "2027-03"): 200},  # fevereiro é estimativa
    {("Azul", "corrente", "2027-02"): 0, ("Azul", "corrente", "2027-03"): 200}])  # sem base para porcentagem
def test_patrimonio_sem_comparacao_segura(con, ana, saldos):
    historico.importar(con, ana, saldos)
    assert painel.ver(con, ana)["patrimonio"] is None


def nova(con, ana, n):
    return regras.criar_categoria(con, ana, dict(nome=f"Nova {n}", cor="#123456", tipo="gasto"))["id"]


def por_nome(p):
    return {c["nome"]: (c["valor"], c["previsto"]) for c in p["categorias"]}


def test_gasto_previsto_entra_na_categoria_sem_virar_pago(con, ana, bia, contas):
    a, b = categoria(con, ana, 0), categoria(con, ana, 1)
    lancar(con, ana, contas["azul"], "receita", 200000, "2027-03-05")
    lancar(con, ana, contas["azul"], "gasto", 30000, "2027-03-06", categoria_id=a["id"])
    previsto(con, ana, contas["azul"], "gasto", 4000, "2027-03-02", categoria_id=a["id"])  # atrasado continua previsto
    previsto(con, ana, contas["azul"], "gasto", 1000, "2027-02-25", categoria_id=a["id"])  # atrasado de outro mês: ao pagar, conta neste
    previsto(con, ana, contas["azul"], "gasto", 9000, "2027-03-31", categoria_id=b["id"])  # só previsto
    previsto(con, ana, contas["azul"], "gasto", 70000, "2027-04-01", categoria_id=b["id"])  # outro mês
    previsto(con, ana, contas["azul"], "receita", 50000, "2027-03-25")
    previsto(con, ana, contas["azul"], "transferencia", 8000, "2027-03-26", destino_id=contas["cofre"])  # guardar não é gastar
    p = painel.ver(con, ana)
    assert (p["gastos"], p["gastos_previstos"], p["entradas"], p["entradas_previstas"]) == (30000, 14000, 200000, 50000)
    assert por_nome(p) == {a["nome"]: (30000, 5000), b["nome"]: (0, 9000)}
    assert painel.ver(con, bia)["gastos_previstos"] == 0
    escola = next(c["id"] for c in p["compromissos"] if c["data"] == "2027-03-31")
    regras.confirmar_lancamento(con, ana, escola)
    p = painel.ver(con, ana)  # foi pago: muda de lado, e o total do mês é o mesmo
    assert (p["gastos"], p["gastos_previstos"], por_nome(p)[b["nome"]]) == (39000, 5000, (9000, 0))


def test_cartao_nao_conta_duas_vezes_na_previsao(con, ana, contas):
    a = categoria(con, ana, 0)
    c = cartao(con, ana, contas["azul"], vence=28, melhor=20)
    comprar(con, ana, c, 20000, data="2027-03-10", categoria_id=a["id"])  # vence em 28/03
    assert por_nome(painel.ver(con, ana)) == {a["nome"]: (0, 20000)}
    comprar(con, ana, c, 6000, vezes=3, data="2027-03-11", categoria_id=a["id"])  # as outras parcelas são dos meses seguintes
    assert por_nome(painel.ver(con, ana)) == {a["nome"]: (0, 22000)}


def test_reembolso_previsto_diminui_a_previsao(con, ana, contas):
    a = categoria(con, ana, 0)
    previsto(con, ana, contas["azul"], "gasto", 9000, "2027-03-25", categoria_id=a["id"])
    previsto(con, ana, contas["azul"], "receita", 2000, "2027-03-26", categoria_id=a["id"], reembolso=True)
    p = painel.ver(con, ana)
    assert (p["gastos_previstos"], p["entradas_previstas"], por_nome(p)) == (7000, 0, {a["nome"]: (0, 7000)})


def test_ordem_e_outras_contam_o_previsto(con, ana, contas):
    for n in range(11):
        previsto(con, ana, contas["azul"], "gasto", 1000 * (n + 1), "2027-03-26", categoria_id=nova(con, ana, n))
    p = painel.ver(con, ana)
    assert [c["previsto"] for c in p["categorias"]] == [11000, 10000, 9000, 8000, 7000, 6000, 5000, 4000, 6000]  # as 8 maiores e as outras juntas
    assert p["gastos_previstos"] == 66000
