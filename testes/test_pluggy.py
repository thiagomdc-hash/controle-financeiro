import json
from datetime import datetime, timezone

import httpx
import pytest

from app import conexao, datas, investimentos, pluggy
from app.main import criar_app
from testes.test_api import entrar, nova_conta
from testes.test_belvo import A, B, Falso, buscar, config, gravados, gravar, inv, ligar as ligar_belvo, marcar, problema, situacao, somar, sql, ver  # noqa: F401

P, Q, R = ("%08d-0000-4000-8000-000000000000" % n for n in (1, 2, 3))
SEGREDO = "pluggy_sk_segredo-de-teste"


def aplicacao(item=P, nome="CDB 100% do CDI", bruto=200.2, tipo="FIXED_INCOME", subtipo="CDB", **resto):
    return dict(id=f"{item}{nome}", itemId=item, name=nome, type=tipo, subtype=subtipo, currencyCode="BRL", amount=bruto, balance=bruto and bruto - 1, quantity=1, value=None,
                dueDate="2028-06-15T00:00:00.000Z", status="ACTIVE") | resto


def banco_(nome, status="UPDATED", **resto):
    return dict(connector=dict(id=1, name=nome), status=status, executionStatus="SUCCESS", lastUpdatedAt="2027-03-18T08:00:00.000Z") | resto


class FalsoPluggy:
    """O Pluggy de mentira, como na documentação dele."""

    def __init__(self):
        self.bancos = {P: banco_("Banco Novo")}
        self.itens, self.pedidos, self.segredo, self.pagina = [aplicacao()], [], SEGREDO, 2
        self.recusa = self.quebrar = self.quebrar_compras = None
        self.compras = {}

    def __call__(self, pedido):
        caminho = pedido.url.path
        self.pedidos.append((pedido.method, caminho))
        if self.quebrar == caminho.split("/")[1]:
            return httpx.Response(500)
        if caminho == "/auth":
            d = json.loads(pedido.content)
            if self.recusa or d["clientSecret"] != self.segredo:
                return httpx.Response(401, json=dict(codeDescription=self.recusa or "CLIENT_KEYS_UNAUTHORIZED"))
            return httpx.Response(200, json=dict(apiKey="chave-de-duas-horas"))
        assert pedido.headers["x-api-key"] == "chave-de-duas-horas"
        if caminho.startswith("/items/"):
            i = caminho.removeprefix("/items/")
            return httpx.Response(200, json=self.bancos[i] | dict(id=i)) if i in self.bancos else httpx.Response(404, json=dict(codeDescription="ITEM_NOT_FOUND"))
        q = pedido.url.params
        if caminho.endswith("/transactions"):
            if self.quebrar_compras:
                return httpx.Response(self.quebrar_compras)
            meus = self.compras.get(caminho.removeprefix("/v2/investments/").removesuffix("/transactions"), [])
        else:
            assert caminho == "/v2/investments"
            meus = [i for i in self.itens if i["itemId"] == q["itemId"]]
        de = int(q.get("after", 0))
        proxima = f"?after={de + self.pagina}" if de + self.pagina < len(meus) else None
        return httpx.Response(200, json=dict(results=meus[de:de + self.pagina], next=proxima))


@pytest.fixture
def servico():
    return Falso()


@pytest.fixture
def falso(monkeypatch, servico):
    f = FalsoPluggy()
    monkeypatch.setattr(conexao, "http", lambda: httpx.Client(transport=httpx.MockTransport(lambda p: f(p) if p.url.host == "api.pluggy.ai" else servico(p))))
    monkeypatch.setattr(investimentos, "iniciar", investimentos.rodar)
    return f


@pytest.fixture
def app(config, falso):
    return criar_app(config)


@pytest.fixture
def ana(app, monkeypatch):
    return entrar(app, monkeypatch)


def ligar(c, *itens, segredo=SEGREDO, cliente="cliente-de-teste"):
    return c.post("/api/conexoes/pluggy", json=dict(client_id=cliente, segredo=segredo, itens=list(itens or [P])))


