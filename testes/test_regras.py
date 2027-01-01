import sqlite3
from datetime import date

import pytest

from app import regras
from app.regras import Recusa


def conta(con, u, nome="Corrente", saldo=100000, tipo="corrente", dia_a_dia=True, desde="2027-01-01"):
    return regras.criar_conta(con, u, dict(nome=nome, tipo=tipo, dia_a_dia=dia_a_dia, saldo_inicial=saldo, data_inicial=desde))["id"]


def lancar(con, u, conta_id, valor=1000, tipo="gasto", data="2027-03-18", **extra):
    base = dict(tipo=tipo, valor=valor, data=data, descricao="", conta_id=conta_id, destino_id=None, categoria_id=None, pedido=None, previsto=False)
    return regras.criar_lancamento(con, u, base | extra)


def saldo(con, u, conta_id):
    return next(c["saldo"] for c in regras.listar_contas(con, u) if c["id"] == conta_id)


def categoria(con, u, tipo="gasto"):
    return next(c["id"] for c in regras.listar_categorias(con, u) if c["tipo"] == tipo)


def quantos(con):
    return con.execute("SELECT count(*) FROM lancamentos").fetchone()[0]


def test_saldo_e_calculado(con, ana):
    c = conta(con, ana)
    lancar(con, ana, c, 3250)
    lancar(con, ana, c, 50000, "receita")
    assert saldo(con, ana, c) == 146750


def test_transferencia_nao_e_gasto_nem_receita(con, ana):
    a, b = conta(con, ana), conta(con, ana, "Poupança", 0, "poupanca", False)
    lancar(con, ana, a, 30000, "transferencia", destino_id=b)
    r = regras.resumo(con, ana, "2027-03")
    assert (saldo(con, ana, a), saldo(con, ana, b)) == (70000, 30000)
    assert (r["entradas"], r["gastos"]) == (0, 0)
    assert (r["saldo_total"], r["saldo_dia_a_dia"]) == (100000, 70000)


def test_transferencia_grava_as_duas_pontas_ou_nenhuma(con, ana, bia):
    a, de_bia = conta(con, ana), conta(con, bia)
    for destino in (de_bia, 999, a, None):
        with pytest.raises(Recusa):
            lancar(con, ana, a, 100, "transferencia", destino_id=destino)
    assert quantos(con) == 0


def test_transferencia_editada_e_excluida_junta(con, ana):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    t = lancar(con, ana, a, 5000, "transferencia", destino_id=b)
    entrada = con.execute("SELECT id FROM lancamentos WHERE valor > 0").fetchone()[0]
    regras.editar_lancamento(con, ana, entrada, dict(valor=7000, data="2027-03-10", descricao="x", conta_id=a, destino_id=b, categoria_id=None))
    assert (saldo(con, ana, a), saldo(con, ana, b)) == (93000, 7000)
    regras.excluir_lancamento(con, ana, entrada)
    assert (saldo(con, ana, a), saldo(con, ana, b)) == (100000, 0)
    regras.restaurar_lancamento(con, ana, t["id"])
    assert (saldo(con, ana, a), saldo(con, ana, b)) == (93000, 7000)


def test_data_futura_fica_prevista_e_nao_mexe_no_saldo(con, ana):
    c = conta(con, ana)
    l = lancar(con, ana, c, 5000, data="2027-03-19")
    assert l["situacao"] == "previsto" and saldo(con, ana, c) == 100000
    assert regras.resumo(con, ana, "2027-03")["gastos"] == 0
    l = regras.confirmar_lancamento(con, ana, l["id"])
    assert (l["situacao"], l["data"]) == ("realizado", "2027-03-18")
    assert saldo(con, ana, c) == 95000


def test_previsto_nao_vira_realizado_sozinho(con, ana, relogio):
    c = conta(con, ana)
    l = lancar(con, ana, c, 5000, data="2027-03-31")
    relogio["dia"] = date(2027, 4, 2)
    assert saldo(con, ana, c) == 100000
    assert regras.confirmar_lancamento(con, ana, l["id"])["data"] == "2027-04-02"  # o dia em que foi pago


