"""Digital para entrar, no Chrome, com um sensor de mentira do próprio navegador."""
import pytest

from testes.test_navegador import aviso, expect, foto, incluir_conta, pagina, servidor  # noqa: F401
from testes.test_navegador_cartoes import medir, mesa  # noqa: F401

pytestmark = pytest.mark.navegador


@pytest.fixture
def celular(pagina):
    """Um celular com sensor. `digital(False)`: o dedo errado."""
    p = pagina
    p.add_init_script("(() => { const m = window.matchMedia.bind(window); window.matchMedia = (q) => (q === '(pointer: coarse)' ? { matches: true } : m(q)); })()")
    cdp = p.context.new_cdp_session(p)
    cdp.send("WebAuthn.enable")
    id_ = cdp.send("WebAuthn.addVirtualAuthenticator", dict(options=dict(protocol="ctap2", transport="internal", hasResidentKey=True, hasUserVerification=True, isUserVerified=True, automaticPresenceSimulation=True)))["authenticatorId"]
    p.digital = lambda certa: cdp.send("WebAuthn.setUserVerified", dict(authenticatorId=id_, isUserVerified=certa))
    p.limpar_sensor = lambda: cdp.send("WebAuthn.clearCredentials", dict(authenticatorId=id_))
    incluir_conta(p, "Banco Azul", "1000000")
    p.goto("/#ajustes")
    p.reload()
    return p


def ligar(p):
    p.get_by_role("button", name="Ligar neste celular").click()
    expect(aviso(p)).to_contain_text("Digital ligada neste celular")


def sair_e_voltar(p, fora=True):
    """O app vai para o fundo e volta. Fora: passou do tempo."""
    p.evaluate("""async (fora) => {
      const por = (v) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => v }); document.dispatchEvent(new Event('visibilitychange')); };
      const agora = Date.now; por(true); await new Promise(r => setTimeout(r, 400));
      if (fora) Date.now = () => agora() + 200000; por(false); Date.now = agora; }""", fora)


tranca = lambda p: p.get_by_role("dialog", name="Confirme que é você")


def test_ligar_trancar_e_abrir(celular):
    p = celular
    ligar(p)
    expect(p.locator("main")).to_contain_text("Este celular")
    expect(p.get_by_label("Pedir de novo")).to_have_value("2")
    medir(p, "digital-ajustes", ".cols")
    sair_e_voltar(p, fora=False)
    expect(tranca(p)).to_have_count(0)

    p.get_by_label("Pedir de novo").select_option(label="Sempre que eu abrir")
    expect(aviso(p)).to_contain_text("Mudança salva")
    p.digital(False)
    sair_e_voltar(p)
    expect(tranca(p)).to_be_visible()
    expect(tranca(p).get_by_role("alert")).to_contain_text("não foi confirmada")
    p.keyboard.press("Escape")
    p.keyboard.press("Escape")
    expect(tranca(p)).to_be_visible()
    assert p.evaluate("fetch('/api/inicio').then(r => r.status)") == 423
    medir(p, "digital-trancado")
    tranca(p).get_by_role("button", name="Não consigo usar a digital").click()
    expect(tranca(p)).to_contain_text("em Ajustes, no computador")
    p.digital(True)
    tranca(p).get_by_role("button", name="Usar a digital", exact=True).click()
    expect(tranca(p)).to_have_count(0)
    expect(p.locator("main")).to_contain_text("Este celular")


def test_abrir_o_app_do_zero_pede_antes_de_mostrar(celular):
    p = celular
    ligar(p)
    p.get_by_label("Pedir de novo").select_option(label="Sempre que eu abrir")
    expect(aviso(p)).to_contain_text("Mudança salva")
    p.digital(False)
    p.goto("about:blank")
    p.goto("/#hoje")
    expect(tranca(p)).to_be_visible()
    expect(tranca(p).get_by_role("alert")).to_be_visible()
    assert "10.000" not in p.locator("body").inner_text()
    p.digital(True)
    tranca(p).get_by_role("button", name="Usar a digital", exact=True).click()
    expect(p.get_by_role("heading", name="Hoje", level=1)).to_be_visible()
    expect(p.locator("main")).to_contain_text("10.000")


def test_abrir_pede_mesmo_sem_o_aviso_de_saida(celular):
    p = celular
    ligar(p)
    p.get_by_label("Pedir de novo").select_option(label="Sempre que eu abrir")
    expect(aviso(p)).to_contain_text("Mudança salva")
    p.digital(False)
    p.evaluate("(() => { const f = window.fetch; window.fetch = (u, o) => (String(u).endsWith('digital/saiu') ? Promise.reject(new Error()) : f(u, o)); })()")
    p.goto("about:blank")
    p.goto("/#hoje")
    expect(tranca(p)).to_be_visible()
    assert "10.000" not in p.locator("body").inner_text()


