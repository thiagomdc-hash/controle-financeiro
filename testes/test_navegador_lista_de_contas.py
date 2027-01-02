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