def marcar_p(c, tipo="FIXED_INCOME_BANKING", conexao=P, sim=True):
    return marcar(c, tipo, conexao, sim, "pluggy")


def mesmo(c, fonte, belvo=A, pluggy=P):
    r = c.put("/api/investimentos/mesmo-banco", json=dict(belvo=belvo, pluggy=pluggy, fonte=fonte))
    assert r.status_code == 200, r.text
    return r.json()


def nos_dois(ana, falso, nome="Corretora Exemplo S.A."):
    """O mesmo banco no Belvo e no Pluggy, com o mesmo dinheiro."""
    falso.bancos, falso.itens = {P: banco_(nome)}, [aplicacao(nome="Tesouro Selic 2029", subtipo="TREASURY", bruto=100.1)]
    ligar_belvo(ana); marcar(ana); buscar(ana); gravar(ana)
    assert ligar(ana).status_code == 200


# ---------- conectar ----------

def test_conectar_guarda_tudo_cifrado(ana, config, falso):
    assert situacao(ana, "pluggy") == "conectar"
    r = ligar(ana)
    assert r.status_code == 200 and r.json()["conexoes"]["pluggy"]["situacao"] == "conectado"
    assert SEGREDO not in r.text and SEGREDO not in json.dumps(ver(ana))
    for arquivo in config.pasta.glob("app.db*"):
        for segredo in (SEGREDO.encode(), b"chave-de-duas-horas", b"cliente-de-teste"):
            assert segredo not in arquivo.read_bytes()
    assert {m for m, _ in falso.pedidos if _ != "/auth"} == {"GET"}
    assert {c.split("/")[1] for _, c in falso.pedidos} == {"auth", "items", "v2"}


def test_codigos_errados_nao_sao_guardados(ana, config, falso):
    r = ligar(ana, segredo="outro")
    assert r.status_code == 422 and "Client Secret" in r.json()["erro"]
    falso.recusa = "CLIENT_SECRET_EXPIRED"
    assert "venceu" in ligar(ana).json()["erro"]
    falso.recusa = None
    assert "2º" in ligar(ana, P, Q).json()["erro"]
    assert ligar(ana, "../auth").status_code == 422
    falso.quebrar = "auth"
    assert ligar(ana).status_code == 502
    assert sql(config, "SELECT * FROM conexoes") == [] and situacao(ana, "pluggy") == "conectar"


def test_incluir_banco_sem_colar_o_segredo_de_novo(ana, falso):
    ligar(ana)
    falso.bancos[Q] = banco_("Banco Dois")
    r = ligar(ana, P, Q, segredo="").json()["conexoes"]["pluggy"]
    assert r["itens"] == [P, Q] and r["client_id"] == "cliente-de-teste"
    assert ligar(ana, P, segredo="", cliente="outro-cliente").status_code == 422, "outro acesso exige o segredo dele"


def test_primeira_vez_exige_o_segredo(ana):
    assert ligar(ana, segredo="").status_code == 422


def test_aviso_do_prazo_de_180_dias(ana, monkeypatch):
    agora = {"v": datetime(2027, 1, 1, 15, tzinfo=timezone.utc)}
    monkeypatch.setattr(datas, "_agora", lambda: agora["v"])
    monkeypatch.setattr(datas, "hoje", lambda: agora["v"].date())
    ligar(ana)
    ver_p = lambda: ver(ana)["conexoes"]["pluggy"]
    assert (ver_p()["trocar_ate"], ver_p()["vencendo"]) == ("2027-06-30", False)
    agora["v"] = datetime(2027, 6, 15, 15, tzinfo=timezone.utc)
    ana.post("/api/conexoes/pluggy", json=dict(client_id="cliente-de-teste", segredo=SEGREDO, itens=[P]))
    assert (ver_p()["trocar_ate"], ver_p()["vencendo"]) == ("2027-06-30", True), "colar o mesmo segredo não renova o prazo"


