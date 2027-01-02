import json
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app import banco, belvo, conexao, datas, investimentos
from app.config import Config
from app.main import criar_app
from testes.test_api import URL, entrar, nova_conta

CHAVE = "k" * 40
A, B = "conexao-a", "conexao-b"


def inv(conexao=A, tipo="TREASURY_BOND", bruto=100.1, nome="Tesouro Selic 2029", quantidade=1, moeda="BRL", **saldo):
    return dict(investment_id=f"{conexao}{tipo}{nome}", connection_id=conexao, type=tipo, currency=moeda, product_name=nome, due_date="2029-03-01",
                balance=dict(gross_value=bruto, net_value=None, quantity=quantidade, closing_price=None) | saldo)


class Falso:
    """O Belvo de mentira: responde como o serviço real respondeu no teste de conexão."""

    def __init__(self):
        self.conexoes = [dict(connection_id=A, institution=dict(name="a", display_name="Corretora Exemplo"), status="valid", last_synced_at="2027-03-18T09:00:00Z"),
                         dict(connection_id=B, institution=dict(name="b", display_name="Banco Exemplo"), status="valid", last_synced_at="2027-03-18T09:00:00Z")]
        self.itens, self.tokens, self.chamadas, self.renovacao, self.maximo = [inv()], [], [], "renova-0", 50
        self.recusar_token = self.quebrar_na = None
        self.atualizados, self.resposta, self.ao_atualizar = [], dict(status="completed"), lambda: None

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        if pedido.url.path == "/oauth2/token":
            q = {k: v[0] for k, v in parse_qs(pedido.content.decode()).items()}
            self.tokens.append(q)
            if self.recusar_token:
                return httpx.Response(self.recusar_token[0], json=dict(error=self.recusar_token[1]))
            if q["grant_type"] == "refresh_token" and q["refresh_token"] != self.renovacao:
                return httpx.Response(400, json=dict(error="invalid_grant"))
            self.renovacao = f"renova-{len(self.tokens)}"
            return httpx.Response(200, json=dict(access_token="passe-falso", expires_in=600, refresh_token=self.renovacao))
        assert pedido.headers["authorization"] == "Bearer passe-falso"
        m = json.loads(pedido.content)
        if "id" not in m:
            return httpx.Response(202)
        if m["method"] == "initialize":
            r = dict(serverInfo={})
        else:
            nome, args = m["params"]["name"], m["params"]["arguments"]
            self.chamadas.append(nome)
            if nome == "list_connections":
                r = dict(structuredContent=dict(items=self.conexoes, next_cursor=None))
            elif nome == "refresh_connection":
                r = self.atualizar(args)
            else:
                de, n = int(args.get("cursor", 0)), args["page_size"]
                if self.quebrar_na is not None and de >= self.quebrar_na:
                    return httpx.Response(500)
                if n > self.maximo:
                    r = dict(isError=True, content=[dict(type="text", text="This page was too large to return.")])
                else:
                    pagina = dict(items=self.itens[de:de + n], next_cursor=str(de + n) if de + n < len(self.itens) else None)
                    r = dict(content=[dict(type="text", text=json.dumps(pagina))])
        return httpx.Response(200, headers={"content-type": "text/event-stream", "mcp-session-id": "s"},
                              text="event: message\ndata: " + json.dumps(dict(jsonrpc="2.0", id=m["id"], result=r)) + "\n\n")


    def atualizar(self, args):
        self.atualizados.append(args)
        if isinstance(self.resposta, Exception):
            raise self.resposta
        if self.resposta["status"] in ("completed", "partial"):
            next(c for c in self.conexoes if c["connection_id"] == args["connection_id"])["last_synced_at"] = "2027-03-18T10:00:00Z"
            self.ao_atualizar()
        return dict(content=[dict(type="text", text=json.dumps(self.resposta))])


@pytest.fixture
def servico(monkeypatch):
    f = Falso()
    monkeypatch.setattr(conexao, "http", lambda: httpx.Client(transport=httpx.MockTransport(f)))
    monkeypatch.setattr(investimentos, "iniciar", investimentos.rodar)  # nos testes, a busca termina antes da resposta
    return f


@pytest.fixture
def config(tmp_path, relogio):
    return Config(nome="Teste", url=URL, google_id="cliente", google_segredo="s", emails=frozenset({"ana@exemplo.com", "bia@exemplo.com"}), pasta=tmp_path, chave=CHAVE)


