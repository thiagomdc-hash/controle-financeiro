"""Uma conta de banco com corrente, poupança e investimento, e a transferência entre eles. Tudo fictício, com hoje em 18/03/2027."""
import sqlite3

import pytest

from app import historico, regras
from app.regras import Recusa
from testes.test_api import ana as ana_web, app, bia as bia_web, config  # noqa: F401

NUBANK = "18236120"
NOVA = dict(nome="", instituicao=NUBANK, apelido="", titular="Ana", data_inicial="2027-03-01",
            tipos=[dict(tipo="corrente", saldo=200000), dict(tipo="poupanca", saldo=0), dict(tipo="investimento", saldo=500000)])
FICHA = dict(nome="", titular="Ana", agencia="", numero="", mudancas=[], instituicao=NUBANK, apelido="", sem_dados=False)
por_tipo = lambda con, u: {c["tipo"]: c for c in regras.listar_contas(con, u)}
saldos = lambda con, u: {c["nome"]: c["saldo"] for c in regras.listar_contas(con, u)}


def mover(con, u, de, para, valor, data="2027-03-18", pedido="pedido-transferencia"):
    ponta = lambda x: dict(conta_id=x, banco=None, parte=None) if type(x) is int else dict(conta_id=None, banco=x[0], parte=x[1])
    return historico.transferir(con, u, dict(de=ponta(de), para=ponta(para), valor=valor, data=data, descricao="", pedido=pedido))


@pytest.fixture
def planilha(con, ana):
    """Azul tem as duas partes, Sol só investimento. A última abertura é março."""
    historico.importar(con, ana, {("Azul", "corrente", "2027-02"): 50000, ("Azul", "investimento", "2027-02"): 880000, ("Azul", "corrente", "2027-03"): 70000,
                                  ("Azul", "investimento", "2027-03"): 900000, ("Sol", "investimento", "2027-03"): 30000})


# ---------- incluir ----------

def test_um_cadastro_com_os_tres_tipos(con, ana, bia):
    regras.criar_cadastro(con, ana, NOVA)
    assert saldos(con, ana) == {"Nubank, Ana: Conta corrente": 200000, "Nubank, Ana: Poupança": 0, "Nubank, Ana: Investimento": 500000}
    c = por_tipo(con, ana)
    assert {x["titulo"] for x in c.values()} == {"Nubank, Ana"} and len({x["grupo"] for x in c.values()}) == 1
    assert [c[t]["dia_a_dia"] for t in ("corrente", "poupanca", "investimento")] == [True, False, False]
    r = regras.resumo(con, ana, "2027-03")
    assert (r["saldo_total"], r["saldo_dia_a_dia"]) == (700000, 200000)
    assert regras.listar_contas(con, bia) == []


def test_um_tipo_so_fica_com_o_nome_simples(con, ana):
    regras.criar_cadastro(con, ana, NOVA | dict(tipos=[dict(tipo="poupanca", saldo=100)]))
    regras.criar_cadastro(con, ana, NOVA | dict(instituicao="", apelido="Bolso", tipos=[dict(tipo="carteira", saldo=50)]))
    assert saldos(con, ana) == {"Bolso": 50, "Nubank, Ana": 100}


@pytest.mark.parametrize("tipos", [[], [dict(tipo="corrente", saldo=1)] * 2, [dict(tipo="carteira", saldo=1), dict(tipo="corrente", saldo=1)]])
def test_recusa_tipos_que_nao_fazem_sentido(con, ana, tipos):
    with pytest.raises(Recusa):
        regras.criar_cadastro(con, ana, NOVA | dict(tipos=tipos))
    assert regras.listar_contas(con, ana) == []