# ---------- valores ----------

@pytest.mark.parametrize("campos, centavos", [
    (dict(bruto=0.1 + 0.2), 30), (dict(bruto=1.005), 101), (dict(bruto=None, balance=9.99), 999), (dict(bruto=0, balance=9.99), 999),
    (dict(bruto=None, balance=None, quantity=3, value=10.333), 3100), (dict(bruto=None, balance=None), None), (dict(bruto=-5, balance=None), None),
])
def test_valor_em_centavos(campos, centavos):
    assert [i["valor"] for i in pluggy.separar([aplicacao(**campos)])[P, "FIXED_INCOME_BANKING"]] == [centavos]


def test_encerrados_outra_moeda_e_repetidos_nao_entram():
    um = aplicacao()
    assert pluggy.separar([um, um, aplicacao(nome="a", status="TOTAL_WITHDRAWAL"), aplicacao(nome="b", currencyCode="USD"), aplicacao(nome="c", bruto=0, balance=0, quantity=0)]) == {
        (P, "FIXED_INCOME_BANKING"): [dict(nome="CDB 100% do CDI", valor=20020, vencimento="2028-06-15")]}


@pytest.mark.parametrize("tipo, subtipo, nome, esperado", [
    ("FIXED_INCOME", "TREASURY", "x", "TREASURY_BOND"), ("FIXED_INCOME", None, "Tesouro IPCA+", "TREASURY_BOND"), ("FIXED_INCOME", None, "LCA Banco", "FIXED_INCOME_BANKING"),
    ("FIXED_INCOME", "CRA", "x", "FIXED_INCOME_CREDIT"), ("FIXED_INCOME", None, "x", "OUTROS"), ("EQUITY", "STOCK", "x", "VARIABLE_INCOME"), ("ETF", None, "x", "VARIABLE_INCOME"),
    ("EQUITY", "REAL_ESTATE_FUND", "x", "VARIABLE_INCOME"), ("MUTUAL_FUND", None, "x", "INVESTMENT_FUND"), ("SECURITY", "RETIREMENT", "x", "PREVIDENCIA"), ("COE", None, "x", "COE"), ("NOVO", None, "x", "OUTROS"),
])
def test_tipos(tipo, subtipo, nome, esperado):
    assert list(pluggy.separar([aplicacao(tipo=tipo, subtipo=subtipo, nome=nome)])) == [(P, esperado)]


def test_escolher_buscar_todas_as_paginas_e_gravar(ana, config, falso):
    falso.itens = [aplicacao(nome=f"CDB {n}", bruto=1.11) for n in range(7)] + [aplicacao(nome="Segredinho", tipo="EQUITY", subtipo="STOCK")]
    ligar(ana)
    assert [o["escolhida"] for o in ver(ana)["opcoes"]] == [False, False] and sql(config, "SELECT * FROM investimentos") == []
    marcar_p(ana)
    c = buscar(ana)["conferir"]
    assert [(i["servico"], i["instituicao"], i["total"], len(i["itens"])) for i in c] == [("pluggy", "Banco Novo", 777, 7)]
    gravar(ana)
    assert somar(ana) == (777, 0, 777)


def test_nome_do_banco_quando_o_conector_e_generico(ana, falso):
    falso.bancos[P] = banco_("MeuPluggy")
    falso.itens = [aplicacao(institution=dict(name="BANCO REAL S.A.", number="1"))]
    ligar(ana)
    assert ver(ana)["opcoes"][0]["instituicao"] == "BANCO REAL S.A."


# ---------- compras de ações e fundos imobiliários ----------

def acao(nome="ABCD11", quantidade=100, cota=10.5, **resto):
    return aplicacao(nome=nome, bruto=quantidade * cota, tipo="EQUITY", subtipo="STOCK", quantity=quantidade, value=cota, date="2027-03-17T03:00:00.000Z", dueDate=None) | resto