@pytest.fixture
def app(config, servico):
    return criar_app(config)


@pytest.fixture
def ana(app, monkeypatch):
    return entrar(app, monkeypatch)


def ligar(c):
    r = c.get("/entrar/belvo")
    q = {k: v[0] for k, v in parse_qs(urlparse(r.headers["location"]).query).items()}
    return c.get("/entrar/belvo/retorno", params=dict(code="codigo", state=q["state"])), q


def ver(c):
    r = c.get("/api/investimentos")
    assert r.status_code == 200, r.text
    return r.json()


def situacao(c, servico="belvo"):
    return ver(c)["conexoes"][servico]["situacao"]


def problema(d, servico="belvo"):
    return d["conexoes"][servico]["problema"]


def marcar(c, tipo="TREASURY_BOND", conexao=A, sim=True, servico="belvo"):
    r = c.put("/api/investimentos/opcoes", json=dict(servico=servico, conexao=conexao, tipo=tipo, escolhida=sim))
    assert r.status_code == 200, r.text
    return r.json()


def buscar(c):
    assert c.post("/api/investimentos/buscar").status_code == 200
    return ver(c)


def gravar(c, *ids):
    return c.post("/api/investimentos/gravar", json=dict(ids=ids or [i["id"] for i in ver(c)["conferir"]]))


def gravados(c):
    return c.get("/api/inicio").json()["investimentos"]


def sql(config, texto, *v):
    with closing(banco.conectar(config.banco)) as con:
        return [tuple(l) for l in con.execute(texto, v)]


# ---------- conectar ----------

def test_ficha_publica_do_app(app):
    from fastapi.testclient import TestClient
    f = TestClient(app, base_url=URL).get("/entrar/belvo/cliente.json").json()
    assert f["client_id"] == URL + "/entrar/belvo/cliente.json" and f["redirect_uris"] == [URL + "/entrar/belvo/retorno"]
    assert f["token_endpoint_auth_method"] == "none"


def test_conectar_guarda_a_autorizacao_cifrada(ana, config, servico):
    assert situacao(ana) == "conectar"
    r, q = ligar(ana)
    assert r.headers["location"] == "/#investimentos"
    assert q["code_challenge_method"] == "S256" and "offline_access" in q["scope"] and q["resource"].endswith("/mcp")
    assert servico.tokens[0]["grant_type"] == "authorization_code" and servico.tokens[0]["code_verifier"]
    assert situacao(ana) == "conectado"
    guardado = sql(config, "SELECT autorizacao FROM conexoes")[0][0]
    assert b"renova" not in guardado
    for arquivo in config.pasta.glob("app.db*"):
        assert b"renova-" not in arquivo.read_bytes() and b"passe-falso" not in arquivo.read_bytes()


def test_retorno_so_vale_para_quem_comecou(app, ana, servico, monkeypatch):
    ana.get("/entrar/belvo")
    r = ana.get("/entrar/belvo/retorno", params=dict(code="codigo", state="outro"))
    assert r.headers["location"] == "/?belvo=nao-concluido#investimentos" and servico.tokens == []
    q = parse_qs(urlparse(ana.get("/entrar/belvo").headers["location"]).query)
    bia = entrar(app, monkeypatch, sub="2", email="bia@exemplo.com", name="Bia")
    ana.cookies.set("__Host-sessao", bia.cookies["__Host-sessao"], domain="dinheiro.exemplo.com", path="/")
    outra = {k: v for k, v in ana.cookies.items()} | {"__Host-sessao": bia.cookies["__Host-sessao"]}
    ana.cookies.clear()
    r = ana.get("/entrar/belvo/retorno", params=dict(code="codigo", state=q["state"][0]), headers={"cookie": "; ".join(f"{k}={v}" for k, v in outra.items())})
    assert "nao-concluido" in r.headers["location"] and servico.tokens == []


def test_sem_chave_a_funcao_fica_desligada(tmp_path, relogio, monkeypatch, servico):
    c = Config(nome="T", url=URL, google_id="cliente", google_segredo="s", emails=frozenset({"ana@exemplo.com"}), pasta=tmp_path)
    ana = entrar(criar_app(c), monkeypatch)
    assert situacao(ana) == "desligado"
    assert ana.get("/entrar/belvo").headers["location"] == "/#investimentos"
    assert ana.post("/api/investimentos/buscar").status_code == 409