def test_previsto_enviado_depois_da_data_continua_previsto(con, ana):
    c = conta(con, ana)
    assert lancar(con, ana, c, data="2027-03-10", previsto=True)["situacao"] == "previsto"
    assert saldo(con, ana, c) == 100000


def test_editar_realizado_para_o_futuro_vira_previsto(con, ana):
    c = conta(con, ana)
    l = lancar(con, ana, c, 5000)
    l = regras.editar_lancamento(con, ana, l["id"], dict(valor=5000, data="2027-04-01", descricao="", conta_id=c, destino_id=None, categoria_id=None))
    assert l["situacao"] == "previsto" and saldo(con, ana, c) == 100000


def test_pedido_repetido_grava_uma_vez(con, ana):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    um = lancar(con, ana, a, 1000, pedido="p1")
    assert lancar(con, ana, a, 1000, pedido="p1")["id"] == um["id"]
    lancar(con, ana, a, 1000, "transferencia", destino_id=b, pedido="p2")
    lancar(con, ana, a, 1000, "transferencia", destino_id=b, pedido="p2")
    assert quantos(con) == 3


def test_pedido_repetido_nao_ressuscita_excluido(con, ana):
    a = conta(con, ana)
    regras.excluir_lancamento(con, ana, lancar(con, ana, a, pedido="p1")["id"])
    lancar(con, ana, a, pedido="p1")
    assert saldo(con, ana, a) == 100000 and quantos(con) == 1


def test_mesmo_pedido_em_usuarios_diferentes(con, ana, bia):
    lancar(con, ana, conta(con, ana), pedido="p1")
    lancar(con, bia, conta(con, bia), pedido="p1")
    assert quantos(con) == 2


def test_ajuste_corrige_saldo_sem_ser_gasto(con, ana):
    c = conta(con, ana)
    regras.ajustar_saldo(con, ana, c, 98765, "a1")
    regras.ajustar_saldo(con, ana, c, 98765, "a1")
    r = regras.resumo(con, ana, "2027-03")
    assert saldo(con, ana, c) == 98765 and (r["entradas"], r["gastos"]) == (0, 0) and quantos(con) == 1
    with pytest.raises(Recusa):
        regras.ajustar_saldo(con, ana, c, 98765, "a2")


def test_recusa_lancamento_antes_do_inicio_da_conta(con, ana):
    c = conta(con, ana, desde="2027-03-10")
    with pytest.raises(Recusa, match="10/03/2027"):
        lancar(con, ana, c, data="2027-03-09")
    lancar(con, ana, c, data="2027-03-10")
    with pytest.raises(Recusa):
        regras.editar_conta(con, ana, c, dict(nome="Corrente", tipo="corrente", dia_a_dia=True, saldo_inicial=0, data_inicial="2027-03-11"))


def test_arquivar_conta(con, ana):
    c, d = conta(con, ana, saldo=1000), conta(con, ana, "Outra", 0)
    with pytest.raises(Recusa):
        regras.arquivar_conta(con, ana, c, True)
    l = lancar(con, ana, c, 1000)
    regras.arquivar_conta(con, ana, c, True)
    assert [x["id"] for x in regras.listar_contas(con, ana)] == [d]
    assert len(regras.listar_lancamentos(con, ana)["itens"]) == 1
    for tentativa in (lambda: lancar(con, ana, c), lambda: regras.excluir_lancamento(con, ana, l["id"]),
                      lambda: lancar(con, ana, d, tipo="transferencia", destino_id=c)):
        with pytest.raises(Recusa):
            tentativa()
    regras.arquivar_conta(con, ana, c, False)
    assert saldo(con, ana, c) == 0


def test_nao_arquiva_conta_com_previsto(con, ana):
    c = conta(con, ana, saldo=0)
    lancar(con, ana, c, data="2027-04-01")
    with pytest.raises(Recusa):
        regras.arquivar_conta(con, ana, c, True)


def test_nomes_repetidos(con, ana, bia):
    conta(con, ana, "Banco")
    conta(con, bia, "Banco")
    with pytest.raises(Recusa):
        conta(con, ana, " banco ")
    with pytest.raises(Recusa):
        regras.criar_categoria(con, ana, dict(nome="mercado", cor="#73753a", tipo="gasto"))