def compra(dia, quantidade, preco, tipo="BUY", **resto):
    return dict(id=f"{dia}{quantidade}{tipo}", date=f"{dia}T03:00:00.000Z", tradeDate=None, type=tipo, quantity=quantidade, value=preco, amount=quantidade and preco and quantidade * preco) | resto


def com_compras(c, falso, *compras, **campos):
    """Liga, escolhe, busca e devolve o detalhe do investimento."""
    falso.itens = [acao(**campos)]
    falso.compras = {falso.itens[0]["id"]: list(compras)}
    ligar(c); marcar_p(c, "VARIABLE_INCOME")
    return buscar(c)["conferir"][0]["itens"][0]["detalhe"]


def test_compras_e_preco_medio(ana, falso):
    d = com_compras(ana, falso, compra("2026-08-05", 40, 10.2), compra("2026-03-12", 60, 10))
    assert (d["quantidade"], d["cotacao"], d["cotacao_em"]) == ("100", 1050, "2027-03-17")
    assert d["compras"] == [dict(data="2026-03-12", venda=False, quantidade="60", preco=1000, total=60000), dict(data="2026-08-05", venda=False, quantidade="40", preco=1020, total=40800)]
    assert (d["soma"], d["medio"]) == ("100", 1008)


def test_todas_as_paginas_das_compras(ana, falso):
    d = com_compras(ana, falso, *(compra(f"2026-{m:02}-10", 10, 10) for m in range(1, 11)))
    assert len(d["compras"]) == 10 and d["medio"] == 1000


@pytest.mark.parametrize("lista, quantidade, medio", [
    ([("2026-02-03", 100, 20), ("2026-05-19", 50, 23), ("2026-10-07", 30, 24.1, "SELL")], 120, 2100),     # venda não muda o preço médio
    ([("2026-02-03", 100, 20), ("2026-05-19", -100, 23, "SELL"), ("2026-10-07", 10, 30)], 10, 3000),      # vendeu tudo: recomeça. Venda com sinal também vale
    ([("2026-02-03", 10, 20, "SELL"), ("2026-02-03", 30, 10)], 20, 1000),                                 # no mesmo dia, a compra vem antes
    ([("2026-02-03", 0.1, 10), ("2026-02-04", 0.2, 10)], 0.3, 1000),                                      # frações sem erro de arredondamento
    ([("2026-02-03", 3, 10.333)], 3, 1033),
    ([("2026-09-14", 30, 95.5)], 80, None),                                                               # falta compra
    ([("2026-02-03", 10, 20, "SELL"), ("2026-05-19", 30, 23)], 20, None),                                 # vendeu antes de comprar: falta o começo
    ([("2026-02-03", 100, 20), ("2026-05-19", 5, 1, "INTEREST"), ("2026-05-20", 5, 1, "TAX")], 100, 2000),  # rendimento e imposto não são compra
    ([("2026-02-03", 100, 20), ("2026-05-19", 20, None)], 120, None),                                     # compra sem preço não conta
])
def test_preco_medio_so_com_historico_completo(ana, falso, lista, quantidade, medio):
    assert com_compras(ana, falso, *(compra(*l) for l in lista), quantidade=quantidade)["medio"] == medio


def test_preco_vem_do_total_da_compra(ana, falso):
    """Em lote, o preço informado pode ser o de várias unidades. O total é o que foi pago."""
    d = com_compras(ana, falso, compra("2026-02-03", 100, 1000, amount=1000, priceFactor=100))
    assert (d["compras"][0]["preco"], d["compras"][0]["total"], d["medio"]) == (1000, 100000, 1000)


def test_banco_que_nao_envia_compras(ana, falso):
    d = com_compras(ana, falso)
    assert (d["compras"], d["medio"], d["quantidade"]) == ([], None, "100")


def test_compras_so_do_que_foi_marcado(ana, falso):
    falso.itens = [acao(), aplicacao()]
    ligar(ana); marcar_p(ana)
    d = buscar(ana)
    assert "detalhe" not in d["conferir"][0]["itens"][0]
    assert not [c for _, c in falso.pedidos if c.endswith("/transactions")], "ações não marcadas: nada de pedir as compras"
    marcar_p(ana, "VARIABLE_INCOME"); buscar(ana)
    assert len({c for _, c in falso.pedidos if c.endswith("/transactions")}) == 1, "do CDB marcado também não"