def test_recusa_a_mesma_conta_duas_vezes_sem_gravar_nada(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    with pytest.raises(Recusa, match="Ana já tem uma conta neste banco"):
        regras.criar_cadastro(con, ana, NOVA | dict(tipos=[dict(tipo="poupanca", saldo=1)]))
    assert len(regras.listar_contas(con, ana)) == 3


# ---------- editar ----------

def test_ficha_vale_para_todos_os_tipos(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    historico.editar_ficha(con, ana, por_tipo(con, ana)["poupanca"]["id"], FICHA | dict(titular="Bruno", agencia="0001", mudancas=["2027-03-10"]))
    for c in regras.listar_contas(con, ana):
        assert (c["titulo"], c["agencia"], c["mudancas"]) == ("Nubank, Bruno", "0001", ["2027-03-10"])
    assert "Nubank, Bruno: Investimento" in saldos(con, ana)


def test_acrescenta_e_tira_tipo(con, ana):
    regras.criar_cadastro(con, ana, NOVA | dict(tipos=[dict(tipo="corrente", saldo=200000)]))
    id_ = por_tipo(con, ana)["corrente"]["id"]
    historico.editar_ficha(con, ana, id_, FICHA | dict(novos=[dict(tipo="poupanca", saldo=300)], data_inicial="2027-03-05"))
    assert saldos(con, ana) == {"Nubank, Ana: Conta corrente": 200000, "Nubank, Ana: Poupança": 300}
    with pytest.raises(Recusa, match="já tem Poupança"):
        historico.editar_ficha(con, ana, id_, FICHA | dict(novos=[dict(tipo="poupanca", saldo=1)], data_inicial="2027-03-05"))
    with pytest.raises(Recusa, match="ainda tem"):
        historico.editar_ficha(con, ana, id_, FICHA | dict(titular="Bruno", tirar=["poupanca"]))
    assert por_tipo(con, ana)["corrente"]["titular"] == "Ana"  # tudo ou nada
    mover(con, ana, por_tipo(con, ana)["poupanca"]["id"], id_, 300)
    historico.editar_ficha(con, ana, id_, FICHA | dict(tirar=["poupanca"]))
    assert saldos(con, ana) == {"Nubank, Ana": 200300}
    with pytest.raises(Recusa):
        historico.editar_ficha(con, ana, id_, FICHA | dict(tirar=["corrente"]))


def test_arquivar_e_reativar_leva_a_conta_inteira(con, ana):
    regras.criar_cadastro(con, ana, NOVA | dict(tipos=[dict(tipo="corrente", saldo=0), dict(tipo="poupanca", saldo=5)]))
    c = por_tipo(con, ana)
    with pytest.raises(Recusa, match="saldo precisa ser zero"):
        regras.arquivar_conta(con, ana, c["corrente"]["id"], True)
    assert len(regras.listar_contas(con, ana)) == 2
    regras.ajustar_saldo(con, ana, c["poupanca"]["id"], 0, None)
    regras.arquivar_conta(con, ana, c["corrente"]["id"], True)
    assert regras.listar_contas(con, ana) == []
    regras.arquivar_conta(con, ana, c["poupanca"]["id"], False)
    assert set(saldos(con, ana)) == {"Nubank, Ana: Conta corrente", "Nubank, Ana: Poupança"}


def test_mudar_o_tipo_nao_repete_o_que_ja_existe(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)["poupanca"]
    corpo = dict(nome=c["titulo"], tipo="investimento", dia_a_dia=False, saldo_inicial=0, data_inicial="2027-03-01")
    with pytest.raises(Recusa, match="já tem Investimento"):
        regras.editar_conta(con, ana, c["id"], corpo)
    with pytest.raises(Recusa):
        regras.editar_conta(con, ana, c["id"], corpo | dict(tipo="carteira"))
    regras.editar_conta(con, ana, c["id"], corpo | dict(tipo="poupanca", saldo_inicial=10))
    assert saldos(con, ana)["Nubank, Ana: Poupança"] == 10


# ---------- transferir ----------

def test_transferencia_entre_tipos_nao_muda_o_total_nem_conta_como_gasto(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    c, antes = por_tipo(con, ana), regras.resumo(con, ana, "2027-03")
    for _ in range(2):  # tocar duas vezes grava uma só
        mover(con, ana, c["corrente"]["id"], c["investimento"]["id"], 50000)
    d, depois = por_tipo(con, ana), regras.resumo(con, ana, "2027-03")
    assert [d[t]["saldo"] for t in ("corrente", "poupanca", "investimento")] == [150000, 0, 550000]
    assert [depois[k] for k in ("saldo_total", "entradas", "gastos")] == [antes[k] for k in ("saldo_total", "entradas", "gastos")]
    assert depois["saldo_dia_a_dia"] == antes["saldo_dia_a_dia"] - 50000


def test_transferencia_em_banco_da_planilha_mexe_nos_dois_lados(con, ana, planilha):
    antes = historico.ver(con, ana)["partes"]
    mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 20000)
    c = por_tipo(con, ana)
    assert (c["corrente"]["saldo"], c["investimento"]["saldo"]) == (50000, 920000)
    assert (c["corrente"]["abertura"], c["investimento"]["abertura"]) == (dict(mes="2027-03", saldo=70000), dict(mes="2027-03", saldo=900000))
    assert historico.ver(con, ana)["partes"] == antes  # a abertura informada não muda
    assert regras.resumo(con, ana, "2027-03")["saldo_total"] == 970000
    # Sol não entrou: só vira conta quando a pessoa usa
    mover(con, ana, c["investimento"]["id"], ("Sol", "investimento"), 1000, pedido="outro-pedido")
    assert saldos(con, ana) == {"Azul: Conta corrente": 50000, "Azul: Investimento": 919000, "Sol: Investimento": 31000}


def test_a_proxima_abertura_volta_a_valer(con, ana, planilha, relogio):
    from datetime import date
    mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 20000)
    relogio["dia"] = date(2027, 4, 2)
    assert por_tipo(con, ana)["investimento"]["saldo"] == 920000
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "investimento", 950000), ("Azul", "corrente", 50000)])
    assert por_tipo(con, ana)["investimento"]["saldo"] == 950000
    assert historico.para_hoje(con, ana)["diferencas"] == []  # rendimento não é lançamento esquecido


