"""O mesmo dinheiro não pode contar duas vezes: a conta do app e o banco do histórico se reencontram. Tudo fictício."""
import pytest

from app import cartoes, historico, regras
from app.regras import Recusa
from testes.test_abertura import conta, criar, historia, lancar, usar

MES = "2027-03"


def total(con, u):
    return historico.resumo(con, u, MES)["patrimonio"]


def planilha(con, u, **bancos):
    """planilha(con, ana, Azul=(corrente, investimento)) na abertura de março."""
    historico.importar(con, u, {(b, p, MES): v for b, par in bancos.items() for p, v in zip(("corrente", "investimento"), par) if v is not None})


def nova(con, u, banco, titular="Ana", saldo=0, tipo="corrente", grupo=None, apelido=""):
    return regras.criar_conta(con, u, dict(nome="", instituicao=banco, apelido=apelido, titular=titular, tipo=tipo, dia_a_dia=tipo == "corrente", saldo_inicial=saldo, data_inicial="2027-03-01"), grupo)


def test_apagar_e_enviar_de_novo_religa_as_contas(con, ana):
    planilha(con, ana, Azul=(1000, 5000), Verde=(None, 700))
    usar(con, ana, "Azul")
    historico._entrar(con, ana, "Azul", "investimento")
    con.commit()
    lancar(con, ana, conta(con, ana, "Azul: Conta corrente")["id"], 30, "2027-03-05")
    assert total(con, ana) == 6670
    historico.apagar(con, ana)
    assert total(con, ana) == 5970  # só as contas do app
    planilha(con, ana, AZUL=(1000, 5000), Verde=(None, 700))
    assert total(con, ana) == 6670
    assert [c["banco"] for c in regras.listar_contas(con, ana)] == ["AZUL", "AZUL"]


def test_sugere_a_mesma_conta_pelo_nome_pelo_titular_e_pelo_valor(con, ana):
    itau, itau_bia = nova(con, ana, "Itaú", saldo=900), nova(con, ana, "Itaú", "Bia", 5)
    bruno = criar(con, ana, "Itaú | Bruno", 7)
    bb, mp = nova(con, ana, "Banco do Brasil", saldo=9000), nova(con, ana, "Mercado Pago", saldo=11, tipo="investimento")
    historico.importar(con, ana, {("Itaú | Ana", "corrente", MES): 500, ("Itaú | Bruno", "corrente", MES): 70, ("BB", "corrente", MES): 9000,
                                  ("Mercado Pago", "investimento", MES): 1200, ("Corretora", "investimento", MES): 33})
    r = historico.repetidas(con, ana)
    assert {p["banco"]: p["sugestao"] for p in r["partes"]} == {"Itaú | Ana": itau["id"], "Itaú | Bruno": bruno, "BB": bb["id"], "Mercado Pago": mp["id"], "Corretora": None}
    assert historico.para_hoje(con, ana)["repetidas"] == 4
    assert itau_bia["id"] in {c["id"] for c in r["contas"]}


def test_na_duvida_nao_sugere(con, ana):
    nova(con, ana, "Itaú", saldo=900), nova(con, ana, "Itaú", "Bia", 5)
    planilha(con, ana, Itaú=(500, None))
    assert historico.repetidas(con, ana)["partes"][0]["sugestao"] is None
    assert historico.para_hoje(con, ana)["repetidas"] == 0


def test_juntar_conta_o_dinheiro_uma_vez_e_leva_os_tipos(con, ana):
    c = nova(con, ana, "Itaú", saldo=900)
    i = nova(con, ana, "Itaú", saldo=4000, tipo="investimento", grupo=c["grupo"])
    lancar(con, ana, c["id"], 100, "2027-03-02")
    historico.importar(con, ana, {("Itaú | Ana", "corrente", MES): 500, ("Itaú | Ana", "investimento", MES): 4200})
    assert total(con, ana) == 900 - 100 + 4000 + 500 + 4200  # o erro: tudo em dobro
    historico.juntar_repetidas(con, ana, [dict(banco="Itaú | Ana", parte="corrente", conta_id=c["id"]), dict(banco="Itaú | Ana", parte="investimento", conta_id=i["id"])])
    assert total(con, ana) == 500 - 100 + 4200
    assert [x["nome"].split(":")[0] for x in regras.listar_contas(con, ana)] == ["Itaú, Ana", "Itaú, Ana"]
    assert historico.para_hoje(con, ana)["repetidas"] == 0


