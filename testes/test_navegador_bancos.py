"""Banco no cadastro: busca com ícone, duas contas no mesmo banco, N/A e uma linha por conta. Pessoas e valores inventados."""
import pytest

from testes.test_historico import dia, planilha
from testes.test_navegador import aviso, expect, foto, pagina, servidor  # noqa: F401
from testes.test_navegador_cadastro import conta
from testes.test_navegador_historico import cabe, enviar

pytestmark = pytest.mark.navegador
PLANILHA = planilha(*[[dia(2027, 1), nome, corrente, investido] for nome, corrente, investido in (
    ("Itaú | Ana", 2000, 50000), ("Itaú | Bruno", 1000, None), ("BTG", None, 9000), ("BrasilPrev", None, 7000), ("Azul", 400, None))])


@pytest.fixture
def cadastro(pagina):
    p = pagina
    enviar(p, PLANILHA)
    p.get_by_role("button", name="Gravar ").click()
    p.get_by_role("button", name="Contas cadastradas").click()
    expect(p.locator(".cad img").first).to_be_visible()
    return p


def banco(j):
    return j.get_by_role("combobox", name="Banco")


def test_uma_linha_por_conta_com_icone(cadastro):
    p = cadastro
    assert p.locator(".cad:not(.titulos) .quem-e").evaluate_all("es => es.map(e => (e.querySelector('b') ?? e).textContent)") == [
        "Itaú", "BTG Pactual", "BrasilPrev", "Itaú", "Azul"]  # do maior saldo para o menor
    assert p.locator(".cad:not(.titulos) .tit").all_inner_texts()[0].endswith("Ana")  # o titular diferencia as duas do Itaú
    assert p.locator(".cad img").first.evaluate("async i => { await i.decode(); return i.naturalWidth; }") > 0
    expect(conta(p, "BrasilPrev").locator(".ban")).to_have_text("N/A")  # sugestão, até alguém mudar
    expect(conta(p, "Azul").locator(".logo")).to_have_text("A")
    p.get_by_role("group", name="Titular").get_by_role("button", name="Ana").click()
    expect(p.locator(".cad:not(.titulos) b")).to_have_text(["Itaú"])
    p.get_by_role("group", name="Titular").get_by_role("button", name="Todos").click()
    for largura in (320, 390, 820, 1100, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"bancos-{largura}")
    p.get_by_role("button", name="Esconder os valores").click()
    assert "52.000" not in p.locator("#app").inner_text()


def test_busca_so_mostra_o_que_a_pessoa_digita(cadastro):
    p = cadastro
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    expect(banco(j)).to_be_focused()
    achados = j.locator("#achados")
    banco(j).click()
    expect(achados).to_be_hidden()  # a lista não abre sozinha nem mostra os bancos que a pessoa já tem
    banco(j).fill("itau")
    expect(achados.locator("button").first).to_contain_text("Itaú")
    expect(achados.locator("button").first).to_contain_text("341")
    assert achados.locator("button").count() <= 6
    for largura in (320, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        assert j.evaluate("d => d.scrollWidth <= d.clientWidth")
        foto(p, f"bancos-busca-{largura}")
    banco(j).press("Escape")
    expect(achados).to_be_hidden()
    expect(j).to_be_visible()  # Esc fecha só a lista
    banco(j).fill("")
    expect(achados).to_be_hidden()
    banco(j).fill("260")
    banco(j).press("ArrowDown")
    p.keyboard.press("Enter")
    expect(banco(j)).to_have_value("Nubank")
    expect(achados).to_be_hidden()
    expect(j.get_by_label("Apelido (opcional)")).to_be_visible()
    expect(j.locator(".qual img")).to_be_visible()


def test_duas_contas_no_mesmo_banco(cadastro):
    p = cadastro
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert").last).to_have_text("Escolha o banco ou dê um nome para a conta.")
    for dono, apelido in (("Ana", ""), ("Bruno", "")):
        banco(j).fill("nubank")
        j.locator("#achados button").first.click()
        j.get_by_label("Titular").fill(dono)
        j.get_by_role("button", name="Salvar").click()
        expect(j).to_have_count(0)
        p.get_by_role("button", name="Incluir conta").click()
    banco(j).fill("Nubank")
    j.get_by_label("Titular").fill("Bruno")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro")).to_have_text("Bruno já tem uma conta neste banco. Dê um apelido para diferenciar.")
    j.get_by_label("Apelido (opcional)").fill("salário")
    expect(j).to_contain_text("Nas outras telas: Nubank, salário, Bruno.")
    j.get_by_role("button", name="Salvar").click()
    expect(aviso(p)).to_contain_text("Nubank, salário, Bruno: conta incluída")
    expect(p.locator(".cad .quem-e b").filter(has_text="Nubank")).to_have_count(3)
    p.goto("/#lancamentos")
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog")
    j.get_by_role("combobox", name="Banco", exact=True).select_option(label="Nubank")
    assert {"A Sem número", "B Sem número", "B salário"} <= set(j.get_by_role("combobox", name="Conta", exact=True).locator("option").all_inner_texts())


def test_editar_banco_sugerido_e_nao_se_aplica(cadastro):
    p = cadastro
    p.get_by_role("button", name="Editar: BTG").click()
    j = p.get_by_role("dialog")
    expect(banco(j)).to_have_value("BTG Pactual")
    expect(j).to_contain_text("Na planilha: BTG.")
    j.get_by_label("Agência").fill("0001")
    na = j.get_by_label("Não se aplica (N/A)")
    na.check()
    expect(j.get_by_label("Agência")).to_be_disabled()
    expect(j.get_by_label("Agência")).to_have_value("")
    na.uncheck()
    expect(j.get_by_label("Agência")).to_have_value("0001")  # o que estava escrito volta
    na.check()
    j.get_by_role("button", name="Salvar").click()
    expect(aviso(p)).to_contain_text("BTG Pactual: mudança salva")
    expect(conta(p, "BTG Pactual").locator(".ban")).to_have_text("N/A")
    p.get_by_role("button", name="Voltar").click()
    expect(p.locator("main .hero")).to_have_text("R$69.400,00")  # o dinheiro não muda
    expect(p.locator(".mc").filter(has_text="BTG Pactual")).to_be_visible()


def test_banco_fora_da_lista_com_imagem_enviada(cadastro):
    from pathlib import Path
    p = cadastro
    p.get_by_role("button", name="Editar: Azul").click()
    j = p.get_by_role("dialog")
    banco(j).fill("Banco Azul da Vila")
    j.get_by_role("button", name="Usar").click()
    expect(j.get_by_label("Apelido (opcional)")).to_have_value("")  # o nome da planilha não vira apelido
    j.locator("input[type=file]").set_input_files(Path(__file__).parent.parent / "web/icones/192.png")
    expect(j.locator(".qual img")).to_be_visible()
    j.get_by_role("button", name="Salvar").click()
    linha = conta(p, "Banco Azul da Vila")
    expect(linha.locator("img.logo")).to_be_visible()
    p.reload()
    p.get_by_role("button", name="Contas cadastradas").click()
    expect(linha.locator("img.logo")).to_be_visible()


def test_carteira_nao_tem_banco(cadastro):
    p = cadastro
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Dinheiro em espécie").click()
    expect(banco(j)).to_have_count(0)
    j.get_by_label("Nome").fill("Bolso")
    j.get_by_role("button", name="Salvar").click()
    expect(conta(p, "Bolso")).to_contain_text("Sem agência")