def test_conta_da_planilha_nao_entra_em_hoje_sozinha(con, ana, planilha):
    mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 20000)
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 0
    assert historico.para_hoje(con, ana)["a_escolher"] == 1  # o convite de Hoje continua
    historico.ligar(con, ana, [dict(banco="Azul", usar=True, conta_id=None)])
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 50000
    assert len(regras.listar_contas(con, ana)) == 2


def test_banco_ja_usado_em_hoje_ganha_o_investimento_na_mesma_conta(con, ana, planilha):
    historico.ligar(con, ana, [dict(banco="Azul", usar=True, conta_id=None)])
    historico.editar_ficha(con, ana, por_tipo(con, ana)["corrente"]["id"], FICHA)
    mover(con, ana, por_tipo(con, ana)["corrente"]["id"], ("Azul", "investimento"), 10000)
    c = por_tipo(con, ana)
    assert c["corrente"]["grupo"] == c["investimento"]["grupo"]
    assert saldos(con, ana) == {"Nubank, Ana: Conta corrente": 60000, "Nubank, Ana: Investimento": 910000}
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 60000
    assert all(x["titular"] == "Ana" for x in c.values())


def test_usar_em_hoje_depois_de_ter_so_o_investimento(con, ana, planilha):
    historico.editar_banco(con, ana, "Sol", FICHA)
    mover(con, ana, ("Sol", "investimento"), ("Azul", "corrente"), 1000)
    historico.gravar_mes(con, ana, "2027-03", [("Sol", "corrente", 400)])
    historico.ligar(con, ana, [dict(banco="Sol", usar=True, conta_id=None)])
    sol = [c for c in regras.listar_contas(con, ana) if c["banco"] == "Sol"]
    assert len(sol) == 2 and len({c["grupo"] for c in sol}) == 1 and {c["saldo"] for c in sol} == {400, 29000}


def test_sem_registro_no_ultimo_mes_parte_do_zero(con, ana, planilha):
    historico.importar(con, ana, {("Lua", "corrente", "2027-02"): 800, ("Azul", "corrente", "2027-03"): 70000})
    mover(con, ana, ("Azul", "corrente"), ("Lua", "corrente"), 500)
    assert saldos(con, ana)["Lua"] == 500