def test_falha_nas_compras_nao_perde_o_valor_nem_o_que_ja_havia(ana, falso):
    com_compras(ana, falso, compra("2026-03-12", 100, 10)); gravar(ana)
    falso.quebrar_compras = 429
    falso.itens = [acao(cota=11), acao("EFGH4")]
    falso.pedidos.clear()
    d = buscar(ana)
    assert problema(d, "pluggy") is None and d["conferir"][0]["total"] == 215000 and d["conferir"][0]["antes"] == 105000
    detalhes = {i["nome"]: i["detalhe"] for i in d["conferir"][0]["itens"]}
    assert detalhes["ABCD11"]["medio"] == 1000 and detalhes["EFGH4"]["compras"] is None and detalhes["EFGH4"]["medio"] is None
    assert len([c for _, c in falso.pedidos if c.endswith("/transactions")]) == 1, "depois da primeira falha, espera a próxima busca"


def test_compra_nova_aparece_sem_conferir_quando_o_valor_nao_muda(ana, falso):
    com_compras(ana, falso, compra("2026-03-12", 60, 10)); gravar(ana)
    assert gravados(ana)[0]["itens"][0]["detalhe"]["medio"] is None
    falso.compras[falso.itens[0]["id"]].append(compra("2026-08-05", 40, 10.2))
    assert buscar(ana)["conferir"] == [] and gravados(ana)[0]["itens"][0]["detalhe"]["medio"] == 1008


# ---------- quando algo falha ----------

@pytest.mark.parametrize("mudanca, esperado", [
    (dict(status="LOGIN_ERROR"), "instituicao"), (dict(status="OUTDATED"), "instituicao"), (dict(status="UPDATING"), None),
    (dict(executionStatus="PARTIAL_SUCCESS", statusDetail=dict(investments=dict(isUpdated=False))), "instituicao"),
])
def test_banco_com_problema_nao_zera(ana, falso, mudanca, esperado):
    ligar(ana); marcar_p(ana); buscar(ana); gravar(ana)
    falso.bancos[P] |= mudanca
    falso.itens = []
    d = buscar(ana)
    assert d["conferir"] == [] and problema(d, "pluggy") == esperado and gravados(ana)[0]["total"] == 20020


def test_banco_atualizando_e_tentado_de_novo_no_mesmo_dia(ana, config, falso, monkeypatch):
    agora = {"v": datetime(2027, 3, 18, 10, tzinfo=timezone.utc)}
    monkeypatch.setattr(datas, "_agora", lambda: agora["v"])
    ligar(ana); marcar_p(ana)
    agora["v"] = datetime(2027, 3, 19, 10, tzinfo=timezone.utc)
    falso.bancos[P]["status"] = "UPDATING"
    investimentos.diaria(config)
    assert ver(ana)["conferir"] == []
    falso.bancos[P]["status"], agora["v"] = "UPDATED", datetime(2027, 3, 19, 11, 1, tzinfo=timezone.utc)
    investimentos.diaria(config)
    assert len(ver(ana)["conferir"]) == 1


def test_busca_incompleta_nao_muda_nada(ana, falso):
    ligar(ana); marcar_p(ana); buscar(ana); gravar(ana)
    falso.itens, falso.quebrar = [aplicacao(bruto=5)], "v2"
    d = buscar(ana)
    assert problema(d, "pluggy") == "falha" and d["conferir"] == [] and situacao(ana, "pluggy") == "conectado"


