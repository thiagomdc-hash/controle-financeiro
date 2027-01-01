"""Vencimento, pagamento e dia em que foi lançado, e as cores das categorias. Tudo fictício, com hoje em 18/03/2027."""
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from app import banco, historico, painel, regras
from app.regras import Recusa
from testes.test_cartoes import cartao, comprar
from testes.test_regras import categoria, conta, lancar, saldo

HOJE = "2027-03-18"


def datas_de(l):
    return l["situacao"], l["data"], l["vencimento"], l["lancado_em"]


def editar(con, u, l, **mudou):
    base = dict(valor=abs(l["valor"]), data=l["data"], descricao="", conta_id=l["conta_id"], destino_id=None, categoria_id=None)
    return regras.editar_lancamento(con, u, l["id"], base | mudou)


def test_lancado_em_e_o_dia_em_que_foi_digitado(con, ana, relogio):
    c = conta(con, ana)
    l = lancar(con, ana, c, data="2027-03-10")
    assert datas_de(l) == ("realizado", "2027-03-10", None, HOJE)
    relogio["dia"] = date(2027, 3, 25)
    assert editar(con, ana, l, valor=2000)["lancado_em"] == HOJE  # editar não muda o dia
    assert comprar(con, ana, cartao(con, ana, c), data="2027-03-20")["lancado_em"] == "2027-03-25"


def test_sem_internet_vale_o_dia_do_aparelho(con, ana):
    c = conta(con, ana)
    for veio, ficou in (("2027-03-15", "2027-03-15"), ("2027-03-19", HOJE), ("ontem", HOJE), (None, HOJE)):
        assert lancar(con, ana, c, lancado_em=veio)["lancado_em"] == ficou
    assert comprar(con, ana, cartao(con, ana, c), lancado_em="2027-03-15")["lancado_em"] == "2027-03-15"


def test_previsto_guarda_o_vencimento_e_conta_no_dia_do_pagamento(con, ana):
    c = conta(con, ana)
    l = lancar(con, ana, c, 5000, data="2027-02-25", previsto=True)
    assert datas_de(l) == ("previsto", "2027-02-25", "2027-02-25", HOJE)
    l = regras.confirmar_lancamento(con, ana, l["id"], "2027-03-05")
    assert datas_de(l) == ("realizado", "2027-03-05", "2027-02-25", HOJE)
    assert (regras.do_mes(con, ana, "2027-02")["gastos"], regras.do_mes(con, ana, "2027-03")["gastos"]) == (0, 5000)
    l = regras.voltar_a_previsto(con, ana, l["id"], "2027-02-25")
    assert datas_de(l)[:3] == ("previsto", "2027-02-25", "2027-02-25")
    assert regras.confirmar_lancamento(con, ana, l["id"])["data"] == HOJE  # sem dizer o dia, foi hoje


def test_pagamento_nao_pode_ser_futuro_nem_antes_da_conta(con, ana):
    c = conta(con, ana, desde="2027-03-01")
    l = lancar(con, ana, c, data="2027-03-25")
    for dia in ("2027-03-19", "2027-02-28", "x"):
        with pytest.raises(Recusa):
            regras.confirmar_lancamento(con, ana, l["id"], dia)
    assert saldo(con, ana, c) == 100000


def test_transferencia_confirmada_muda_os_dois_lados(con, ana):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    l = lancar(con, ana, a, 500, "transferencia", destino_id=b, data="2027-03-25")
    regras.confirmar_lancamento(con, ana, l["id"], "2027-03-17")
    assert [tuple(x) for x in con.execute("SELECT data, vencimento, lancado_em FROM lancamentos")] == [("2027-03-17", "2027-03-25", HOJE)] * 2


def test_vencimento_de_um_gasto_ja_pago(con, ana):
    c = conta(con, ana)
    l = lancar(con, ana, c, data="2027-03-10", vencimento="2027-03-05")
    assert datas_de(l)[1:3] == ("2027-03-10", "2027-03-05")
    assert editar(con, ana, l)["vencimento"] == "2027-03-05"  # quem não fala do vencimento não apaga
    assert editar(con, ana, l, vencimento="")["vencimento"] is None
    with pytest.raises(Recusa):
        editar(con, ana, l, vencimento="31/02")


def test_editar_troca_entre_pago_e_a_pagar(con, ana):
    c = conta(con, ana)
    l = lancar(con, ana, c, data="2027-03-10", previsto=True)
    l = editar(con, ana, l, previsto=False, data="2027-03-12")
    assert datas_de(l)[:3] == ("realizado", "2027-03-12", "2027-03-10") and saldo(con, ana, c) == 99000
    l = editar(con, ana, l, previsto=True, data="2027-03-30")
    assert datas_de(l)[:3] == ("previsto", "2027-03-30", "2027-03-30") and saldo(con, ana, c) == 100000