def test_responder_que_nao_e_a_mesma_encerra_a_pergunta(con, ana):
    c = nova(con, ana, "Itaú", saldo=900)
    historico.importar(con, ana, {("Itaú | Ana", "corrente", MES): 500})
    historico.juntar_repetidas(con, ana, [dict(banco="Itaú | Ana", parte="corrente", conta_id=None)])
    assert (historico.para_hoje(con, ana)["repetidas"], total(con, ana)) == (0, 1400)
    assert conta(con, ana, "Itaú, Ana")["id"] == c["id"]


def test_juntar_recusa_conta_repetida_de_outro_tipo_ou_de_outra_pessoa(con, ana, bia):
    c, i, alheia = nova(con, ana, "Itaú"), nova(con, ana, "Inter", tipo="investimento"), nova(con, bia, "Itaú")
    historico.importar(con, ana, {("A", "corrente", MES): 500, ("B", "corrente", MES): 600})
    for pares in ([("A", c), ("B", c)], [("A", i)], [("A", alheia)], [("Z", c)]):
        with pytest.raises(Recusa):
            historico.juntar_repetidas(con, ana, [dict(banco=b, parte="corrente", conta_id=x["id"]) for b, x in pares])
    assert not any(x["banco"] for x in regras.listar_contas(con, ana))


def test_excluir_conta_so_sem_lancamentos(con, ana, bia):
    c, outra = nova(con, ana, "Itaú", saldo=900), criar(con, ana, "Carteira", 50, tipo="carteira")
    nova(con, ana, "Itaú", saldo=40, tipo="investimento", grupo=c["grupo"])
    t = lancar(con, ana, c["id"], 10, "2027-03-05", "transferencia", outra)
    with pytest.raises(Recusa, match="tem 1 lançamento"):
        regras.excluir_conta(con, ana, c["id"])
    regras.excluir_lancamento(con, ana, t)
    with pytest.raises(Recusa):
        regras.excluir_conta(con, bia, c["id"])
    regras.excluir_conta(con, ana, c["id"])  # a conta sai inteira, e a lixeira dela também
    assert [x["id"] for x in regras.listar_contas(con, ana, arquivadas=True)] == [outra]
    assert con.execute("SELECT count(*) FROM lancamentos").fetchone()[0] == 0
    assert total(con, ana) == 50


def test_conta_que_paga_cartao_nao_sai(con, ana):
    c = nova(con, ana, "Itaú")
    cartoes.criar(con, ana, dict(nome="Roxo", vence=10, melhor=3, conta_id=c["id"]))
    with pytest.raises(Recusa, match="Roxo"):
        regras.excluir_conta(con, ana, c["id"])


def test_excluir_a_conta_ligada_deixa_o_banco_no_historico(con, ana):
    planilha(con, ana, Azul=(1000, None))
    usar(con, ana, "Azul")
    regras.excluir_conta(con, ana, conta(con, ana, "Azul")["id"])
    assert total(con, ana) == 1000


def test_o_nome_cadastrado_fica_em_qualquer_carga(con, ana):
    p = {("Azul", "corrente", MES): 1000, ("Sol", "investimento", MES): 500}
    historico.importar(con, ana, p)
    usar(con, ana, "Azul")
    c, = regras.listar_contas(con, ana)
    regras.editar_conta(con, ana, c["id"], c | dict(nome="Meu Azul", instituicao=None))
    historico.editar_banco(con, ana, "Sol", dict(nome="Meu Sol", agencia="", numero="", titular="Ana"))
    nomes = lambda: ([x["titulo"] for x in regras.listar_contas(con, ana)], {b: (d["nome"], d["titular"]) for b, d in historico.dados_dos_bancos(con, ana).items()})
    certo = (["Meu Azul"], {"Sol": ("Meu Sol", "Ana")})
    assert nomes() == certo
    historico.importar(con, ana, p)
    assert nomes() == certo
    historico.apagar(con, ana)
    assert nomes() == (["Meu Azul"], {})  # sem histórico, o banco não aparece
    historico.importar(con, ana, p)
    assert nomes() == certo