def test_categoria_arquivada_mantem_historico(con, ana):
    c, cat = conta(con, ana), categoria(con, ana)
    l = lancar(con, ana, c, categoria_id=cat)
    regras.arquivar_categoria(con, ana, cat, True)
    assert regras.listar_lancamentos(con, ana)["itens"][0]["categoria"]
    regras.editar_lancamento(con, ana, l["id"], dict(valor=5, data="2027-03-18", descricao="", conta_id=c, destino_id=None, categoria_id=cat))
    with pytest.raises(Recusa):
        lancar(con, ana, c, categoria_id=cat)


def test_categoria_so_sai_sem_lancamentos(con, ana, bia):
    c, nova = conta(con, ana), regras.criar_categoria(con, ana, dict(nome="Pets", cor="#73753a", tipo="gasto"))["id"]
    usos = lambda: next((k["usos"] for k in regras.listar_categorias(con, ana) if k["id"] == nova), None)
    assert usos() == 0
    l = lancar(con, ana, c, categoria_id=nova)
    assert usos() == 1
    with pytest.raises(Recusa, match="tem 1 lançamento"):
        regras.excluir_categoria(con, ana, nova)
    with pytest.raises(Recusa):
        regras.excluir_categoria(con, bia, nova)
    regras.excluir_lancamento(con, ana, l["id"])
    regras.excluir_categoria(con, ana, nova)
    assert usos() is None
    regras.restaurar_lancamento(con, ana, l["id"])  # quem volta da lixeira volta sem categoria
    assert regras.listar_lancamentos(con, ana)["itens"][0]["categoria"] is None


def test_previsto_e_compra_no_cartao_seguram_a_categoria(con, ana):
    from app import cartoes
    c, nova = conta(con, ana), regras.criar_categoria(con, ana, dict(nome="Pets", cor="#73753a", tipo="gasto"))["id"]
    k = cartoes.criar(con, ana, dict(nome="Roxo", vence=10, melhor=3, conta_id=c))["id"]
    x = cartoes.comprar(con, ana, dict(cartao_id=k, valor=900, data="2027-03-18", descricao="Ração", categoria_id=nova, vezes=3, pedido=None))
    with pytest.raises(Recusa, match="tem 1 lançamento"):  # três parcelas, uma compra
        regras.excluir_categoria(con, ana, nova)
    cartoes.excluir_compra(con, ana, x["id"])
    lancar(con, ana, c, categoria_id=nova, previsto=True)
    regras.arquivar_categoria(con, ana, nova, True)
    with pytest.raises(Recusa, match="tem 1 lançamento"):
        regras.excluir_categoria(con, ana, nova)


def test_categoria_precisa_combinar_com_o_tipo(con, ana):
    with pytest.raises(Recusa):
        lancar(con, ana, conta(con, ana), categoria_id=categoria(con, ana, "receita"))


@pytest.mark.parametrize("valor", [0, -1, 1.5, True, "10", 10**12])
def test_valor_invalido(con, ana, valor):
    c = conta(con, ana)
    with pytest.raises(Recusa):
        lancar(con, ana, c, valor)


def test_isolamento(con, ana, bia):
    a, b = conta(con, ana), conta(con, bia)
    l = lancar(con, ana, a, categoria_id=categoria(con, ana), descricao="segredo")
    dados = dict(valor=1, data="2027-03-18", descricao="", conta_id=b, destino_id=None, categoria_id=None)
    for tentativa in (
        lambda: lancar(con, bia, a), lambda: lancar(con, bia, b, categoria_id=categoria(con, ana)),
        lambda: regras.editar_lancamento(con, bia, l["id"], dados), lambda: regras.excluir_lancamento(con, bia, l["id"]),
        lambda: regras.restaurar_lancamento(con, bia, l["id"]), lambda: regras.confirmar_lancamento(con, bia, l["id"]),
        lambda: regras.voltar_a_previsto(con, bia, l["id"], "2027-03-18"),
        lambda: regras.ajustar_saldo(con, bia, a, 1, None), lambda: regras.arquivar_conta(con, bia, a, True),
        lambda: regras.arquivar_categoria(con, bia, categoria(con, ana), True),
        lambda: regras.editar_conta(con, bia, a, dict(nome="x", tipo="corrente", dia_a_dia=True, saldo_inicial=0, data_inicial="2027-01-01")),
        lambda: regras.editar_categoria(con, bia, categoria(con, ana), dict(nome="x", cor="#73753a")),
    ):
        with pytest.raises(Recusa) as e:
            tentativa()
        assert e.value.status == 404
    assert regras.listar_lancamentos(con, bia)["itens"] == []
    assert regras.sugerir_categoria(con, bia, "gasto", "segredo") is None
    assert regras.resumo(con, bia, "2027-03")["gastos"] == 0


