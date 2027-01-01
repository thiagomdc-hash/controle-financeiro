import json
import re
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app import login
from app.config import Config
from app.main import criar_app

URL = "https://dinheiro.exemplo.com"
CHAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def config(tmp_path, relogio):
    return Config(nome="Teste", url=URL, google_id="cliente", google_segredo="s", emails=frozenset({"ana@exemplo.com", "bia@exemplo.com"}), pasta=tmp_path)


@pytest.fixture
def app(config):
    return criar_app(config)


def token(nonce, **mudar):
    agora = int(time.time())
    base = dict(iss="https://accounts.google.com", aud="cliente", sub="1", email="ana@exemplo.com", email_verified=True, name="Ana", nonce=nonce, iat=agora, exp=agora + 60)
    return jwt.encode(base | mudar, CHAVE, algorithm="RS256")


def entrar(app, monkeypatch, estado=None, **mudar):
    """Passa pelo mesmo caminho do login real; só o Google é de mentira."""
    c = TestClient(app, base_url=URL, headers={"Origin": URL}, follow_redirects=False)
    r = c.get("/entrar")
    assert r.headers["location"].startswith("https://accounts.google.com/")
    from urllib.parse import parse_qs, urlparse
    q = {k: v[0] for k, v in parse_qs(urlparse(r.headers["location"]).query).items()}
    assert q["code_challenge_method"] == "S256" and q["redirect_uri"] == URL + "/entrar/retorno"
    monkeypatch.setattr(login, "_trocar_codigo", lambda config, codigo, verificador: token(**({"nonce": q["nonce"]} | mudar)))
    monkeypatch.setattr(login, "_chave_do_google", lambda t: CHAVE.public_key())
    c.ultima = c.get("/entrar/retorno", params={"code": "x", "state": estado or q["state"]})
    return c


@pytest.fixture
def ana(app, monkeypatch):
    return entrar(app, monkeypatch)


@pytest.fixture
def bia(app, monkeypatch):
    return entrar(app, monkeypatch, sub="2", email="bia@exemplo.com", name="Bia")


def nova_conta(c, nome="Corrente", saldo=100000):
    r = c.post("/api/contas", json=dict(nome=nome, tipo="corrente", dia_a_dia=True, saldo_inicial=saldo, data_inicial="2027-01-01"))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def corpo(conta, **mudar):
    return dict(tipo="gasto", valor=3250, data="2027-03-18", descricao="Padaria", conta_id=conta, pedido="pedido-0001") | mudar


def test_entrar_e_ver_inicio(ana):
    assert ana.ultima.headers["location"] == "/"
    cookie = ana.ultima.headers["set-cookie"]
    assert "__Host-sessao=" in cookie and "HttpOnly" in cookie and "Secure" in cookie and "samesite=lax" in cookie.lower()
    d = ana.get("/api/inicio").json()
    assert d["usuario"]["nome"] == "Ana" and d["hoje"] == "2027-03-18" and len(d["categorias"]) == 14


@pytest.mark.parametrize("mudar", [
    dict(email="outro@exemplo.com"), dict(email_verified=False), dict(aud="outro"), dict(nonce="outro"),
    dict(iss="https://malvado.com"), dict(exp=1),
])
def test_login_recusado(app, monkeypatch, mudar):
    c = entrar(app, monkeypatch, **mudar)
    assert c.ultima.headers["location"].startswith("/?erro=")
    assert c.get("/api/inicio").status_code == 401


def test_login_recusa_state_trocado(app, monkeypatch):
    c = entrar(app, monkeypatch, estado="outro")
    assert c.get("/api/inicio").status_code == 401


def test_mesmo_email_com_outra_identidade_google_e_recusado(ana, app, monkeypatch):
    assert entrar(app, monkeypatch, sub="999").get("/api/inicio").status_code == 401


def test_email_retirado_da_lista_perde_a_sessao(ana, app, config):
    object.__setattr__(config, "emails", frozenset({"bia@exemplo.com"}))
    assert ana.get("/api/inicio").status_code == 401


