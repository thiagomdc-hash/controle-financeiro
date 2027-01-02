"""Os três tipos numa conta só e a transferência entre eles, no Chrome. Bancos, pessoas e valores inventados."""
import pytest

from testes.test_historico import dia, planilha
from testes.test_navegador import abrir_conta, abrir, dono_escolhido, escolher_conta, aviso, expect, foto, incluir_conta, pagina, saldo, servidor  # noqa: F401
from testes.test_navegador_bancos import banco
from testes.test_navegador_cadastro import conta
from testes.test_navegador_historico import cabe, enviar

pytestmark = pytest.mark.navegador
R = "R$\u00a0"


@pytest.fixture
def cadastro(pagina):
    """Itaú da Ana tem as duas partes, e o do Bruno só a conta corrente."""
    p = pagina
    hoje = p.evaluate("fetch('/api/inicio').then(r => r.json())")["hoje"]
    a, m = int(hoje[:4]), int(hoje[5:7])
    enviar(p, planilha([dia(a, m), "Itaú | Ana", 2000, 50000], [dia(a, m), "Itaú | Bruno", 1000, None]))
    p.get_by_role("button", name="Gravar ").click()
    p.get_by_role("button", name="Contas cadastradas").click()
    expect(p.locator(".cad img").first).to_be_visible()
    return p


def tipos(p, linha):
    return [t.split("\n") for t in p.locator(".cad:not(.titulos)").nth(linha).locator(".tipos li").all_inner_texts()]


def campo_da_conta(j, nome, rotulo):
    return j.get_by_role("combobox", name=f"{nome} " + dict(De="de origem", Para="de destino")[rotulo], exact=True)


def lado(j, rotulo, conta_, tipo):
    """`conta_`: "Itaú, Ana" é a conta da Ana no Itaú. Só o banco, quando ele tem uma conta só."""
    banco_, _, de_quem = conta_.partition(", ")
    for nome, valor in (("Banco", banco_), ("Conta", de_quem), ("Tipo de conta", tipo)):
        if valor:
            campo_ = campo_da_conta(j, nome, rotulo)
            escolher_conta(campo_, valor) if nome == "Conta" else campo_.select_option(label=valor)


def escolhido(j, rotulo):
    banco_, de_quem, tipo = [dono_escolhido(campo_da_conta(j, n, rotulo)) for n in ("Banco", "Conta", "Tipo de conta")]
    return [f"{banco_}, {de_quem}", tipo]


def por_dialogo(p, de, para, valor):
    j = p.get_by_role("dialog", name="Transferir")
    j.get_by_label("Valor em reais").press_sequentially(valor)
    lado(j, "De", *de)
    lado(j, "Para", *para)
    return j


def medir(p, j, nome):
    for largura in (320, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        assert j.evaluate("d => d.scrollWidth <= d.clientWidth")
        cortados = j.evaluate("""d => [...d.querySelectorAll(".troca select")].filter((s) => s.offsetWidth).filter((s) => {
            const c = document.createElement("canvas").getContext("2d"), e = getComputedStyle(s); c.font = e.font;
            return c.measureText(s.selectedOptions[0].textContent).width + parseFloat(e.paddingLeft) + 22 > s.clientWidth;
        }).map((s) => s.selectedOptions[0].textContent)""")
        assert cortados == [], (largura, cortados)
        foto(p, f"{nome}-{largura}")


def test_incluir_com_os_tres_tipos_e_transferir(cadastro):
    p = cadastro
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    banco(j).fill("nubank")
    j.locator("#achados button").first.click()
    j.get_by_label("Titular").fill("Ana")
    expect(j.get_by_label("Saldo: Poupança")).to_be_hidden()
    j.get_by_label("Saldo: Conta corrente").press_sequentially("200000")
    j.get_by_label("Poupança", exact=True).check()
    expect(j.get_by_label("Saldo: Poupança")).to_be_focused()
    j.get_by_label("Investimento", exact=True).check()
    j.get_by_label("Saldo: Investimento").press_sequentially("500000")
    medir(p, j, "tipos-incluir")
    j.get_by_role("button", name="Salvar").click()
    expect(aviso(p)).to_contain_text("Nubank, Ana: conta incluída")
    assert tipos(p, 1) == [["Conta corrente", R + "2.000,00"], ["Poupança", R + "0,00"], ["Investimento", R + "5.000,00"]]
    antes = saldo(p)
    p.get_by_role("button", name="Transferir: Nubank").click()
    j = por_dialogo(p, ("Nubank, Ana", "Conta corrente"), ("Nubank, Ana", "Investimento"), "50000")
    expect(j.locator(".depois")).to_contain_text(f"{R}2.000,00 → {R}1.500,00")
    medir(p, j, "tipos-transferir")
    j.get_by_role("button", name="Inverter").click()
    expect(j.locator(".depois li").first).to_contain_text(f"{R}5.000,00 → {R}4.500,00")
    j.get_by_role("button", name="Inverter").click()
    j.get_by_role("button", name="Transferir").click()
    expect(aviso(p)).to_contain_text("de Nubank A: Conta corrente para Nubank A: Investimento")
    assert tipos(p, 1) == [["Conta corrente", R + "1.500,00"], ["Poupança", R + "0,00"], ["Investimento", R + "5.500,00"]]
    assert saldo(p) == antes
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator(".cad:not(.titulos)").nth(1).locator(".tipos")).to_contain_text(R + "2.000,00")
    for largura in (320, 390, 820, 1100, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"tipos-lista-{largura}")
    p.goto("/#lancamentos")
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog")
    j.get_by_role("combobox", name="Banco", exact=True).select_option(label="Nubank")
    assert "Investimento" in j.get_by_role("combobox", name="Tipo de conta", exact=True).locator("option").all_inner_texts()