def test_banco_barra_mistura_de_usuarios(con, ana, bia):
    a = conta(con, ana)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO lancamentos (usuario_id,conta_id,tipo,valor,data,situacao) VALUES (?,?,'gasto',-1,'2027-03-01','realizado')", (bia, a))


def test_resumo_respeita_virada_do_mes(con, ana):
    c = conta(con, ana)
    lancar(con, ana, c, 100, data="2027-02-28")
    lancar(con, ana, c, 200, data="2027-03-01")
    assert regras.resumo(con, ana, "2027-02")["gastos"] == 100
    assert regras.resumo(con, ana, "2027-03")["gastos"] == 200


def test_filtros_e_busca(con, ana):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    cat = categoria(con, ana)
    lancar(con, ana, a, descricao="Pão de Açúcar 100%", categoria_id=cat)
    lancar(con, ana, a, descricao="Ônibus", data="2027-02-10")
    lancar(con, ana, a, 500, "transferencia", destino_id=b)
    lista = lambda **f: regras.listar_lancamentos(con, ana, **f)["itens"]
    assert len(lista()) == 3
    assert [l["descricao"] for l in lista(busca="PAO de acucar")] == ["Pão de Açúcar 100%"]
    assert lista(busca="_") == [] and len(lista(busca="%")) == 1
    assert len(lista(mes="2027-02")) == 1 and len(lista(categoria=cat)) == 1
    [t] = lista(conta=b)
    assert (t["valor"], t["conta_id"], t["outra_conta_id"]) == (500, b, a)


def test_lista_em_partes(con, ana):
    c = conta(con, ana)
    for i in range(5):
        lancar(con, ana, c, i + 1)
    r = regras.listar_lancamentos(con, ana, limite=2)
    assert len(r["itens"]) == 2 and r["tem_mais"]
    assert not regras.listar_lancamentos(con, ana, limite=2, pular=4)["tem_mais"]


def test_sugere_categoria_mais_recente(con, ana):
    c = conta(con, ana)
    cats = [x["id"] for x in regras.listar_categorias(con, ana) if x["tipo"] == "gasto"]
    lancar(con, ana, c, descricao="Padaria", categoria_id=cats[0], data="2027-03-01")
    lancar(con, ana, c, descricao="padaria ", categoria_id=cats[1], data="2027-03-02")
    assert regras.sugerir_categoria(con, ana, "gasto", "PADÁRIA") == cats[1]
    regras.arquivar_categoria(con, ana, cats[1], True)
    assert regras.sugerir_categoria(con, ana, "gasto", "padaria") == cats[0]


def test_excluidos_somem_de_vez_depois_de_30_dias(con, ana, relogio):
    c = conta(con, ana)
    regras.excluir_lancamento(con, ana, lancar(con, ana, c)["id"])
    relogio["dia"] = date(2027, 4, 17)
    regras.limpar_excluidos(con)
    assert quantos(con) == 1
    relogio["dia"] = date(2027, 4, 18)
    regras.limpar_excluidos(con)
    assert quantos(con) == 0


def test_desfazer_confirmacao(con, ana):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    l = lancar(con, ana, a, 500, "transferencia", destino_id=b, data="2027-03-25")
    regras.confirmar_lancamento(con, ana, l["id"])
    assert saldo(con, ana, b) == 500
    l = regras.voltar_a_previsto(con, ana, l["id"], "2027-03-25")
    assert (l["situacao"], l["data"]) == ("previsto", "2027-03-25")
    assert (saldo(con, ana, a), saldo(con, ana, b)) == (100000, 0)
