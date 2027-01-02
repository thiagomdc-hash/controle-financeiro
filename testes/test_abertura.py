"""Hoje parte da abertura do mês: banco do histórico vira conta, e o saldo soma os lançamentos desde o dia 1º. Tudo fictício."""
from datetime import date

import pytest

from app import historico, regras
from app.regras import Recusa
from testes.test_api import ana as ana_web, app, bia as bia_web, config  # noqa: F401

# O relógio dos testes está em 18/03/2027


def historia(con, u, **bancos):
    """historia(con, ana, Azul={"2027-03": 1000}): aberturas da conta corrente, como se viessem da planilha."""
    historico.importar(con, u, {(b, "corrente", mes): v for b, meses in bancos.items() for mes, v in meses.items()})


def usar(con, u, *bancos, conta=None):
    historico.ligar(con, u, [dict(banco=b, usar=True, conta_id=conta) for b in bancos])


def conta(con, u, nome):
    return next(c for c in regras.listar_contas(con, u) if c["nome"] == nome)


def criar(con, u, nome, saldo=0, desde="2027-01-01", tipo="corrente", dia=True):
    return regras.criar_conta(con, u, dict(nome=nome, tipo=tipo, dia_a_dia=dia, saldo_inicial=saldo, data_inicial=desde))["id"]


def lancar(con, u, onde, valor, data, tipo="gasto", destino=None):
    return regras.criar_lancamento(con, u, dict(tipo=tipo, valor=valor, data=data, descricao="x", conta_id=onde, destino_id=destino, categoria_id=None, pedido=None, previsto=False))["id"]


def dia(con, u):
    return historico.para_hoje(con, u)["dia"]


# ---------- o saldo ----------

def test_banco_escolhido_vira_conta_com_a_abertura_do_mes(con, ana):
    historia(con, ana, Azul={"2027-02": 900, "2027-03": 1000}, Verde={"2027-03": 500})
    usar(con, ana, "Azul")
    c, = regras.listar_contas(con, ana)
    assert (c["nome"], c["tipo"], c["dia_a_dia"], c["saldo"], c["data_inicial"]) == ("Azul", "corrente", True, 1000, "2027-03-01")
    assert c["abertura"] == dict(mes="2027-03", saldo=1000)
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 1000


def test_lancamentos_do_dia_primeiro_em_diante_entram_na_soma(con, ana):
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul")
    c = conta(con, ana, "Azul")["id"]
    lancar(con, ana, c, 100, "2027-03-01")
    lancar(con, ana, c, 50, "2027-03-18", "receita")
    lancar(con, ana, c, 700, "2027-03-19")  # previsto não conta
    assert conta(con, ana, "Azul")["saldo"] == 950


def test_abertura_nova_vira_o_ponto_de_partida_e_sem_ela_a_conta_continua(con, ana, relogio):
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul")
    c = conta(con, ana, "Azul")["id"]
    lancar(con, ana, c, 100, "2027-03-10")
    relogio["dia"] = date(2027, 4, 3)
    lancar(con, ana, c, 20, "2027-04-02")
    assert conta(con, ana, "Azul")["saldo"] == 880
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "corrente", 850)])
    assert conta(con, ana, "Azul")["saldo"] == 830
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "corrente", None)])
    assert conta(con, ana, "Azul")["saldo"] == 880


def test_abertura_de_mes_que_nao_chegou_espera(con, ana, relogio):
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul")
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "corrente", 5)])
    assert conta(con, ana, "Azul")["saldo"] == 1000
    relogio["dia"] = date(2027, 4, 1)
    assert conta(con, ana, "Azul")["saldo"] == 5


def test_estimado_nao_serve_de_partida(con, ana, relogio):
    historia(con, ana, Azul={"2027-01": 100, "2027-03": 300})
    relogio["dia"] = date(2027, 2, 10)
    usar(con, ana, "Azul")
    assert conta(con, ana, "Azul")["abertura"] == dict(mes="2027-01", saldo=100)


