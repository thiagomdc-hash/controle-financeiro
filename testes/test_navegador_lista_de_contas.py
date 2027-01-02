"""A lista de contas em colunas: cada dado no seu lugar, e as ações só na conta tocada."""
import re

import httpx
import pytest
from playwright.sync_api import expect

from testes.test_navegador import foto, pagina, servidor  # noqa: F401

pytestmark = pytest.mark.navegador


@pytest.fixture
def contas(pagina, servidor):
    with httpx.Client(base_url=servidor, cookies={x["name"]: x["value"] for x in pagina.context.cookies()}, headers={"Origin": servidor}) as s:
        for banco, dono, ag, num, tipos in (("60701190", "Ana", "0001", "12345-6", [("corrente", 120050)]), ("60701190", "Bruno", "", "", [("corrente", 84000)]), ("18236120", "Bruno", "0001", "55443-2", [("corrente", -5600), ("poupanca", 150000)])):
            r = s.post("/api/cadastros", json=dict(nome="", instituicao=banco, apelido="", titular=dono, agencia=ag, numero=num, sem_dados=False, data_inicial="2026-12-01", tipos=[dict(tipo=t, saldo=v) for t, v in tipos]))
            assert r.status_code == 200, r.text
    pagina.goto("/#contas")
    pagina.reload()
    return pagina


@pytest.mark.parametrize("largura", [320, 390, 800, 1280])
def test_cada_dado_alinhado_e_acoes_so_na_conta_tocada(contas, largura):
    p = contas
    p.set_viewport_size(dict(width=largura, height=844))
    linhas = p.locator(".conta-l")
    expect(linhas).to_have_count(4)
    foto(p, f"lista-contas-{largura}")
    if largura == 1280:
        expect(linhas.first.get_by_text("0001", exact=True)).to_be_visible()  # no computador, cada dado na sua coluna
        expect(p.locator(".cab-l").first).to_be_visible()
    expect(p.get_by_role("button", name=re.compile("^(Editar|Transferir|Ajustar saldo): "))).to_have_count(0)
    itau = linhas.filter(has_text="12345-6")
    expect(itau).to_contain_text("Itaú")
    expect(itau.get_by_role("img", name="Titular: Ana")).to_be_visible()
    itau.locator("button").first.click()
    for acao in ("Editar", "Transferir", "Ajustar saldo"):
        expect(itau.get_by_role("button", name=re.compile(f"^{acao}: "))).to_be_visible()
    foto(p, f"lista-contas-aberta-{largura}")
    linhas.filter(has_text="Poupança").locator("button").first.click()  # uma por vez
    expect(itau.locator("button")).to_have_count(1)
    linhas.filter(has_text="Poupança").locator("button").first.click()
    expect(p.get_by_role("button", name=re.compile("^Editar: "))).to_have_count(0)
    for lista in p.locator(".lista-l").all():  # o marcador e o saldo ficam na mesma coluna em toda a lista
        for parte in (".selo", ".valor"):
            lados = {round(c.bounding_box()["x"] + (c.bounding_box()["width"] if parte == ".valor" else 0)) for c in lista.locator(f".conta-l {parte}").all()}
            assert len(lados) == 1, (parte, lados)
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_agencia_e_numero_somem_com_o_olho(contas):
    p = contas
    p.set_viewport_size(dict(width=1280, height=844))
    p.get_by_role("button", name="Esconder os valores").click()
    expect(p.locator(".conta-l").first).to_be_visible()
    for texto in ("12345-6", "55443-2", "0001", "1.200,50"):
        expect(p.locator(".lista-l").get_by_text(texto)).to_have_count(0)


