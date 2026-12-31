"""O app inteiro no Chrome. Rode só estes com: pytest -m navegador"""
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.datas import BRASILIA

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
    amb = os.environ | dict(APP_URL=url, LOGIN_SIMULADO="1", EMAILS_PERMITIDOS="ana@exemplo.com,bia@exemplo.com", DADOS=str(tmp_path), PYTHONUTF8="1", INDICADORES="0")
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
        for tela in ("hoje", "lancamentos", "contas", "planos", "relatorios", "indicadores", "ajustes"):
            p.goto(f"/#{tela}")
            p.wait_for_timeout(120)
            foto(p, f"{tela}-{largura}")
            assert p.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), (tela, largura)
            pequenos = p.evaluate("""[...document.querySelectorAll('button, a')].filter(b => b.offsetParent && !b.closest('[hidden]') && (b.offsetHeight < 44 || b.offsetWidth < 36))
                .map(b => b.textContent + ' ' + b.offsetWidth + 'x' + b.offsetHeight)""")
            assert largura != 390 or pequenos == [], (tela, pequenos)
            assert p.locator(".btn.primary:visible").count() == 1
            assert p.locator(".progress:visible").count() == 1, (tela, largura)  # a linha do mês aparece em todas
    p.goto("/#hoje")
    p.get_by_role("button", name="Esconder os valores").click()
    texto = p.locator("#app").inner_text()
    assert "3.309" not in texto and "32,50" not in texto
    p.reload()
    expect(p.locator(".hero")).to_have_text("R$••••")


def test_titulo_nao_cobre_o_menu(pagina):
    p = pagina
    telas = dict(hoje="Hoje", lancamentos="Lançamentos", contas="Contas", planos="Planos", relatorios="Relatórios", indicadores="Indicadores", ajustes="Ajustes")
    for largura in (320, 360, 375, 390, 800, 820, 848, 900, 959, 960, 1024, 1280):
        p.set_viewport_size(dict(width=largura, height=900))
        for tela, nome in telas.items():
            p.goto(f"/#{tela}")
            expect(p.locator(".top h1")).to_have_text(nome)
            titulo, menu, fim_do_menu, botoes = p.evaluate("""() => {
                const texto = document.createRange(), nav = document.querySelector('.nav').getBoundingClientRect();
                texto.selectNodeContents(document.querySelector('.top h1'));
                return [texto.getBoundingClientRect().right, nav.left, nav.right, document.querySelector('.top .icon').getBoundingClientRect().left];
            }""")
            if largura < 800:  # no celular, o menu fica embaixo
                assert titulo <= botoes, (tela, largura, titulo, botoes)
            else:
                assert titulo <= menu and fim_do_menu <= botoes, (tela, largura, titulo, menu, fim_do_menu, botoes)


def test_topo_congelado(pagina, tmp_path):
    p = pagina
    guardar_indicadores(tmp_path, datetime.now(BRASILIA))
    incluir_conta(p, "Banco Azul", "384217")
    for nome in ("Padaria", "Mercado", "Cinema", "Farmácia"):
        lancar(p, "3250", nome, categoria="Alimentação")
    medir = """() => ['.top h1', '.progress', '.band'].map(s => document.querySelector(s).getBoundingClientRect().top)"""
    for largura in (320, 390, 848, 1280):
        p.set_viewport_size(dict(width=largura, height=568))
        for tela in ("hoje", "lancamentos", "indicadores", "ajustes"):
            p.goto(f"/#{tela}")
            expect(p.locator(f'.top a[href="#{tela}"]')).to_have_attribute("aria-current", "page")
            p.evaluate("scrollTo(0, 0)")
            p.wait_for_timeout(80)
            antes = p.evaluate(medir)
            p.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
            p.wait_for_timeout(80)
            foto(p, f"congelado-{tela}-{largura}")
            assert p.evaluate("scrollY") > 20, (tela, largura)
            assert p.evaluate(medir) == pytest.approx(antes, abs=1), (tela, largura)
            assert p.evaluate("""() => { const f = document.querySelector('.band'), r = f.getBoundingClientRect();
                return f.contains(document.elementFromPoint(r.left + 30, r.top + r.height / 2)); }"""), (tela, largura)  # nada passa por cima da faixa
    p.set_viewport_size(dict(width=844, height=390))  # celular deitado: congelar tomaria quase toda a tela
    p.goto("/#lancamentos")
    p.evaluate("scrollTo(0, 200)")
    p.wait_for_timeout(80)
    assert p.evaluate(medir)[0] < 0


