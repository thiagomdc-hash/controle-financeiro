"""Total aplicado, aportes, resgates e rendimento do mês. Tudo fictício, com hoje em 18/03/2027."""
from datetime import date

import pytest

from app import historico, regras, rendimento
from app.regras import Recusa
from testes.test_api import ana as ana_web, app, bia as bia_web, config  # noqa: F401
from testes.test_tipos import NOVA, enviar, mover, planilha, por_tipo  # noqa: F401

um = lambda r, titulo: next(i for i in r["itens"] if i["nome"] == titulo)
conta = lambda x: {k: x[k] for k in ("inicial", "aportes", "resgates", "aplicado", "final", "rendeu")}


def lancar(con, u, conta_id, tipo, valor, data, **mais):
    return regras.criar_lancamento(con, u, dict(tipo=tipo, conta_id=conta_id, destino_id=None, valor=valor, data=data, descricao="", categoria_id=None, previsto=False, pedido=None) | mais)


@pytest.fixture
def fevereiro(con, ana, relogio):
    """Os números da prévia, em fevereiro: Azul recebe aporte no dia 9, Verde tem resgate no dia 15 e Sol cai."""
    relogio["dia"] = date(2027, 2, 20)
    historico.importar(con, ana, {("Azul", "investimento", "2027-02"): 5000000, ("Verde", "investimento", "2027-02"): 3000000, ("Sol", "investimento", "2027-02"): 2000000,
                                  ("Azul", "corrente", "2027-02"): 9000000})
    mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 1000000, "2027-02-09", "pedido-do-aporte")
    mover(con, ana, ("Verde", "investimento"), ("Azul", "corrente"), 500000, "2027-02-15", "pedido-do-resgate")


def fechar(con, u, **saldos):
    return rendimento.informar(con, u, "2027-02", [dict(banco=b, conta_id=None, saldo=v) for b, v in saldos.items()])


# ---------- a conta ----------

def test_mes_aberto_mostra_o_aplicado_e_espera_o_saldo(con, ana, fevereiro):
    r = rendimento.ver(con, ana, "2027-02")
    assert conta(r["total"]) == dict(inicial=10000000, aportes=1000000, resgates=500000, aplicado=10500000, final=None, rendeu=None)
    assert conta(um(r, "Azul")) == dict(inicial=5000000, aportes=1000000, resgates=0, aplicado=6000000, final=None, rendeu=None)
    assert (r["meses"], r["seguinte"]) == (["2027-02"], "2027-03")
    assert sorted(r["faltam"]) == ["Azul", "Sol", "Verde"]


def test_rendimento_desconta_aporte_e_devolve_resgate(con, ana, fevereiro):
    r = fechar(con, ana, Azul=6056000, Verde=2526200, Sol=1984000)
    assert conta(r["total"]) == dict(inicial=10000000, aportes=1000000, resgates=500000, aplicado=10500000, final=10566200, rendeu=66200)
    assert {i["nome"]: i["rendeu"] for i in r["itens"]} == {"Azul": 56000, "Verde": 26200, "Sol": -16000}
    assert r["faltam"] == []


def test_a_data_pesa_na_porcentagem(con, ana, fevereiro):
    r = fechar(con, ana, Azul=6056000, Verde=2526200, Sol=1984000)
    azul, verde = um(r, "Azul"), um(r, "Verde")
    assert azul["medio"] == round(5000000 + 1000000 * 20 / 28)  # dia 9 a 28: 20 dos 28 dias
    assert verde["medio"] == round(3000000 - 500000 * 14 / 28)
    assert azul["taxa"] == pytest.approx(56000 / (5000000 + 1000000 * 20 / 28), abs=1e-6)
    assert um(r, "Sol")["taxa"] == pytest.approx(-0.008)
    assert r["total"]["taxa"] == pytest.approx(66200 / (10000000 + 1000000 * 20 / 28 - 250000), abs=1e-6)


def test_saldo_de_so_um_banco_apura_so_ele(con, ana, fevereiro):
    r = fechar(con, ana, Azul=6056000)
    assert (r["total"]["rendeu"], r["total"]["final"], sorted(r["faltam"])) == (56000, None, ["Sol", "Verde"])
    assert r["total"]["taxa"] == um(r, "Azul")["taxa"]  # a porcentagem é só sobre o que já dá para apurar
    assert um(r, "Sol")["rendeu"] is None


