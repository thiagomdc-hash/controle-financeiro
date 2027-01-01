"""Agência e número da conta: opcionais, só para contas de banco. Tudo fictício."""
import pytest

from app import exportar, historico, regras
from app.regras import Recusa
from testes.test_api import ana as ana_web, app, bia as bia_web, config  # noqa: F401
from testes.test_exportar_e_backup import ler_csv

BASE = dict(nome="Banco Azul", tipo="corrente", dia_a_dia=True, saldo_inicial=1000, data_inicial="2027-03-01")
dados = lambda c: (c["nome"], c["agencia"], c["numero"])


def test_guarda_muda_e_apaga(con, ana):
    c = regras.criar_conta(con, ana, BASE | dict(agencia=" 0001 ", numero="12345-6"))
    assert dados(c) == ("Banco Azul", "0001", "12345-6")
    assert dados(regras.editar_conta(con, ana, c["id"], BASE | dict(nome="Azul da casa"))) == ("Azul da casa", "0001", "12345-6")  # tela antiga não apaga
    assert dados(regras.editar_conta(con, ana, c["id"], BASE | dict(agencia="", numero="99-X"))) == ("Banco Azul", "", "99-X")
    assert dados(regras.listar_contas(con, ana)[0]) == ("Banco Azul", "", "99-X")


def test_e_opcional_e_carteira_nao_tem(con, ana):
    assert dados(regras.criar_conta(con, ana, BASE)) == ("Banco Azul", "", "")
    assert dados(regras.criar_conta(con, ana, BASE | dict(nome="Carteira", tipo="carteira", agencia="1", numero="2"))) == ("Carteira", "", "")


@pytest.mark.parametrize("ruim", [dict(agencia="12<3"), dict(numero="minha conta"), dict(numero="1" * 21)])
def test_recusa_o_que_nao_e_numero_de_conta(con, ana, ruim):
    with pytest.raises(Recusa):
        regras.criar_conta(con, ana, BASE | ruim)


def test_mudar_o_nome_nao_desliga_do_historico(con, ana):
    historico.importar(con, ana, {("Azul", "corrente", "2027-03"): 700})
    historico.ligar(con, ana, [dict(banco="Azul", usar=True, conta_id=None)])
    c, = regras.listar_contas(con, ana)
    regras.editar_conta(con, ana, c["id"], BASE | dict(nome="Conta da casa", agencia="0001", numero="1-2"))
    historico.gravar_mes(con, ana, "2027-03", [("Azul", "corrente", 800)])
    assert [(x["nome"], x["saldo"]) for x in regras.listar_contas(con, ana)] == [("Conta da casa", 800)]


def test_sai_na_planilha(con, ana):
    regras.criar_conta(con, ana, BASE | dict(agencia="0001", numero="12345-6"))
    c, = ler_csv(exportar.gerar_zip(con, ana), "contas.csv")
    assert (c["Agência"], c["Número"]) == ("0001", "12345-6")


# ---------- banco do histórico que não é conta do app, como uma corretora só com investimentos ----------

def corretora(con, u):
    historico.importar(con, u, {("Corretora Sol", "investimento", "2027-03"): 9000, ("Azul", "corrente", "2027-03"): 700})


def test_banco_sem_conta_tem_nome_agencia_e_numero_sem_mexer_no_dinheiro(con, ana, bia):
    corretora(con, ana)
    corretora(con, bia)
    antes = regras.resumo(con, ana, "2027-03")
    historico.editar_banco(con, ana, "corretora sol", dict(nome=" Sol  da casa ", agencia="0001", numero="12-3"))
    assert {b: dados(d) for b, d in historico.ver(con, ana)["bancos"].items()} == {"Corretora Sol": ("Sol da casa", "0001", "12-3")}
    assert historico.ver(con, bia)["bancos"] == {}
    assert regras.resumo(con, ana, "2027-03") == antes and regras.listar_contas(con, ana) == []
    historico.importar(con, ana, {("CORRETORA SOL", "investimento", "2027-03"): 9500})  # planilha nova não apaga
    assert historico.ver(con, ana)["bancos"]["CORRETORA SOL"]["nome"] == "Sol da casa"


def test_banco_sem_conta_recusa_o_que_nao_serve(con, ana):
    corretora(con, ana)
    regras.criar_conta(con, ana, BASE | dict(nome="Carteira"))
    certo = dict(nome="Sol", agencia="", numero="")
    for banco, d in (("Não existe", certo), ("Azul", certo | dict(nome="carteira")), ("Azul", certo | dict(nome="Corretora Sol")), ("Azul", certo | dict(nome=" ")), ("Azul", certo | dict(numero="abc"))):
        with pytest.raises(Recusa):
            historico.editar_banco(con, ana, banco, d)
    historico.editar_banco(con, ana, "Azul", certo | dict(nome="Azul"))
    assert list(historico.ver(con, ana)["bancos"]) == ["Azul"]


def test_dados_do_banco_passam_para_a_conta_nova_saem_no_csv_e_se_apagam(con, ana):
    corretora(con, ana)
    historico.editar_banco(con, ana, "Azul", dict(nome="Azul da casa", agencia="0001", numero="9-9"))
    b, = ler_csv(exportar.gerar_zip(con, ana), "bancos.csv")
    assert (b["Banco"], b["Nome"], b["Agência"], b["Número"]) == ("Azul", "Azul da casa", "0001", "9-9")
    historico.ligar(con, ana, [dict(banco="Azul", usar=True, conta_id=None)])
    assert [dados(c) for c in regras.listar_contas(con, ana)] == [("Azul da casa", "0001", "9-9")]
    historico.apagar(con, ana)
    assert con.execute("SELECT count(*) FROM dados_do_banco").fetchone()[0] == 0


def test_rota_do_banco(ana_web, bia_web):  # noqa: F811
    ana_web.put("/api/historico/abertura/2027-03", json=dict(saldos=[dict(banco="Sol", parte="investimento", saldo=100)]))
    corpo = dict(banco="Sol", nome="Sol da casa", agencia="", numero="1-2")
    assert ana_web.put("/api/historico/banco", json=corpo).json()["bancos"]["Sol"]["nome"] == "Sol da casa"
    assert bia_web.put("/api/historico/banco", json=corpo).status_code == 404