def test_sair_invalida_a_sessao(ana):
    biscoito = ana.cookies["__Host-sessao"]
    assert ana.post("/api/sair").status_code == 200
    ana.cookies.set("__Host-sessao", biscoito)
    assert ana.get("/api/inicio").status_code == 401


def test_toda_rota_da_api_exige_login(app):
    c = TestClient(app, base_url=URL, headers={"Origin": URL})
    vistas = 0
    for caminho, metodos in app.openapi()["paths"].items():
        if caminho.startswith("/api/"):
            for metodo in metodos:
                r = c.request(metodo, caminho.replace("{id}", "1"), json={} if metodo != "get" else None)
                assert r.status_code == 401, (metodo, caminho, r.status_code)
                vistas += 1
    assert vistas >= 15


def test_uma_conta_nao_ve_nem_muda_a_outra(ana, bia):
    a, b = nova_conta(ana), nova_conta(bia)
    l = ana.post("/api/lancamentos", json=corpo(a)).json()["id"]
    cat = ana.get("/api/inicio").json()["categorias"][0]["id"]
    conta = dict(nome="X", tipo="corrente", dia_a_dia=True, saldo_inicial=0, data_inicial="2027-01-01")
    for metodo, caminho, dados in [
        ("post", "/api/lancamentos", corpo(a, pedido="pedido-0002")),
        ("post", "/api/lancamentos", corpo(b, tipo="transferencia", destino_id=a, pedido="pedido-0003")),
        ("put", f"/api/lancamentos/{l}", corpo(b)), ("delete", f"/api/lancamentos/{l}", None),
        ("post", f"/api/lancamentos/{l}/restaurar", {}), ("post", f"/api/lancamentos/{l}/confirmar", {}), ("post", f"/api/lancamentos/{l}/previsto", dict(data="2027-03-18")),
        ("put", f"/api/contas/{a}", conta), ("post", f"/api/contas/{a}/arquivar", {}), ("post", f"/api/contas/{a}/reativar", {}),
        ("post", f"/api/contas/{a}/ajuste", dict(saldo_real=1, pedido="pedido-0004")),
        ("put", f"/api/categorias/{cat}", dict(nome="X", cor="#73753a")),
        ("post", f"/api/categorias/{cat}/arquivar", {}), ("post", f"/api/categorias/{cat}/reativar", {}), ("delete", f"/api/categorias/{cat}", None),
    ]:
        assert bia.request(metodo, caminho, json=dados).status_code == 404, (metodo, caminho)
    assert bia.get("/api/lancamentos").json()["itens"] == []
    assert bia.get("/api/lancamentos", params={"conta": a}).json()["itens"] == []
    assert "Padaria" not in json.dumps(bia.get("/api/inicio").json())
    assert ana.get("/api/inicio").json()["resumo"]["gastos"] == 3250


def test_lancamento_nao_sobe_na_conta_de_quem_nao_digitou(ana, bia):
    a = nova_conta(bia)
    id_ana = ana.get("/api/inicio").json()["usuario"]["id"]
    r = bia.post("/api/lancamentos", json=corpo(a), headers={"X-Usuario": str(id_ana)})
    assert r.status_code == 412


def test_pedido_repetido(ana):
    a = nova_conta(ana)
    um, dois = (ana.post("/api/lancamentos", json=corpo(a)).json()["id"] for _ in range(2))
    assert um == dois


def test_pedido_de_outro_site_e_barrado(ana):
    for origem in ("https://malvado.com", "null", ""):
        assert ana.post("/api/sair", headers={"Origin": origem}).status_code == 403


@pytest.mark.parametrize("mudar", [dict(valor=10.5), dict(valor="10"), dict(valor=0), dict(data="ontem"), dict(tipo="ajuste"), dict(conta_id=2**70), dict(pedido=None)])
def test_dados_errados_tem_mensagem(ana, mudar):
    a = nova_conta(ana)
    r = ana.post("/api/lancamentos", json=corpo(a) | mudar)
    assert r.status_code == 422 and r.json()["erro"]