@pytest.mark.parametrize("de,para,valor,data", [(("Azul", "corrente"), ("Azul", "corrente"), 5, "2027-03-18"), (("Azul", "corrente"), ("Não existe", "corrente"), 5, "2027-03-18"),
                                              (("Azul", "corrente"), ("Azul", "investimento"), 0, "2027-03-18"), (("Azul", "corrente"), ("Azul", "investimento"), 5, "2027-02-10"), (999, ("Azul", "corrente"), 5, "2027-03-18")])
def test_recusa_sem_criar_conta(con, ana, planilha, de, para, valor, data):
    with pytest.raises(Recusa):
        mover(con, ana, de, para, valor, data)
    assert regras.listar_contas(con, ana) == []


def test_poupanca_em_banco_da_planilha(con, ana, planilha):
    antes = historico.ver(con, ana)
    historico.editar_banco(con, ana, "Azul", FICHA | dict(novos=[dict(tipo="poupanca", saldo=1500)], data_inicial="2027-03-02"))
    assert saldos(con, ana) == {"Nubank, Ana: Conta corrente": 70000, "Nubank, Ana: Investimento": 900000, "Nubank, Ana: Poupança": 1500}
    assert historico.ver(con, ana)["partes"] == antes["partes"]
    id_ = por_tipo(con, ana)["corrente"]["id"]
    with pytest.raises(Recusa, match="planilha"):
        historico.editar_ficha(con, ana, id_, FICHA | dict(tirar=["investimento"]))


def test_tipo_que_a_planilha_dizia_zerado(con, ana, planilha):
    """No dia da abertura vale o que a pessoa disse. Antes dela, o app recusa em vez de ignorar o valor."""
    historico.gravar_mes(con, ana, "2027-03", [("Sol", "corrente", 0)])
    novo = FICHA | dict(novos=[dict(tipo="corrente", saldo=400)])
    with pytest.raises(Recusa, match="01/03/2027"):
        historico.editar_banco(con, ana, "Sol", novo | dict(data_inicial="2027-02-20"))
    assert regras.listar_contas(con, ana) == []
    historico.editar_banco(con, ana, "Sol", novo | dict(data_inicial="2027-03-01"))
    c = por_tipo(con, ana)
    assert (c["corrente"]["saldo"], c["investimento"]["saldo"], c["corrente"]["dia_a_dia"]) == (400, 30000, True)


def test_conta_nova_nao_repete_banco_da_planilha(con, ana, planilha):
    historico.editar_banco(con, ana, "Azul", FICHA)
    with pytest.raises(Recusa, match="Ana já tem uma conta neste banco"):
        historico.incluir(con, ana, NOVA)
    assert regras.listar_contas(con, ana) == []


def test_juntar_recusa_tipo_em_dobro(con, ana, planilha):
    regras.criar_cadastro(con, ana, NOVA)
    historico.gravar_mes(con, ana, "2027-03", [("Sol", "corrente", 700)])
    mover(con, ana, ("Sol", "investimento"), por_tipo(con, ana)["poupanca"]["id"], 100)
    livre = next(c for c in regras.listar_contas(con, ana) if c["tipo"] == "corrente")
    with pytest.raises(Recusa, match="já tem Investimento"):
        historico.ligar(con, ana, [dict(banco="Sol", usar=True, conta_id=livre["id"])])


def test_lancamentos_dizem_o_tipo(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)
    l = mover(con, ana, c["corrente"]["id"], c["investimento"]["id"], 100)
    assert (l["conta"], l["outra_conta"]) == ("Nubank, Ana: Conta corrente", "Nubank, Ana: Investimento")


def test_editar_so_a_ficha_nao_cria_conta(con, ana, planilha):
    historico.editar_banco(con, ana, "Azul", FICHA)
    assert regras.listar_contas(con, ana) == []


def test_apagar_o_historico_guarda_o_saldo_dos_dois_lados(con, ana, planilha):
    mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 20000)
    antes = saldos(con, ana)
    historico.apagar(con, ana)
    assert saldos(con, ana) == antes


# ---------- banco antigo e rotas ----------