def test_segredo_vencido_pede_outro_e_guarda_as_escolhas(ana, falso):
    ligar(ana); marcar_p(ana); buscar(ana); gravar(ana)
    falso.recusa = "CLIENT_SECRET_EXPIRED"
    assert buscar(ana)["conexoes"]["pluggy"]["situacao"] == "entrar" and gravados(ana)
    assert ver(ana)["conexoes"]["pluggy"]["itens"] == [P], "só o segredo precisa ser colado de novo"
    falso.recusa, falso.segredo = None, "novo"
    assert ligar(ana, segredo="").status_code == 422
    assert ligar(ana, segredo="novo").status_code == 200 and ver(ana)["opcoes"][0]["escolhida"]


def test_um_servico_fora_do_ar_nao_atrapalha_o_outro(ana, falso):
    ligar_belvo(ana); marcar(ana); ligar(ana); marcar_p(ana)
    falso.quebrar = "auth"
    d = buscar(ana)
    assert [i["servico"] for i in d["conferir"]] == ["belvo"] and problema(d) is None and problema(d, "pluggy") == "falha"


def test_banco_conectado_de_novo_com_outro_codigo_herda_tudo(ana, falso):
    ligar(ana); marcar_p(ana); buscar(ana); gravar(ana)
    falso.bancos, falso.itens = {Q: banco_("Banco Novo")}, [aplicacao(Q, bruto=300)]
    ligar(ana, Q)
    d = ver(ana)
    assert [(o["conexao"], o["escolhida"]) for o in d["opcoes"]] == [(Q, True)] and [(i["antes"], i["total"]) for i in d["conferir"]] == [(20020, 30000)]
    gravar(ana)
    assert somar(ana) == (30000, 0, 30000), "o mesmo dinheiro não aparece duas vezes"


def test_desconectar_um_mantem_o_outro(ana, config, falso):
    ligar_belvo(ana); marcar(ana); ligar(ana); marcar_p(ana); buscar(ana); gravar(ana)
    assert ana.delete("/api/conexoes/pluggy").status_code == 200
    assert situacao(ana) == "conectado" and situacao(ana, "pluggy") == "conectar" and len(gravados(ana)) == 2
    assert sql(config, "SELECT servico FROM conexoes") == [("belvo",)] and {o["servico"] for o in ver(ana)["opcoes"]} == {"belvo"}
    assert ana.delete("/api/conexoes/outro").status_code == 422


# ---------- o mesmo banco nos dois ----------

@pytest.mark.parametrize("um, outro, igual", [
    ("Itaú - Pessoa Física", "ITAU UNIBANCO S.A.", True), ("Banco C6\xa0- Pessoa Física", "C6 Bank", True), ("Mercado Pago", "Mercado Pago", True), ("BTG Investimentos - Pessoa Fisica", "BTG Pactual", True),
    ("Mercado Pago", "Mercado Bitcoin", False), ("Itaú", "Inter", False), ("Banco", "Banco Inter", False), ("Banco do Brasil", "Banco Bradesco", False),
])
def test_reconhecer_o_mesmo_banco(um, outro, igual):
    assert bool(investimentos.casar({("belvo", "b"): um, ("pluggy", "p"): outro}, {})) is igual


def test_nome_exato_ganha_do_parecido():
    nomes = {("belvo", "b1"): "Banco Exemplo", ("belvo", "b2"): "Corretora Exemplo", ("pluggy", "p1"): "Banco Exemplo"}
    assert investimentos.casar(nomes, {}) == [("b1", "p1")]


def test_banco_repetido_so_entra_depois_da_resposta(ana, falso):
    nos_dois(ana, falso)
    d = ver(ana)
    assert d["pares"] == [dict(belvo=A, pluggy=P, fonte=None)]
    assert ana.put("/api/investimentos/opcoes", json=dict(servico="pluggy", conexao=P, tipo="TREASURY_BOND", escolhida=True)).status_code == 409
    assert somar(ana) == (10010, 0, 10010)
    mesmo(ana, "belvo")
    assert ana.put("/api/investimentos/opcoes", json=dict(servico="pluggy", conexao=P, tipo="TREASURY_BOND", escolhida=True)).status_code == 409
    assert somar(ana) == (10010, 0, 10010)


