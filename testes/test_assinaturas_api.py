"""Assinaturas pela internet: as rotas, quem pode e o que volta para a tela."""
from testes.test_api import ana, app, bia, config, nova_conta  # noqa: F401


def cartao(c):
    r = c.post("/api/cartoes", json=dict(nome="Roxo", vence=10, melhor=3, conta_id=nova_conta(c)))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def nova(cartao_id, **mudar):
    return dict(cartao_id=cartao_id, valor=3990, data="2027-03-20", repete="mes", fim=None, descricao="Filmes", categoria_id=None, pedido="assina-0001") | mudar


def na_tela(c):
    return c.get("/api/inicio").json()["assinaturas"]


def test_vai_e_volta(ana):
    c = cartao(ana)
    s = ana.post("/api/assinaturas", json=nova(c)).json()
    assert ana.post("/api/assinaturas", json=nova(c)).json()["id"] == s["id"] and len(na_tela(ana)) == 1
    assert s["proxima"]["data"] == "2027-03-20"
    r = ana.put(f"/api/assinaturas/{s['id']}", json=dict(valor=4490, vale="todas", cobranca="2027-04", fim=None, descricao="Filmes", categoria_id=None))
    assert r.status_code == 200 and r.json()["valor"] == 4490
    assert ana.post(f"/api/assinaturas/{s['id']}/encerrar", json=dict(cobranca="2027-03")).json()["proxima"] is None
    assert ana.post(f"/api/assinaturas/{s['id']}/reabrir", json=dict(fim=None)).json()["proxima"]["data"] == "2027-03-20"
    compras = [l for l in ana.get("/api/lancamentos").json()["itens"] if l["compra_id"]]
    assert compras and all(l["assinatura_id"] == s["id"] and l["cobranca"] == l["data_da_compra"][:7] for l in compras)
    assert ana.delete(f"/api/assinaturas/{s['id']}").status_code == 200 and na_tela(ana) == []


def test_a_de_uma_pessoa_nao_aparece_nem_muda_na_outra(ana, bia):
    c = cartao(ana)
    s = ana.post("/api/assinaturas", json=nova(c)).json()["id"]
    assert na_tela(bia) == []
    for m, caminho, d in (("POST", "", nova(c)), ("PUT", f"/{s}", dict(valor=1, vale="todas", cobranca="2027-04", fim=None)), ("DELETE", f"/{s}", None),
                          ("POST", f"/{s}/encerrar", dict(cobranca="2027-04")), ("POST", f"/{s}/reabrir", dict(fim=None))):
        assert bia.request(m, "/api/assinaturas" + caminho, json=d).status_code == 404, (m, caminho)
    assert na_tela(ana)[0]["valor"] == 3990


def test_dados_errados(ana):
    c = cartao(ana)
    for mudar in (dict(valor=0), dict(valor=-5), dict(valor=10.5), dict(data="2027-02-31"), dict(data="x"), dict(repete="semana"), dict(fim="2027-13"), dict(fim="2027-01")):
        assert ana.post("/api/assinaturas", json=nova(c, **mudar)).status_code in (400, 409, 422), mudar
    assert na_tela(ana) == []
