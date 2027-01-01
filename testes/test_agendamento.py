"""Em aberto, agendado e pago, e a agenda do mês. Tudo fictício, com hoje em 18/03/2027."""
import sqlite3
from datetime import date

import pytest

from app import cartoes, exportar, historico, painel, regras
from app.regras import Recusa
from testes.test_cartoes import cartao, comprar
from testes.test_datas import editar
from testes.test_regras import categoria, conta, lancar, saldo

HOJE = "2027-03-18"


def como(l):
    return l["situacao"], l["agendado"], l["data"], l["vencimento"]


def agendar(con, u, c, valor=5000, dia="2027-03-20", vence="2027-03-22", **extra):
    return lancar(con, u, c, valor, data=dia, agendado=True, vencimento=vence, **extra)


def agenda(con, u, mes="2027-03", **filtro):
    return painel.agenda(con, u, mes, **filtro)["itens"]


def test_agendar_guarda_os_dois_dias_e_nao_muda_o_saldo(con, ana):
    c = conta(con, ana)
    assert como(agendar(con, ana, c)) == ("previsto", 1, "2027-03-20", "2027-03-22")
    assert como(agendar(con, ana, c, vence="")) == ("previsto", 1, "2027-03-20", None)  # sem vencimento também vale
    assert como(agendar(con, ana, c, dia=HOJE)) == ("previsto", 1, HOJE, "2027-03-22")
    assert saldo(con, ana, c) == 100000
    with pytest.raises(Recusa, match="passada"):
        agendar(con, ana, c, dia="2027-03-17")


def test_agendado_sem_internet_ainda_entra_depois_do_dia(con, ana):
    c = conta(con, ana)
    assert como(agendar(con, ana, c, dia="2027-03-16", lancado_em="2027-03-15"))[:3] == ("previsto", 1, "2027-03-16")
    with pytest.raises(Recusa):
        agendar(con, ana, c, dia="2027-03-14", lancado_em="2027-03-15")


def test_passado_o_dia_continua_esperando_a_confirmacao(con, ana, relogio):
    c = conta(con, ana)
    l = agendar(con, ana, c)
    relogio["dia"] = date(2027, 3, 21)
    assert saldo(con, ana, c) == 100000
    l = editar(con, ana, l, valor=6000)  # corrigir o valor não obriga a mudar o dia que já passou
    assert como(l) == ("previsto", 1, "2027-03-20", "2027-03-22")
    l = regras.mudar_situacao(con, ana, l["id"], "pago", "2027-03-20")
    assert como(l)[:3] == ("realizado", 0, "2027-03-20") and saldo(con, ana, c) == 94000


def test_mudar_entre_as_tres_situacoes(con, ana):
    c = conta(con, ana)
    l = lancar(con, ana, c, 5000, data="2027-03-25", previsto=True)
    assert como(l) == ("previsto", 0, "2027-03-25", "2027-03-25")
    muda = lambda *d: como(regras.mudar_situacao(con, ana, l["id"], *d))
    assert muda("agendado", "2027-03-24") == ("previsto", 1, "2027-03-24", "2027-03-25")
    assert muda("pago", "2027-03-17") == ("realizado", 0, "2027-03-17", "2027-03-25")
    assert saldo(con, ana, c) == 95000
    assert muda("aberto", "2027-03-26") == ("previsto", 0, "2027-03-26", "2027-03-26")
    assert muda("agendado", "2027-03-20", "") == ("previsto", 1, "2027-03-20", None)
    assert muda("pago", HOJE) == ("realizado", 0, HOJE, None)  # quem não tinha vencimento continua sem
    for errado in (("pago", "2027-03-19"), ("agendado", "2027-03-17"), ("aberto", "x"), ("talvez", HOJE)):
        with pytest.raises(Recusa):
            muda(*errado)


def test_desfazer_volta_ao_que_era(con, ana, relogio):
    c = conta(con, ana)
    l = agendar(con, ana, c)
    relogio["dia"] = date(2027, 3, 25)
    regras.confirmar_lancamento(con, ana, l["id"], "2027-03-20")
    l = regras.voltar_a_previsto(con, ana, l["id"], "2027-03-20", "2027-03-22", True)  # o dia do agendamento já passou
    assert como(l) == ("previsto", 1, "2027-03-20", "2027-03-22") and saldo(con, ana, c) == 100000


def test_transferencia_agendada_muda_os_dois_lados(con, ana, bia):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    l = lancar(con, ana, a, 500, "transferencia", destino_id=b, data="2027-03-25")
    regras.mudar_situacao(con, ana, l["id"], "agendado", "2027-03-24")
    assert [tuple(x) for x in con.execute("SELECT data, agendado, situacao FROM lancamentos")] == [("2027-03-24", 1, "previsto")] * 2
    with pytest.raises(Recusa):
        regras.mudar_situacao(con, bia, l["id"], "pago", HOJE)