def test_trocar_a_fonte_nunca_soma_as_duas(ana, falso):
    nos_dois(ana, falso)
    d = mesmo(ana, "pluggy")
    assert gravados(ana) == [] and [(o["servico"], o["escolhida"]) for o in d["opcoes"]] == [("belvo", False), ("pluggy", True)], "a escolha passa para o outro"
    assert [i["servico"] for i in ver(ana)["conferir"]] == ["pluggy"]
    gravar(ana)
    assert somar(ana) == (10010, 0, 10010)
    mesmo(ana, "belvo"); gravar(ana)
    assert somar(ana) == (10010, 0, 10010) and gravados(ana)[0]["servico"] == "belvo"


def test_bancos_diferentes_somam(ana, falso):
    nos_dois(ana, falso)
    assert mesmo(ana, "nenhum")["pares"] == []
    marcar_p(ana, "TREASURY_BOND"); buscar(ana); gravar(ana)
    assert somar(ana) == (20020, 0, 20020)


def test_indicar_o_mesmo_banco_a_mao(ana, falso):
    nos_dois(ana, falso, "Nome Irreconhecível")
    falso.itens = [aplicacao(nome="Outro título", subtipo="TREASURY", bruto=300)]
    assert ver(ana)["pares"] == []
    marcar_p(ana, "TREASURY_BOND"); buscar(ana); gravar(ana)
    assert somar(ana)[0] == 40010
    assert mesmo(ana, "belvo")["pares"] == [dict(belvo=A, pluggy=P, fonte="belvo")]
    assert somar(ana) == (10010, 0, 10010)


def carteira(fator=1.0, nomes="abc"):
    return [dict(nome=f"CDB {n}", valor=round(10000 * (i + 1) * fator), vencimento=f"203{i}-01-10") for i, n in enumerate(nomes)]


@pytest.mark.parametrize("um, outro, igual", [
    (carteira(), carteira(1.008, "xyz"), True),                        # mesmo vencimento, valor de outro dia, nomes escritos de outro jeito
    (carteira(), carteira(1.3, "xyz"), False),                         # vencimentos iguais por acaso, valores bem diferentes
    (carteira(), [i | dict(vencimento="2040-01-01") for i in carteira(1, "xyz")], False),
    ([dict(nome="PETR4", valor=10000, vencimento=None)], [dict(nome="petr4", valor=10300, vencimento=None)], True),
    ([dict(nome="PETR4", valor=10000, vencimento=None)], [dict(nome="VALE3", valor=10000, vencimento=None)], False),
    (carteira(nomes="abcdefgh"), carteira(nomes="a") + [dict(nome="x", valor=7, vencimento=None)] * 3, False),   # um só, por acaso, em quatro
    (carteira(), [], False), ([dict(nome="a", valor=None, vencimento="2030-01-10")], [dict(nome="a", valor=None, vencimento="2030-01-10")], False),
])
def test_reconhecer_os_mesmos_investimentos(um, outro, igual):
    nomes = {("belvo", "b"): "Banco Real", ("pluggy", "p"): "MeuPluggy"}
    assert bool(investimentos.casar(nomes, {}, {("belvo", "b"): um, ("pluggy", "p"): outro})) is igual


def test_mesmos_investimentos_apontam_o_banco_certo():
    nomes = {("belvo", "b1"): "Banco Um", ("belvo", "b2"): "Banco Dois", ("pluggy", "p1"): "MeuPluggy", ("pluggy", "p2"): "MeuPluggy"}
    itens = {("belvo", "b1"): carteira(), ("belvo", "b2"): carteira(5), ("pluggy", "p1"): carteira(5), ("pluggy", "p2"): carteira()}
    assert investimentos.casar(nomes, {}, itens) == [("b1", "p2"), ("b2", "p1")]
    assert investimentos.casar(nomes, {("b1", "p2"): "nenhum", ("b2", "p1"): "belvo"}, itens) == []


