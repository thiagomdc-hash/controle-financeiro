"""O app inteiro no Chrome. Rode só estes com: pytest -m navegador"""
import os
import socket
import subprocess
import sys
import time

import httpx
import pytest

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = pytest.mark.navegador
FOTOS = os.environ.get("FOTOS")


@pytest.fixture(scope="session")
def chrome():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        yield b
        b.close()


@pytest.fixture
def servidor(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    url = f"http://localhost:{porta}"
    amb = os.environ | dict(APP_URL=url, LOGIN_SIMULADO="1", EMAILS_PERMITIDOS="ana@exemplo.com,bia@exemplo.com", DADOS=str(tmp_path), PYTHONUTF8="1")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--factory", "--host", "localhost", "--port", str(porta), "--log-level", "warning"], env=amb)
    for _ in range(100):
        try:
            httpx.get(url + "/saude")
            break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield url
    proc.terminate()
    proc.wait()


@pytest.fixture
def pagina(chrome, servidor):
    c = chrome.new_context(base_url=servidor, viewport=dict(width=390, height=844), has_touch=True, locale="pt-BR")
    p = c.new_page()
    p.set_default_timeout(5000)
    p.erros = []
    p.on("pageerror", lambda e: p.erros.append(str(e)))
    p.on("console", lambda m: p.erros.append(m.text) if "Content Security Policy" in m.text else None)
    p.goto("/")
    p.get_by_role("link", name="Entrar com Google").click()
    expect(p.get_by_role("heading", name="Hoje", level=1)).to_be_visible()
    p.evaluate("navigator.serviceWorker.ready.then(() => 1)")
    yield p
    assert p.erros == []
    c.close()


def foto(p, nome):
    if FOTOS:
        p.wait_for_timeout(100)
        p.screenshot(path=f"{FOTOS}/{nome}.png", full_page=True)


def incluir_conta(p, nome, valor, uso="Dia a dia"):
    p.goto("/#contas")
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Nome").fill(nome)
    j.get_by_role("button", name=uso).click()
    j.get_by_label("Saldo em reais").press_sequentially(valor)
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    expect(p.locator("main").get_by_text(nome, exact=True)).to_be_visible()


def lancar(p, valor, descricao, **campos):
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog")
    if "tipo" in campos:
        j.get_by_role("button", name=campos["tipo"]).click()
    j.get_by_label("Valor em reais").press_sequentially(valor)
    j.get_by_label("Descrição").fill(descricao)
    if "categoria" in campos:
        j.get_by_label("Categoria").select_option(label=campos["categoria"])
    if "data" in campos:
        j.get_by_label("Data").fill(campos["data"])
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()


def itens(p):
    return p.evaluate("fetch('/api/lancamentos').then(r => r.json()).then(d => d.itens)")


def saldo(p):
    return p.evaluate("fetch('/api/inicio').then(r => r.json()).then(d => d.resumo.saldo_total)")


def aviso(p):
    return p.locator("#aviso")


def test_uso_normal(pagina):
    p = pagina
    foto(p, "vazio-390")
    incluir_conta(p, "Banco Azul", "384217")
    incluir_conta(p, "Poupança", "1240000", "Guardado")
    p.goto("/#hoje")
    lancar(p, "3250", "Padaria", categoria="Alimentação")
    expect(p.locator(".hero")).to_have_text("R$3.809,67")
    lancar(p, "50000", "", tipo="Transferência")
    expect(p.locator(".hero")).to_have_text("R$3.309,67")
    assert saldo(p) == 384217 + 1240000 - 3250
    futuro = p.evaluate("new Date(Date.now() + 3 * 864e5).toISOString().slice(0, 10)")
    lancar(p, "9900", "Academia", data=futuro)
    expect(p.locator(".hero")).to_have_text("R$3.309,67")
    p.get_by_role("button", name="Marcar como pago: Academia").click()
    expect(p.locator(".hero")).to_have_text("R$3.210,67")
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator(".hero")).to_have_text("R$3.309,67")
    # categoria sugerida
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Descrição").fill("padaria")
    expect(j.get_by_text("Sugerida pelos lançamentos anteriores")).to_be_visible()
    foto(p, "incluir-390")
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert")).to_have_text("Digite um valor maior que zero.")
    j.get_by_role("button", name="Cancelar").click()
    expect(p.get_by_role("button", name="Incluir lançamento")).to_be_focused()
    # excluir e desfazer
    p.goto("/#lancamentos")
    p.locator("main").get_by_role("button", name="Padaria").click()
    p.get_by_role("dialog").get_by_role("button", name="Excluir").click()
    expect(p.locator("main").get_by_role("button", name="Padaria")).to_have_count(0)
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator("main").get_by_role("button", name="Padaria")).to_be_visible()


