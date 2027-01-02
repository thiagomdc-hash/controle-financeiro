"""O app inteiro no Chrome. Rode só estes com: pytest -m navegador"""
import json
import os
import re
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
    p.get_by_role("link", name="Fazer login com o Google").click()
    expect(p.get_by_role("heading", name="Hoje", level=1)).to_be_visible()
    p.evaluate("navigator.serviceWorker.ready.then(() => 1)")
    yield p
    assert p.erros == []
    c.close()


def foto(p, nome):
    if FOTOS:
        p.wait_for_timeout(100)
        p.screenshot(path=f"{FOTOS}/{nome}.png", full_page=True)

@pytest.mark.parametrize("largura,altura", [(320, 568), (390, 844), (844, 390), (1280, 800)])
def test_tela_de_entrada(chrome, servidor, largura, altura):
    c = chrome.new_context(base_url=servidor, viewport=dict(width=largura, height=altura), locale="pt-BR")
    p = c.new_page()
    p.goto("/?erro=tente-de-novo" if altura < 600 else "/")
    botao = p.get_by_role("link", name="Fazer login com o Google")
    expect(botao).to_be_visible()
    expect(p.get_by_text("Entre com sua conta Google")).to_be_visible()
    assert p.evaluate("document.querySelector('.google img').decode().then(() => 1)") == 1
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    lados = p.evaluate("[...document.querySelectorAll('.entrada > :not(.versao)')].map((e) => Math.round(e.getBoundingClientRect().left))")
    assert len(set(lados)) == 1   # símbolo, nome, texto e botão no mesmo alinhamento
    caixa = botao.bounding_box()
    assert caixa["height"] >= 44 and caixa["y"] + caixa["height"] <= max(altura, p.evaluate("document.documentElement.scrollHeight"))
    foto(p, f"entrada-{largura}")
    c.close()


def incluir_conta(p, nome, valor, uso="Dia a dia", tipo=None):
    p.goto("/#contas")
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    if tipo == "Carteira":
        j.get_by_role("button", name="Dinheiro em espécie").click()
        j.get_by_label("Saldo em reais").press_sequentially(valor)
    else:
        tipo = tipo or ("Conta corrente" if uso == "Dia a dia" else "Poupança")
        if tipo != "Conta corrente":
            j.get_by_label("Conta corrente", exact=True).uncheck()
            j.get_by_label(tipo, exact=True).check()
        j.get_by_label(f"Saldo: {tipo}").press_sequentially(valor)
    j.get_by_label("Nome").fill(nome)
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    expect(p.locator("main b").get_by_text(nome, exact=True)).to_be_visible()


def escolher_conta(campo, dono):
    """A conta vem com o marcador e o número. `dono`: de quem é, que está no marcador."""
    campo.select_option(value=campo.locator("option").filter(has=campo.page.locator(f"i[title='{dono}']")).first.get_attribute("value"))


def donos(campo):
    return campo.evaluate("s => [...s.options].filter(o => o.value).map(o => o.querySelector('i')?.title ?? o.textContent)")


def dono_escolhido(campo):
    return campo.evaluate("s => s.selectedOptions[0].querySelector('i')?.title ?? s.selectedOptions[0].textContent")


def abrir_conta(p, nome):
    """Na lista de contas, as ações só aparecem na conta tocada."""
    linha = p.locator(".conta-l").filter(has_text=nome).locator("button").first
    if linha.get_attribute("aria-expanded") == "false":
        linha.click()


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
        if campos.get("tipo") == "Transferência":
            j.get_by_label("Data").fill(campos["data"])
        elif campos["data"] > p.evaluate("new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date())"):
            j.locator("[data-v=aberto]").click()
            j.get_by_label("Vence em").fill(campos["data"])
        else:
            j.get_by_label("Pago em").or_(j.get_by_label("Recebido em")).locator("visible=true").fill(campos["data"])
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()


def confirmar(p, nome, dia=None):
    p.get_by_role("button", name=f"Mudar a situação: {nome}").click()
    j = p.get_by_role("dialog")
    j.locator("[data-v=pago]").click()
    if dia:
        j.get_by_label("Pago em").fill(dia)
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()


def por_dia_lancado(p):
    """No celular, a ordem fica com os filtros, recolhida."""
    abre = p.get_by_role("button", name="Conta, categoria e busca")
    if abre.is_visible() and abre.get_attribute("aria-expanded") == "false":
        abre.click()
    p.get_by_role("button", name="Por dia lançado").click()