@pytest.mark.parametrize("largura", [320, 390, 820, 1100, 1280])
def test_contas_do_mes_no_padrao_do_cadastro(contas, servidor, largura):
    p = contas
    mes = p.evaluate("fetch('/api/inicio').then(r => r.json())")["hoje"][:7]
    with httpx.Client(base_url=servidor, cookies={x["name"]: x["value"] for x in p.context.cookies()}, headers={"Origin": servidor}) as s:
        r = s.put(f"/api/historico/abertura/{mes}", json=dict(saldos=[dict(banco=b, parte=q, saldo=v) for b, q, v in (("Mercado Pago | Ana", "corrente", 500000), ("Mercado Pago | Ana", "investimento", 9000000), ("Inter | Bruno", "corrente", 33447), ("Corretora Zeta", "investimento", 28945), ("Casa Beta | Ana", "corrente", 100))]))
        assert r.status_code == 200, r.text
    p.set_viewport_size(dict(width=largura, height=844))
    p.reload()
    linhas = p.locator(".mc")
    expect(linhas).to_have_count(4)
    mp = linhas.first
    expect(mp.locator("img.logo")).to_be_visible()  # o ícone do banco, como no cadastro
    expect(linhas.nth(2).locator(".logo.letra")).to_be_visible()  # sem banco conhecido, a letra
    expect(linhas.nth(3).locator("b").first).to_have_text("Casa Beta")  # sem banco conhecido, o dono também não vem escrito
    expect(mp.locator("b").first).to_have_text("Mercado Pago")  # o marcador saiu do meio do texto
    expect(mp.get_by_role("img", name="Titular: Ana")).to_be_visible()
    if largura >= 1100:
        expect(linhas.nth(1)).to_contain_text("Agência e conta a preencher")
    altos = p.locator(".mc").evaluate_all("es => es.map(e => e.offsetHeight)")
    assert max(altos) <= (84 if largura == 320 else 74), altos  # o nome não pode virar uma letra por linha
    mp.get_by_role("button", name=re.compile("^Editar: ")).click()
    j = p.get_by_role("dialog")
    j.get_by_label("Agência").fill("0001")
    j.get_by_label("Número da conta").fill("12345-6")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(mp).to_contain_text("Ag. 0001, conta 12345-6")
    expect(p.locator("#aviso")).to_be_hidden(timeout=15000)
    foto(p, f"contas-do-mes-{largura}")
    recuo = p.locator(".quem").evaluate_all("es => es.map(e => { const s = [...e.querySelectorAll('small > span')].find(x => x.offsetWidth); return Math.round(s.getBoundingClientRect().left - e.querySelector('b').getBoundingClientRect().left); })")
    assert set(recuo) == {0}, recuo  # a segunda linha começa junto do nome
    fora = p.locator(".mc .link").evaluate_all("es => es.map(e => Math.round(e.getBoundingClientRect().right - e.closest('.mc').getBoundingClientRect().right))")
    assert set(fora) == {0}, fora
    for parte, lado in ((".logo", "left"), (".quem b", "left"), (".selo", "left"), (".tot", "right")):
        lados = set(p.locator(f".mc {parte}").evaluate_all("(es, lado) => es.map(e => Math.round(e.getBoundingClientRect()[lado]))", lado))
        assert len(lados) == 1, (parte, lados)
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    p.get_by_role("button", name="Esconder os valores").click()
    expect(mp).not_to_contain_text("12345-6")
    expect(mp).not_to_contain_text("0001")


@pytest.mark.parametrize("largura", [320, 390, 820, 1100, 1280])
def test_contas_de_hoje_no_padrao_do_cadastro(contas, servidor, largura):
    p = contas
    with httpx.Client(base_url=servidor, cookies={x["name"]: x["value"] for x in p.context.cookies()}, headers={"Origin": servidor}) as s:
        r = s.post("/api/cadastros", json=dict(nome="Carteira", instituicao="", apelido="", titular="Ana", agencia="", numero="", sem_dados=True, data_inicial="2026-12-01", tipos=[dict(tipo="carteira", saldo=36000)]))
        assert r.status_code == 200, r.text
    p.set_viewport_size(dict(width=largura, height=844))
    p.goto("/#hoje")
    p.reload()
    linhas = p.locator(".conta-s")
    expect(linhas).to_have_count(4)
    p.locator("details:has(.saldos) > summary").click()
    itau = linhas.first
    expect(itau.locator("b").first).to_have_text("Itaú")  # o marcador e o número saíram do nome
    expect(itau).to_contain_text("Ag. 0001, conta 12345-6")
    expect(itau.get_by_role("img", name="Titular: Ana")).to_be_visible()
    if largura >= 1100:
        expect(linhas.nth(1)).to_contain_text("Agência e conta a preencher")
    carteira = linhas.filter(has_text="Carteira")
    expect(carteira).to_contain_text("Dinheiro em espécie")
    expect(carteira).not_to_contain_text("N/A")
    foto(p, f"contas-de-hoje-{largura}")
    for parte, lado in ((".logo", "left"), (".nome-s b", "left"), (".selo", "left"), (".valor-s", "right")):
        lados = set(p.locator(f".conta-s {parte}").evaluate_all("(es, lado) => es.map(e => Math.round(e.getBoundingClientRect()[lado]))", lado))
        assert len(lados) == 1, (parte, lados)
    altos = linhas.evaluate_all("es => es.map(e => e.offsetHeight)")
    assert max(altos) <= (110 if largura == 320 else 92), altos
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    p.get_by_role("button", name="Esconder os valores").click()
    expect(itau).not_to_contain_text("12345-6")
    expect(itau).not_to_contain_text("0001")
