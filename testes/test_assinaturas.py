"""Assinaturas no cartão: o que entra sozinho em cada fatura. Tudo fictício, com hoje em 18/03/2027, vencimento dia 10 e melhor dia 3."""
from datetime import date

import pytest

from app import assinaturas, cartoes, painel, regras
from app.regras import Recusa
from testes.test_cartoes import azul, cartao, comprar, faturas  # noqa: F401
from testes.test_regras import categoria, saldo


@pytest.fixture
def roxo(con, ana, azul):  # noqa: F811
    return cartao(con, ana, azul)


def assinar(con, u, cartao_id, valor=4490, data="2027-03-20", **mais):
    return assinaturas.criar(con, u, dict(cartao_id=cartao_id, valor=valor, data=data, repete="mes", fim=None, descricao="Vídeo", categoria_id=None, pedido=None) | mais)


def editar(con, u, s, **mais):
    agora = next(x for x in assinaturas.listar(con, u) if x["id"] == s["id"])
    return assinaturas.editar(con, u, s["id"], dict(valor=agora["proxima"]["valor"], vale="todas", cobranca=agora["proxima"]["mes"], descricao=agora["descricao"], categoria_id=agora["categoria_id"], fim=agora["fim"]) | mais)


totais = lambda con, u, c: {f["mes"]: f["total"] for f in faturas(con, u, c)}
dias = lambda con, u, c: [i["data"] for f in faturas(con, u, c) for i in cartoes.itens(con, u, c, f["mes"])]


def test_entra_sozinha_nas_proximas_faturas(con, ana, azul, roxo):  # noqa: F811
    s = assinar(con, ana, roxo)
    assert totais(con, ana, roxo) == {"2027-04": 4490, "2027-05": 4490, "2027-06": 4490}  # até três faturas depois deste mês
    assert dias(con, ana, roxo) == ["2027-03-20", "2027-04-20", "2027-05-20"]
    assert s["proxima"] == dict(data="2027-03-20", mes="2027-03", valor=4490, vence="2027-04-10", compra_id=s["proxima"]["compra_id"])
    assert saldo(con, ana, azul) == 1000000
    i = cartoes.itens(con, ana, roxo, "2027-04")[0]
    assert (i["situacao"], i["assinatura_id"], i["cobranca"], i["descricao"]) == ("previsto", s["id"], "2027-03", "Vídeo")


def test_segue_entrando_sem_repetir(con, ana, roxo, relogio):
    assinar(con, ana, roxo)
    assinaturas.completar(con)
    assinaturas.completar(con)
    assert len(dias(con, ana, roxo)) == 3
    relogio["dia"] = date(2027, 5, 2)
    assinaturas.completar(con)
    assert dias(con, ana, roxo) == ["2027-03-20", "2027-04-20", "2027-05-20", "2027-06-20", "2027-07-20"]


def test_conta_no_gasto_do_mes_em_que_a_fatura_vence(con, ana, roxo, relogio):
    assinar(con, ana, roxo, categoria_id=categoria(con, ana))
    relogio["dia"] = date(2027, 4, 1)
    assert painel.ver(con, ana)["gastos_previstos"] == 4490


def test_dia_31_e_bissexto(con, ana, roxo, relogio):
    relogio["dia"] = date(2028, 1, 20)
    assinar(con, ana, roxo, data="2028-01-31")
    assert dias(con, ana, roxo) == ["2028-01-31", "2028-02-29", "2028-03-31"]


def test_todo_ano(con, ana, roxo, relogio):
    s = assinar(con, ana, roxo, 14900, "2027-03-20", repete="ano")
    assert dias(con, ana, roxo) == ["2027-03-20"]
    relogio["dia"] = date(2027, 3, 21)
    agora = assinaturas.listar(con, ana)[0]["proxima"]
    assert agora == dict(data="2028-03-20", mes="2028-03", valor=14900, vence="2028-04-10", compra_id=None)
    editar(con, ana, s, valor=15900)  # a próxima ainda não está em nenhuma fatura: o valor novo fica guardado
    assert assinaturas.listar(con, ana)[0]["proxima"]["valor"] == 15900 and totais(con, ana, roxo) == {"2027-04": 14900}
    with pytest.raises(Recusa, match="ainda não está em nenhuma fatura"):
        editar(con, ana, s, valor=100, vale="uma")
    relogio["dia"] = date(2028, 1, 5)
    assinaturas.completar(con)
    assert totais(con, ana, roxo)["2028-04"] == 15900