def test_conta_que_ja_existia_continua_igual(tmp_path, relogio):
    import shutil
    from app import banco
    velhas = tmp_path / "velhas"
    velhas.mkdir()
    for p in banco.MIGRACOES.glob("0*.sql"):
        if int(p.name[:3]) <= 10:
            shutil.copy(p, velhas)
    banco.migrar(tmp_path / "a.db", tmp_path / "c", velhas)
    c = sqlite3.connect(tmp_path / "a.db")
    c.execute("INSERT INTO usuarios (id, google_id, email, nome) VALUES (1,'g','a@exemplo.com','Ana')")
    c.execute("INSERT INTO contas (id, usuario_id, nome, tipo, dia_a_dia, saldo_inicial, data_inicial, banco) VALUES (7,1,'Azul','corrente',1,100,'2027-02-01','Azul')")
    c.execute("INSERT INTO saldos_mensais VALUES (1,'Azul','corrente','2027-03',900,'manual')")
    c.commit()
    c.close()
    banco.migrar(tmp_path / "a.db", tmp_path / "c")
    con = banco.conectar(tmp_path / "a.db")
    c, = regras.listar_contas(con, 1)
    assert (c["nome"], c["titulo"], c["grupo"], c["parte"], c["saldo"]) == ("Azul", "Azul", 7, "corrente", 900)
    con.close()


def test_rotas(ana_web, bia_web):  # noqa: F811
    d = NOVA | dict(data_inicial="2026-01-10")
    r = ana_web.post("/api/cadastros", json=d)
    assert r.status_code == 200 and len(r.json()) == 3
    a, b = r.json()[0]["id"], r.json()[1]["id"]
    corpo = dict(de=dict(conta_id=a), para=dict(conta_id=b), valor=100, data="2026-02-01", descricao="", pedido="pedido-da-rota")
    assert bia_web.post("/api/transferencias", json=corpo).status_code == 404
    assert ana_web.post("/api/transferencias", json=corpo).json()["tipo"] == "transferencia"
    assert ana_web.post("/api/transferencias", json=corpo | dict(de=dict())).status_code == 422
    assert ana_web.put(f"/api/contas/{a}/ficha", json=FICHA | dict(tirar=["carro"])).status_code == 422
    ana_web.put("/api/historico/abertura/2026-03", json=dict(saldos=[dict(banco="Sol", parte="investimento", saldo=100)]))
    assert ana_web.put("/api/historico/banco", json=FICHA | dict(banco="Sol", titular="Bruno", novos=[dict(tipo="poupanca", saldo=5)], data_inicial="2026-03-01")).status_code == 200
    assert {"Nubank, Bruno: Poupança", "Nubank, Bruno: Investimento"} <= {c["nome"] for c in ana_web.get("/api/inicio").json()["contas"]}


# ---------- saldo do dia, aporte e resgate ----------

def usar_azul(con, u):
    historico.ligar(con, u, [dict(banco="Azul", usar=True, conta_id=None)])
    return next(c["id"] for c in regras.listar_contas(con, u) if c["banco"] == "Azul")


def test_para_conta_corrente_continua_no_saldo_do_dia(con, ana, planilha):
    azul = usar_azul(con, ana)
    l = mover(con, ana, azul, ("Sol", "corrente"), 10000)
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 70000
    assert l["movimento"] == "entre"


def test_para_investimento_sai_do_dia_e_e_aporte(con, ana, planilha):
    azul = usar_azul(con, ana)
    l = mover(con, ana, azul, ("Sol", "investimento"), 10000)
    r = regras.resumo(con, ana, "2027-03")
    assert (r["saldo_dia_a_dia"], r["entradas"], r["gastos"], l["movimento"]) == (60000, 0, 0, "aporte")
    sol = l["outra_conta_id"]
    assert mover(con, ana, sol, azul, 500, pedido="pedido-do-resgate")["movimento"] == "resgate"
    vistos = {(x["conta_id"], x["movimento"]) for c in (azul, sol) for x in regras.listar_lancamentos(con, ana, conta=c)["itens"]}
    assert vistos == {(azul, "aporte"), (azul, "resgate"), (sol, "aporte"), (sol, "resgate")}


def test_entre_investimentos_nao_e_aporte(con, ana, planilha):
    assert mover(con, ana, ("Azul", "investimento"), ("Sol", "investimento"), 100)["movimento"] == "entre"