def test_chave_curta_e_recusada():
    with pytest.raises(ValueError, match="INVESTIMENTOS_CHAVE"):
        Config.do_ambiente(dict(APP_URL=URL, EMAILS_PERMITIDOS="a@b.c", GOOGLE_CLIENT_ID="x", GOOGLE_CLIENT_SECRET="y", INVESTIMENTOS_CHAVE="curta"))


# ---------- escolher ----------

def test_tudo_comeca_desmarcado_e_sem_valor_guardado(ana, config, servico):
    servico.itens = [inv(bruto=12345.67, nome="Produto secreto"), inv(B, "FIXED_INCOME_BANKING", nome="CDB")]
    ligar(ana)
    d = ver(ana)
    assert [(o["instituicao"], o["tipo"], o["escolhida"]) for o in d["opcoes"]] == [("Banco Exemplo", "FIXED_INCOME_BANKING", False), ("Corretora Exemplo", "TREASURY_BOND", False)]
    assert d["conferir"] == [] and sql(config, "SELECT * FROM investimentos") == []
    for arquivo in config.pasta.glob("app.db*"):
        assert b"Produto secreto" not in arquivo.read_bytes()


def test_so_entra_o_que_foi_marcado(ana, servico):
    servico.itens = [inv(), inv(tipo="VARIABLE_INCOME", nome="ABCD3", bruto=50)]
    ligar(ana)
    marcar(ana)
    assert [(i["tipo"], i["total"], i["antes"]) for i in buscar(ana)["conferir"]] == [("TREASURY_BOND", 10010, None)]
    assert set(servico.chamadas) == {"list_connections", "open_finance_list_investments"}


def test_opcao_que_nao_existe(ana):
    ligar(ana)
    assert ana.put("/api/investimentos/opcoes", json=dict(servico="belvo", conexao="x", tipo="TREASURY_BOND", escolhida=True)).status_code == 404


def test_desmarcar_tira_do_app(ana):
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    assert len(gravados(ana)) == 1
    marcar(ana, sim=False)
    assert gravados(ana) == [] and buscar(ana)["conferir"] == []


# ---------- valores ----------

@pytest.mark.parametrize("item, centavos", [
    (inv(bruto=0.1 + 0.2), 30), (inv(bruto=1.005), 101), (inv(bruto="1234.56"), 123456), (inv(bruto=None, net_value=9.99), 999),
    (inv(bruto=None, quantidade=3, closing_price=10.333), 3100), (inv(bruto=0), 0), (inv(bruto=None), None), (inv(bruto="NaN"), None), (inv(bruto=-5), None),
])
def test_valor_em_centavos(item, centavos):
    assert [i["valor"] for i in belvo.separar([item])[A, "TREASURY_BOND"]] == [centavos]


def test_encerrados_outra_moeda_e_repetidos_nao_entram():
    um = inv()
    assert belvo.separar([um, um, inv(nome="Velho", bruto=0, quantidade=0), inv(nome="Fora", moeda="USD")]) == {
        (A, "TREASURY_BOND"): [dict(nome="Tesouro Selic 2029", valor=10010, vencimento="2029-03-01")]}


def test_quantidade_e_cotacao_das_acoes():
    acao = lambda **saldo: inv(tipo="VARIABLE_INCOME", nome="ABCD11", bruto=1050, **saldo)
    detalhe = lambda i: belvo.separar([i])[A, "VARIABLE_INCOME"][0]["detalhe"]
    assert detalhe(acao(quantidade=100.0, closing_price=10.5, purchase_unit_price=9.876, reference_date="2027-03-17T03:00:00Z")) == dict(
        quantidade="100", cotacao=1050, cotacao_em="2027-03-17", pago=988)
    assert detalhe(acao(quantidade="0.50000", closing_price=None, gross_unit_price=2100))["cotacao"] == 210000
    assert detalhe(acao(quantidade=None, purchase_unit_price=0)) == dict(quantidade=None, cotacao=None, cotacao_em=None, pago=None)
    assert "detalhe" not in belvo.separar([inv()])[A, "TREASURY_BOND"][0]