def test_ate_quando(con, ana, roxo, relogio):
    assinar(con, ana, roxo, fim="2027-04")
    assert dias(con, ana, roxo) == ["2027-03-20", "2027-04-20"]
    relogio["dia"] = date(2027, 4, 21)
    assinaturas.completar(con)
    s = assinaturas.listar(con, ana)[0]
    assert s["proxima"] is None and s["ultima"] == "2027-04-20" and len(dias(con, ana, roxo)) == 2


def test_mudar_o_preco_de_uma_ou_das_proximas(con, ana, roxo, relogio):
    s = assinar(con, ana, roxo)
    editar(con, ana, s, valor=5990, vale="uma")
    assert totais(con, ana, roxo) == {"2027-04": 5990, "2027-05": 4490, "2027-06": 4490}
    editar(con, ana, s, valor=4990, cobranca="2027-04")
    assert totais(con, ana, roxo) == {"2027-04": 5990, "2027-05": 4990, "2027-06": 4990}
    relogio["dia"] = date(2027, 5, 2)
    assinaturas.completar(con)
    assert totais(con, ana, roxo)["2027-07"] == 4990


def test_mudar_so_o_nome_nao_mexe_nos_valores(con, ana, roxo):
    s, k = assinar(con, ana, roxo), categoria(con, ana)
    editar(con, ana, s, valor=5990, vale="uma")
    editar(con, ana, s, descricao="Filmes", categoria_id=k)
    assert totais(con, ana, roxo) == {"2027-04": 5990, "2027-05": 4490, "2027-06": 4490}
    assert {(i["descricao"], i["categoria_id"]) for f in faturas(con, ana, roxo) for i in cartoes.itens(con, ana, roxo, f["mes"])} == {("Filmes", k)}


def test_fatura_paga_nao_muda(con, ana, azul, roxo):  # noqa: F811
    s = assinar(con, ana, roxo)
    cartoes.pagar(con, ana, roxo, "2027-04", dict(conta_id=azul, data="2027-03-18", pedido="pagar-01"))
    for acao in (lambda: editar(con, ana, s, valor=5990), lambda: assinaturas.encerrar(con, ana, s["id"], "2027-03"), lambda: assinaturas.excluir(con, ana, s["id"])):
        with pytest.raises(Recusa, match="já foi paga"):
            acao()
    editar(con, ana, s, valor=5990, cobranca="2027-04")
    assert totais(con, ana, roxo) == {"2027-04": 4490, "2027-05": 5990, "2027-06": 5990}


def test_encerrar_e_desfazer(con, ana, roxo, relogio):
    s = assinar(con, ana, roxo)
    editar(con, ana, s, valor=5990, vale="uma", cobranca="2027-05")
    relogio["dia"] = date(2027, 4, 2)
    assinaturas.encerrar(con, ana, s["id"], "2027-04")
    assert totais(con, ana, roxo) == {"2027-04": 4490}
    assinaturas.completar(con)
    assert totais(con, ana, roxo) == {"2027-04": 4490} and assinaturas.listar(con, ana)[0]["proxima"] is None
    assinaturas.reabrir(con, ana, s["id"], None)
    assert totais(con, ana, roxo) == {"2027-04": 4490, "2027-05": 4490, "2027-06": 5990, "2027-07": 4490}  # o valor que era só de uma volta também


def test_cobranca_excluida_nao_volta(con, ana, roxo, relogio):
    s = assinar(con, ana, roxo)
    cartoes.excluir_compra(con, ana, s["proxima"]["compra_id"])
    relogio["dia"] = date(2027, 5, 30)
    regras.limpar_excluidos(con)
    assinaturas.completar(con)
    assert "2027-03-20" not in dias(con, ana, roxo) and len(dias(con, ana, roxo)) == 4


def test_excluir_desfaz_a_inclusao(con, ana, roxo):
    s = assinar(con, ana, roxo)
    assinaturas.excluir(con, ana, s["id"])
    assert assinaturas.listar(con, ana) == [] and faturas(con, ana, roxo) == []


