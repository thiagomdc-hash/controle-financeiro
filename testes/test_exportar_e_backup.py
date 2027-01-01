import csv
import io
import sqlite3
import zipfile
from datetime import date

import pytest

from app import backup, banco, exportar, regras
from testes.test_regras import conta, lancar


def ler_csv(conteudo, nome):
    bruto = zipfile.ZipFile(io.BytesIO(conteudo)).read(nome)
    assert bruto.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(bruto.decode("utf-8-sig")), delimiter=";"))


def test_csv_tem_tudo_e_so_da_propria_conta(con, ana, bia):
    a, b = conta(con, ana), conta(con, ana, "Poupança", 0, "poupanca")
    lancar(con, ana, a, 123456, descricao="Pão; com \"aspas\"")
    lancar(con, ana, a, 500, "transferencia", destino_id=b)
    lancar(con, ana, a, 100, data="2027-04-01", descricao="futuro")
    regras.excluir_lancamento(con, ana, lancar(con, ana, a, descricao="apagado")["id"])
    lancar(con, bia, conta(con, bia, "Da Bia"), descricao="da bia")
    z = exportar.gerar_zip(con, ana)
    ls = ler_csv(z, "lancamentos.csv")
    assert len(ls) == 4
    pao = next(l for l in ls if l["Descrição"].startswith("Pão"))
    assert pao["Descrição"] == "Pão; com \"aspas\"" and pao["Valor"] == "-1234,56" and pao["Data"] == "18/03/2027"
    assert {l["Situação"] for l in ls} == {"previsto", "realizado"}
    cs = ler_csv(z, "contas.csv")
    assert [c["Nome"] for c in cs] == ["Corrente", "Poupança"] and cs[0]["Saldo"] == "-239,56"
    assert len(ler_csv(z, "categorias.csv")) == 14


@pytest.mark.parametrize("texto", ["=1+1", "+55", "-x", "@soma", "\tx"])
def test_csv_nao_vira_formula(texto):
    assert exportar.texto_seguro(texto) == "'" + texto


def test_copia_diaria_uma_por_dia_e_retencao(tmp_path, con, relogio):
    db, pasta = tmp_path / "app.db", tmp_path / "copias"
    assert backup.diaria(db, pasta) and not backup.diaria(db, pasta)
    for d in range(1, 41):
        relogio["dia"] = date.fromordinal(date(2027, 3, 18).toordinal() + d)
        backup.diaria(db, pasta)
    (pasta / "antes-da-versao-2-20270401-000000.db").write_bytes(b"x")
    backup.limpar(pasta)
    diarias = sorted(p.name for p in pasta.glob("diaria-*.db"))
    assert len(diarias) == 30 and diarias[-1] == "diaria-2027-04-27.db" == backup.ultima(pasta).name
    assert (pasta / "antes-da-versao-2-20270401-000000.db").exists()


def test_restaurar_de_ponta_a_ponta(tmp_path, con, ana):
    db, pasta = tmp_path / "app.db", tmp_path / "copias"
    c = conta(con, ana)
    lancar(con, ana, c, 1000)
    backup.diaria(db, pasta)
    lancar(con, ana, c, 5000)
    con.close()
    seguranca = backup.restaurar(db, pasta / "diaria-2027-03-18.db", pasta)
    nova = banco.conectar(db)
    assert regras.listar_contas(nova, ana)[0]["saldo"] == 99000
    nova.close()
    antiga = sqlite3.connect(seguranca)
    assert antiga.execute("SELECT count(*) FROM lancamentos").fetchone()[0] == 2
    antiga.close()


def test_restaurar_com_o_app_ligado(tmp_path, con, ana):
    """É assim pelo Portainer: o console só existe com o app rodando."""
    db, pasta = tmp_path / "app.db", tmp_path / "copias"
    c = conta(con, ana)
    backup.diaria(db, pasta)
    lancar(con, ana, c, 5000)
    backup.restaurar(db, pasta / "diaria-2027-03-18.db", pasta)
    assert regras.listar_contas(con, ana)[0]["saldo"] == 100000
    lancar(con, ana, c, 1000)
    assert regras.listar_contas(con, ana)[0]["saldo"] == 99000


def test_restaurar_recusa_arquivo_ruim(tmp_path, con, ana):
    db, ruim, vazio = tmp_path / "app.db", tmp_path / "ruim.db", tmp_path / "vazio.db"
    ruim.write_bytes(b"isto nao e um banco" * 100)
    sqlite3.connect(vazio).close()
    for arquivo in (ruim, vazio, tmp_path / "nao-existe.db"):
        with pytest.raises(backup.CopiaInvalida):
            backup.restaurar(db, arquivo, tmp_path / "copias")
    assert not (tmp_path / "nao-existe.db").exists()
    assert con.execute("SELECT count(*) FROM usuarios").fetchone()[0] == 1


def test_csv_tem_cartoes_parcelas_reembolso_e_finalidade(con, ana):
    from app import cartoes
    from testes.test_regras import categoria
    a, b = conta(con, ana), conta(con, ana, "Fundo", 0, "investimento", False)
    c = cartoes.criar(con, ana, dict(nome="=Roxo", vence=10, melhor=3, conta_id=a))["id"]
    cartoes.comprar(con, ana, dict(cartao_id=c, valor=10000, vezes=3, data="2027-03-18", descricao="Geladeira", categoria_id=None, pedido=None))
    cartoes.pagar(con, ana, c, "2027-04", dict(conta_id=a, data="2027-03-18", pedido=None))
    lancar(con, ana, a, 700, "receita", reembolso=True, categoria_id=categoria(con, ana))
    lancar(con, ana, a, 500, "transferencia", destino_id=b)
    z = exportar.gerar_zip(con, ana)
    ls = ler_csv(z, "lancamentos.csv")
    g = [l for l in ls if l["Descrição"] == "Geladeira"]
    assert [(l["Valor"], l["Parcela"], l["Cartão"], l["Vence em"]) for l in g] == [("-33,34", "1 de 3", "'=Roxo", "10/04/2027"), ("-33,33", "2 de 3", "'=Roxo", "10/05/2027"), ("-33,33", "3 de 3", "'=Roxo", "10/06/2027")]
    assert {l["Tipo"] for l in ls} == {"gasto", "reembolso", "transferencia", "pagamento de fatura"}
    assert {l["Finalidade"] for l in ls} == {"", "Aporte"}
    cs = ler_csv(z, "cartoes.csv")
    assert (cs[0]["Nome"], cs[0]["Dia do vencimento"], cs[0]["Melhor dia de compra"], cs[0]["Conta que paga"]) == ("'=Roxo", "10", "3", "Corrente")
