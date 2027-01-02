"""Acesso compartilhado: outra pessoa entra com o próprio Google e usa a mesma base."""
import sqlite3

import pytest

from testes.test_api import ana, app, bia, config, corpo, entrar, nova_conta  # noqa: F401

CAIO = dict(sub="3", email="caio@exemplo.com", name="Caio Souza")


def convidar(c, email="caio@exemplo.com", pode="lanca"):
    return c.post("/api/acessos", json=dict(email=email, pode=pode))


@pytest.fixture
def caio(app, ana, monkeypatch):
    """Não está na lista do servidor: quem libera é o convite."""
    assert convidar(ana, " Caio@Exemplo.com ").status_code == 200
    return entrar(app, monkeypatch, **CAIO)


def eu(c):
    return c.get("/api/inicio").json()["usuario"]


def test_sem_convite_nao_entra(app, ana, monkeypatch):
    assert entrar(app, monkeypatch, **CAIO).ultima.headers["location"] == "/?erro=nao-permitido"


def test_convidado_usa_a_mesma_base_e_o_lancamento_diz_quem_fez(ana, caio):
    conta = nova_conta(ana)
    d = caio.get("/api/inicio").json()
    assert [c["id"] for c in d["contas"]] == [conta]
    assert (d["usuario"]["papel"], d["usuario"]["dona"], d["usuario"]["nome"]) == ("lanca", "Ana", "Caio Souza")
    assert caio.post("/api/lancamentos", json=corpo(conta)).status_code == 200
    assert ana.post("/api/lancamentos", json=corpo(conta, descricao="Feira", pedido="pedido-0002")).status_code == 200
    assert {l["descricao"]: l["autor"] for l in ana.get("/api/lancamentos").json()["itens"]} == {"Padaria": "Caio Souza", "Feira": "Ana"}
    assert eu(ana)["papel"] == "dono" and eu(ana)["compartilhada"] and not "acessos" in d


def test_quem_corrige_nao_vira_autor(ana, caio):
    conta = nova_conta(ana)
    l = ana.post("/api/lancamentos", json=corpo(conta)).json()
    assert caio.put(f"/api/lancamentos/{l['id']}", json={k: v for k, v in corpo(conta, valor=100).items() if k != "pedido"}).status_code == 200
    assert ana.get("/api/lancamentos").json()["itens"][0]["autor"] == "Ana"


def test_compra_no_cartao_tambem_diz_quem_fez(ana, caio):
    conta = nova_conta(ana)
    k = ana.post("/api/cartoes", json=dict(nome="Roxo", vence=10, melhor=3, conta_id=conta)).json()["id"]
    assert caio.post("/api/lancamentos", json=dict(tipo="gasto", cartao_id=k, valor=500, data="2027-03-18", descricao="Livro", pedido="pedido-0003")).status_code == 200
    assert ana.get("/api/lancamentos").json()["itens"][0]["autor"] == "Caio Souza"


def test_so_ver_nao_muda_nada(app, ana, caio):
    conta = nova_conta(ana)
    id_ = ana.get("/api/acessos").json()[0]["id"]
    assert ana.put(f"/api/acessos/{id_}", json=dict(pode="ve")).status_code == 200
    assert eu(caio)["papel"] == "ve"
    feitos = 0
    for r in app.routes:
        for m in getattr(r, "methods", None) or ():
            if m in ("POST", "PUT", "DELETE", "PATCH") and r.path != "/api/sair" and not r.path.startswith("/api/digital"):
                caminho = r.path.replace("{id}", str(conta)).replace("{mes}", "2027-03").replace("{servico}", "belvo").replace("{numero}", "1")
                resposta = caio.request(m, caminho, json={})
                assert resposta.status_code == 403, (m, r.path, resposta.status_code)
                feitos += 1
    assert feitos > 40
    assert caio.get("/api/lancamentos").status_code == 200 and caio.get("/api/historico").status_code == 200
    assert caio.post("/api/sair").status_code == 200