def test_mes_seguinte_parte_do_saldo_informado(con, ana, fevereiro, relogio):
    fechar(con, ana, Azul=6056000, Verde=2526200, Sol=1984000)
    relogio["dia"] = date(2027, 3, 18)
    r = rendimento.ver(con, ana, "2027-03")
    assert (r["meses"], r["total"]["inicial"], r["total"]["aplicado"]) == (["2027-02", "2027-03"], 10566200, 10566200)
    assert regras.listar_contas(con, ana) and por_tipo(con, ana)["investimento"]["saldo"] in (6056000, 2526200)


def test_sem_o_saldo_inicial_nao_inventa_rendimento(con, ana, fevereiro, relogio):
    """Fevereiro ficou sem fechar: o aplicado de março continua pelos lançamentos, mas o rendimento não sai."""
    relogio["dia"] = date(2027, 3, 18)
    r = rendimento.ver(con, ana, "2027-03")
    assert (r["total"]["inicial"], r["total"]["rendeu"], um(r, "Azul")["inicial_certo"]) == (10500000, None, False)


def test_estimativa_nao_vira_rendimento(con, ana, relogio):
    relogio["dia"] = date(2027, 2, 20)
    historico.importar(con, ana, {("Sol", "investimento", "2027-01"): 1000, ("Sol", "investimento", "2027-03"): 3000})
    historico.importar(con, ana, {("Sol", "investimento", "2027-01"): 1000, ("Sol", "investimento", "2027-03"): 3000})
    relogio["dia"] = date(2027, 3, 18)
    assert rendimento.ver(con, ana, "2027-03")["total"]["rendeu"] is None


def test_entre_investimentos_nao_muda_o_total(con, ana, fevereiro):
    mover(con, ana, ("Sol", "investimento"), ("Verde", "investimento"), 100000, "2027-02-18", "pedido-da-troca")
    r = rendimento.ver(con, ana, "2027-02")
    assert (r["total"]["aportes"], r["total"]["resgates"], r["total"]["entre"], r["total"]["aplicado"]) == (1000000, 500000, 0, 10500000)
    assert (um(r, "Sol")["entre"], um(r, "Sol")["aplicado"], um(r, "Verde")["entre"]) == (-100000, 1900000, 100000)


def test_envio_a_terceiro_e_resgate_e_receita_e_rendimento(con, ana, relogio):
    regras.criar_cadastro(con, ana, NOVA)
    c = por_tipo(con, ana)["investimento"]["id"]
    enviar(con, ana, c, "Carlos", 50000)
    lancar(con, ana, c, "receita", 700, "2027-03-10")
    r = rendimento.informar(con, ana, "2027-03", [dict(conta_id=c, banco=None, saldo=450700)])
    assert conta(r["total"]) == dict(inicial=500000, aportes=0, resgates=50000, aplicado=450000, final=450700, rendeu=700)


def test_previsto_e_excluido_ficam_de_fora(con, ana, fevereiro):
    l = mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 7, "2027-02-19", "pedido-excluido")
    regras.excluir_lancamento(con, ana, l["id"])
    mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 9, "2027-02-25", "pedido-previsto")
    r = rendimento.ver(con, ana, "2027-02")
    assert r["total"]["aportes"] == 1000000 and len(r["lancamentos"]) == 2


# ---------- contas que não vieram da planilha ----------

def test_conta_so_do_app_tambem_rende(con, ana):
    regras.criar_cadastro(con, ana, NOVA | dict(data_inicial="2027-03-11"))
    c = por_tipo(con, ana)["investimento"]
    r = rendimento.ver(con, ana, "2027-03")
    assert (r["meses"], conta(r["total"])) == (["2027-03"], dict(inicial=500000, aportes=0, resgates=0, aplicado=500000, final=None, rendeu=None))
    r = rendimento.informar(con, ana, "2027-03", [dict(conta_id=c["id"], banco=None, saldo=501000)])
    assert (r["total"]["rendeu"], r["total"]["medio"]) == (1000, round(500000 * 21 / 31))  # começou no dia 11
    assert por_tipo(con, ana)["investimento"]["saldo"] == 500000  # abril ainda não chegou
    with pytest.raises(Recusa):
        rendimento.informar(con, ana, "2027-03", [dict(conta_id=por_tipo(con, ana)["corrente"]["id"], banco=None, saldo=1)])


def test_sem_investimento_vem_vazio(con, ana):
    r = rendimento.ver(con, ana, "2027-03")
    assert (r["meses"], r["itens"], r["total"]["aplicado"]) == (["2027-03"], [], 0)


@pytest.mark.parametrize("mes", ["2027-13", "x", "2027-3"])
def test_mes_invalido(con, ana, mes):
    with pytest.raises(Recusa):
        rendimento.ver(con, ana, mes)


