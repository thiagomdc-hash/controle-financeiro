"""Os achados da revisão geral de 01/01/2027. Cada teste repete o caso que dava errado. Tudo fictício."""
import dataclasses
import io
import sqlite3
import time
from datetime import date, datetime, timezone

import openpyxl
import pytest

from app import backup, banco, cartoes, conexao, datas, historico, investimentos, regras
from app.regras import Recusa
from testes.test_api import URL, ana as ana_web, app, config, corpo, nova_conta  # noqa: F401
from testes.test_cartoes import azul, cartao, comprar, faturas  # noqa: F401
from testes.test_historico import COLUNAS, dia, planilha as xlsx
from testes.test_regras import categoria, conta, lancar, saldo
from testes.test_tipos import mover, planilha  # noqa: F401


def totais(con, u):
    r = historico.resumo(con, u, "2027-03")
    return r["saldo_total"], r["patrimonio"], r["aplicado"]


def vazio(banco_, **mais):
    return dict(nome=banco_, agencia="", numero="", titular="", mudancas=None) | mais


# ---------- o total ----------

def test_marcar_banco_da_planilha_como_inativo_nao_muda_o_total(con, ana, planilha):
    antes = totais(con, ana)
    historico.editar_banco(con, ana, "Azul", vazio("Azul", mudancas=["2027-03-15"]))
    assert totais(con, ana) == antes
    assert "Azul" not in {p["banco"] for p in historico.partes_livres(con, ana)}, "a conta parada não é destino de transferência"


def test_transferir_para_o_tipo_que_so_a_planilha_tem_nao_esconde_o_saldo(con, ana, planilha):
    de = conta(con, ana, "Outra", 100000)
    corrente = historico._entrar(con, ana, "Azul", "corrente")["id"]
    antes = totais(con, ana)
    historico.transferir(con, ana, dict(de=dict(conta_id=de), para=dict(conta_id=corrente, tipo="investimento"), valor=1000, data="2027-03-18", descricao="", pedido="pedido-teste"))
    assert totais(con, ana) == (antes[0], antes[1], antes[2] + 1000)


# ---------- fatura ----------

def pagar(con, u, k, conta_, pedido):
    return cartoes.pagar(con, u, k, "2027-04", dict(conta_id=conta_, data="2027-03-18", pedido=pedido))["id"]


def test_desfazer_volta_um_pagamento_quando_a_fatura_tem_outro(con, ana, azul):
    k = cartao(con, ana, azul)
    comprar(con, ana, k, 10000)
    primeiro = pagar(con, ana, k, azul, "pagar-01")
    comprar(con, ana, k, 2500)
    pagar(con, ana, k, azul, "pagar-02")
    regras.excluir_lancamento(con, ana, primeiro)
    regras.restaurar_lancamento(con, ana, primeiro)
    assert faturas(con, ana, k)[0]["resto"] == 0 and saldo(con, ana, azul) == 1000000 - 12500


def test_restaurar_pagamento_nao_paga_a_mais(con, ana, azul):
    k = cartao(con, ana, azul)
    x = comprar(con, ana, k, 10000)["compra_id"]
    pago = pagar(con, ana, k, azul, "pagar-01")
    regras.excluir_lancamento(con, ana, pago)
    cartoes.excluir_compra(con, ana, x)
    with pytest.raises(Recusa, match="mudou"):
        regras.restaurar_lancamento(con, ana, pago)
    assert saldo(con, ana, azul) == 1000000


def test_corrigir_o_valor_nao_muda_a_fatura_da_compra(con, ana, azul):
    k = cartao(con, ana, azul, vence=10, melhor=20)
    x = comprar(con, ana, k, 10000, 2)["compra_id"]
    cartoes.editar(con, ana, k, dict(nome="Roxo", vence=10, melhor=15, conta_id=azul))
    novo = dict(cartao_id=k, valor=10100, vezes=3, data="2027-03-18", descricao="", categoria_id=None)
    cartoes.editar_compra(con, ana, x, novo)
    assert [f["mes"] for f in faturas(con, ana, k)] == ["2027-04", "2027-05", "2027-06"]
    cartoes.editar_compra(con, ana, x, novo | dict(data="2027-03-17"))  # a data mudou: vale o melhor dia de agora
    assert faturas(con, ana, k)[0]["mes"] == "2027-05"


