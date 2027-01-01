"""Titulares: incluir, renomear, juntar e tirar pessoas. Nomes inventados."""
import pytest

from app import historico, regras, titulares
from app.regras import Recusa
from testes.test_regras import conta

ANA, BRUNO = dict(cor="dourado", letras="A"), dict(cor="verde", letras="B")
ITAU, NUBANK = "60701190", "18236120"


def nova(con, u, instituicao, titular="", apelido=""):
    return regras.criar_conta(con, u, dict(nome="", tipo="corrente", dia_a_dia=True, saldo_inicial=1000, data_inicial="2027-01-01", instituicao=instituicao, titular=titular, apelido=apelido))["id"]


def de(con, u, id_):
    return next(c["titular"] for c in regras.listar_contas(con, u) if c["id"] == id_)


def gravar(con, u, contas=(), marcas=None, esquecer=()):
    titulares.gravar(con, u, dict(contas=list(contas), marcas=marcas or {}, esquecer=list(esquecer)))


def test_pessoa_pode_nao_ter_conta(con, ana, bia):
    gravar(con, ana, marcas=dict(Bruno=BRUNO))
    assert historico.ver(con, ana)["pessoas"] == ["Bruno"] and historico.ver(con, ana)["marcas"] == dict(Bruno=BRUNO)
    assert historico.ver(con, bia)["pessoas"] == []
    regras.gravar_marcas(con, ana, dict(Bruno=ANA))  # mudar o marcador na ficha de uma conta não tira a pessoa da lista
    assert historico.ver(con, ana)["pessoas"] == ["Bruno"]


def test_marcador_antigo_sem_conta_nao_vira_pessoa(con, ana):
    regras.gravar_marcas(con, ana, dict(Antigo=ANA))
    assert historico.ver(con, ana)["pessoas"] == []


def test_dar_contas_a_uma_pessoa_e_renomear(con, ana):
    i, n = nova(con, ana, ITAU), nova(con, ana, NUBANK)
    gravar(con, ana, [dict(conta_id=i, titular="Ana"), dict(conta_id=n, titular="Ana")], dict(Ana=ANA))
    assert de(con, ana, i) == de(con, ana, n) == "Ana"
    assert {c["titulo"] for c in regras.listar_contas(con, ana)} == {"Itaú, Ana", "Nubank, Ana"}
    gravar(con, ana, [dict(conta_id=i, titular="Ana Maria"), dict(conta_id=n, titular="Ana Maria")], {"Ana Maria": ANA}, ["Ana"])
    assert historico.ver(con, ana)["pessoas"] == ["Ana Maria"] and de(con, ana, n) == "Ana Maria"
    assert sum(c["saldo"] for c in regras.listar_contas(con, ana)) == 2000


def test_duas_contas_iguais_nao_passam_e_nada_muda(con, ana):
    a, b = nova(con, ana, ITAU, "Ana"), nova(con, ana, ITAU, "Bruno")
    with pytest.raises(Recusa, match="Ana ficaria com duas contas iguais: Itaú. Dê um apelido"):
        gravar(con, ana, [dict(conta_id=b, titular="Ana")], esquecer=["Bruno"])
    assert de(con, ana, b) == "Bruno"
    gravar(con, ana, [dict(conta_id=b, titular="Ana"), dict(conta_id=a, titular="Bruno")])  # trocar as duas de uma vez pode
    assert (de(con, ana, a), de(con, ana, b)) == ("Bruno", "Ana")


def test_banco_que_so_existe_na_planilha(con, ana):
    historico.gravar_mes(con, ana, "2027-03", [("Itaú | Ana", "corrente", 1000), ("Cofre", "corrente", 500)])
    gravar(con, ana, [dict(banco="Itaú | Ana", titular="Ana Maria", instituicao=ITAU, apelido=""), dict(banco="Cofre", titular="Bruno")])
    b = historico.ver(con, ana)["bancos"]
    assert (b["Itaú | Ana"]["titular"], b["Itaú | Ana"]["nome"]) == ("Ana Maria", "Itaú, Ana Maria")
    assert (b["Cofre"]["titular"], b["Cofre"]["nome"]) == ("Bruno", "Cofre")
    assert historico.ver(con, ana)["partes"]["corrente"]["Cofre"]["saldos"] == [500]


def test_conta_de_outro_usuario(con, ana, bia):
    alheia = conta(con, bia)
    for ref in (dict(conta_id=alheia), dict(banco="Nada")):
        with pytest.raises(Recusa) as e:
            gravar(con, ana, [ref | dict(titular="Ana")])
        assert e.value.status == 404