def itens(p):
    return p.evaluate("fetch('/api/lancamentos').then(r => r.json()).then(d => d.itens)")


def saldo(p):
    return p.evaluate("fetch('/api/inicio').then(r => r.json()).then(d => d.resumo.saldo_total)")


def abrir(p, titulo):
    """Um dos detalhes recolhidos no fim de Hoje."""
    p.locator("summary", has_text=titulo).click()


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
    confirmar(p, "Academia")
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
        for tela in ("hoje", "lancamentos", "contas", "historico", "do-historico", "planos", "relatorios", "indicadores", "ajustes"):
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
            if tela == "indicadores":
                expect(p.locator(".principal, .ind")).to_have_count(11)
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
             for n, v, d in (("dolar", 5.7164, 0.74), ("euro", 6.0544, -0.43), ("ibovespa", 168104.04, 0), ("bitcoin_usd", 50955.07, 5.96))}
    itens |= {n: dict(valor=v, quando=dia.isoformat(), buscado=busca, serie=diaria(v)) for n, v in (("selic", 13.75), ("cdi", 13.65), ("poupanca", 0.6714))}
    itens |= {n: dict(valor=5.2, no_mes=0.36, quando="2026-11-01", buscado=busca, serie=mensal) for n in ("ipca", "igpm", "inpc")}
    ano = buscado.year
    for n, v in (("dolar", 5.55), ("selic", 12.75), ("ipca", 5.38), ("igpm", 4.77)):
        itens[n] |= dict(projetado_em=dia.isoformat(), projetado_anos=[[ano + k, round(v - k / 2, 2), v - 2, v + 2] for k in range(3)])
    itens["selic"]["projetado_pontos"] = [[f"{ano + 1}-06-17", 12.5, 11, 14, f"R4/{ano + 1}"]]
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
    expect(p.locator(".principal, .ind")).to_have_count(11)
    expect(p.locator(".notice")).to_have_count(0)
    for largura in (320, 360, 390, 820, 960, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        foto(p, f"indicadores-cheia-{largura}")
        assert p.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), largura
        assert p.evaluate("[...document.querySelectorAll('.nav a')].every(a => a.scrollWidth <= a.clientWidth && a.getBoundingClientRect().right <= innerWidth)"), largura
    p.get_by_role("button", name="Bitcoin").click()
    d = p.get_by_role("dialog", name="Bitcoin")
    expect(d).to_contain_text("US$50.955")
    expect(d).to_contain_text("em 24 h")
    expect(d.get_by_text("Hora da cotação").locator("..")).to_contain_text(f"{antes:%d/%m} às 18:00")
    expect(d.get_by_text("Última busca").locator("..")).to_contain_text(f"Hoje às {agora:%H:%M}")
    d.get_by_role("button", name="1 mês").click()
    expect(d.get_by_role("button", name="1 mês")).to_have_attribute("aria-pressed", "true")
    d.locator(".grafico").hover()
    expect(d.locator(".datas strong")).to_contain_text("US$")
    foto(p, "indicadores-janela")
    d.get_by_role("button", name="Fechar").click()
    expect(p.get_by_role("dialog")).to_have_count(0)


