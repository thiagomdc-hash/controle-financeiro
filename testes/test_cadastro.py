"""Contas cadastradas: titular e datas em que a conta parou ou voltou. Tudo fictício, com hoje em 18/03/2027."""
import pytest

from app import exportar, historico, regras
from app.regras import Recusa
from testes.test_api import ana as ana_web, app, bia as bia_web, config  # noqa: F401
from testes.test_exportar_e_backup import ler_csv

FICHA = dict(nome="Azul", titular="Ana", agencia="0001", numero="1-2", mudancas=[])
CONTA = dict(nome="Carteira", tipo="corrente", dia_a_dia=True, saldo_inicial=1000, data_inicial="2027-01-10")


@pytest.fixture
def dois(con, ana, bia):
    """Azul é conta do app; Sol só existe no histórico e zerou em fevereiro."""
    for u in (ana, bia):
        historico.importar(con, u, {("Azul", "corrente", m): 700 for m in ("2027-01", "2027-02", "2027-03")} | {
            ("Sol", "investimento", "2027-01"): 9000, ("Sol", "investimento", "2027-02"): 0, ("Sol", "investimento", "2027-03"): 0})
        historico.ligar(con, u, [dict(banco="Azul", usar=True, conta_id=None)])
    return regras.listar_contas(con, ana)[0]


@pytest.mark.parametrize("dia,ativa", [("2026-01-09", True), ("2026-01-10", False), ("2026-04-30", False), ("2026-05-01", True), ("2027-01-01", True)])
def test_situacao_em_cada_dia(dia, ativa):
    assert regras.ativa_em(["2026-01-10", "2026-05-01"], dia) is ativa


def test_sem_datas_a_conta_sempre_esteve_ativa():
    assert regras.ativa_em([], "2020-01-01")


def test_conta_do_app_guarda_a_ficha_sem_mexer_no_dinheiro(con, ana, bia, dois):
    antes = regras.resumo(con, ana, "2027-03")
    assert (dois["titular"], dois["mudancas"]) == (None, [])
    historico.editar_ficha(con, ana, dois["id"], FICHA | dict(nome=" Azul da  casa ", titular=" Ana  Souza ", mudancas=["2027-02-10", "2027-03-01"]))
    c, = regras.listar_contas(con, ana)
    assert [c[k] for k in ("nome", "titular", "agencia", "numero", "mudancas", "banco")] == ["Azul da casa", "Ana Souza", "0001", "1-2", ["2027-02-10", "2027-03-01"], "Azul"]
    assert regras.resumo(con, ana, "2027-03") == antes
    assert regras.listar_contas(con, bia)[0]["titular"] is None
    regras.editar_conta(con, ana, c["id"], CONTA | dict(nome="Azul", data_inicial="2027-03-01"))  # a outra janela não apaga a ficha
    assert regras.listar_contas(con, ana)[0]["titular"] == "Ana Souza"


def test_banco_do_historico_guarda_a_mesma_ficha(con, ana, dois):
    historico.editar_banco(con, ana, "Sol", FICHA | dict(nome="Sol", mudancas=["2027-02-01"]))
    b = historico.ver(con, ana)["bancos"]["Sol"]
    assert (b["titular"], b["mudancas"]) == ("Ana", ["2027-02-01"])
    historico.editar_banco(con, ana, "Sol", dict(nome="Sol", agencia="", numero=""))  # tela antiga não apaga
    assert historico.ver(con, ana)["bancos"]["Sol"]["mudancas"] == ["2027-02-01"]


@pytest.mark.parametrize("mudancas,motivo", [
    (["2027-03-19"], "futuro"), (["2027-02-10", "2027-02-10"], "depois da anterior"), (["2027-02-10", "2027-02-01"], "depois da anterior"),
    (["2026-12-31"], "depois"), (["2027-01-01"], "depois"), (["2027-02-30"], "válida"), ([f"2027-02-{d:02}" for d in range(1, 29)] * 3, "demais")])
def test_recusa_datas_que_nao_fazem_sentido(con, ana, dois, mudancas, motivo):
    for gravar in (lambda d: historico.editar_ficha(con, ana, dois["id"], d), lambda d: historico.editar_banco(con, ana, "Sol", d | dict(nome="Sol"))):
        with pytest.raises(Recusa, match=motivo):
            gravar(FICHA | dict(mudancas=mudancas))


