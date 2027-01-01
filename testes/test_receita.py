"""De onde veio a receita, o reembolso e a finalidade da transferência. Tudo fictício, com hoje em 18/03/2027."""
import sqlite3
from pathlib import Path

import pytest

from app import banco, painel, regras
from app.regras import Recusa
from testes.test_regras import categoria, conta, lancar, saldo

ORIGENS = {"Salário", "Trabalho extra", "Juros e dividendos", "Aluguel", "Venda", "Presente ou ajuda", "Outras receitas"}


def test_conta_nova_ja_tem_as_origens(con, ana):
    assert {c["nome"] for c in regras.listar_categorias(con, ana) if c["tipo"] == "receita"} == ORIGENS


def test_quem_ja_usava_ganha_as_origens_que_faltam(tmp_path):
    velhas = tmp_path / "m"
    velhas.mkdir()
    for p in sorted(Path("app/migracoes").glob("*.sql"))[:12]:
        (velhas / p.name).write_bytes(p.read_bytes())
    db = tmp_path / "app.db"
    banco.migrar(db, tmp_path / "c", velhas)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO usuarios VALUES (1,'g','a@exemplo.com','Ana')")
    con.executemany("INSERT INTO categorias (usuario_id,nome,cor,tipo,arquivada_em) VALUES (1,?,'#4a4a46','receita',?)", [("Salário", None), ("aluguel", "2027-01-01"), ("Minha", None)])
    con.commit()
    con.close()
    banco.migrar(db, tmp_path / "c")
    con = sqlite3.connect(db)
    nomes = sorted(n for n, in con.execute("SELECT nome FROM categorias"))
    con.close()
    assert nomes == sorted((ORIGENS - {"Aluguel"}) | {"aluguel", "Minha"})  # o que a pessoa arquivou não volta


def test_reembolso_diminui_o_gasto_e_nao_e_receita(con, ana):
    a, k = conta(con, ana, saldo=100000), categoria(con, ana)
    lancar(con, ana, a, 30000, categoria_id=k)
    l = lancar(con, ana, a, 10000, "receita", categoria_id=k, reembolso=True)
    assert l["reembolso"] == 1 and saldo(con, ana, a) == 80000
    r, p = regras.resumo(con, ana, "2027-03"), painel.ver(con, ana)
    assert (r["entradas"], r["gastos"]) == (0, 20000)
    assert (p["entradas"], p["gastos"], p["categorias"][0]["valor"]) == (0, 20000, 20000)


def test_reembolso_pede_qual_gasto(con, ana):
    a = conta(con, ana)
    with pytest.raises(Recusa, match="qual gasto"):
        lancar(con, ana, a, 1000, "receita", reembolso=True)
    with pytest.raises(Recusa, match="não serve"):
        lancar(con, ana, a, 1000, "receita", reembolso=True, categoria_id=categoria(con, ana, "receita"))
    with pytest.raises(Recusa, match="Só uma receita"):
        lancar(con, ana, a, 1000, "gasto", reembolso=True, categoria_id=categoria(con, ana))


def test_editar_entre_receita_e_reembolso(con, ana):
    a = conta(con, ana)
    l = lancar(con, ana, a, 1000, "receita", descricao="Acerto", categoria_id=categoria(con, ana, "receita"))
    novo = dict(valor=1000, data="2027-03-18", descricao="Acerto", conta_id=a, destino_id=None, categoria_id=categoria(con, ana))
    assert regras.editar_lancamento(con, ana, l["id"], novo | dict(reembolso=True))["reembolso"] == 1
    assert regras.sugerir_categoria(con, ana, "receita", "acerto") is None  # categoria de gasto não serve para receita
    volta = regras.editar_lancamento(con, ana, l["id"], novo | dict(categoria_id=categoria(con, ana, "receita")))
    assert volta["reembolso"] == 0


@pytest.mark.parametrize("de,para,finalidade", [
    ("corrente", "investimento", "aporte"), ("investimento", "corrente", "resgate"), ("investimento", "poupanca", "resgate"), ("poupanca", "investimento", "aporte"),
    ("corrente", "poupanca", "guardado"), ("carteira", "poupanca", "guardado"), ("poupanca", "corrente", "reserva"), ("corrente", "carteira", "entre"), ("investimento", "investimento", "entre"),
])
def test_finalidade_sai_dos_tipos_das_contas(con, ana, de, para, finalidade):
    a, b = conta(con, ana, "A", tipo=de), conta(con, ana, "B", tipo=para)
    assert lancar(con, ana, a, 1000, "transferencia", destino_id=b)["movimento"] == finalidade
    assert lancar(con, ana, a, 1000)["movimento"] is None
