"""Banco, conta e tipo em campos separados, em toda janela que escolhe uma conta. Valores inventados."""
import pytest

from testes.test_navegador import abrir, dono_escolhido, donos, escolher_conta, expect, foto, incluir_conta, pagina, servidor  # noqa: F401
from testes.test_navegador_cartoes import medir, nova
from testes.test_navegador_entra_em import contas
from testes.test_navegador_painel import enviar

pytestmark = pytest.mark.navegador


def campos(j, qual=""):
    return [j.get_by_role("combobox", name=f"{n}{qual and ' ' + qual}", exact=True) for n in ("Banco", "Conta", "Tipo de conta")]


def escolhidos(j, qual=""):
    return [dono_escolhido(c) for c in campos(j, qual)]


def preencher(j, qual, banco, dono, tipo=None):
    b, c, t = campos(j, qual)
    b.select_option(label=banco)
    escolher_conta(c, dono)
    if tipo:
        t.select_option(label=tipo)


def lista(c):
    return c.locator("option").all_inner_texts()


@pytest.fixture
def casa(pagina):
    """Dois titulares no Itaú, um com os três tipos, e uma conta só no Nubank. A da Ana no Itaú tem número."""
    p = pagina
    cadastro = lambda banco, titular, *tipos, numero="": enviar(p, "cadastros", dict(nome="", instituicao=banco, apelido="", titular=titular, data_inicial="2026-01-01", tipos=[dict(tipo=t, saldo=v) for t, v in tipos], agencia="", numero=numero, mudancas=[], sem_dados=False))
    cadastro("60701190", "Ana", ("corrente", 200000), ("poupanca", 50000), ("investimento", 900000), numero="12345-6")
    cadastro("60701190", "Bruno", ("corrente", 70000))
    cadastro("18236120", "Ana", ("corrente", 30000))
    p.goto("/#hoje")
    p.reload()
    return p


def test_gasto_escolhe_banco_conta_e_tipo(casa):
    p = casa
    j = nova(p)
    banco, conta, tipo = campos(j)
    assert [x.strip() for x in lista(banco)] == ["Escolha o banco", "Itaú", "Nubank"]
    banco.select_option(label="Nubank")
    assert escolhidos(j) == ["Nubank", "Ana", "Conta corrente"]  # só há uma: já vem escolhida
    banco.select_option(label="Itaú")
    assert donos(conta) == ["Ana", "Bruno"] and lista(conta) == ["Escolha a conta", "A 12345-6", "B Sem número"]
    j.get_by_label("Valor em reais").press_sequentially("1000")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_have_text("Escolha a conta.")
    escolher_conta(conta, "Ana")
    assert lista(tipo) == ["Escolha o tipo", "Conta corrente", "Poupança", "Investimento"]
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_have_text("Escolha o tipo de conta.")
    tipo.select_option(label="Poupança")
    medir(p, "tres-gasto")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert contas(p)["Itaú, Ana", "poupanca"] == 49000


def test_receita_e_transferencia_tem_os_tres(casa):
    p = casa
    j = nova(p, "Receita")
    preencher(j, "que recebe", "Itaú", "Bruno")
    assert escolhidos(j, "que recebe") == ["Itaú", "Bruno", "Conta corrente"]
    medir(p, "tres-receita")
    j.get_by_role("button", name="Transferência", exact=True).click()
    preencher(j, "de origem", "Itaú", "Ana", "Investimento")
    preencher(j, "de destino", "Itaú", "Bruno", "Investimento")
    j.get_by_label("Valor em reais").press_sequentially("10000")
    medir(p, "tres-transferencia")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert (contas(p)["Itaú, Ana", "investimento"], contas(p)["Itaú, Bruno", "investimento"]) == (890000, 10000)


def test_cartao_e_fatura_tem_os_tres_sem_investimento(casa):
    p = casa
    p.goto("/#cartoes")
    p.get_by_role("button", name="Cadastrar cartão").first.click()
    j = p.get_by_role("dialog", name="Cadastrar cartão")
    j.get_by_label("Nome do cartão").fill("Roxo")
    preencher(j, "que paga", "Itaú", "Ana")
    assert lista(campos(j, "que paga")[2]) == ["Escolha o tipo", "Conta corrente", "Poupança"]
    campos(j, "que paga")[2].select_option(label="Conta corrente")
    medir(p, "tres-cartao")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    c = d["cartoes"][0]
    assert next(x["nome"] for x in d["contas"] if x["id"] == c["conta_id"]) == "Itaú, Ana: Conta corrente"
    enviar(p, "lancamentos", dict(tipo="gasto", cartao_id=c["id"], valor=5000, data=d["hoje"], descricao="Livro", pedido="pedido-do-livro"))
    p.reload()
    p.get_by_role("button", name="Pagar fatura: Roxo").first.click()
    j = p.get_by_role("dialog", name="Pagar fatura")
    assert escolhidos(j, "que paga") == ["Itaú", "Ana", "Conta corrente"]
    medir(p, "tres-pagar")


