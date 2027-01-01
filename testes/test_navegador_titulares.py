"""A tela Titulares no Chrome. Pessoas e contas inventadas."""
import pytest

from testes.test_navegador import aviso, expect, foto, incluir_conta, pagina, servidor  # noqa: F401
from testes.test_navegador_cartoes import medir

pytestmark = pytest.mark.navegador


@pytest.fixture
def lista(pagina):
    p = pagina
    for nome in ("Conta Azul", "Conta Verde", "Conta Lilás"):
        incluir_conta(p, nome, "100000")
    p.goto("/#contas")
    p.get_by_role("button", name="Titulares").click()
    expect(p.get_by_role("heading", name="Titulares")).to_be_visible()
    return p


def linha(p, nome):
    return p.locator(".cad.pt:not(.titulos)").filter(has=p.locator("b", has_text=nome))


def incluir(p, nome, *contas):
    p.get_by_role("button", name="Incluir titular").click()
    j = p.get_by_role("dialog", name="Incluir titular")
    j.get_by_label("Nome").fill(nome)
    for c in contas:
        j.get_by_role("checkbox", name=c).check()
    return j


def salvar(j):
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)


def test_incluir_dar_contas_e_desfazer(lista):
    p = lista
    expect(p.locator(".pergunta")).to_contain_text("3 contas sem titular.")
    j = incluir(p, "Ana Souza", "Conta Azul")
    expect(j.locator(".selo.grande")).to_have_text("AS")
    medir(p, "titular-janela")
    salvar(j)
    expect(linha(p, "Ana Souza")).to_contain_text("Conta Azul")
    salvar(incluir(p, "Bruno"))  # pode não ter conta ainda
    expect(linha(p, "Bruno")).to_contain_text("Nenhuma conta ainda")
    p.get_by_role("button", name="Definir titulares").click()
    j = p.get_by_role("dialog", name="De quem são estas contas?")
    j.get_by_label("Titular: Conta Verde").select_option(label="Bruno")
    medir(p, "titular-definir")
    salvar(j)
    expect(linha(p, "Bruno")).to_contain_text("Conta Verde")
    medir(p, "titulares", "main")
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(linha(p, "Bruno")).to_contain_text("Nenhuma conta ainda")
    p.reload()
    expect(p.get_by_role("heading", name="Hoje", level=1).or_(p.get_by_role("heading", name="Contas", level=1))).to_be_visible()
    assert p.evaluate("fetch('/api/historico').then(r => r.json()).then(d => d.pessoas)") == ["Ana Souza", "Bruno"]


def test_renomear_juntar_e_tirar(lista):
    p = lista
    salvar(incluir(p, "Ana", "Conta Azul"))
    salvar(incluir(p, "Bruno", "Conta Verde"))
    cor = linha(p, "Ana").locator(".selo").get_attribute("class")
    p.get_by_role("button", name="Editar: Ana").click()
    j = p.get_by_role("dialog", name="Editar titular")
    j.get_by_label("Nome").fill("Ana Lima")
    salvar(j)
    expect(linha(p, "Ana Lima")).to_contain_text("Conta Azul")
    assert linha(p, "Ana Lima").locator(".selo").get_attribute("class") == cor and linha(p, "Ana Lima").locator(".selo").inner_text() == "AL"
    p.get_by_role("button", name="Editar: Ana Lima").click()
    j.get_by_label("Nome").fill("bruno")
    expect(j.locator(".junta")).to_contain_text("Bruno já está na lista.")
    j.get_by_role("button", name="Juntar").click()
    expect(linha(p, "Ana Lima")).to_have_count(0)
    expect(linha(p, "Bruno")).to_contain_text("2 contas")
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(linha(p, "Ana Lima")).to_contain_text("Conta Azul")
    p.get_by_role("button", name="Editar: Ana Lima").click()
    j.get_by_role("button", name="Remover").click()
    expect(linha(p, "Ana Lima")).to_have_count(0)
    expect(p.locator(".pergunta")).to_contain_text("2 contas sem titular.")


def test_ver_as_contas_de_uma_pessoa(lista):
    p = lista
    salvar(incluir(p, "Ana", "Conta Azul", "Conta Lilás"))
    salvar(incluir(p, "Bruno", "Conta Verde"))
    p.get_by_role("button", name="Ver contas: Ana").click()
    expect(p.get_by_role("heading", name="Contas cadastradas")).to_be_visible()
    expect(p.locator(".cad:not(.titulos)")).to_have_count(2)
    medir(p, "cadastradas", "main")