def test_excluir_e_desfazer(ana):
    a = nova_conta(ana)
    l = ana.post("/api/lancamentos", json=corpo(a)).json()["id"]
    assert ana.delete(f"/api/lancamentos/{l}").status_code == 200
    assert ana.get("/api/lancamentos").json()["itens"] == []
    assert ana.post(f"/api/lancamentos/{l}/restaurar").status_code == 200
    assert len(ana.get("/api/lancamentos").json()["itens"]) == 1


def test_protecoes_nas_respostas(ana):
    r = ana.get("/api/inicio")
    assert r.headers["cache-control"] == "no-store"
    csp = ana.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in csp and "unsafe" not in csp and "frame-ancestors 'none'" in csp


def test_login_simulado_so_no_proprio_computador(tmp_path):
    ambiente = dict(APP_URL=URL, EMAILS_PERMITIDOS="a@b.com", DADOS=str(tmp_path), LOGIN_SIMULADO="1", GOOGLE_CLIENT_ID="x", GOOGLE_CLIENT_SECRET="y")
    with pytest.raises(ValueError, match="LOGIN_SIMULADO"):
        Config.do_ambiente(ambiente)
    assert Config.do_ambiente(ambiente | {"APP_URL": "http://localhost:8000"}).simulado
    with pytest.raises(ValueError):
        Config.do_ambiente(ambiente | {"APP_URL": "http://localhost.malvado.com", "LOGIN_SIMULADO": "1"})