def test_o_que_estava_digitando_continua(celular):
    p = celular
    ligar(p)
    p.goto("/#hoje")
    p.get_by_role("button", name="Incluir lançamento").click()
    p.get_by_role("dialog", name="Incluir lançamento").get_by_label("Descrição").fill("Padaria")
    sair_e_voltar(p)
    expect(tranca(p)).to_have_count(0)  # a digital certa abre sozinha
    expect(p.get_by_role("dialog", name="Incluir lançamento").get_by_label("Descrição")).to_have_value("Padaria")


def test_trancado_sem_internet_so_inclui(celular):
    p = celular
    ligar(p)
    p.goto("/#hoje")
    expect(p.locator("main")).to_contain_text("10.000")
    p.context.set_offline(True)
    sair_e_voltar(p)
    expect(tranca(p)).to_contain_text("Sem conexão")
    medir(p, "digital-sem-internet")
    tranca(p).get_by_role("button", name="Incluir lançamento").click()
    expect(p.locator("main")).to_contain_text("Você pode incluir lançamentos")
    assert "10.000" not in p.locator("body").inner_text()
    p.context.set_offline(False)


def test_desligar_pede_a_digital(celular):
    p = celular
    ligar(p)
    p.digital(False)
    p.get_by_role("button", name="Desligar: este celular").click()
    expect(aviso(p)).to_contain_text("não foi confirmada")
    p.digital(True)
    p.get_by_role("button", name="Desligar: este celular").click()
    expect(aviso(p)).to_contain_text("Digital desligada")
    expect(p.get_by_role("button", name="Ligar neste celular")).to_be_visible()


def test_quem_desiste_de_ligar_continua_como_estava(celular):
    p = celular
    p.digital(False)
    p.get_by_role("button", name="Ligar neste celular").click()
    expect(aviso(p)).to_contain_text("não foi confirmada")
    expect(p.get_by_role("button", name="Ligar neste celular")).to_be_visible()


def test_no_computador_nao_oferece_mas_desliga_a_do_celular(celular, chrome, servidor):
    p = celular
    ligar(p)
    c = chrome.new_context(base_url=servidor, viewport=dict(width=1280, height=900), locale="pt-BR")
    m = c.new_page()
    m.set_default_timeout(5000)
    m.goto("/")
    m.get_by_role("link", name="Fazer login com o Google").click()
    expect(m.get_by_role("heading", name="Hoje", level=1)).to_be_visible()
    m.goto("/#ajustes")
    expect(m.get_by_role("heading", name="Digital para entrar")).to_be_visible()
    expect(m.get_by_role("button", name="Ligar neste celular")).to_have_count(0)
    foto(m, "digital-computador")
    m.get_by_role("button", name="Desligar: celular").click()
    expect(aviso(m)).to_contain_text("Digital desligada")
    expect(m.get_by_role("heading", name="Digital para entrar")).to_have_count(0)
    c.close()


def sempre(p):
    ligar(p)
    p.get_by_label("Pedir de novo").select_option(label="Sempre que eu abrir")
    expect(aviso(p)).to_contain_text("Mudança salva")
    p.digital(False)  # se pedir, fica trancado e o teste vê


def test_atualizar_nao_e_sair(celular):
    """O ícone de atualizar e o recarregar do navegador não pedem a digital de novo."""
    p = celular
    sempre(p)
    p.get_by_role("button", name="Atualizar a página").click()
    expect(aviso(p)).to_contain_text("Atualizado")
    p.wait_for_timeout(500)
    expect(tranca(p)).to_have_count(0)
    p.reload()
    expect(p.locator("main")).to_contain_text("Este celular")
    p.wait_for_timeout(500)
    expect(tranca(p)).to_have_count(0)
    sair_e_voltar(p)  # sair de verdade continua pedindo
    expect(tranca(p)).to_be_visible()


def test_recarregar_trancado_continua_trancado(celular):
    p = celular
    sempre(p)
    sair_e_voltar(p)
    expect(tranca(p).get_by_role("alert")).to_be_visible()
    p.reload()
    expect(tranca(p)).to_be_visible()
    assert p.evaluate("fetch('/api/inicio').then(r => r.status)") == 423


def test_recarga_antiga_nao_vale(celular):
    """A marca de que foi só uma atualização vale por poucos segundos."""
    p = celular
    sempre(p)
    p.add_init_script("{ const n = Date.now; Date.now = () => n() + 60000; }")
    p.reload()
    expect(tranca(p)).to_be_visible()