def test_receita_nao_e_agendada(con, ana):
    c = conta(con, ana)
    l = lancar(con, ana, c, 500, "receita", data="2027-03-25")
    with pytest.raises(Recusa, match="[Rr]eceita"):
        regras.mudar_situacao(con, ana, l["id"], "agendado", "2027-03-25")
    with pytest.raises(Recusa, match="[Rr]eceita"):
        agendar(con, ana, c, tipo="receita")


def test_editar_sem_falar_do_agendamento_mantem(con, ana):
    l = agendar(con, ana, conta(con, ana))
    assert como(editar(con, ana, l, descricao="Luz")) == ("previsto", 1, "2027-03-20", "2027-03-22")
    assert como(editar(con, ana, l, data="2027-03-23", previsto=True, agendado=False)) == ("previsto", 0, "2027-03-23", "2027-03-23")
    assert como(editar(con, ana, l, data=HOJE, previsto=False, agendado=False))[:3] == ("realizado", 0, HOJE)


def test_o_mes_e_o_do_dinheiro_e_o_dia_e_o_do_vencimento(con, ana):
    c = conta(con, ana)
    lancar(con, ana, c, 1000, data="2027-03-02", vencimento="2027-02-27", descricao="Venceu em fevereiro")
    lancar(con, ana, c, 700, data="2027-03-05", descricao="Sem vencimento")
    lancar(con, ana, c, 300, data="2027-03-01", vencimento="2027-03-07", descricao="Paga antes")
    assert agenda(con, ana, "2027-02") == []
    assert [(l["descricao"], l["dia"]) for l in agenda(con, ana)] == [("Venceu em fevereiro", "2027-03-02"), ("Sem vencimento", "2027-03-05"), ("Paga antes", "2027-03-07")]
    assert regras.do_mes(con, ana, "2027-03")["gastos"] == 2000


def test_o_mes_atual_traz_o_que_ficou_atrasado(con, ana):
    c = conta(con, ana)
    lancar(con, ana, c, 1000, data="2027-02-20", previsto=True, descricao="Internet")
    agendar(con, ana, c, 2000, dia="2027-02-25", vence="2027-02-26", lancado_em="2027-02-20", descricao="Seguro")
    lancar(con, ana, c, 500, data="2027-02-10", descricao="Paga")
    k = cartao(con, ana, c)
    comprar(con, ana, k, 9000, data="2027-01-05")
    nomes = lambda mes, **q: [l["descricao"] for l in agenda(con, ana, mes, **q)]
    assert nomes("2027-03") == ["Fatura Roxo", "Internet", "Seguro"]
    assert nomes("2027-03", busca="inter") == ["Internet"]
    assert nomes("2027-02") == ["Fatura Roxo", "Paga", "Internet", "Seguro"]
    assert nomes("2027-04") == []


def test_agenda_em_ordem_com_o_saldo_depois(con, ana):
    c, guardado = conta(con, ana), conta(con, ana, "Poupança", 0, "poupanca", False)
    lancar(con, ana, c, 1000, data="2027-03-10", descricao="Mercado")
    lancar(con, ana, c, 2000, data="2027-03-25", descricao="Luz")
    agendar(con, ana, c, 3000, dia="2027-03-24", vence="2027-03-26", descricao="Casa")
    lancar(con, ana, c, 4000, "receita", data="2027-03-30", descricao="Extra")
    lancar(con, ana, guardado, 500, data="2027-03-31", descricao="Outra")
    l = agenda(con, ana)
    assert [(x["descricao"], x["dia"], x["saldo_apos"]) for x in l] == [
        ("Mercado", "2027-03-10", None), ("Luz", "2027-03-25", 97000), ("Casa", "2027-03-26", 94000), ("Extra", "2027-03-30", 98000), ("Outra", "2027-03-31", 98000)]
    # a tela Hoje mostra os mesmos números, na mesma ordem
    assert [(x["descricao"], x["dia"], x["saldo_apos"]) for x in painel.ver(con, ana)["compromissos"]] == [(x["descricao"], x["dia"], x["saldo_apos"]) for x in l[1:]]
    # filtrar não muda a conta do saldo
    assert [(x["descricao"], x["saldo_apos"]) for x in agenda(con, ana, busca="casa")] == [("Casa", 94000)]