def test_desfazer_ja_estava_paga_tira_so_a_ultima_vez(con, ana, azul):
    k = cartao(con, ana, azul)
    comprar(con, ana, k, 14590)
    cartoes.quitar(con, ana, k, "2027-04")
    comprar(con, ana, k, 5000)
    cartoes.quitar(con, ana, k, "2027-04")
    cartoes.reabrir(con, ana, k, "2027-04", 5000)
    assert faturas(con, ana, k)[0]["resto"] == 5000
    cartoes.reabrir(con, ana, k, "2027-04")
    assert faturas(con, ana, k)[0]["resto"] == 19590


def test_o_mesmo_pedido_nao_vira_gasto_na_conta_e_compra_no_cartao(con, ana, azul):
    k = cartao(con, ana, azul)
    lancar(con, ana, azul, 100, pedido="pedido-igual")
    comprar(con, ana, k, 100, pedido="pedido-igual")
    assert faturas(con, ana, k) == []
    comprar(con, ana, k, 100, pedido="pedido-outro")
    lancar(con, ana, azul, 100, pedido="pedido-outro")
    assert saldo(con, ana, azul) == 1000000 - 100


def test_transferencia_repetida_responde_mesmo_com_a_conta_arquivada(con, ana):
    a, b = conta(con, ana, "Uma", 1000), conta(con, ana, "Duas", 0)
    feita = mover(con, ana, a, b, 1000)
    regras.arquivar_conta(con, ana, a, True)
    assert mover(con, ana, a, b, 1000)["id"] == feita["id"]


def test_conta_que_paga_cartao_nao_e_arquivada_nem_vira_investimento(con, ana):
    paga = conta(con, ana, "Paga", 0)
    k = cartao(con, ana, paga)
    with pytest.raises(Recusa, match="paga o cartão Roxo"):
        regras.arquivar_conta(con, ana, paga, True)
    c = regras.listar_contas(con, ana)[0]
    with pytest.raises(Recusa, match="paga o cartão Roxo"):
        regras.editar_conta(con, ana, paga, c | dict(nome=c["titulo"], tipo="investimento", dia_a_dia=False))
    cartoes.arquivar(con, ana, k, True)
    regras.arquivar_conta(con, ana, paga, True)


def test_receita_nao_fica_agendada_e_ajuste_nao_muda_de_data(con, ana):
    c = conta(con, ana)
    r = lancar(con, ana, c, 100, "receita")["id"]
    with pytest.raises(Recusa, match="Receita não é agendada"):
        regras.voltar_a_previsto(con, ana, r, "2027-03-20", None, True)
    regras.ajustar_saldo(con, ana, c, 5, "pedido-ajuste")
    ajuste = con.execute("SELECT id FROM lancamentos WHERE tipo='ajuste'").fetchone()[0]
    with pytest.raises(Recusa, match="Ajuste de saldo"):
        regras.confirmar_lancamento(con, ana, ajuste, "2027-03-10")


# ---------- planilha ----------

def test_ano_errado_na_planilha_fica_de_fora_com_aviso(con, ana):
    inicio = time.time()
    saldos, r = historico.ler_planilha(xlsx([dia(2027, 1, 1), "Azul", 10, None], [dia(9999, 1, 1), "Azul", 20, None], [dia(1900, 5, 1), "Azul", 5, None], [dia(2027, 9, 1), "Azul", 7, None]), True)
    assert set(saldos) == {("Azul", "corrente", "2027-01")} and len(r["avisos"]) == 3 and "01/9999" in r["avisos"][0]
    historico.importar(con, ana, saldos)
    assert time.time() - inicio < 3