def test_previsto_so_muda_hoje_quando_acontece(con, ana, planilha):
    azul = usar_azul(con, ana)
    historico.gravar_mes(con, ana, "2027-03", [("Sol", "corrente", 300)])
    l = mover(con, ana, azul, ("Sol", "corrente"), 10000, data="2027-03-25")
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 70000
    regras.confirmar_lancamento(con, ana, l["id"])
    assert regras.resumo(con, ana, "2027-03")["saldo_dia_a_dia"] == 70300


def test_corrigir_o_destino_da_transferencia(con, ana, planilha):
    azul = usar_azul(con, ana)
    l = mover(con, ana, azul, ("Sol", "corrente"), 10000)
    d = dict(de=dict(conta_id=azul, tipo=None, banco=None, parte=None), para=dict(conta_id=None, tipo=None, banco="Sol", parte="investimento"), valor=10000, data="2027-03-18", descricao="")
    novo = historico.editar_transferencia(con, ana, l["id"], d)
    assert (novo["id"], novo["movimento"]) == (l["id"], "aporte")
    c = {(x["banco"], x["parte"]): x["saldo"] for x in regras.listar_contas(con, ana)}
    assert c == {("Azul", "corrente"): 60000, ("Sol", "corrente"): 0, ("Sol", "investimento"): 40000}


def test_tipo_novo_nasce_com_a_transferencia(con, ana):
    regras.criar_cadastro(con, ana, NOVA | dict(tipos=[dict(tipo="corrente", saldo=200000)]))
    id_ = por_tipo(con, ana)["corrente"]["id"]
    d = dict(de=dict(conta_id=id_, tipo=None, banco=None, parte=None), para=dict(conta_id=id_, tipo="investimento", banco=None, parte=None), valor=5000, data="2027-03-18", descricao="", pedido="pedido-tipo-novo")
    for _ in range(2):
        assert historico.transferir(con, ana, d)["movimento"] == "aporte"
    assert saldos(con, ana) == {"Nubank, Ana: Conta corrente": 195000, "Nubank, Ana: Investimento": 5000}


def test_partes_que_ainda_nao_sao_conta(con, ana, planilha):
    usar_azul(con, ana)
    ver = lambda: {(p["banco"], p["parte"], p["saldo"], p["tem"]) for p in historico.partes_livres(con, ana)}
    assert ver() == {("Azul", "investimento", 900000, True), ("Sol", "investimento", 30000, True), ("Sol", "corrente", 0, False)}
    historico.editar_banco(con, ana, "Sol", FICHA | dict(mudancas=["2027-03-10"]))  # parada, não recebe dinheiro
    assert ver() == {("Azul", "investimento", 900000, True)}


# ---------- conta de terceiro ----------

def enviar(con, u, de, quem, valor, pedido="pedido-para-terceiro", **mais):
    return historico.transferir(con, u, dict(de=dict(conta_id=de), para=None, terceiro=quem, valor=valor, data="2027-03-18", descricao="", pedido=pedido) | mais)


def test_para_terceiro_so_tem_a_saida_e_conta_como_gasto(con, ana, bia):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)["corrente"]["id"]
    for _ in range(2):  # tocar duas vezes grava uma só
        l = enviar(con, ana, c, "  Carlos   Lima ", 30000)
    assert (l["tipo"], l["terceiro"], l["valor"], l["outra_conta"], l["movimento"]) == ("gasto", "Carlos Lima", -30000, None, None)
    r = regras.resumo(con, ana, "2027-03")
    assert (r["saldo_total"], r["saldo_dia_a_dia"], r["gastos"], r["entradas"]) == (670000, 170000, 30000, 0)
    assert [x["id"] for x in regras.listar_lancamentos(con, ana, busca="carlos")["itens"]] == [l["id"]]
    assert regras.listar_lancamentos(con, bia)["itens"] == []