def test_so_o_dinheiro_pede_conferencia(ana, servico):
    """A data da cotação muda todo dia. Com o mesmo valor, o detalhe se atualiza sem perguntar."""
    acao = lambda bruto, dia: inv(tipo="VARIABLE_INCOME", nome="ABCD11", bruto=bruto, quantidade=100, closing_price=bruto / 100, reference_date=dia)
    servico.itens = [acao(1050, "2027-03-16")]
    ligar(ana); marcar(ana, "VARIABLE_INCOME"); buscar(ana); gravar(ana)
    servico.itens = [acao(1050, "2027-03-17")]
    assert buscar(ana)["conferir"] == []
    assert gravados(ana)[0]["itens"][0]["detalhe"]["cotacao_em"] == "2027-03-17"
    servico.itens = [acao(1060, "2027-03-18")]
    assert [(i["antes"], i["total"]) for i in buscar(ana)["conferir"]] == [(105000, 106000)]
    assert gravados(ana)[0]["itens"][0]["detalhe"]["cotacao_em"] == "2027-03-17", "o gravado só muda depois de conferir"
    servico.itens = [acao(1060, "2027-03-19")]
    assert buscar(ana)["conferir"][0]["itens"][0]["detalhe"]["cotacao_em"] == "2027-03-19"


def test_gravado_antes_do_detalhe_continua_funcionando(ana, config, servico):
    servico.itens = [inv(tipo="VARIABLE_INCOME", nome="ABCD11", bruto=1050, quantidade=100, closing_price=10.5)]
    ligar(ana); marcar(ana, "VARIABLE_INCOME"); buscar(ana); gravar(ana)
    sql(config, "UPDATE investimentos SET itens=?", json.dumps([dict(nome="ABCD11", valor=105000, vencimento="2029-03-01")]))
    assert "detalhe" not in gravados(ana)[0]["itens"][0]
    assert buscar(ana)["conferir"] == [] and gravados(ana)[0]["itens"][0]["detalhe"]["quantidade"] == "100"


def test_tipo_desconhecido_vira_outros():
    assert list(belvo.separar([inv(tipo="NOVIDADE")])) == [(A, "OUTROS")]


def test_soma_todas_as_paginas(ana, servico):
    servico.itens = [inv(nome=f"T{n}", bruto=1.11) for n in range(23)]
    servico.maximo = 5  # páginas grandes são recusadas, como no serviço real
    ligar(ana); marcar(ana)
    c = buscar(ana)["conferir"][0]
    assert c["total"] == 23 * 111 and len(c["itens"]) == 23


def test_busca_incompleta_nao_muda_nada(ana, servico):
    servico.itens = [inv(nome=f"T{n}", bruto=1) for n in range(30)]
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    servico.itens = [inv(nome=f"T{n}", bruto=2) for n in range(30)]
    servico.quebrar_na = 10
    d = buscar(ana)
    assert problema(d) == "falha" and d["conferir"] == [] and gravados(ana)[0]["total"] == 3000


# ---------- conferir e gravar ----------

def test_gravar_mostrar_diferenca_e_desfazer(ana, servico):
    ligar(ana); marcar(ana); buscar(ana)
    assert gravados(ana) == []
    assert gravar(ana).status_code == 200
    assert [(i["total"], i["instituicao"]) for i in gravados(ana)] == [(10010, "Corretora Exemplo")] and ver(ana)["conferir"] == []
    assert buscar(ana)["conferir"] == [], "sem mudança, não há o que conferir"
    servico.itens = [inv(bruto=105)]
    novo = buscar(ana)["conferir"][0]
    assert (novo["antes"], novo["total"]) == (10010, 10500) and gravados(ana)[0]["total"] == 10010
    gravar(ana)
    assert gravados(ana)[0]["total"] == 10500
    assert ana.post("/api/investimentos/desfazer", json=dict(ids=[novo["id"]])).status_code == 200
    assert gravados(ana)[0]["total"] == 10010 and ver(ana)["conferir"][0]["total"] == 10500


def test_valor_que_mudou_depois_de_aberto_nao_e_gravado(ana, servico):
    ligar(ana); marcar(ana)
    velho = buscar(ana)["conferir"][0]["id"]
    servico.itens = [inv(bruto=999)]
    buscar(ana)
    assert gravar(ana, velho).status_code == 409 and gravados(ana) == []