def test_telas_nos_dois_tamanhos(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "384217")
    incluir_conta(p, "Poupança", "1240000", "Guardado")
    lancar(p, "3250", "Padaria", categoria="Alimentação")
    lancar(p, "50000", "", tipo="Transferência")
    lancar(p, "9900", "Academia", data=p.evaluate("new Date(Date.now() + 3 * 864e5).toISOString().slice(0, 10)"))
    for largura, altura in ((390, 844), (820, 900), (1280, 800)):
        p.set_viewport_size(dict(width=largura, height=altura))
        for tela in ("hoje", "lancamentos", "contas", "planos", "relatorios", "ajustes"):
            p.goto(f"/#{tela}")
            p.wait_for_timeout(120)
            foto(p, f"{tela}-{largura}")
            assert p.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), (tela, largura)
            pequenos = p.evaluate("""[...document.querySelectorAll('button, a')].filter(b => b.offsetParent && !b.closest('[hidden]') && (b.offsetHeight < 44 || b.offsetWidth < 36))
                .map(b => b.textContent + ' ' + b.offsetWidth + 'x' + b.offsetHeight)""")
            assert largura != 390 or pequenos == [], (tela, pequenos)
            assert p.locator(".btn.primary:visible").count() == 1
    p.goto("/#hoje")
    p.get_by_role("button", name="Esconder os valores").click()
    texto = p.locator("#app").inner_text()
    assert "3.309" not in texto and "32,50" not in texto
    p.reload()
    expect(p.locator(".hero")).to_have_text("R$••••")


def test_sem_internet(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    p.goto("/#hoje")
    p.context.set_offline(True)
    p.reload()  # o app abre mesmo sem rede
    expect(p.get_by_text("Sem conexão. Você pode incluir")).to_be_visible()
    lancar(p, "1000", "Feira")
    lancar(p, "2000", "Uber")
    lancar(p, "500", "Engano")
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.get_by_role("button", name="Engano")).to_have_count(0)
    p.reload()
    expect(p.get_by_role("button", name="Feira")).to_be_visible()
    foto(p, "sem-internet-390")
    p.context.set_offline(False)
    expect(p.get_by_text("Aguardando envio")).to_have_count(0)
    expect(p.locator(".hero")).to_have_text("R$970,00")
    assert sorted(i["descricao"] for i in itens(p)) == ["Feira", "Uber"]


def test_resposta_perdida_nao_grava_duas_vezes(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    p.goto("/#hoje")

    def perder(rota):
        if rota.request.method == "POST":
            rota.fetch()  # o servidor grava, mas a resposta não volta
            rota.abort()
        else:
            rota.continue_()
    p.route("**/api/lancamentos", perder)
    lancar(p, "1000", "Feira")
    expect(p.get_by_role("button", name="Guardado neste aparelho")).to_be_visible()
    assert saldo(p) == 99000
    p.unroute("**/api/lancamentos")
    p.evaluate("dispatchEvent(new Event('online'))")
    expect(p.get_by_role("button", name="Guardado neste aparelho")).to_have_count(0)
    assert len(itens(p)) == 1 and saldo(p) == 99000


def test_outra_pessoa_no_mesmo_aparelho(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    p.goto("/#hoje")
    p.context.set_offline(True)
    lancar(p, "1000", "Segredo da Ana")
    p.context.clear_cookies()
    p.context.set_offline(False)
    expect(p.get_by_text("1 lançamento guardado neste aparelho")).to_be_visible()
    p.goto("/entrar?email=bia@exemplo.com")
    expect(p.get_by_text("Nenhuma conta ainda")).to_be_visible()
    assert "Segredo" not in p.locator("body").inner_text() and itens(p) == []
    p.goto("/entrar?email=ana@exemplo.com")
    expect(p.locator(".hero")).to_have_text("R$990,00")


def test_recusado_no_envio_pode_ser_corrigido(pagina):
    p = pagina
    incluir_conta(p, "Vazia", "0")
    incluir_conta(p, "Banco Azul", "100000")
    p.goto("/#hoje")
    p.context.set_offline(True)
    lancar(p, "1000", "Feira")
    conta = p.context.request.get("/api/inicio").json()["contas"][0]["id"]
    origem = {"Origin": p.evaluate("location.origin")}
    assert p.context.request.post(f"/api/contas/{conta}/arquivar", headers=origem).ok
    p.context.set_offline(False)
    p.get_by_role("button", name="Precisa de correção").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_text("Escolha a conta.")).to_be_visible()
    j.locator("select").nth(1).select_option(label="Banco Azul")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    expect(p.get_by_text("Precisa de correção")).to_have_count(0)
    expect(p.locator(".hero")).to_have_text("R$990,00")
    assert len(itens(p)) == 1