@pytest.mark.parametrize("quem", ["", "   ", "x" * 61])
def test_terceiro_precisa_de_nome(con, ana, quem):
    regras.criar_cadastro(con, ana, NOVA)
    with pytest.raises(Recusa):
        enviar(con, ana, por_tipo(con, ana)["corrente"]["id"], quem, 100)
    assert regras.listar_lancamentos(con, ana)["itens"] == []


def test_terceiro_saindo_de_banco_da_planilha(con, ana, planilha):
    l = historico.transferir(con, ana, dict(de=dict(conta_id=None, banco="Sol", parte="investimento"), para=None, terceiro="Carlos", valor=1000, data="2027-03-18", descricao="", pedido="pedido-da-planilha"))
    assert (l["conta"], saldos(con, ana)) == ("Sol: Investimento", {"Sol: Investimento": 29000})


def test_trocar_entre_conta_propria_e_de_terceiro(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)
    l = mover(con, ana, c["corrente"]["id"], c["poupanca"]["id"], 1000)
    base = dict(de=dict(conta_id=c["corrente"]["id"]), valor=1000, data="2027-03-18", descricao="")
    g = historico.editar_transferencia(con, ana, l["id"], base | dict(para=None, terceiro="Carlos"))
    assert (g["tipo"], g["terceiro"]) == ("gasto", "Carlos") and {t: x["saldo"] for t, x in por_tipo(con, ana).items()} == dict(corrente=199000, poupanca=0, investimento=500000)
    g2 = historico.editar_transferencia(con, ana, g["id"], base | dict(para=None, terceiro="Carla", valor=2000))
    assert (g2["id"], g2["terceiro"], g2["valor"]) == (g["id"], "Carla", -2000)
    t = historico.editar_transferencia(con, ana, g["id"], base | dict(para=dict(conta_id=c["investimento"]["id"]), terceiro=None))
    assert t["movimento"] == "aporte" and len(regras.listar_lancamentos(con, ana)["itens"]) == 1
    assert {k: x["saldo"] for k, x in por_tipo(con, ana).items()} == dict(corrente=199000, poupanca=0, investimento=501000)


def test_gasto_comum_nao_vira_transferencia(con, ana):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)["corrente"]["id"]
    g = regras.criar_lancamento(con, ana, dict(tipo="gasto", conta_id=c, destino_id=None, valor=5, data="2027-03-18", descricao="", categoria_id=None, previsto=False, pedido=None))
    with pytest.raises(Recusa):
        historico.editar_transferencia(con, ana, g["id"], dict(de=dict(conta_id=c), para=None, terceiro="Carlos", valor=5, data="2027-03-18", descricao=""))


def test_poupanca_nova_em_banco_so_da_planilha(con, ana, planilha):
    mover_ = dict(de=dict(conta_id=None, banco="Azul", parte="corrente"), para=dict(conta_id=None, banco="Azul", parte="corrente", tipo="poupanca"), valor=1000, data="2027-03-18", descricao="", pedido="pedido-poupanca-nova")
    historico.transferir(con, ana, mover_)
    assert saldos(con, ana) == {"Azul: Conta corrente": 69000, "Azul: Poupança": 1000}


def test_rotas_do_terceiro(ana_web):  # noqa: F811
    c = ana_web.post("/api/cadastros", json=NOVA | dict(data_inicial="2026-01-10")).json()[0]["id"]
    corpo = dict(de=dict(conta_id=c), terceiro="Carlos", valor=100, data="2026-02-01", pedido="pedido-rota-terceiro")
    l = ana_web.post("/api/transferencias", json=corpo).json()
    assert l["terceiro"] == "Carlos"
    for errado in (dict(terceiro=None), dict(para=dict(conta_id=c))):  # nem nenhum, nem os dois
        assert ana_web.post("/api/transferencias", json=corpo | errado | dict(pedido="outro-pedido-rota")).status_code == 422
    assert ana_web.post("/api/lancamentos", json=dict(tipo="gasto", conta_id=c, terceiro="Carla", valor=5, data="2026-02-01", pedido="pedido-pela-fila")).json()["terceiro"] == "Carla"
    assert ana_web.post("/api/lancamentos", json=dict(tipo="receita", conta_id=c, terceiro="Carla", valor=5, data="2026-02-01", pedido="pedido-receita")).status_code == 422