def test_recusa_nome_repetido_titular_enorme_e_conta_de_outra_pessoa(con, ana, bia, dois):
    regras.criar_conta(con, ana, CONTA)
    for d in (dict(nome="carteira"), dict(nome="SOL"), dict(titular="x" * 61), dict(nome=" ")):
        with pytest.raises(Recusa):
            historico.editar_ficha(con, ana, dois["id"], FICHA | d)
    with pytest.raises(Recusa):
        historico.editar_ficha(con, bia, dois["id"], FICHA)
    assert regras.listar_contas(con, ana)[0]["nome"] == "Azul"


def test_conta_fora_do_historico_conta_da_data_inicial(con, ana):
    c = regras.criar_conta(con, ana, CONTA)
    with pytest.raises(Recusa):
        historico.editar_ficha(con, ana, c["id"], FICHA | dict(mudancas=["2027-01-10"]))
    historico.editar_ficha(con, ana, c["id"], FICHA | dict(mudancas=["2027-01-11"]))
    assert regras.listar_contas(con, ana)[0]["mudancas"] == ["2027-01-11"]


def test_hoje_nao_cobra_saldo_de_conta_inativa(con, ana):
    historico.importar(con, ana, {("Azul", "corrente", "2027-02"): 700, ("Sol", "corrente", "2027-02"): 300, ("Azul", "corrente", "2027-03"): 700})
    faltam = lambda: historico.para_hoje(con, ana)["patrimonio"]["faltam"]
    assert faltam() == 1
    historico.editar_banco(con, ana, "Sol", FICHA | dict(nome="Sol", mudancas=["2027-03-02"]))
    assert faltam() == 1  # no dia 1º ainda estava ativa
    historico.editar_banco(con, ana, "Sol", FICHA | dict(nome="Sol", mudancas=["2027-02-15"]))
    assert faltam() == 0
    assert historico.para_hoje(con, ana)["patrimonio"]["corrente"] == 700
    historico.editar_banco(con, ana, "Sol", FICHA | dict(nome="Sol", mudancas=["2027-02-15", "2027-03-01"]))
    assert faltam() == 1


def test_continua_ativa_guarda_o_ultimo_mes_com_saldo(con, ana, bia, dois):
    historico.continua_ativa(con, ana, "sol")
    historico.continua_ativa(con, ana, "Azul")
    assert historico.ver(con, ana)["bancos"]["Sol"]["continua"] == "2027-01"
    assert regras.listar_contas(con, ana)[0]["continua"] == "2027-03"
    assert historico.ver(con, bia)["bancos"] == {}
    with pytest.raises(Recusa):
        historico.continua_ativa(con, ana, "Não existe")


def test_ficha_vai_junto_quando_o_banco_vira_conta_e_quando_ela_e_arquivada(con, ana):
    historico.importar(con, ana, {("Azul", "corrente", "2027-01"): 5, ("Azul", "corrente", "2027-03"): 0})
    historico.editar_banco(con, ana, "Azul", FICHA | dict(mudancas=["2027-02-01"]))
    historico.ligar(con, ana, [dict(banco="Azul", usar=True, conta_id=None)])
    c, = regras.listar_contas(con, ana)
    assert (c["titular"], c["mudancas"]) == ("Ana", ["2027-02-01"])
    historico.editar_ficha(con, ana, c["id"], FICHA | dict(titular="Bia"))
    regras.arquivar_conta(con, ana, c["id"], True)
    assert historico.ver(con, ana)["bancos"]["Azul"]["titular"] == "Bia"


def test_ligar_a_uma_conta_que_ja_existe_completa_o_que_falta(con, ana):
    historico.importar(con, ana, {("Azul", "corrente", "2027-03"): 5})
    historico.editar_banco(con, ana, "Azul", FICHA)
    c = regras.criar_conta(con, ana, CONTA)
    historico.ligar(con, ana, [dict(banco="Azul", usar=True, conta_id=c["id"])])
    c, = regras.listar_contas(con, ana)
    assert (c["nome"], c["titular"]) == ("Carteira", "Ana")