def test_investimento_resgatado_aparece_zerado_para_conferir(ana, servico):
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    servico.itens = []
    assert [(i["antes"], i["total"]) for i in buscar(ana)["conferir"]] == [(10010, 0)]


def test_instituicao_vencida_nao_zera(ana, servico):
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    servico.itens, servico.conexoes[0]["status"] = [], "invalid"
    d = buscar(ana)
    assert d["conferir"] == [] and problema(d) == "instituicao" and gravados(ana)[0]["total"] == 10010


def test_nao_entra_no_saldo(ana):
    nova_conta(ana)
    antes = resumo(ana)
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    for campo in ("saldo_total", "saldo_dia_a_dia", "entradas", "gastos"):
        assert resumo(ana)[campo] == antes[campo]


# ---------- patrimônio ----------

def resumo(c):
    return c.get("/api/inicio").json()["resumo"]


def conta_de_investimento(c, saldo=7000, nome="Corretora"):
    r = c.post("/api/contas", json=dict(nome=nome, tipo="investimento", dia_a_dia=False, saldo_inicial=saldo, data_inicial="2027-01-01"))
    assert r.json()["ja_conectada"] is None
    return r.json()["id"]


def somar(c):
    r = resumo(c)
    assert r["patrimonio"] == r["saldo_total"] + (r["investimentos"] or 0) - r["repetido"]
    return r["investimentos"], r["repetido"], r["patrimonio"]


def test_patrimonio_soma_contas_e_investimentos(ana):
    nova_conta(ana, saldo=100000)
    assert somar(ana) == (None, 0, 100000)
    ligar(ana); marcar(ana); buscar(ana)
    assert somar(ana) == (None, 0, 100000), "o que não foi conferido não conta"
    gravar(ana)
    assert somar(ana) == (10010, 0, 110010)


def test_conta_que_ja_esta_ja_conectada_nao_conta_duas_vezes(ana):
    nova_conta(ana, saldo=100000)
    id_ = conta_de_investimento(ana)
    assert somar(ana) == (None, 0, 107000), "sem investimentos do Belvo, a conta manual vale"
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    assert somar(ana) == (10010, 7000, 110010), "sem resposta, fica fora para não contar em dobro"
    assert ana.post(f"/api/contas/{id_}/conectada", json=dict(ja_conectada=False)).json()["ja_conectada"] is False
    assert somar(ana) == (10010, 0, 117010)
    assert ana.post(f"/api/contas/{id_}/conectada", json=dict(ja_conectada=True)).json()["ja_conectada"] is True
    assert somar(ana) == (10010, 7000, 110010)
    ana.delete(f"/api/investimentos/{gravados(ana)[0]['id']}")
    assert somar(ana) == (None, 0, 107000), "sem o Belvo, a conta manual volta a valer"


def test_investimento_zerado_ainda_evita_a_conta_em_dobro(ana, servico):
    conta_de_investimento(ana)
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    servico.itens = []
    buscar(ana); gravar(ana)
    assert somar(ana) == (0, 7000, 0)


def test_so_conta_de_investimento_responde_sobre_o_belvo(app, ana, monkeypatch):
    corrente, id_ = nova_conta(ana), conta_de_investimento(ana)
    assert ana.post(f"/api/contas/{corrente}/conectada", json=dict(ja_conectada=True)).status_code == 422
    bia = entrar(app, monkeypatch, sub="2", email="bia@exemplo.com", name="Bia")
    assert bia.post(f"/api/contas/{id_}/conectada", json=dict(ja_conectada=True)).status_code == 404
    ana.post(f"/api/contas/{id_}/conectada", json=dict(ja_conectada=True))
    dados = dict(nome="Corretora", dia_a_dia=False, saldo_inicial=7000, data_inicial="2027-01-01")
    assert ana.put(f"/api/contas/{id_}", json=dados | dict(tipo="investimento")).json()["ja_conectada"] is True
    assert ana.put(f"/api/contas/{id_}", json=dados | dict(tipo="poupanca")).json()["ja_conectada"] is None


def test_patrimonio_de_um_nao_ve_o_do_outro(app, ana, monkeypatch):
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    bia = entrar(app, monkeypatch, sub="2", email="bia@exemplo.com", name="Bia")
    assert somar(bia) == (None, 0, 0)