def test_abertura_zero_vale_zero(con, ana):
    historia(con, ana, Azul={"2027-02": 900, "2027-03": 0}, Verde={"2027-03": 10})
    usar(con, ana, "Azul")
    assert conta(con, ana, "Azul")["saldo"] == 0


def test_ajustar_saldo_parte_da_abertura(con, ana):
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul")
    assert regras.ajustar_saldo(con, ana, conta(con, ana, "Azul")["id"], 700, None)["saldo"] == 700


def test_conta_sem_ligacao_nao_muda(con, ana):
    c = criar(con, ana, "Azul", 5000)
    lancar(con, ana, c, 100, "2027-02-10")
    historia(con, ana, Azul={"2027-03": 1000})
    assert (conta(con, ana, "Azul")["saldo"], conta(con, ana, "Azul")["abertura"]) == (4900, None)


# ---------- escolher ----------

def test_juntar_com_conta_que_ja_existe_guarda_os_lancamentos(con, ana):
    c = criar(con, ana, "Meu banco", 5000)
    lancar(con, ana, c, 100, "2027-02-10")
    lancar(con, ana, c, 30, "2027-03-05")
    historia(con, ana, Azul={"2027-03": 1000})
    opcoes = historico.opcoes(con, ana)
    assert opcoes["contas"] == [dict(id=c, nome="Meu banco", saldo=4870, data_inicial="2027-01-01", movimento=-30)]
    usar(con, ana, "Azul", conta=c)
    assert [(x["nome"], x["saldo"]) for x in regras.listar_contas(con, ana)] == [("Meu banco", 970)]
    assert len(regras.listar_lancamentos(con, ana)["itens"]) == 2


def test_conta_que_comecou_depois_da_abertura_fica_como_esta(con, ana):
    c = criar(con, ana, "Azul", 5000, "2027-03-10")
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul", conta=c)
    assert (conta(con, ana, "Azul")["saldo"], conta(con, ana, "Azul")["abertura"]) == (5000, None)


def test_opcoes_mostram_os_bancos_do_ultimo_mes_com_zeros_no_fim(con, ana):
    historia(con, ana, Antigo={"2027-01": 50}, Zerado={"2027-02": 9, "2027-03": 0}, Azul={"2027-03": 100}, Verde={"2027-03": 900})
    c = criar(con, ana, "azul")
    o = historico.opcoes(con, ana)
    assert o["mes"] == "2027-03"
    assert [(b["banco"], b["saldo"], b["conta_id"], b["sugestao"]) for b in o["bancos"]] == [("Verde", 900, None, None), ("Azul", 100, None, c), ("Zerado", 0, None, None)]


def test_desmarcar_tira_de_hoje_sem_apagar_nada(con, ana):
    historia(con, ana, Azul={"2027-03": 1000}, Verde={"2027-03": 500})
    usar(con, ana, "Azul", "Verde")
    lancar(con, ana, conta(con, ana, "Verde")["id"], 100, "2027-03-02")
    historico.ligar(con, ana, [dict(banco="Verde", usar=False, conta_id=None)])
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 1000
    assert (conta(con, ana, "Verde")["dia_a_dia"], conta(con, ana, "Verde")["saldo"]) == (False, 400)
    usar(con, ana, "Verde")
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 1400
    assert len(regras.listar_contas(con, ana)) == 2


def test_recusas_nao_gravam_nada_pela_metade(con, ana, bia):
    historia(con, ana, Azul={"2027-03": 1000}, Verde={"2027-03": 500})
    c, dela = criar(con, ana, "Conta"), criar(con, bia, "Da Bia")
    poupanca = criar(con, ana, "Poupança", tipo="poupanca", dia=False)
    um = lambda b, conta_id=None: dict(banco=b, usar=True, conta_id=conta_id)
    for ruim in ([um("Azul", c), um("Verde", c)], [um("Azul"), um("Nenhum")], [um("Azul"), um("Verde", dela)], [um("Azul"), um("Verde", poupanca)], [um("Azul"), um("Azul")]):
        with pytest.raises(Recusa):
            historico.ligar(con, ana, ruim)
        assert all(x["abertura"] is None for x in regras.listar_contas(con, ana)) and len(regras.listar_contas(con, ana)) == 2