def test_sai_no_csv(con, ana, dois):
    historico.editar_ficha(con, ana, dois["id"], FICHA | dict(mudancas=["2027-02-10", "2027-03-01"]))
    historico.editar_banco(con, ana, "Sol", FICHA | dict(nome="Sol", titular="=1+1", mudancas=["2027-02-01"]))
    z = exportar.gerar_zip(con, ana)
    c, = ler_csv(z, "contas.csv")
    assert (c["Titular"], c["Inativa e reativada em"]) == ("Ana", "10/02/2027, 01/03/2027")
    b, = ler_csv(z, "bancos.csv")
    assert (b["Titular"], b["Inativa e reativada em"]) == ("'=1+1", "01/02/2027")


def test_rotas(ana_web, bia_web):  # noqa: F811
    c = ana_web.post("/api/contas", json=CONTA | dict(data_inicial="2026-01-10")).json()
    corpo = FICHA | dict(mudancas=["2026-02-01"])
    assert ana_web.put(f"/api/contas/{c['id']}/ficha", json=corpo).json()["mudancas"] == ["2026-02-01"]
    assert bia_web.put(f"/api/contas/{c['id']}/ficha", json=corpo).status_code == 404
    ana_web.put("/api/historico/abertura/2026-03", json=dict(saldos=[dict(banco="Sol", parte="investimento", saldo=100)]))
    assert ana_web.put("/api/historico/banco", json=corpo | dict(banco="Sol", nome="Sol", mudancas=[])).json()["bancos"]["Sol"]["titular"] == "Ana"
    assert ana_web.post("/api/historico/continua", json=dict(banco="Sol")).json()["bancos"]["Sol"]["continua"] == "2026-03"
    assert bia_web.post("/api/historico/continua", json=dict(banco="Sol")).status_code == 404


# ---------- marcador do titular ----------

MARCA = dict(cor="terra", letras="an")


def test_marcador_vale_para_a_pessoa_em_qualquer_conta(con, ana, bia, dois):
    historico.editar_banco(con, ana, "Sol", FICHA | dict(nome="Sol", marcas={" Ana ": MARCA}))
    assert historico.ver(con, ana)["marcas"] == {"Ana": dict(cor="terra", letras="AN")}
    assert historico.ver(con, bia)["marcas"] == {}
    historico.editar_ficha(con, ana, dois["id"], FICHA | dict(marcas={"Ana": dict(cor="azul", letras="A"), "Bruno": dict(cor="verde", letras="b")}))
    assert historico.ver(con, ana)["marcas"] == {"Ana": dict(cor="azul", letras="A"), "Bruno": dict(cor="verde", letras="B")}
    historico.editar_ficha(con, ana, dois["id"], FICHA)  # sem marcador no pedido, nada muda
    historico.apagar(con, ana)
    assert len(historico.ver(con, ana)["marcas"]) == 2  # as contas do app continuam com titular


@pytest.mark.parametrize("marcas", [{"Ana": dict(cor="roxo", letras="A")}, {"Ana": dict(cor="azul", letras=" ")}, {"Ana": dict(cor="azul", letras="ABC")},
                                    {" ": MARCA}, {"x" * 61: MARCA}])
def test_recusa_marcador_invalido_sem_gravar_a_ficha(con, ana, dois, marcas):
    for gravar in (lambda d: historico.editar_ficha(con, ana, dois["id"], d), lambda d: historico.editar_banco(con, ana, "Sol", d | dict(nome="Sol"))):
        with pytest.raises(Recusa):
            gravar(FICHA | dict(marcas=marcas))
    assert historico.ver(con, ana)["marcas"] == {} and regras.listar_contas(con, ana)[0]["titular"] is None


def test_rotas_do_marcador(ana_web, bia_web):  # noqa: F811
    c = ana_web.post("/api/contas", json=CONTA | dict(data_inicial="2026-01-10")).json()
    assert ana_web.put(f"/api/contas/{c['id']}/ficha", json=FICHA | dict(marcas={"Ana": MARCA})).status_code == 200
    assert ana_web.get("/api/historico").json()["marcas"] == {"Ana": dict(cor="terra", letras="AN")}
    assert bia_web.get("/api/historico").json()["marcas"] == {}
    assert ana_web.put(f"/api/contas/{c['id']}/ficha", json=FICHA | dict(marcas={"Ana": dict(cor="azul")})).status_code == 422