def test_pedido_repetido_nao_grava_duas_vezes(con, ana, roxo):
    assert assinar(con, ana, roxo, pedido="pedido-01")["id"] == assinar(con, ana, roxo, pedido="pedido-01")["id"]
    assert len(dias(con, ana, roxo)) == 3


def test_cobranca_so_muda_pela_assinatura(con, ana, roxo):
    s = assinar(con, ana, roxo)
    with pytest.raises(Recusa, match="assinatura"):
        cartoes.editar_compra(con, ana, s["proxima"]["compra_id"], dict(cartao_id=roxo, valor=1, vezes=1, data="2027-03-18", descricao="", categoria_id=None))


def test_mudar_os_dias_do_cartao_leva_as_proximas(con, ana, azul, roxo):  # noqa: F811
    comprar(con, ana, roxo, 1000)
    assinar(con, ana, roxo)
    cartoes.editar(con, ana, roxo, dict(nome="Roxo", vence=25, melhor=22, conta_id=azul))
    fs = totais(con, ana, roxo)
    assert fs == {"2027-03": 4490, "2027-04": 4490 + 1000, "2027-05": 4490, "2027-06": 4490}  # a compra já feita fica onde estava


def test_arquivar_cartao_com_assinatura(con, ana, roxo):
    s = assinar(con, ana, roxo)
    with pytest.raises(Recusa, match="assinatura"):
        cartoes.arquivar(con, ana, roxo, True)
    assinaturas.encerrar(con, ana, s["id"], "2027-03")
    assert cartoes.arquivar(con, ana, roxo, True)["arquivado"]


def test_categoria_de_assinatura_sem_fatura_nao_sai(con, ana, roxo):
    k = categoria(con, ana)
    s = assinar(con, ana, roxo, data="2027-12-20", repete="ano", categoria_id=k)
    with pytest.raises(Recusa, match="1 lançamento"):
        regras.excluir_categoria(con, ana, k)
    assinaturas.encerrar(con, ana, s["id"], "2027-12")
    regras.excluir_categoria(con, ana, k)
    assert assinaturas.listar(con, ana)[0]["categoria_id"] is None


@pytest.mark.parametrize("muda,erro", [(dict(valor=0), "valor"), (dict(data="2027-01-02"), "já venceu"), (dict(data="ontem"), "data"), (dict(fim="2027-02"), "depois"), (dict(fim="abril"), "mês"), (dict(cartao_id=99), "não encontrado")])
def test_recusas(con, ana, roxo, muda, erro):
    with pytest.raises(Recusa, match=erro):
        assinar(con, ana, **(dict(cartao_id=roxo) | muda))


def test_uma_pessoa_nao_mexe_na_assinatura_da_outra(con, ana, bia, roxo):
    s = assinar(con, ana, roxo)
    for acao in (lambda: assinaturas.encerrar(con, bia, s["id"], "2027-03"), lambda: assinaturas.reabrir(con, bia, s["id"], None), lambda: assinaturas.excluir(con, bia, s["id"]),
                 lambda: assinaturas.editar(con, bia, s["id"], dict(valor=1, vale="todas", cobranca="2027-03", descricao="", categoria_id=None, fim=None)), lambda: assinar(con, bia, roxo)):
        with pytest.raises(Recusa, match="não encontrad"):
            acao()
    assert assinaturas.listar(con, bia) == []


def test_a_fatura_diz_quanto_e_assinatura(con, ana, roxo):
    comprar(con, ana, roxo, valor=10000, data="2027-03-18")
    assinar(con, ana, roxo)
    abril = next(f for f in faturas(con, ana, roxo) if f["mes"] == "2027-04")
    assert (abril["total"], abril["assinaturas"]) == (14490, 4490)


def test_mudar_so_o_nome_nao_mexe_em_nenhum_valor(con, ana, roxo):
    s = assinar(con, ana, roxo)
    editar(con, ana, s, valor=5000, vale="uma")
    assinaturas.encerrar(con, ana, s["id"], "2027-05")
    antes = totais(con, ana, roxo)
    r = assinaturas.editar(con, ana, s["id"], dict(valor=None, vale="todas", cobranca="2027-03", descricao="Outro", categoria_id=None, fim="2027-04"))
    assert (r["descricao"], totais(con, ana, roxo)) == ("Outro", antes)