def test_transferir_em_conta_da_planilha(cadastro):
    p = cadastro
    p.get_by_role("button", name="Transferir: Itaú | Ana").click()
    j = por_dialogo(p, ("Itaú, Ana", "Conta corrente"), ("Itaú, Ana", "Investimento"), "30000")
    j.get_by_role("button", name="Transferir").click()
    expect(j).to_have_count(0)
    assert tipos(p, 0) == [["Conta corrente", R + "1.700,00"], ["Investimento", R + "50.300,00"]]
    assert p.locator(".cad:not(.titulos)").count() == 2  # não aparece uma conta a mais
    p.get_by_role("button", name="Transferir: Itaú | Bruno").click()
    j = por_dialogo(p, ("Itaú, Bruno", "Conta corrente"), ("Itaú, Ana", "Investimento"), "10000")
    j.get_by_role("button", name="Transferir").click()
    expect(j).to_have_count(0)
    assert tipos(p, 0)[1] == ["Investimento", R + "50.400,00"] and tipos(p, 1) == [["Conta corrente", R + "900,00"]]
    p.get_by_role("button", name="Voltar").click()
    expect(p.locator("main .hero")).to_have_text("R$53.000,00")  # a abertura informada não muda
    expect(p.locator(".mc").filter(has_text="Itaú").filter(has=p.get_by_role("img", name="Titular: Ana"))).to_contain_text(f"Agora: {R}52.100,00")
    cabe(p)
    p.goto("/#hoje")
    expect(p.get_by_role("link", name="Escolher o que entra em Hoje")).to_be_visible()


def test_lancamento_pergunta_o_tipo_e_hoje_acompanha(cadastro):
    """Para conta corrente, o dinheiro segue no saldo do dia. Para investimento, sai dele e vira aporte."""
    p = cadastro
    p.goto("/#do-historico")
    p.get_by_label("Itaú | Ana").check()
    p.get_by_label("Itaú | Bruno").uncheck()
    p.get_by_role("button", name="Usar em Hoje").click()
    hero = p.locator("main .hero")
    expect(hero).to_have_text("R$2.000,00")

    def transferir(valor, para):
        p.get_by_role("button", name="Incluir lançamento").click()
        j = p.get_by_role("dialog")
        j.get_by_role("button", name="Transferência").click()
        j.get_by_label("Valor em reais").press_sequentially(valor)
        lado(j, "De", "Itaú, Ana", "Conta corrente")
        if not para:
            j.get_by_role("button", name="Salvar").click()
            expect(j.locator(".erro")).to_have_text("Escolha para onde vai o dinheiro.")
            campo_da_conta(j, "Banco", "Para").select_option(label="Itaú")
            escolher_conta(campo_da_conta(j, "Conta", "Para"), "Ana")
            j.get_by_role("button", name="Salvar").click()
            expect(j.locator(".erro")).to_have_text("Escolha o tipo da conta que recebe o dinheiro.")
            return j.get_by_role("button", name="Cancelar").click()
        lado(j, "Para", *para)
        return j

    transferir("100", None)  # o app não escolhe sozinho
    j = transferir("10000", ("Itaú, Bruno", "Investimento"))
    expect(j).to_contain_text("Entra no total aplicado e no cálculo do rendimento. Sai do saldo do dia a dia.")
    medir(p, j, "lancar-transferencia")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(hero).to_have_text("R$1.900,00")
    feito = p.locator("main li").filter(has_text="Aporte")
    expect(feito).to_contain_text("para Itaú B: Investimento")
    abrir(p, "Últimos lançamentos")
    feito.locator("button").click()  # era para a conta corrente: corrige pelo próprio lançamento
    assert (escolhido(j, "De"), escolhido(j, "Para")) == (["Itaú, Ana", "Conta corrente"], ["Itaú, Bruno", "Investimento"])
    lado(j, "Para", "Itaú, Bruno", "Conta corrente")
    expect(j).to_contain_text("O dinheiro só muda de conta.")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(hero).to_have_text("R$3.000,00")  # a conta do Bruno entrou em Hoje, com os 1.000 que já tinha
    expect(feito).to_have_count(0)