def test_cada_pessoa_usa_so_o_proprio_historico(con, ana, bia):
    historia(con, ana, Azul={"2027-03": 1000})
    historia(con, bia, Azul={"2027-03": 7})
    usar(con, ana, "Azul")
    usar(con, bia, "Azul")
    assert (conta(con, ana, "Azul")["saldo"], conta(con, bia, "Azul")["saldo"]) == (1000, 7)


# ---------- o histórico muda ----------

def test_planilha_nova_com_o_nome_escrito_de_outro_jeito_continua_ligada(con, ana):
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul")
    historia(con, ana, AZUL={"2027-03": 1200})
    assert conta(con, ana, "Azul")["saldo"] == 1200


def test_apagar_o_historico_nao_muda_o_saldo_das_contas(con, ana):
    c = criar(con, ana, "Azul", 5000)
    lancar(con, ana, c, 100, "2027-02-10")
    lancar(con, ana, c, 30, "2027-03-05")
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul", conta=c)
    historico.apagar(con, ana)
    assert (conta(con, ana, "Azul")["saldo"], conta(con, ana, "Azul")["abertura"]) == (970, None)


# ---------- o que Hoje mostra ----------

def test_hoje_explica_o_saldo(con, ana):
    historia(con, ana, Azul={"2027-03": 1000}, Verde={"2027-03": 500})
    usar(con, ana, "Azul", "Verde")
    carteira = criar(con, ana, "Carteira", 80, "2027-02-01", "carteira")
    poupanca = criar(con, ana, "Poupança", 0, tipo="poupanca", dia=False)
    azul = conta(con, ana, "Azul")["id"]
    lancar(con, ana, carteira, 30, "2027-02-20")
    lancar(con, ana, azul, 200, "2027-03-02")
    lancar(con, ana, azul, 70, "2027-03-03", "receita")
    lancar(con, ana, azul, 100, "2027-03-04", "transferencia", poupanca)
    lancar(con, ana, azul, 10, "2027-03-04", "transferencia", carteira)
    d = dia(con, ana)
    assert d == dict(mes="2027-03", partida=1550, entradas=70, gastos=200, outros=-100, faltam=0)
    assert d["partida"] + d["entradas"] - d["gastos"] + d["outros"] == regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"]


def test_hoje_diz_quantas_aberturas_faltam_no_mes_novo(con, ana, relogio):
    historia(con, ana, Azul={"2027-03": 1000}, Verde={"2027-03": 500})
    usar(con, ana, "Azul", "Verde")
    lancar(con, ana, conta(con, ana, "Azul")["id"], 100, "2027-03-10")
    relogio["dia"] = date(2027, 4, 3)
    assert dia(con, ana) == dict(mes="2027-04", partida=1400, entradas=0, gastos=0, outros=0, faltam=2)
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "corrente", 850)])
    assert (dia(con, ana)["partida"], dia(con, ana)["faltam"]) == (1350, 1)


def test_hoje_mostra_a_diferenca_entre_a_abertura_e_os_lancamentos(con, ana, relogio):
    historia(con, ana, Azul={"2027-02": 1, "2027-03": 1000}, Verde={"2027-03": 500})
    usar(con, ana, "Azul", "Verde")
    assert historico.para_hoje(con, ana)["diferencas"] == []  # o que veio antes da conta não é comparado
    c = conta(con, ana, "Azul")["id"]
    lancar(con, ana, c, 100, "2027-03-10")
    relogio["dia"] = date(2027, 4, 3)
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "corrente", 850), ("Verde", "corrente", 500)])
    assert historico.para_hoje(con, ana)["diferencas"] == [dict(conta="Azul", conta_id=c, esperado=900, abertura=850, diferenca=-50)]
    lancar(con, ana, c, 50, "2027-03-20")  # o gasto esquecido fecha a conta sem mexer no saldo de agora
    assert historico.para_hoje(con, ana)["diferencas"] == []
    assert conta(con, ana, "Azul")["saldo"] == 850