def test_so_o_dono_convida_liga_bancos_e_apaga_o_historico(ana, caio):
    id_ = ana.get("/api/acessos").json()[0]["id"]
    for m, c in (("GET", "/api/acessos"), ("POST", "/api/acessos"), ("PUT", f"/api/acessos/{id_}"), ("DELETE", f"/api/acessos/{id_}"), ("DELETE", "/api/historico"), ("PUT", "/api/investimentos/opcoes"),
                 ("PUT", "/api/investimentos/mesmo-banco"), ("POST", "/api/investimentos/buscar"), ("POST", "/api/investimentos/gravar"), ("POST", "/api/investimentos/desfazer"), ("DELETE", "/api/investimentos/1"),
                 ("POST", "/api/conexoes/pluggy"), ("DELETE", "/api/conexoes/belvo"), ("GET", "/api/investimentos")):
        assert caio.request(m, c, json=dict(email="x@y.com", pode="lanca")).status_code == 403, c
    assert caio.get("/entrar/belvo").headers["location"] == "/"
    assert caio.get("/entrar/belvo/retorno?code=x&state=y").headers["location"] == "/"


def test_tirar_o_acesso_vale_na_hora(app, ana, caio, monkeypatch):
    id_ = ana.get("/api/acessos").json()[0]["id"]
    assert ana.delete(f"/api/acessos/{id_}").status_code == 200
    assert caio.get("/api/inicio").status_code == 401
    assert entrar(app, monkeypatch, **CAIO).ultima.headers["location"] == "/?erro=nao-permitido"


def test_lista_mostra_quem_ja_entrou(app, ana, monkeypatch):
    convidar(ana, pode="ve")
    assert ana.get("/api/acessos").json()[0] | dict(id=0) == dict(id=0, email="caio@exemplo.com", nome="caio", pode="ve", entrou=False)
    entrar(app, monkeypatch, **CAIO)
    assert ana.get("/api/acessos").json()[0] | dict(id=0) == dict(id=0, email="caio@exemplo.com", nome="Caio Souza", pode="ve", entrou=True)


def test_convites_recusados(ana, bia):
    assert convidar(ana, "ana@exemplo.com").status_code == 409  # a própria pessoa
    assert convidar(ana, "sem-arroba").status_code in (409, 422)
    assert convidar(ana, "caio@exemplo.com", "tudo").status_code == 422
    assert convidar(ana).status_code == 200 and convidar(ana).status_code == 409 and convidar(bia).status_code == 409
    nova_conta(bia)
    r = convidar(ana, "bia@exemplo.com")  # a base dela sumiria da frente dela
    assert r.status_code == 409 and "já usa" in r.json()["erro"]


def test_quem_convidou_alguem_nao_vira_convidado(ana, bia):
    assert convidar(bia).status_code == 200
    assert convidar(ana, "bia@exemplo.com").status_code == 409


def test_quem_ja_tinha_login_passa_para_a_base_e_volta_para_a_sua(ana, bia):
    """A tela aberta na base antiga não grava na nova."""
    conta, antes = nova_conta(ana), eu(bia)
    assert convidar(ana, "bia@exemplo.com").status_code == 200
    assert bia.get("/api/inicio", headers={"X-Usuario": str(antes["id"])}).status_code == 412
    agora = eu(bia)
    assert agora["id"] != antes["id"] and agora["papel"] == "lanca"
    assert bia.post("/api/lancamentos", json=corpo(conta), headers={"X-Usuario": agora["id"]}).status_code == 200
    ana.delete(f"/api/acessos/{ana.get('/api/acessos').json()[0]['id']}")
    assert bia.post("/api/lancamentos", json=corpo(conta, pedido="pedido-0009"), headers={"X-Usuario": agora["id"]}).status_code == 412
    assert eu(bia) == antes and bia.get("/api/inicio").json()["contas"] == []


def test_uma_base_nao_mexe_nos_acessos_da_outra(ana, bia, caio):
    id_ = ana.get("/api/acessos").json()[0]["id"]
    assert bia.get("/api/acessos").json() == []
    assert bia.put(f"/api/acessos/{id_}", json=dict(pode="ve")).status_code == 404 and bia.delete(f"/api/acessos/{id_}").status_code == 404
    assert eu(caio)["papel"] == "lanca"


def test_dono_fora_da_lista_do_servidor_fecha_a_base(config, app, ana, caio):
    with sqlite3.connect(config.banco) as con:
        con.execute("UPDATE usuarios SET email = 'outra@exemplo.com' WHERE nome = 'Ana'")
    assert caio.get("/api/inicio").status_code == 401