def test_acrescentar_e_tirar_um_tipo(cadastro):
    p = cadastro
    p.get_by_role("button", name="Editar: Itaú | Ana").click()
    j = p.get_by_role("dialog", name="Editar conta")
    expect(j.get_by_label("Conta corrente", exact=True)).to_be_checked()
    expect(j.get_by_label("Poupança", exact=True)).not_to_be_checked()
    j.get_by_label("Poupança", exact=True).check()
    j.get_by_label("Saldo: Poupança").press_sequentially("10000")
    medir(p, j, "tipos-editar")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert tipos(p, 0) == [["Conta corrente", R + "2.000,00"], ["Poupança", R + "100,00"], ["Investimento", R + "50.000,00"]]
    expect(p.locator(".cad:not(.titulos)")).to_have_count(2)
    p.get_by_role("button", name="Editar: Itaú, Ana").click()
    j.get_by_label("Poupança", exact=True).uncheck()
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert").last).to_have_text(f"Poupança ainda tem {R}100,00. Transfira o valor antes de tirar.")
    j.get_by_role("button", name="Cancelar").click()
    p.get_by_role("button", name="Transferir: Itaú, Ana").click()
    t = por_dialogo(p, ("Itaú, Ana", "Poupança"), ("Itaú, Ana", "Conta corrente"), "10000")
    t.get_by_role("button", name="Transferir").click()
    expect(t).to_have_count(0)
    p.get_by_role("button", name="Editar: Itaú, Ana").click()
    j.get_by_label("Poupança", exact=True).uncheck()
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert [t[0] for t in tipos(p, 0)] == ["Conta corrente", "Investimento"]


def test_sem_historico_tambem_transfere_e_arquiva(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    incluir_conta(p, "Bolso", "0", tipo="Carteira")
    abrir_conta(p, "Bolso")
    p.get_by_role("button", name="Transferir: Bolso").click()
    j = p.get_by_role("dialog", name="Transferir")
    expect(campo_da_conta(j, "Banco", "De").locator("option:checked")).to_have_text("Bolso")
    expect(j.get_by_label("Tipo de conta de origem")).to_be_hidden()  # dinheiro em espécie não tem tipo
    j.get_by_role("button", name="Inverter").click()
    j.get_by_label("Valor em reais").press_sequentially("2500")
    j.get_by_role("button", name="Transferir").click()
    expect(j).to_have_count(0)
    expect(p.locator("main li").filter(has_text="Bolso")).to_contain_text(R + "25,00")
    abrir_conta(p, "Bolso")
    p.get_by_role("button", name="Editar: Bolso").click()
    e = p.get_by_role("dialog", name="Editar conta")
    e.get_by_role("button", name="Arquivar").click()
    expect(e.get_by_role("alert").last).to_contain_text("o saldo precisa ser zero")


def test_conta_corrente_negativa(pagina):
    p = pagina
    p.goto("/#contas")
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Nome").fill("Azul")
    j.get_by_label("Saldo: Conta corrente").press_sequentially("15000")
    j.get_by_role("button", name="Está negativo").click()
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert saldo(p) == -15000


def test_conta_de_terceiro(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    p.goto("/#hoje")
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Transferência").click()
    j.get_by_label("Valor em reais").press_sequentially("20000")
    expect(j.get_by_label("Categoria")).to_be_hidden()
    j.get_by_label("Conta de terceiro").check()
    expect(campo_da_conta(j, "Banco", "Para")).to_be_hidden()
    expect(j.get_by_label("Para quem foi enviado")).to_be_focused()
    expect(j).to_contain_text("O dinheiro sai das suas contas e conta nos gastos do mês")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro")).to_have_text("Escreva para quem foi enviado.")
    j.get_by_label("Para quem foi enviado").fill("Carlos Lima")
    j.get_by_label("Categoria").select_option(label="Moradia")
    medir(p, j, "terceiro")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(p.locator("main .hero")).to_have_text("R$800,00")
    linha = p.locator("main li").filter(has_text="Carlos Lima")
    for texto in ("Para Carlos Lima", "Moradia", "Conta de terceiro"):
        expect(linha).to_contain_text(texto)
    abrir(p, "Últimos lançamentos")
    linha.locator("button").first.click()
    expect(j.get_by_label("Conta de terceiro")).to_be_checked()
    expect(j.get_by_label("Para quem foi enviado")).to_have_value("Carlos Lima")
    expect(j.get_by_label("Categoria").locator("option:checked")).to_have_text("Moradia")
    j.get_by_label("Conta de terceiro").uncheck()  # era para a própria poupança
    lado(j, "Para", "Banco Azul", "Poupança")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(linha).to_have_count(0)
    assert saldo(p) == 100000
    expect(p.locator("main li").filter(has_text="Dinheiro guardado")).to_contain_text("Banco Azul: Conta corrente para Banco Azul: Poupança")