def test_agenda_traz_a_fatura_e_as_compras_do_cartao(con, ana):
    c, outra = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    k = cartao(con, ana, c)
    comprar(con, ana, k, 9000, data="2027-03-02", descricao="Tênis")
    f = next(f for x in cartoes.listar(con, ana) for f in x["faturas"])
    l = agenda(con, ana, f["vence"][:7])
    fatura = next(x for x in l if x["tipo"] == "fatura")
    assert (fatura["dia"], fatura["valor"], fatura["saldo_apos"], fatura["conta_id"]) == (f["vence"], -9000, 91000, c)
    assert [x["descricao"] for x in agenda(con, ana) if x["compra_id"]] == ["Tênis"]
    nomes = lambda **q: [x["tipo"] for x in agenda(con, ana, f["vence"][:7], **q) if x["tipo"] == "fatura"]
    assert nomes(conta=c) == nomes(cartao=k) == nomes(busca="fatura") == ["fatura"]
    assert nomes(conta=outra) == nomes(categoria=categoria(con, ana)) == nomes(busca="tênis") == []
    # pagar com data futura é agendar, e a fatura em aberto dá lugar ao pagamento
    p = cartoes.pagar(con, ana, k, f["mes"], dict(conta_id=c, data="2027-03-19", pedido="pedido-fatura"))
    assert como(p) == ("previsto", 1, "2027-03-19", f["vence"])
    assert [(x["tipo"], x["dia"]) for x in agenda(con, ana, f["vence"][:7]) if x["cartao_id"] and not x["compra_id"]] == [("ajuste", f["vence"])]
    with pytest.raises(Recusa):
        regras.mudar_situacao(con, ana, p["id"], "aberto", "2027-03-25")
    assert como(regras.mudar_situacao(con, ana, p["id"], "pago", HOJE)) == ("realizado", 0, HOJE, f["vence"])


def test_fatura_de_daqui_a_varios_meses_aparece_sem_saldo(con, ana):
    c = conta(con, ana)
    k = cartao(con, ana, c)
    comprar(con, ana, k, 60000, vezes=6, data="2027-03-02")
    longe = [f for x in cartoes.listar(con, ana) for f in x["faturas"]][-1]
    l = next(x for x in agenda(con, ana, longe["vence"][:7]) if x["tipo"] == "fatura")
    assert (l["valor"], l["saldo_apos"]) == (-10000, None)


def test_agenda_de_cada_pessoa(con, ana, bia):
    lancar(con, ana, conta(con, ana))
    assert agenda(con, bia) == []


def test_transferencia_trocada_para_terceiro_continua_agendada(con, ana):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    l = lancar(con, ana, a, 500, "transferencia", destino_id=b, data="2027-03-25")
    regras.mudar_situacao(con, ana, l["id"], "agendado", "2027-03-24")
    novo = historico.editar_transferencia(con, ana, l["id"], dict(de=dict(conta_id=a), para=None, terceiro="Bruno", categoria_id=None, valor=500, data="2027-03-24", descricao=""))
    assert como(novo)[:3] == ("previsto", 1, "2027-03-24")


def test_planilha_diz_agendado(con, ana):
    import io
    import zipfile
    agendar(con, ana, conta(con, ana), descricao="Casa")
    with zipfile.ZipFile(io.BytesIO(exportar.gerar_zip(con, ana))) as z:
        linha = next(l for l in z.read("lancamentos.csv").decode("utf-8-sig").splitlines() if "Casa" in l)
    assert ";agendado;" in linha and "22/03/2027" in linha


def test_migracao_marca_a_fatura_que_ja_estava_agendada():
    from pathlib import Path
    con = sqlite3.connect(":memory:")
    con.executescript("""CREATE TABLE lancamentos (id INTEGER PRIMARY KEY, situacao TEXT, fatura TEXT);
        INSERT INTO lancamentos VALUES (1,'previsto','2027-04'),(2,'previsto',NULL),(3,'realizado','2027-03');""")
    con.executescript(Path("app/migracoes/015_agendamento.sql").read_text(encoding="utf-8"))
    assert [x[0] for x in con.execute("SELECT agendado FROM lancamentos ORDER BY id")] == [1, 0, 0]


def test_situacao_e_agenda_pela_api(con, ana, tmp_path, monkeypatch, relogio):
    from testes.test_api import URL, Config, criar_app, entrar
    app = criar_app(Config(nome="Teste", url=URL, google_id="cliente", google_segredo="s", emails=frozenset({"ana@exemplo.com"}), pasta=tmp_path / "api"))
    c = entrar(app, monkeypatch)
    if isinstance(c, tuple):
        c = c[0]
    k = c.post("/api/contas", json=dict(nome="Banco", tipo="corrente", dia_a_dia=True, saldo_inicial=10000, data_inicial="2027-01-01")).json()
    hoje = regras.datas.hoje().isoformat()
    r = c.post("/api/lancamentos", json=dict(tipo="gasto", conta_id=k["id"], destino_id=None, categoria_id=None, valor=500, data=hoje, descricao="Luz", previsto=True, pedido="pedido-luz-1"))
    assert r.status_code < 300, r.text
    i = r.json()["id"]
    assert c.post(f"/api/lancamentos/{i}/situacao", json=dict(situacao="agendado", data=hoje)).json()["agendado"] == 1
    lista = c.get("/api/lancamentos", params=dict(mes=hoje[:7], ordem="agenda")).json()["itens"]
    assert [(l["descricao"], l["dia"], l["saldo_apos"]) for l in lista] == [("Luz", hoje, 9500)]
    assert c.post(f"/api/lancamentos/{i}/situacao", json=dict(situacao="talvez", data=hoje)).status_code >= 400
    assert c.post(f"/api/lancamentos/{i}/situacao", json=dict(situacao="pago", data=hoje)).json()["situacao"] == "realizado"