def test_hoje_mostra_o_patrimonio_da_abertura(con, ana):
    historico.importar(con, ana, {("Azul", "corrente", "2026-12"): 5, ("Azul", "corrente", "2027-02"): 90, ("Azul", "corrente", "2027-03"): 100,
                                  ("Azul", "investimento", "2027-02"): 800, ("Verde", "investimento", "2027-03"): 900})
    h = historico.para_hoje(con, ana)
    assert h["patrimonio"] == dict(mes="2027-03", corrente=100, investimento=900, desde="2026-12", faltam=1, fora=0, meses=[["2026-12", 5], ["2027-01", 48], ["2027-02", 890], ["2027-03", 1000]])
    assert (h["dia"], h["a_escolher"]) == (None, 1)
    usar(con, ana, "Azul")
    assert historico.para_hoje(con, ana)["a_escolher"] == 0


def test_evolucao_traz_as_treze_ultimas_aberturas(con, ana):
    historia(con, ana, Azul={f"{2026 + (m > 12)}-{(m - 1) % 12 + 1:02}": m * 10 for m in range(1, 16)})
    meses = historico.para_hoje(con, ana)["patrimonio"]["meses"]
    assert (len(meses), meses[0], meses[-1]) == (13, ["2026-03", 30], ["2027-03", 150])


def test_abertura_soma_a_conta_que_esta_fora_do_historico(con, ana):
    """Sem isso, a conta que já existia pareceria dinheiro novo no mês."""
    historia(con, ana, Azul={"2027-03": 1000})
    usar(con, ana, "Azul")
    bolso = criar(con, ana, "Bolso", 300, "2027-01-10")
    lancar(con, ana, bolso, 40, "2027-02-10")
    lancar(con, ana, bolso, 25, "2027-03-05")  # deste mês: não muda a abertura
    criar(con, ana, "Nova", 70, "2027-03-02")  # começou neste mês: não estava na abertura
    p = historico.para_hoje(con, ana)["patrimonio"]
    assert (p["corrente"] + p["investimento"], p["fora"]) == (1000, 260)


def test_hoje_sem_historico_fica_como_antes(con, ana):
    criar(con, ana, "Azul", 10)
    assert historico.para_hoje(con, ana) == dict(dia=None, diferencas=[], patrimonio=None, a_escolher=0, repetidas=0)


def test_rotas(ana_web, app, bia_web):
    historico_ = {"saldos": [{"banco": "Azul", "parte": "corrente", "saldo": 1000}]}
    hoje = ana_web.get("/api/inicio").json()["hoje"][:7]
    assert ana_web.put(f"/api/historico/abertura/{hoje}", json=historico_).status_code == 200
    assert ana_web.get("/api/inicio").json()["abertura"]["a_escolher"] == 1
    assert [b["banco"] for b in ana_web.get("/api/historico/contas").json()["bancos"]] == ["Azul"]
    assert ana_web.put("/api/historico/contas", json={"bancos": [{"banco": "Azul", "usar": True, "conta_id": None}]}).status_code == 200
    d = ana_web.get("/api/inicio").json()
    assert (d["contas"][0]["saldo"], d["abertura"]["dia"]["partida"]) == (1000, 1000)
    assert bia_web.get("/api/historico/contas").json()["bancos"] == []
    assert bia_web.put("/api/historico/contas", json={"bancos": [{"banco": "Azul", "usar": True, "conta_id": None}]}).status_code == 422