def guardar_indicadores(pasta, buscado):
    """Como o servidor guardaria. A cotação é de dois dias atrás, às 18h de Brasília."""
    antes = (datetime.now(BRASILIA) - timedelta(days=2)).replace(hour=18, minute=0, second=0, microsecond=0)
    dia, busca = antes.date(), buscado.astimezone(timezone.utc).isoformat()
    diaria = lambda v: [[(dia - timedelta(days=n)).isoformat(), round(v * (1 + (n % 9) / 100), 4)] for n in range(360, 0, -1)]
    mensal = [[f"{2025 + (10 + n) // 12}-{(10 + n) % 12 + 1:02}-01", 4 + n / 10] for n in range(13)]
    itens = {n: dict(valor=v, variacao=d, quando=antes.astimezone(timezone.utc).isoformat(), buscado=busca, serie=diaria(v))
             for n, v, d in (("dolar", 5.7164, 0.74), ("euro", 6.0544, -0.43), ("ibovespa", 168104.04, 0), ("bitcoin", 289553, 5.71))}
    itens |= {n: dict(valor=v, quando=dia.isoformat(), buscado=busca, serie=diaria(v)) for n, v in (("selic", 13.75), ("cdi", 13.65), ("poupanca", 0.6714))}
    itens |= {n: dict(valor=5.2, no_mes=0.36, quando="2026-11-01", buscado=busca, serie=mensal) for n in ("ipca", "igpm", "inpc")}
    itens["previsao"] = dict(valor=5.38, ano=2027, quando=dia.isoformat(), buscado=busca, serie=diaria(5.38))
    (pasta / "indicadores.json").write_text(json.dumps(dict(fontes={}, itens=itens)), encoding="utf-8")
    return antes


def test_indicadores(pagina, tmp_path):
    p = pagina
    agora = datetime.now(BRASILIA)
    antes = guardar_indicadores(tmp_path, agora)
    p.goto("/#indicadores")
    dolar = p.get_by_role("button", name="Dólar")
    expect(dolar).to_contain_text("5,72")
    expect(dolar).to_contain_text("▲ 0,74% no dia")
    expect(dolar).to_contain_text(f"{antes:%d/%m} às 18:00")  # a hora da cotação, não a da busca
    expect(p.get_by_role("button", name="Ibovespa")).to_contain_text(f"{antes:%d/%m} às 18:00")
    expect(p.get_by_role("button", name="IGP-M")).to_contain_text("12 meses, até 11/2026")
    expect(p.locator(".band")).to_contain_text(f"Última busca hoje às {agora:%H:%M}")
    expect(p.locator(".principal, .ind")).to_have_count(12)
    expect(p.locator(".notice")).to_have_count(0)
    for largura in (320, 360, 390, 820, 960, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        foto(p, f"indicadores-cheia-{largura}")
        assert p.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), largura
        assert p.evaluate("[...document.querySelectorAll('.nav a')].every(a => a.scrollWidth <= a.clientWidth && a.getBoundingClientRect().right <= innerWidth)"), largura
    p.get_by_role("button", name="Bitcoin").click()
    d = p.get_by_role("dialog", name="Bitcoin")
    expect(d).to_contain_text("em 24 h")
    expect(d.get_by_text("Hora da cotação").locator("..")).to_contain_text(f"{antes:%d/%m} às 18:00")
    expect(d.get_by_text("Última busca").locator("..")).to_contain_text(f"Hoje às {agora:%H:%M}")
    d.get_by_role("button", name="1 mês").click()
    expect(d.get_by_role("button", name="1 mês")).to_have_attribute("aria-pressed", "true")
    d.locator(".grafico").hover()
    expect(d.locator(".datas strong")).to_contain_text("R$")
    foto(p, "indicadores-janela")
    d.get_by_role("button", name="Fechar").click()
    expect(p.get_by_role("dialog")).to_have_count(0)


def test_indicadores_atrasados_avisam(pagina, tmp_path):
    p = pagina
    p.goto("/#indicadores")
    expect(p.get_by_text("Buscando os indicadores")).to_be_visible()
    guardar_indicadores(tmp_path, datetime.now(BRASILIA) - timedelta(hours=3))
    p.reload()
    expect(p.locator(".notice")).to_contain_text("Sem resposta da fonte: Dólar, Euro, Ibovespa, Bitcoin.")
    p.context.set_offline(True)
    expect(p.locator(".notice")).to_contain_text("Sem conexão. Estes são os últimos números")
    expect(p.get_by_role("button", name="Dólar")).to_contain_text("5,72")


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