def test_exportar_leva_os_investimentos(ana, config, servico):
    import io, zipfile
    servico.itens = [inv(nome="=1+1", bruto=10)]
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    z = zipfile.ZipFile(io.BytesIO(ana.get("/api/exportar").content))
    assert "Corretora Exemplo;Tesouro Direto;'=1+1;10,00;01/03/2029" in z.read("investimentos.csv").decode("utf-8-sig")


# ---------- uma pessoa não alcança a outra ----------

def test_cada_um_so_ve_o_seu(app, ana, servico, monkeypatch):
    ligar(ana); marcar(ana); id_ = buscar(ana)["conferir"][0]["id"]
    bia = entrar(app, monkeypatch, sub="2", email="bia@exemplo.com", name="Bia")
    assert situacao(bia) == "conectar" and ver(bia)["opcoes"] == []
    assert gravar(bia, id_).status_code == 409
    assert bia.put("/api/investimentos/opcoes", json=dict(servico="belvo", conexao=A, tipo="TREASURY_BOND", escolhida=False)).status_code == 404
    gravar(ana)
    assert bia.delete(f"/api/investimentos/{id_}").status_code == 404 and gravados(bia) == [] and len(gravados(ana)) == 1


def test_api_exige_login(app):
    from fastapi.testclient import TestClient
    c = TestClient(app, base_url=URL, headers={"Origin": URL}, follow_redirects=False)
    assert c.get("/api/investimentos").status_code == 401 and c.post("/api/investimentos/buscar").status_code == 401
    assert c.get("/entrar/belvo").headers["location"] == "/"


# ---------- autorização ----------

def test_renovacao_trocada_e_guardada_mesmo_se_a_busca_falhar(ana, servico):
    ligar(ana); marcar(ana)
    servico.quebrar_na = 0
    assert problema(buscar(ana)) == "falha"
    servico.quebrar_na = None
    d = buscar(ana)
    assert problema(d) is None and d["conferir"]


def test_autorizacao_vencida_pede_para_entrar(ana, servico):
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    servico.recusar_token = (400, "invalid_grant")
    d = buscar(ana)
    assert d["conexoes"]["belvo"]["situacao"] == "entrar" and len(gravados(ana)) == 1
    servico.recusar_token = None
    ligar(ana)
    assert situacao(ana) == "conectado" and ver(ana)["opcoes"][0]["escolhida"], "as escolhas continuam"


def test_belvo_fora_do_ar_nao_derruba_a_conexao(ana, servico):
    ligar(ana)
    servico.recusar_token = (503, "x")
    assert buscar(ana)["conexoes"]["belvo"]["situacao"] == "conectado"


def test_chave_do_servidor_trocada_pede_para_entrar(ana, config):
    import dataclasses
    ligar(ana)
    investimentos.rodar(dataclasses.replace(config, chave="z" * 40), 1)
    assert situacao(ana) == "entrar"


def test_desconectar_apaga_a_autorizacao_e_mantem_o_gravado(ana, config):
    ligar(ana); marcar(ana); buscar(ana); gravar(ana)
    assert ana.delete("/api/conexoes/belvo").status_code == 200
    assert situacao(ana) == "conectar" and sql(config, "SELECT * FROM conexoes") == [] and sql(config, "SELECT * FROM opcoes") == []
    id_ = gravados(ana)[0]["id"]
    assert ana.delete(f"/api/investimentos/{id_}").status_code == 200 and gravados(ana) == []


def test_desconectar_no_meio_da_busca(ana, config, servico, monkeypatch):
    ligar(ana); marcar(ana)
    original = belvo._ler_tudo

    def no_meio(*a):
        r = original(*a)
        ana.delete("/api/conexoes/belvo")
        return r
    monkeypatch.setattr(belvo, "_ler_tudo", no_meio)
    buscar(ana)
    assert sql(config, "SELECT * FROM conexoes") == [] and sql(config, "SELECT * FROM investimentos") == []


# ---------- busca diária ----------