def test_banco_sem_nome_com_os_mesmos_investimentos_nao_soma_em_dobro(ana, falso):
    """Aconteceu com o Pluggy real: o banco veio só como MeuPluggy."""
    nos_dois(ana, falso, "MeuPluggy")
    assert ver(ana)["pares"] == []
    marcar_p(ana, "TREASURY_BOND")
    d = buscar(ana)
    assert d["pares"] == [dict(belvo=A, pluggy=P, fonte=None)] and [i["servico"] for i in d["conferir"]] == ["pluggy"]
    r = gravar(ana)
    assert r.status_code == 409 and somar(ana) == (10010, 0, 10010)
    mesmo(ana, "pluggy"); gravar(ana)
    assert somar(ana) == (10010, 0, 10010) and gravados(ana)[0]["servico"] == "pluggy"


def test_repetidos_ainda_por_conferir_tambem_sao_barrados(ana, falso):
    falso.bancos, falso.itens = {P: banco_("MeuPluggy")}, [aplicacao(nome="Tesouro Selic 2029", subtipo="TREASURY", bruto=100.1)]
    ligar_belvo(ana); marcar(ana); ligar(ana); marcar_p(ana, "TREASURY_BOND"); buscar(ana)
    assert gravar(ana).status_code == 409 and gravados(ana) == []
    mesmo(ana, "nenhum")
    assert gravar(ana).status_code == 200 and somar(ana) == (20020, 0, 20020)


def test_dois_bancos_sem_nome_nao_se_misturam(ana, falso):
    """Tirar um MeuPluggy e pôr outro não pode passar as escolhas de um banco para o outro."""
    falso.bancos[P] = banco_("MeuPluggy")
    ligar(ana); marcar_p(ana); buscar(ana); gravar(ana)
    falso.bancos, falso.itens = {Q: banco_("MeuPluggy")}, [aplicacao(Q, nome="CDB de outro banco", bruto=900, dueDate="2031-01-01")]
    ligar(ana, Q)
    assert {(o["conexao"], o["escolhida"]) for o in ver(ana)["opcoes"]} == {(P, True), (Q, False)}
    falso.bancos, falso.itens = {R: banco_("MeuPluggy")}, [aplicacao(R, bruto=201)]
    ligar(ana, R)
    assert (R, True) in {(o["conexao"], o["escolhida"]) for o in ver(ana)["opcoes"]}, "com os mesmos investimentos, é o mesmo banco"


def test_valor_de_servico_desconectado_ainda_evita_contar_em_dobro(ana, falso):
    nos_dois(ana, falso)
    ana.delete("/api/conexoes/belvo")
    assert len(ver(ana)["pares"]) == 1 and gravados(ana)
    mesmo(ana, "pluggy"); gravar(ana)
    assert somar(ana) == (10010, 0, 10010)


def test_uma_pessoa_nao_alcanca_a_outra(app, ana, falso, monkeypatch):
    nos_dois(ana, falso)
    bia = entrar(app, monkeypatch, sub="2", email="bia@exemplo.com", name="Bia")
    assert ver(bia)["conexoes"]["pluggy"] == dict(situacao="conectar", buscando=False, buscado=None, problema=None, client_id="", itens=[], trocar_ate=None, vencendo=False)
    assert bia.put("/api/investimentos/mesmo-banco", json=dict(belvo=A, pluggy=P, fonte="pluggy")).status_code == 404
    bia.delete("/api/conexoes/pluggy")
    assert situacao(ana, "pluggy") == "conectado" and len(gravados(ana)) == 1


def test_registro_nao_leva_segredo_nem_valor(ana, falso, caplog):
    falso.itens = [aplicacao(nome="Produto secreto", bruto=98765.43)]
    ligar(ana); marcar_p(ana); buscar(ana)
    falso.quebrar = "v2"
    buscar(ana)
    for segredo in ("Produto secreto", "98765", SEGREDO, "chave-de-duas-horas", P):
        assert segredo not in "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx") or r.levelno >= 30)
    import logging
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