def test_trocar_o_destino_mantem_o_dia_lancado(con, ana, relogio):
    a, b = conta(con, ana), conta(con, ana, "Carteira", 0, "carteira")
    l = lancar(con, ana, a, 500, "transferencia", destino_id=b)
    relogio["dia"] = date(2027, 3, 20)
    novo = historico.editar_transferencia(con, ana, l["id"], dict(de=dict(conta_id=a), para=None, terceiro="Loja", valor=500, data=HOJE, descricao=""))
    assert novo["tipo"] == "gasto" and novo["lancado_em"] == HOJE


def test_ordenar_pelo_dia_lancado(con, ana, relogio):
    c = conta(con, ana)
    ids = [lancar(con, ana, c, data="2027-03-17")["id"]]
    relogio["dia"] = date(2027, 3, 19)
    ids.append(lancar(con, ana, c, data="2027-03-02")["id"])
    con.execute("UPDATE lancamentos SET lancado_em=NULL WHERE id=?", (lancar(con, ana, c, data="2027-03-18")["id"],))
    ver = lambda **k: [x["id"] for x in regras.listar_lancamentos(con, ana, "2027-03", cartoes=True, **k)["itens"]]
    assert ver()[1:] == ids and ver(ordem="lancado") == [ids[1], ids[0], ver()[0]]  # o que não tem dia fica no fim


def test_atrasado_de_outro_mes_entra_na_previsao(con, ana):
    """Ao ser pago, ele conta neste mês."""
    c = conta(con, ana)
    lancar(con, ana, c, 1000, data="2027-02-25", previsto=True)
    lancar(con, ana, c, 700, data="2027-04-01")
    assert painel.ver(con, ana)["gastos_previstos"] == 1000


def antes_da_14(tmp_path):
    velhas = tmp_path / "m"
    velhas.mkdir()
    for p in sorted(Path("app/migracoes").glob("*.sql"))[:13]:
        (velhas / p.name).write_bytes(p.read_bytes())
    banco.migrar(tmp_path / "app.db", tmp_path / "c", velhas)
    con = sqlite3.connect(tmp_path / "app.db")
    con.execute("INSERT INTO usuarios VALUES (1,'g','a@exemplo.com','Ana')")
    return con


def test_quem_ja_usava_guarda_o_vencimento_e_troca_as_cores(tmp_path):
    con = antes_da_14(tmp_path)
    con.execute("DELETE FROM categorias")
    con.executemany("INSERT INTO categorias (usuario_id,nome,cor,tipo) VALUES (1,?,?,'gasto')", [("Mercado", "#73753a"), ("Outros", "#4a4a46")])
    con.execute("INSERT INTO contas (id,usuario_id,nome,tipo,dia_a_dia,saldo_inicial,data_inicial) VALUES (1,1,'Azul','corrente',1,0,'2027-01-01')")
    con.executemany("INSERT INTO lancamentos (usuario_id,conta_id,tipo,valor,data,situacao) VALUES (1,1,'gasto',-5,?,?)", [("2027-01-05", "realizado"), ("2027-01-20", "previsto")])
    con.commit(), con.close()
    banco.migrar(tmp_path / "app.db", tmp_path / "c")
    con = sqlite3.connect(tmp_path / "app.db")
    assert con.execute("SELECT data, vencimento, lancado_em FROM lancamentos").fetchall() == [("2027-01-05", None, None), ("2027-01-20", "2027-01-20", None)]
    cores = [c for c, in con.execute("SELECT cor FROM categorias ORDER BY id")]
    con.close()
    assert set(cores) <= set(regras.CORES) and len(set(cores)) == 2


def test_cor_pronta_ou_montada(con, ana):
    nova = lambda nome, cor: regras.criar_categoria(con, ana, dict(nome=nome, cor=cor, tipo="gasto"))
    assert nova("Pets", regras.CORES[8])["cor"] == regras.CORES[8]
    c = nova("Casa", "#1F7A8C")
    assert c["cor"] == "#1f7a8c"
    assert regras.editar_categoria(con, ana, c["id"], dict(nome="Casa", cor="#abcdef"))["cor"] == "#abcdef"
    for ruim in ("", "azul", "#12", "#12345g", "1f7a8c", "#1f7a8c;x", "#1f7a8c\n"):
        with pytest.raises(Recusa):
            nova("Outra", ruim)


def test_categorias_iniciais_tem_cores_diferentes_e_prontas(con, ana):
    for tipo in ("gasto", "receita"):
        cores = [c["cor"] for c in regras.listar_categorias(con, ana) if c["tipo"] == tipo]
        assert len(set(cores)) == 7 and set(cores) <= set(regras.CORES)


def test_grafico_usa_a_cor_da_categoria(con, ana):
    c, k = conta(con, ana), categoria(con, ana)
    regras.editar_categoria(con, ana, k, dict(nome="Mercado", cor="#123456"))
    lancar(con, ana, c, 500, categoria_id=k)
    lancar(con, ana, c, 300)
    p = painel.ver(con, ana)["categorias"]
    assert [x["nome"] for x in p] == ["Mercado", "Sem categoria"]
    assert p[0]["cor"] == "#123456" and p[1]["cor"] not in regras.CORES