def test_sem_internet_tambem(casa):
    p = casa
    expect(p.locator("main .hero")).to_have_text("R$3.000,00")
    p.wait_for_timeout(300)  # as contas ficam guardadas no aparelho
    p.context.set_offline(True)
    p.reload()
    expect(p.get_by_text("Sem conexão. Você pode incluir")).to_be_visible()
    j = nova(p)
    banco, conta, tipo = campos(j)
    assert [x.strip() for x in lista(banco)] == ["Escolha o banco", "Itaú", "Nubank"]
    banco.select_option(label="Itaú")
    escolher_conta(conta, "Bruno")
    assert escolhidos(j) == ["Itaú", "Bruno", "Conta corrente"]


def test_filtro_de_lancamentos_por_banco_conta_e_tipo(casa):
    p = casa
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    ids = {c["nome"]: c["id"] for c in d["contas"]}
    for nome, conta in (("Padaria", "Itaú, Ana: Conta corrente"), ("Reserva", "Itaú, Ana: Poupança"), ("Farmácia", "Itaú, Bruno"), ("Livro", "Nubank, Ana")):
        certa = next(i for n, i in ids.items() if n.startswith(conta))
        enviar(p, "lancamentos", dict(tipo="gasto", conta_id=certa, valor=1000, data=d["hoje"], descricao=nome, pedido=f"pedido-{nome}"))
    p.goto("/#lancamentos")
    p.reload()
    p.get_by_role("button", name="Conta, categoria e busca").click()
    f = p.locator(".busca-l")
    banco, conta, tipo = campos(f)
    vistos = lambda *nomes: [expect(p.locator("main li").filter(has_text=n)).to_have_count(1 if n in nomes else 0) for n in ("Padaria", "Reserva", "Farmácia", "Livro")]
    vistos("Padaria", "Reserva", "Farmácia", "Livro")
    expect(conta).to_be_disabled()  # primeiro o banco
    banco.select_option(label="Itaú")
    vistos("Padaria", "Reserva", "Farmácia")
    assert lista(conta) == ["Todas", "A 12345-6", "B Sem número"]
    escolher_conta(conta, "Ana")
    vistos("Padaria", "Reserva")
    tipo.select_option(label="Poupança")
    vistos("Reserva")
    medir(p, "tres-filtro", ".busca-l")
    banco.select_option(label="Todos")
    tipo.select_option(label="Conta corrente")
    vistos("Padaria", "Farmácia", "Livro")
    assert p.evaluate("fetch('/api/lancamentos?conta=999999').then(r => r.json())")["itens"] == []


def test_a_conta_aparece_com_banco_marcador_e_numero(casa):
    """O titular não vem escrito: quem diz é o marcador. O leitor de tela fala o nome."""
    p = casa
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    ana = next(c["id"] for c in d["contas"] if c["nome"] == "Itaú, Ana: Conta corrente")
    enviar(p, "lancamentos", dict(tipo="gasto", conta_id=ana, valor=1000, data=d["hoje"], descricao="Padaria", pedido="pedido-padaria"))
    p.reload()
    abrir(p, "Saldos e contas")
    nomes = p.locator(".conta-s .nome-s b")  # nas listas, o marcador e o número têm lugar próprio
    assert nomes.all_inner_texts() == ["Itaú", "Itaú", "Nubank"]
    assert p.locator(".conta-s .selo").all_inner_texts() == ["A", "B", "A"]
    expect(p.locator(".conta-s").first.get_by_role("img", name="Titular: Ana")).to_be_visible()
    medir(p, "marca-hoje")
    for tela in ("hoje", "lancamentos", "contas", "investimentos"):
        p.goto(f"/#{tela}")
        p.wait_for_timeout(500)
        foto(p, f"marca-{tela}")
        assert "Itaú, Ana" not in p.locator("main").inner_text(), tela
    p.goto("/#lancamentos")
    expect(p.locator(".it").first).to_contain_text("Itaú A 12345-6")
    p.get_by_role("button", name="Esconder os valores").click()
    expect(p.locator("main")).not_to_contain_text("12345-6")
