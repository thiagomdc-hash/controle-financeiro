"""Acesso compartilhado, nas telas."""
import re

import httpx
import pytest
from playwright.sync_api import expect

from testes.test_navegador import foto, incluir_conta, lancar, pagina, servidor  # noqa: F401

pytestmark = pytest.mark.navegador
MUDA = re.compile(r"^(\+|Inclu|Edita|Exclu|Tirar|Paga|Transferir$|Ajustar|Arquiv|Reativ|Reabr|Inform|Corrig|Apagar|Enviar|Salvar|Gravar|Cadastr|Convid|Mudar|Defin|Preench|Escolher planilha|Usar|Marcar|Trocar|Conectar|Abrir investimentos)")


@pytest.fixture
def entrar_como(chrome, servidor):
    """Outro aparelho, com outra pessoa."""
    abertos = []

    def abrir(email, largura=390):
        c = chrome.new_context(base_url=servidor, viewport=dict(width=largura, height=844), locale="pt-BR")
        p = c.new_page()
        p.set_default_timeout(5000)
        p.erros = []
        p.on("pageerror", lambda e: p.erros.append(str(e)))
        p.goto(f"/entrar?email={email}")
        abertos.append((c, p))
        return p
    yield abrir
    for c, p in abertos:
        assert p.erros == []
        c.close()


def convidar(p, email="caio@exemplo.com", pode=None):
    p.goto("/#ajustes")
    p.get_by_role("button", name="Convidar").click()
    d = p.get_by_role("dialog", name="Convidar para esta base")
    d.get_by_label("Gmail da pessoa").fill(email)
    if pode:
        d.get_by_role("button", name=pode).click()
    d.get_by_role("button", name="Liberar").click()
    expect(d).to_have_count(0)


@pytest.mark.parametrize("largura", [320, 390, 1280])
def test_convidar_mudar_e_tirar(pagina, largura):
    p = pagina
    p.set_viewport_size(dict(width=largura, height=844))
    p.goto("/#ajustes")
    gente = p.get_by_role("list", name="Quem usa esta base")
    expect(gente).to_contain_text("Ana, você")
    expect(gente).to_contain_text("Criou esta base")
    p.get_by_role("button", name="Convidar").click()
    d = p.get_by_role("dialog", name="Convidar para esta base")
    d.get_by_role("button", name="Liberar").click()
    expect(d.get_by_role("alert")).to_have_text("Escreva o Gmail da pessoa.")
    expect(d).to_contain_text("Inclui, corrige e exclui lançamentos")
    d.get_by_role("button", name="Só vê").click()
    expect(d).to_contain_text("Não inclui nem muda nada.")
    foto(p, f"convidar-{largura}")
    d.get_by_role("button", name="Cancelar").click()
    convidar(p)
    expect(gente).to_contain_text("Lança e edita. Ainda não entrou")
    foto(p, f"gente-{largura}")
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    p.get_by_role("button", name="Mudar: caio").click()
    d = p.get_by_role("dialog", name="Acesso de caio")
    expect(d.get_by_label("Gmail da pessoa")).to_be_disabled()
    d.get_by_role("button", name="Só vê").click()
    d.get_by_role("button", name="Salvar").click()
    expect(gente).to_contain_text("Só vê. Ainda não entrou")
    p.get_by_role("button", name="Mudar: caio").click()
    p.get_by_role("button", name="Tirar o acesso").click()
    expect(gente).not_to_contain_text("caio")