def test_indicadores_com_projecao(pagina, tmp_path):
    p, agora = pagina, datetime.now(BRASILIA)
    guardar_indicadores(tmp_path, agora)
    p.goto("/#indicadores")
    dolar = p.get_by_role("button", name="Dólar")
    expect(dolar.locator(".anos-p")).to_contain_text(f"Fim de {agora.year}")
    expect(dolar.locator(".anos-p")).to_contain_text("5,55")
    expect(p.get_by_role("button", name="IGP-M")).to_contain_text(f"4,77% em {agora.year}")
    expect(p.locator(".futuro")).to_have_count(4)  # o euro, a bolsa e os outros seguem sem projeção
    expect(p.locator("main")).to_contain_text("É o que o mercado espera, não uma garantia")
    expect(p.get_by_role("button", name="Previsão do IPCA")).to_have_count(0)
    for largura in (320, 390, 820, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        assert p.evaluate("""[...document.querySelectorAll('.futuro:not(.mini)')].every(f => { const r = f.getBoundingClientRect(), i = f.querySelector('i').getBoundingClientRect(), s = f.querySelector('s').getBoundingClientRect();
            return i.left >= r.left - 5 && i.right <= r.right + 5 && s.width > r.width / 3 && Math.abs(s.right - r.right) < 1; })"""), largura
    p.get_by_role("button", name="Selic").click()
    d = p.get_by_role("dialog", name="Selic")
    expect(d.get_by_role("button", name="Projeção")).to_have_attribute("aria-pressed", "true")
    expect(d.get_by_text(f"Fim de {agora.year}").locator("..")).to_contain_text("12,75% de 10,75% a 14,75%")
    caixa = d.locator(".grafico").bounding_box()
    d.locator(".grafico").hover(position=dict(x=caixa["width"] - 2, y=80))
    expect(d.locator(".datas")).to_contain_text(f"projetado para o fim de {agora.year + 1}")
    d.locator(".grafico").hover(position=dict(x=3, y=80))
    expect(d.locator(".datas")).not_to_contain_text("projetado")
    for largura in (320, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        foto(p, f"indicadores-projecao-{largura}")
    d.get_by_role("button", name="12 meses").click()
    expect(d.locator(".leque")).to_have_count(0)
    expect(d).to_contain_text("Maior no período")
    d.get_by_role("button", name="Fechar").click()
    p.get_by_role("button", name="Euro").click()
    expect(p.get_by_role("dialog", name="Euro").get_by_role("button", name="Projeção")).to_have_count(0)


def test_indicadores_completam_sozinhos_na_primeira_busca(pagina, tmp_path):
    p = pagina
    guardar_indicadores(tmp_path, datetime.now(BRASILIA))
    arquivo = tmp_path / "indicadores.json"
    tudo = json.loads(arquivo.read_text(encoding="utf-8"))
    arquivo.write_text(json.dumps(dict(fontes={}, itens=dict(dolar=tudo["itens"]["dolar"]))), encoding="utf-8")
    p.goto("/#indicadores")
    expect(p.locator(".principal, .ind")).to_have_count(1)
    arquivo.write_text(json.dumps(tudo), encoding="utf-8")
    expect(p.locator(".principal, .ind")).to_have_count(11, timeout=15000)


def test_indicadores_que_faltam_avisam(pagina, tmp_path):
    p = pagina
    guardar_indicadores(tmp_path, datetime.now(BRASILIA))
    arquivo = tmp_path / "indicadores.json"
    d = json.loads(arquivo.read_text(encoding="utf-8"))
    for n in ("dolar", "euro", "bitcoin_usd"):
        del d["itens"][n]
    arquivo.write_text(json.dumps(dict(fontes=dict(cambio=dict(tentativa="2026-12-31T20:00:00+00:00")), itens=d["itens"])), encoding="utf-8")
    p.goto("/#indicadores")
    expect(p.locator(".notice")).to_contain_text("Não carregou: Dólar, Euro, Bitcoin. O app tenta de novo a cada 15 minutos.")
    foto(p, "indicadores-faltam")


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
    expect(j.get_by_text("Escolha o banco.")).to_be_visible()
    j.get_by_role("combobox", name="Banco", exact=True).select_option(label="Banco Azul")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    expect(p.get_by_text("Precisa de correção")).to_have_count(0)
    expect(p.locator(".hero")).to_have_text("R$990,00")
    assert len(itens(p)) == 1


def test_investimentos_do_belvo(pagina):
    p = pagina
    p.goto("/#ajustes")
    p.get_by_role("link", name="Abrir investimentos").click()
    expect(p.get_by_role("heading", name="Investimentos", level=1)).to_be_visible()
    foto(p, "belvo-1-conectar-390")
    p.locator(".servico", has_text="Belvo").click()
    p.get_by_role("button", name="Entrar no Belvo").click()
    tesouro = p.get_by_label("Tesouro Direto")
    expect(tesouro).to_be_visible(timeout=10000)
    assert p.locator(".marcar input:checked").count() == 0
    expect(p.get_by_role("button", name="Buscar agora")).to_be_disabled()
    tesouro.check()
    expect(p.get_by_text("Entra na busca diária")).to_have_count(1)
    p.get_by_label("CDB, LCI e LCA").check()
    expect(p.get_by_text("Entra na busca diária")).to_have_count(2)
    foto(p, "belvo-2-escolher-390")
    p.get_by_role("button", name="Buscar agora").click()
    expect(p.get_by_role("heading", name="O que será gravado")).to_be_visible(timeout=10000)
    expect(p.get_by_text("Novo no app")).to_have_count(2)
    for largura in (1280, 390, 320):
        p.set_viewport_size(dict(width=largura, height=844))
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert p.evaluate("[...document.querySelectorAll('.panel button, .panel .marcar, .panel a')].every(e => e.offsetHeight >= 44)")
        foto(p, f"belvo-3-conferir-{largura}")
    p.set_viewport_size(dict(width=390, height=844))
    p.get_by_label("CDB, LCI e LCA").uncheck()
    p.get_by_role("button", name="Gravar").click()
    expect(p.get_by_text("1 investimento gravado")).to_be_visible()
    p.goto("/#contas")
    linha = p.get_by_role("button", name="Tesouro Direto")
    expect(linha).to_contain_text("9.274,15")
    expect(p.get_by_text("Não soma no saldo das contas.")).to_be_visible()
    incluir_conta(p, "Corretora antiga", "700000", uso="Guardado", tipo="Investimento")
    resumo = p.locator("section").filter(has=p.get_by_role("heading", name="Patrimônio total"))
    expect(resumo.locator(".hero")).to_have_text("R$9.274,15")
    foto(p, "belvo-4-pergunta-390")
    p.get_by_role("button", name="Não, somar").click()
    expect(resumo.locator(".hero")).to_have_text("R$16.274,15")
    abrir_conta(p, "Corretora antiga")
    p.get_by_role("button", name="Editar: Corretora antiga").click()
    p.get_by_role("dialog").get_by_role("button", name="Detalhes: Investimento").click()
    p.get_by_role("dialog").get_by_role("button", name="Sim").click()
    p.get_by_role("button", name="Salvar").click()
    expect(resumo.locator(".hero")).to_have_text("R$9.274,15")
    expect(p.get_by_text("Já está nos conectados")).to_be_visible()
    expect(resumo.get_by_text("Contas fora da soma")).to_be_visible()
    for largura in (1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        foto(p, f"belvo-4-contas-{largura}")
    p.goto("/#hoje")
    abrir(p, "Saldos e contas")
    expect(p.locator(".saldos .total-s")).to_have_text("R$\u00a09.274,15")
    expect(p.locator(".saldos")).to_contain_text("Conectados")
    expect(p.locator(".saldos")).to_contain_text("já está nos conectados")
    foto(p, "belvo-6-hoje-390")
    p.goto("/#contas")
    linha.click()
    expect(p.get_by_role("dialog").get_by_text("Tesouro Selic 2029")).to_be_visible()
    foto(p, "belvo-5-janela-390")
    p.get_by_role("button", name="Tirar do app").click()
    expect(linha).to_have_count(0)
    p.goto("/#investimentos")
    p.get_by_role("button", name="O que trazer").click()
    expect(p.get_by_label("Tesouro Direto")).not_to_be_checked()
    p.set_viewport_size(dict(width=1280, height=844))
    foto(p, "belvo-2-escolher-1280")
    p.get_by_role("button", name="Conexões").click()
    p.locator(".servico", has_text="Belvo").click()
    p.get_by_role("button", name="Desconectar").click()
    expect(p.get_by_role("alert")).to_contain_text("Toque de novo")
    p.get_by_role("button", name="Desconectar").click()
    expect(p.locator(".servico", has_text="Belvo")).to_contain_text("Conectar")


def test_belvo_e_pluggy_juntos(pagina):
    p = pagina
    cabe = lambda: p.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.panel button, .panel .marcar')].every(e => e.offsetHeight >= 44)")
    p.goto("/#investimentos")
    foto(p, "con-1-inicio-390")
    p.locator(".servico", has_text="Pluggy").click()
    j = p.get_by_role("dialog")
    expect(j.get_by_label("Client Secret")).to_have_attribute("type", "password")
    expect(j.get_by_label("Client ID")).to_have_attribute("readonly", "")
    foto(p, "con-2-pluggy-390")
    j.get_by_role("button", name="Conectar").click()
    p.get_by_label("CDB, LCI e LCA").check(timeout=10000)
    p.get_by_role("button", name="Conexões").click()
    expect(p.locator(".servico", has_text="Pluggy")).to_contain_text("Conectado")
    p.locator(".servico", has_text="Belvo").click()
    foto(p, "con-3-belvo-390")
    p.get_by_role("button", name="Entrar no Belvo").click()
    expect(p.get_by_text("De onde trazer?")).to_be_visible(timeout=10000)
    expect(p.get_by_label("CDB, LCI e LCA")).to_have_count(0)
    for largura in (1280, 390, 320):
        p.set_viewport_size(dict(width=largura, height=844))
        assert cabe()
        foto(p, f"con-4-pergunta-{largura}")
    p.set_viewport_size(dict(width=390, height=844))
    p.get_by_role("group", name="De onde trazer Banco Exemplo").get_by_role("button", name="Belvo").click()
    expect(p.get_by_text("Trazendo só de")).to_be_visible()
    expect(p.get_by_label("CDB, LCI e LCA")).to_be_checked()
    p.locator("section", has=p.get_by_role("heading", name="Banco Digital Modelo")).get_by_label("Fundos de investimento").first.check()
    foto(p, "con-5-trazer-390")
    p.get_by_role("button", name="Conferir").click()
    expect(p.get_by_text("Novo no app")).to_have_count(1, timeout=10000)
    p.get_by_role("button", name="O que trazer").click()
    p.get_by_role("button", name="Buscar agora").click()
    expect(p.get_by_text("Novo no app")).to_have_count(2, timeout=10000)
    for largura in (1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        assert cabe()
        foto(p, f"con-6-conferir-{largura}")
    p.get_by_role("button", name="Gravar").click()
    p.goto("/#contas")
    resumo = p.locator("section").filter(has=p.get_by_role("heading", name="Patrimônio total"))
    expect(resumo.locator(".hero")).to_have_text("R$18.312,30")
    p.goto("/#investimentos")
    p.get_by_role("button", name="Conexões").click()
    p.set_viewport_size(dict(width=1280, height=844))
    foto(p, "con-7-conexoes-1280")
    p.locator(".servico", has_text="Pluggy").click()
    expect(p.get_by_text("Trocar o código secreto até")).to_be_visible()
    foto(p, "con-8-pluggy-ligado-1280")
    p.get_by_role("button", name="Cancelar").click()
    p.get_by_role("button", name="Indicar outro banco repetido").click()
    foto(p, "con-9-repetido-1280")
    p.get_by_role("dialog").get_by_label("No Belvo").select_option(label="Corretora Exemplo")
    p.get_by_role("dialog").get_by_label("No Pluggy").select_option(label="Banco Digital Modelo")
    p.get_by_role("dialog").get_by_role("button", name="Salvar").click()
    p.get_by_role("button", name="O que trazer").click()
    expect(p.get_by_role("heading", name="Corretora Exemplo e Banco Digital Modelo")).to_be_visible()


def test_atualizar_a_pagina(pagina, servidor):
    p = pagina
    incluir_conta(p, "Carteira", "10000")
    botao = p.get_by_role("button", name="Atualizar a página")
    # outro aparelho muda os dados; o ícone traz a mudança e continua na mesma tela
    p.evaluate("""async () => { const d = await (await fetch('/api/inicio')).json();
        await fetch('/api/contas', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario': d.usuario.id },
          body: JSON.stringify({ nome: 'Conta de outro aparelho', tipo: 'corrente', dia_a_dia: true, saldo_inicial: 500, data_inicial: d.hoje }) }) }""")
    p.goto("/#contas")
    p.evaluate("window.antiga = true")
    botao.click()
    expect(p.get_by_text("Atualizado")).to_be_visible()
    assert p.evaluate("window.antiga === undefined && location.hash === '#contas'")
    expect(p.get_by_text("Conta de outro aparelho")).to_be_visible()
    # versão nova no servidor: a página só recarrega depois de recebê-la
    p.context.route("**/sw.js", lambda r: r.fulfill(response=(x := r.fetch()), body=x.text().replace("telas-", "telas-nova-")))
    botao.click()
    p.wait_for_function("caches.keys().then((n) => n.length === 1 && n[0].startsWith('telas-nova-'))")
    expect(p.get_by_text("Atualizado")).to_be_visible()
    # sem internet: avisa e não perde a tela
    p.context.set_offline(True)
    botao.click()
    expect(p.get_by_text("Sem conexão. Tente de novo quando a internet voltar.")).to_be_visible()
    expect(botao).to_be_enabled()
    p.context.set_offline(False)


def test_topo_cabe_em_todas_as_larguras(pagina):
    """Título, menu e ícones lado a lado, sem um cobrir o outro."""
    ruins = []
    for largura in (320, 360, 375, 390, 430, 799, 800, 860, 959, 960, 1024, 1099, 1100, 1280):
        pagina.set_viewport_size(dict(width=largura, height=844))
        for tela in ("hoje", "lancamentos", "indicadores", "investimentos"):
            pagina.goto(f"/#{tela}")
            sobra = pagina.evaluate("""() => { const r = document.createRange(), c = (e) => e.getBoundingClientRect(); r.selectNodeContents(document.querySelector('.top h1'));
                const t = c(r), icones = [...document.querySelectorAll('.top .icon, .top .btn')].map(c), nav = c(document.querySelector('.nav'));
                const ao = innerWidth >= 800 ? [nav.left - t.right, icones[0].left - nav.right] : [icones[0].left - t.right];
                return Math.min(...ao, innerWidth - Math.max(...icones.map((i) => i.right)), ...icones.map((i) => i.width - 44)); }""")
            if sobra < 0:
                ruins.append((largura, tela, round(sobra, 1)))
        foto(pagina, f"topo-{largura}")
    assert not ruins, str(ruins)


def test_avisa_quando_a_posicao_e_antiga(pagina):
    p = pagina
    p.goto("/#investimentos")
    p.locator(".servico", has_text="Belvo").click()
    p.get_by_role("button", name="Entrar no Belvo").click()
    p.get_by_label("Fundos de investimento").check(timeout=10000)
    p.get_by_role("button", name="Buscar agora").click()
    aviso = p.get_by_text("O Belvo ainda tem a posição de")
    expect(aviso).to_be_visible(timeout=10000)
    for largura in (1280, 390, 320):
        p.set_viewport_size(dict(width=largura, height=844))
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        foto(p, f"pos-1-conferir-{largura}")
    p.get_by_role("button", name="Gravar").click()
    expect(p.get_by_text("investimento gravado")).to_be_visible()
    p.goto("/#contas")
    grupo = p.get_by_role("button", name="Fundos de investimento")
    expect(grupo).to_contain_text("posição de")
    grupo.click()
    expect(p.get_by_role("dialog").get_by_text("O Belvo ainda tem a posição de")).to_be_visible()
    foto(p, "pos-2-janela-320")
    assert p.erros == []


def test_detalhe_das_acoes(pagina):
    p, grupo = pagina, "Ações e fundos imobiliários"
    p.goto("/#investimentos")
    p.locator(".servico", has_text="Pluggy").click()
    p.get_by_role("dialog").get_by_role("button", name="Conectar").click()
    p.get_by_label(grupo).check(timeout=10000)
    p.get_by_role("button", name="Conexões").click()
    p.locator(".servico", has_text="Belvo").click()
    p.get_by_role("button", name="Entrar no Belvo").click()
    expect(p.get_by_label(grupo)).to_have_count(2, timeout=10000)
    for n in range(2):
        p.get_by_label(grupo).nth(n).check()
    expect(p.get_by_text("Entra na busca diária")).to_have_count(2)
    p.get_by_role("button", name="Buscar agora").click()
    expect(p.get_by_text("Novo no app")).to_have_count(2, timeout=10000)
    expect(p.get_by_text("100 × R$ 10,50")).to_be_visible()
    for largura in (1280, 800, 390, 320):
        p.set_viewport_size(dict(width=largura, height=844))
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        foto(p, f"det-1-conferir-{largura}")
    p.get_by_role("button", name="Gravar").click()
    expect(p.get_by_text("investimentos gravados")).to_be_visible()
    p.goto("/#contas")
    p.get_by_role("button", name=grupo).filter(has_text="Banco Digital Modelo").click()
    j = p.get_by_role("dialog")
    linha = lambda nome: j.get_by_role("button", name=nome)
    linha("DUAS11").click()
    expect(j.get_by_text("R$ 10,08")).to_be_visible()
    expect(j.locator("tbody tr:visible td:first-child")).to_have_text(["05/08/2026", "12/03/2026"])
    linha("VEND4").click()
    expect(linha("DUAS11")).to_have_attribute("aria-expanded", "false")
    expect(j.locator("tbody tr:visible td:first-child").first).to_have_text("07/10/2026Venda")
    expect(j.get_by_text("R$ 21,00")).to_be_visible()
    for largura in (1280, 390, 320):
        p.set_viewport_size(dict(width=largura, height=844))
        assert j.evaluate("e => e.scrollWidth <= e.clientWidth")
        assert j.evaluate("e => [...e.querySelectorAll('.linhas button')].every(b => !b.offsetHeight || b.offsetHeight >= 44)")
        foto(p, f"det-2-venda-{largura}")
    linha("PARC11").click()
    expect(j.get_by_text("somam 30, e a quantidade atual é 80")).to_be_visible()
    expect(j.locator(".compras:visible").get_by_text("Preço médio de compra")).to_have_count(0)
    linha("MUIT11").click()
    expect(j.locator("tbody tr:visible")).to_have_count(5)
    foto(p, "det-3-muitas-320")
    j.get_by_role("button", name="Ver todas as 14").click()
    expect(j.locator("tbody tr:visible")).to_have_count(14)
    expect(linha("MUIT11")).to_be_focused()
    linha("NADA3").click()
    expect(j.get_by_text("O banco não enviou as compras")).to_be_visible()
    linha("NADA3").click()
    expect(j.locator(".compras:visible")).to_have_count(0)
    j.get_by_role("button", name="Fechar").click()
    p.get_by_role("button", name=grupo).filter(has_text="Corretora Exemplo").click()
    linha("EXEM11").click()
    expect(j.get_by_text("O Belvo não envia a data de cada compra.").first).to_be_visible()
    expect(j.get_by_text("R$ 9,87")).to_be_visible()
    foto(p, "det-4-belvo-320")
    assert p.erros == []


def test_conferir_espera_a_resposta_sobre_banco_repetido(pagina):
    """Os testes do servidor cobrem quando ele desconfia. Aqui, só a tela: a pergunta que falta trava o Gravar."""
    p = pagina
    p.goto("/#investimentos")
    p.locator(".servico", has_text="Belvo").click()
    p.get_by_role("button", name="Entrar no Belvo").click()
    p.get_by_label("CDB, LCI e LCA").check(timeout=10000)
    p.get_by_role("button", name="Buscar agora").click()
    expect(p.get_by_role("button", name="Gravar")).to_be_enabled(timeout=10000)

    def com_pergunta(rota):
        r = rota.fetch()
        rota.fulfill(response=r, json=r.json() | dict(pares=[dict(belvo="b1", pluggy="p1", fonte=None)]))
    p.route("**/api/investimentos", com_pergunta)
    p.reload()
    expect(p.get_by_text("Diga de onde trazer antes de gravar")).to_be_visible()
    expect(p.get_by_role("button", name="Gravar")).to_be_disabled()
    for largura in (1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.panel button, .panel .marcar')].every(e => e.offsetHeight >= 44)")
        foto(p, f"rep-{largura}")
    p.get_by_role("button", name="Escolher de onde trazer").click()
    expect(p.get_by_role("group", name="De onde trazer Banco Exemplo")).to_be_visible()


def test_versao_aparece_em_ajustes(pagina):
    pagina.goto("/#ajustes")
    expect(pagina.locator(".versao")).to_have_text(re.compile(r"^Versão [0-9a-f]{7}, de \d\d/\d\d/\d{4} às \d\d:\d\d$"))
    foto(pagina, "versao-ajustes-390")


def test_icones_ganham_cor_so_na_tela_aberta(pagina):
    p = pagina
    # Acha e lê no mesmo passo: a tela pode se redesenhar no meio, e ícone que saiu da página não tem cor
    cores = lambda: p.evaluate("""() => [...document.querySelectorAll('.top svg')].map(s => [...s.querySelectorAll('*')].some(e => !['none', ''].includes(getComputedStyle(e).fill)))""")
    menu = ["hoje", "lancamentos", "contas", "planos", "relatorios", "indicadores"]
    for largura in (390, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        for n, tela in enumerate(menu + ["ajustes"]):
            p.goto(f"/#{tela}")
            expect(p.locator(".top [aria-current=page]")).to_have_attribute("href", f"#{tela}")
            n = 8 if tela == "ajustes" else n  # a ordem é: menu, atualizar, olho e ajustes
            assert cores() == [k == n for k in range(9)], tela
            foto(p, f"icone-{tela}-{largura}")
    p.get_by_role("button", name="Esconder os valores").click()
    assert cores() == [k in (7, 8) for k in range(9)]
    foto(p, "icone-olho-1280")