def test_busca_uma_vez_por_dia(ana, config, servico, monkeypatch):
    agora = {"v": datetime(2027, 3, 18, 12, tzinfo=timezone.utc)}
    monkeypatch.setattr(datas, "_agora", lambda: agora["v"])
    ligar(ana)
    quantas = lambda: servico.chamadas.count("open_finance_list_investments")
    antes = quantas()
    agora["v"] = datetime(2027, 3, 19, 12, tzinfo=timezone.utc)
    investimentos.diaria(config)
    assert quantas() == antes, "sem nada marcado, não busca"
    marcar(ana)
    investimentos.diaria(config); investimentos.diaria(config)
    assert quantas() == antes + 1
    agora["v"] = datetime(2027, 3, 20, 8, 30, tzinfo=timezone.utc)  # 5h30 em Brasília
    investimentos.diaria(config)
    assert quantas() == antes + 1
    agora["v"] = datetime(2027, 3, 20, 9, 30, tzinfo=timezone.utc)
    servico.quebrar_na = 0
    investimentos.diaria(config); investimentos.diaria(config)
    assert quantas() == antes + 2, "depois de falhar, espera uma hora"
    agora["v"], servico.quebrar_na = datetime(2027, 3, 20, 10, 31, tzinfo=timezone.utc), None
    investimentos.diaria(config)
    assert quantas() == antes + 3 and ver(ana)["conferir"]


def test_registro_nao_leva_segredo_nem_valor(ana, servico, caplog):
    caplog.set_level("DEBUG")
    servico.itens = [inv(nome="Produto secreto", bruto=98765.43)]
    ligar(ana); marcar(ana); buscar(ana)
    servico.quebrar_na = 0
    buscar(ana)
    for segredo in ("Produto secreto", "98765", "renova-", "passe-falso"):
        assert segredo not in caplog.text


# ---------- o Belvo guarda uma cópia: o app precisa pedir a posição nova do banco ----------

ONTEM = "2027-03-17T09:00:00Z"


def envelhecer(servico, *conexoes):
    for c in servico.conexoes:
        if c["connection_id"] in (conexoes or (A, B)):
            c["last_synced_at"] = ONTEM


def test_pede_a_posicao_nova_antes_de_ler(ana, servico):
    ligar(ana)
    marcar(ana)
    envelhecer(servico)
    servico.ao_atualizar = lambda: servico.itens.__setitem__(0, inv(bruto=250))
    d = buscar(ana)
    assert servico.atualizados == [dict(connection_id=A, window="short")]  # só o banco escolhido, no limite maior
    assert [i["total"] for i in d["conferir"]] == [25000]
    assert d["conferir"][0]["quando"][:10] == "2027-03-18"


def test_uma_atualizacao_por_dia_para_nao_gastar_o_limite(ana, servico, relogio):
    ligar(ana)
    marcar(ana)
    buscar(ana)
    assert servico.atualizados == []  # a cópia já é de hoje
    envelhecer(servico)
    servico.resposta = dict(status="failed", reason="x")
    buscar(ana)
    buscar(ana)
    assert len(servico.atualizados) == 1  # falhou: não insiste no mesmo dia


@pytest.mark.parametrize("resposta", [dict(status="partial"), dict(status="failed"), dict(status="unavailable"), dict(status="skipped", retry_after=9), dict(status="mfa_required"),
                                      httpx.ReadTimeout("demorou")])
def test_sem_posicao_nova_vale_a_copia(ana, servico, resposta):
    ligar(ana)
    marcar(ana)
    envelhecer(servico)
    servico.resposta = resposta
    d = buscar(ana)
    assert [i["total"] for i in d["conferir"]] == [10010]
    assert problema(d) is None


def test_autorizacao_nova_depois_de_esperar_o_banco(ana, servico):
    """A autorização dura 10 minutos, e o banco pode demorar mais que isso."""
    ligar(ana)
    marcar(ana)
    antes = len(servico.tokens)
    envelhecer(servico)
    buscar(ana)
    assert len(servico.tokens) - antes == 2
    buscar(ana)
    assert situacao(ana) == "conectado"


def test_mostra_de_que_dia_e_a_posicao(ana, servico):
    ligar(ana)
    servico.itens = [inv(reference_date="2027-03-01T12:00:00Z"), inv(nome="Tesouro IPCA", reference_date="2027-03-17T12:00:00Z")]
    marcar(ana)
    d = buscar(ana)
    assert d["conferir"][0]["posicao"] == "2027-03-01"  # a mais antiga do grupo
    gravar(ana)
    assert gravados(ana)[0]["posicao"] == "2027-03-01"
    servico.itens = [inv(), inv(nome="Tesouro IPCA")]
    assert buscar(ana)["conferir"] == []  # mudar só a data não pede conferência
    assert gravados(ana)[0]["posicao"] is None