@pytest.mark.parametrize("largura", [390, 1280])
def test_quem_lanca_ve_de_quem_e_a_base_e_quem_lancou(pagina, entrar_como, largura):
    p = pagina
    incluir_conta(p, "Corrente", "1.000,00")
    p.goto("/#hoje")
    lancar(p, "50,00", "Feira")
    p.goto("/#lancamentos")
    expect(p.get_by_text("Feira")).to_be_visible()
    expect(p.get_by_text("lançado por")).to_have_count(0)  # base de uma pessoa só: nada muda
    convidar(p)
    c = entrar_como("caio@exemplo.com", largura)
    expect(c.get_by_text("Base de Ana", exact=True)).to_be_visible()
    lancar(c, "30,00", "Padaria")
    c.goto("/#lancamentos")
    expect(c.get_by_role("listitem").filter(has_text="Padaria")).to_contain_text("lançado por Caio")
    expect(c.get_by_role("listitem").filter(has_text="Feira")).to_contain_text("lançado por Ana")
    expect(c.get_by_text("Base de Ana", exact=True)).to_be_visible()
    foto(c, f"base-lanca-{largura}")
    assert c.evaluate("document.documentElement.scrollWidth <= innerWidth")
    c.goto("/#ajustes")
    expect(c.get_by_text("Você usa a base de Ana.")).to_be_visible()
    expect(c.get_by_role("button", name="Convidar")).to_have_count(0)
    expect(c.get_by_role("link", name="Abrir investimentos")).to_have_count(0)
    c.goto("/#investimentos")
    expect(c.get_by_text("Só Ana pode ligar bancos.")).to_be_visible()


@pytest.mark.parametrize("largura", [320, 390, 1280])
def test_quem_so_ve_nao_encontra_botao_de_mudar(pagina, entrar_como, servidor, largura):
    p = pagina
    incluir_conta(p, "Corrente", "1.000,00")
    p.goto("/#hoje")
    lancar(p, "50,00", "Feira")
    with httpx.Client(base_url=servidor, cookies={x["name"]: x["value"] for x in p.context.cookies()}, headers={"Origin": servidor}) as s:
        conta = s.get("/api/inicio").json()["contas"][0]["id"]
        dia = s.get("/api/inicio").json()["hoje"]
        k = s.post("/api/cartoes", json=dict(nome="Roxo", vence=10, melhor=3, conta_id=conta)).json()["id"]
        assert s.post("/api/lancamentos", json=dict(tipo="gasto", cartao_id=k, valor=500, data=dia, descricao="Livro", pedido="pedido-0003")).status_code == 200
        assert s.put(f"/api/historico/abertura/{dia[:7]}", json=dict(saldos=[dict(banco="Banco Um", parte="corrente", saldo=5000), dict(banco="Banco Um", parte="investimento", saldo=9000)])).status_code == 200
    convidar(p, pode="Só vê")
    c = entrar_como("caio@exemplo.com", largura)
    expect(c.get_by_text("Base de Ana, só para ver")).to_be_visible()
    foto(c, f"base-ve-hoje-{largura}")
    for tela in ("hoje", "lancamentos", "cartoes", "contas", "historico", "rendimento", "ajustes"):
        c.goto(f"/#{tela}")
        c.wait_for_load_state("networkidle")
        c.wait_for_timeout(150)
        foto(c, f"base-ve-{tela}-{largura}")
        nomes = [b.inner_text().strip() for b in c.locator("button:visible, a:visible, label.btn:visible").all()]
        assert [n for n in nomes if MUDA.match(n)] == [], tela
        assert c.evaluate("document.documentElement.scrollWidth <= innerWidth"), tela
    c.goto("/#lancamentos")
    c.get_by_role("button", name=re.compile("Feira")).click()
    d = c.get_by_role("dialog")
    expect(d.get_by_label("Descrição")).to_be_disabled()
    expect(d.get_by_role("button", name="Fechar")).to_be_visible()
    expect(d.get_by_role("button", name=re.compile("Salvar|Excluir|Nova categoria"))).to_have_count(0)
    foto(c, f"ver-lancamento-{largura}")


def test_acesso_tirado_volta_para_a_entrada(pagina, entrar_como):
    convidar(pagina)
    c = entrar_como("caio@exemplo.com")
    expect(c.get_by_text("Base de Ana", exact=True)).to_be_visible()
    pagina.get_by_role("button", name="Mudar: Caio").or_(pagina.get_by_role("button", name="Mudar: caio")).click()
    pagina.get_by_role("button", name="Tirar o acesso").click()
    expect(pagina.get_by_role("dialog")).to_have_count(0)
    c.get_by_role("button", name="Atualizar a página").click()
    expect(c.get_by_role("link", name="Fazer login com o Google")).to_be_visible()