@pytest.mark.parametrize("falta", ["APP_URL", "EMAILS_PERMITIDOS", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"])
def test_configuracao_incompleta_nao_liga(tmp_path, falta):
    ambiente = dict(APP_URL=URL, EMAILS_PERMITIDOS="a@b.com", DADOS=str(tmp_path), GOOGLE_CLIENT_ID="x", GOOGLE_CLIENT_SECRET="y")
    with pytest.raises(ValueError, match=falta):
        Config.do_ambiente(ambiente | {falta: ""})


def test_versao_do_aparelho_muda_com_os_arquivos(app):
    c = TestClient(app, base_url=URL)
    texto = c.get("/sw.js").text
    assert "__VERSAO__" not in texto and "__ARQUIVOS__" not in texto


def test_pagina_mostra_a_mesma_versao_guardada_no_aparelho(app):
    c = TestClient(app, base_url=URL)
    codigo = re.search(r"telas-([0-9a-f]{12})", c.get("/sw.js").text)[1]
    pagina = c.get("/").text
    assert "__VERSAO__" not in pagina
    assert re.search(rf'<meta name="versao" content="{codigo[:7]}, de \d\d/\d\d/\d{{4}} às \d\d:\d\d">', pagina)


def test_indicadores_so_com_login(app, config, monkeypatch):
    (config.pasta / "indicadores.json").write_text(json.dumps(dict(fontes={}, itens=dict(dolar=dict(
        valor=5.71, variacao=0.7, quando="2027-03-18T21:00:00+00:00", buscado="2027-03-18T21:05:00+00:00", serie=[["2027-03-17", 5.6]])))), encoding="utf-8")
    assert TestClient(app, base_url=URL).get("/api/indicadores").status_code == 401
    r = entrar(app, monkeypatch).get("/api/indicadores")
    assert r.status_code == 200 and r.json()["itens"]["dolar"]["quando"] == "2027-03-18T21:00:00+00:00"
    assert r.json()["itens"]["dolar"]["serie"] == [["2027-03-17", 5.6], ["2027-03-18", 5.71]]


def test_nome_padrao_do_app(tmp_path):
    amb = dict(APP_URL="http://localhost:8000", LOGIN_SIMULADO="1", EMAILS_PERMITIDOS="ana@exemplo.com", DADOS=str(tmp_path))
    assert Config.do_ambiente(amb).nome == "FinUP"
    assert Config.do_ambiente(amb | {"APP_NOME": "Outro"}).nome == "Outro"


def test_cartao_pela_api(ana, app, monkeypatch):
    """Do cadastro ao pagamento, e a outra pessoa não chega em nada disso."""
    conta = ana.post("/api/contas", json=dict(nome="Azul", tipo="corrente", dia_a_dia=True, saldo_inicial=100000, data_inicial="2027-01-01")).json()["id"]
    c = ana.post("/api/cartoes", json=dict(nome="Roxo", vence=10, melhor=3, conta_id=conta)).json()["id"]
    corpo = dict(tipo="gasto", valor=10000, data="2027-03-18", descricao="Livro", cartao_id=c, vezes=2, pedido="pedido-do-cartao")
    x = ana.post("/api/lancamentos", json=corpo).json()
    assert (x["valor"], x["vezes"], x["vence"]) == (-5000, 2, "2027-04-10")
    assert ana.post("/api/lancamentos", json=corpo | dict(tipo="receita", pedido="outro-pedido")).status_code == 422
    r = ana.get("/api/lancamentos", params=dict(mes="2027-03")).json()
    assert r["do_mes"] == dict(entradas=0, gastos=0, no_cartao=0) and r["itens"][0]["cartao"] == "Roxo"
    assert [i["descricao"] for i in ana.get(f"/api/cartoes/{c}/faturas/2027-04").json()] == ["Livro"]
    pago = ana.post(f"/api/cartoes/{c}/faturas/2027-04/pagar", json=dict(conta_id=conta, data="2027-03-18", pedido="pagamento-1")).json()
    d = ana.get("/api/inicio").json()
    assert d["contas"][0]["saldo"] == 95000 and [f["resto"] for f in d["cartoes"][0]["faturas"]] == [0, 5000]
    assert ana.delete(f"/api/compras/{x['compra_id']}").status_code == 409
    bia = entrar(app, monkeypatch, sub="2", email="bia@exemplo.com", name="Bia")
    compra = dict(cartao_id=c, valor=100, data="2027-03-18")
    for metodo, caminho, dados in (
        ("put", f"/api/cartoes/{c}", dict(nome="X", vence=1, melhor=1, conta_id=conta)), ("post", f"/api/cartoes/{c}/arquivar", None), ("post", f"/api/cartoes/{c}/reativar", None),
        ("get", f"/api/cartoes/{c}/faturas/2027-04", None), ("post", f"/api/cartoes/{c}/faturas/2027-05/quitar", None), ("post", f"/api/cartoes/{c}/faturas/2027-05/reabrir", None),
        ("post", f"/api/cartoes/{c}/faturas/2027-05/pagar", dict(conta_id=conta, data="2027-03-18", pedido="pagamento-2")), ("put", f"/api/compras/{x['compra_id']}", compra),
        ("put", f"/api/cartoes/{c}/faturas/2027-05", dict(valor=100)), ("post", f"/api/cartoes/{c}/faturas/2027-05/do-gasto", dict(lancamento_id=1)),
        ("post", f"/api/cartoes/{c}/faturas/2027-05/desfazer-gasto", dict(lancamento_id=1)),
        ("delete", f"/api/compras/{x['compra_id']}", None), ("post", f"/api/compras/{x['compra_id']}/restaurar", None), ("post", "/api/lancamentos", corpo | dict(pedido="da-bia-aqui")),
        ("post", "/api/cartoes", dict(nome="X", vence=1, melhor=1, conta_id=conta)), ("put", "/api/titulares", dict(contas=[dict(conta_id=conta, titular="Bia")]))):
        assert bia.request(metodo, caminho, json=dados).status_code == 404, caminho
    assert bia.get("/api/lancamentos").json()["itens"] == [] and bia.get("/api/inicio").json()["cartoes"] == []
    assert ana.delete(f"/api/lancamentos/{pago['id']}").status_code == 200
    assert ana.delete(f"/api/compras/{x['compra_id']}").status_code == 200