# ---------- o total de todas as contas ----------

def test_total_conta_a_planilha_inteira_e_nao_muda_com_transferencia(con, ana, bia, planilha):  # noqa: F811
    antes = historico.resumo(con, ana, "2027-03")
    assert (antes["saldo_total"], antes["aplicado"], antes["patrimonio"]) == (1000000, 930000, 1000000)
    mover(con, ana, ("Azul", "corrente"), ("Azul", "investimento"), 10000)
    depois = historico.resumo(con, ana, "2027-03")
    assert (depois["saldo_total"], depois["aplicado"], depois["aportes"]) == (1000000, 940000, 10000)
    assert historico.resumo(con, bia, "2027-03")["saldo_total"] == 0


def test_informar_so_os_investimentos_nao_apaga_o_resto(con, ana, planilha, relogio):  # noqa: F811
    """O mês novo sem a conta corrente: o total continua com a última abertura dela."""
    rendimento.informar(con, ana, "2027-03", [dict(banco="Azul", conta_id=None, saldo=905000)])
    relogio["dia"] = date(2027, 4, 2)
    assert historico.resumo(con, ana, "2027-04")["saldo_total"] == 70000 + 905000 + 30000
    mover(con, ana, ("Azul", "corrente"), ("Sol", "investimento"), 1000, "2027-04-02")
    assert historico.resumo(con, ana, "2027-04")["saldo_total"] == 70000 + 905000 + 30000


def test_banco_que_saiu_da_planilha_nao_volta_ao_total(con, ana):
    historico.importar(con, ana, {("Velho", "corrente", "2027-01"): 999, ("Azul", "corrente", "2027-01"): 1, ("Azul", "corrente", "2027-02"): 2, ("Azul", "corrente", "2027-03"): 3})
    assert historico.resumo(con, ana, "2027-03")["saldo_total"] == 3


def test_parte_arquivada_nao_volta_ao_total(con, ana, planilha):  # noqa: F811
    mover(con, ana, ("Sol", "investimento"), ("Azul", "corrente"), 30000)
    sol = next(c for c in regras.listar_contas(con, ana) if c["banco"] == "Sol")
    regras.arquivar_conta(con, ana, sol["id"], True)
    assert historico.resumo(con, ana, "2027-03")["saldo_total"] == 1000000


# ---------- pela internet ----------

def test_rotas(ana_web, bia_web):  # noqa: F811
    hoje = ana_web.get("/api/inicio").json()["hoje"]
    mes = hoje[:7]
    c = ana_web.post("/api/cadastros", json=NOVA | dict(data_inicial=f"{mes}-01")).json()
    id_ = next(x["id"] for x in c if x["tipo"] == "investimento")
    assert ana_web.get(f"/api/rendimento/{mes}").json()["total"]["aplicado"] == 500000
    assert ana_web.get("/api/inicio").json()["resumo"]["aplicado"] == 500000
    assert ana_web.put(f"/api/rendimento/{mes}", json=dict(saldos=[dict(conta_id=id_, saldo=500100)])).json()["total"]["rendeu"] == 100
    assert bia_web.get(f"/api/rendimento/{mes}").json()["itens"] == []
    assert bia_web.put(f"/api/rendimento/{mes}", json=dict(saldos=[dict(conta_id=id_, saldo=1)])).status_code == 404
    for errado in (dict(saldo=1), dict(conta_id=id_, banco="Azul", saldo=1), dict(conta_id=id_)):
        assert ana_web.put(f"/api/rendimento/{mes}", json=dict(saldos=[errado])).status_code == 422


def test_saldo_antigo_de_quem_saiu_da_planilha_nao_volta_no_total(con, ana, relogio):
    """O banco ficou só nos meses antigos da planilha e depois virou conta com saldo zero: o valor antigo não é dinheiro de hoje."""
    relogio["dia"] = date(2027, 2, 20)
    historico.importar(con, ana, {("Azul", "investimento", "2026-01"): 4500000, ("Azul", "corrente", "2026-01"): 100, ("Verde", "investimento", "2026-01"): 2000000, ("Verde", "investimento", "2027-02"): 3000000})
    historico._entrar(con, ana, "Azul", "investimento")
    r = rendimento.ver(con, ana, "2027-02")
    assert r["total"]["aplicado"] == historico.resumo(con, ana, "2027-02")["aplicado"] == 3000000
    relogio["dia"] = date(2027, 3, 2)
    assert rendimento.ver(con, ana, "2027-03")["total"]["aplicado"] == historico.resumo(con, ana, "2027-03")["aplicado"] == 3000000