def test_planilha_com_muitas_colunas_nao_enche_a_memoria():
    import tracemalloc
    livro = openpyxl.Workbook(write_only=True)
    aba = livro.create_sheet()
    aba.append(COLUNAS)
    for _ in range(300):
        aba.append([None] * 16383 + [1])
    saida = io.BytesIO()
    livro.save(saida)
    tracemalloc.start()
    linhas = historico._abrir(saida.getvalue())
    pico = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert max(map(len, linhas)) <= 100 and pico < 15_000_000


def test_mes_so_aceita_algarismos_comuns(con, ana):
    with pytest.raises(Recusa, match="Mês inválido"):
        historico.gravar_mes(con, ana, "20２７-03", [("Azul", "corrente", 1)])


# ---------- servidor ----------

def test_pedido_grande_demais_e_recusado_sem_ler(ana_web):
    assert ana_web.post("/api/lancamentos", content=b'{"x":"' + b"a" * 2_000_000 + b'"}', headers={"Content-Type": "application/json"}).status_code == 413

    def aos_poucos():
        yield b'{"x":"a"}'
    assert ana_web.post("/api/lancamentos", content=aos_poucos(), headers={"Content-Type": "application/json"}).status_code == 411


def test_letra_quebrada_vira_recusa_e_nao_erro_do_servidor(ana_web):
    r = ana_web.put("/api/titulares", content=rb'{"contas":[],"marcas":{"\ud800":{"cor":"azul","letras":"A"}},"esquecer":[]}', headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "erro" in r.json()


def test_quem_saiu_da_lista_nao_tem_mais_busca_diaria(ana_web, config, monkeypatch):
    with sqlite3.connect(config.banco) as c:
        u = c.execute("SELECT id FROM usuarios").fetchone()[0]
        c.execute("INSERT INTO conexoes (usuario_id, servico, autorizacao) VALUES (?, 'belvo', x'00')", (u,))
        c.execute("INSERT INTO opcoes (usuario_id, servico, conexao, instituicao, tipo, escolhida) VALUES (?, 'belvo', 'c', 'Azul', 'FUNDO', 1)", (u,))
    c.close()
    monkeypatch.setattr(datas, "_agora", lambda: datetime(2027, 3, 18, 15, tzinfo=timezone.utc))
    buscas = []
    monkeypatch.setattr(investimentos, "rodar", lambda cfg, usuario, servico: buscas.append(usuario))
    com = dataclasses.replace(config, chave="c" * 64)
    investimentos.diaria(com)
    assert buscas == [u]
    investimentos.diaria(dataclasses.replace(com, emails=frozenset({"bia@exemplo.com"})))
    assert buscas == [u]


# ---------- cópias ----------

def test_restaurar_quando_o_banco_de_agora_esta_estragado(tmp_path, con, ana):
    db, pasta = tmp_path / "app.db", tmp_path / "copias"
    conta(con, ana)
    backup.diaria(db, pasta)
    con.close()
    for fim in ("-wal", "-shm"):
        db.with_name(db.name + fim).unlink(missing_ok=True)
    db.write_bytes(b"lixo" * 5000)
    guardado = backup.restaurar(db, pasta / "diaria-2027-03-18.db", pasta)
    assert guardado.suffix == ".defeito" and guardado.read_bytes().startswith(b"lixo")
    nova = banco.conectar(db)
    assert len(regras.listar_contas(nova, ana)) == 1
    nova.close()
    assert not list(pasta.glob("*.parcial"))


def test_copias_automaticas_antigas_saem_depois_de_90_dias(tmp_path, relogio):
    velhas = ["antes-da-versao-2-20261201-000000.db", "antes-de-restaurar-20261201-000000.db", "antes-de-restaurar-20261201-000000.defeito"]
    ficam = ["antes-da-versao-15-20270101-000000.db", "manual-20200101-000000.db", "outra.db"]
    for n in velhas + ficam:
        (tmp_path / n).write_bytes(b"x")
    relogio["dia"] = date(2027, 3, 18)
    backup.limpar(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(ficam)
