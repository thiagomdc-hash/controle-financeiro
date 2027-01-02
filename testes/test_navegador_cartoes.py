"""Listas, calendário, lançamento com forma de pagamento, cartões e a tela Lançamentos, no Chrome. Tudo inventado."""
import pytest

from testes.test_navegador import aviso, confirmar, expect, foto, incluir_conta, itens, lancar, pagina, por_dia_lancado, saldo, servidor  # noqa: F401
from testes.test_navegador_historico import cabe

pytestmark = pytest.mark.navegador
NB = "\u00a0"


@pytest.fixture
def comeco(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    incluir_conta(p, "Cofre", "500000", "Guardado")
    p.goto("/#lancamentos")
    return p


@pytest.fixture
def mesa(chrome, servidor):
    """No computador, com mouse: aqui aparece o calendário do app."""
    c = chrome.new_context(base_url=servidor, viewport=dict(width=1280, height=900), locale="pt-BR")
    p = c.new_page()
    p.set_default_timeout(5000)
    erros = []
    p.on("pageerror", lambda e: erros.append(str(e)))
    p.on("console", lambda m: erros.append(m.text) if "Content Security Policy" in m.text else None)
    p.goto("/")
    p.get_by_role("link", name="Fazer login com o Google").click()
    expect(p.get_by_role("heading", name="Hoje", level=1)).to_be_visible()
    yield p
    assert erros == []
    c.close()


def nova(p, tipo=None):
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog", name="Incluir lançamento")
    if tipo:
        j.get_by_role("button", name=tipo, exact=True).click()
    return j


def cadastrar(p, j, nome, vence, melhor):
    j.get_by_role("button", name="Cadastrar cartão").click()
    c = p.get_by_role("dialog", name="Cadastrar cartão")
    c.get_by_label("Nome do cartão").fill(nome)
    c.get_by_label("Dia do vencimento").select_option(value=str(vence))
    c.get_by_label("Melhor dia de compra").select_option(value=str(melhor))
    return c


def medir(p, nome, seletor="dialog[open]"):
    for largura in (320, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=900))
        cabe(p)
        assert p.evaluate("s => [...document.querySelectorAll(s)].every(d => d.scrollWidth <= d.clientWidth)", seletor), largura
        foto(p, f"{nome}-{largura}")


def test_lista_e_calendario_no_visual_do_app(mesa):
    p = mesa
    incluir_conta(p, "Banco Azul", "1000000")
    incluir_conta(p, "Cofre", "500000", "Guardado")
    p.goto("/#lancamentos")
    lancar(p, "100", "Fruta")
    j = nova(p)
    conta = j.get_by_role("combobox", name="Banco", exact=True)
    assert conta.evaluate("s => getComputedStyle(s).appearance") == "base-select"
    conta.click()
    estilo = conta.evaluate("s => { const e = getComputedStyle(s, '::picker(select)'); return [e.borderRadius, e.backgroundColor, e.borderTopColor]; }")
    assert estilo == ["0px", "rgb(255, 255, 255)", "rgb(17, 17, 17)"]
    foto(p, "lista-aberta")
    p.keyboard.press("Escape")
    expect(j).to_be_visible()  # Esc fecha só a lista
    j.get_by_role("button", name="Em aberto").click()
    data = j.get_by_label("Vence em")
    data.fill(p.evaluate("new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(new Date())"))
    hoje = data.input_value()
    j.get_by_role("button", name="Abrir o calendário").locator("visible=true").click()
    cal = data.locator("xpath=..").locator(".cal")
    expect(cal).to_be_visible()
    expect(cal.locator("[aria-pressed=true]")).to_have_attribute("data-dia", hoje)
    foto(p, "calendario-aberto")
    cal.get_by_role("button", name="Próximo mês").click()
    cal.locator("[data-dia]").first.click()
    expect(cal).to_be_hidden()
    assert data.input_value() > hoje and data.input_value().endswith("-01")
    expect(j).to_contain_text("Fica em aberto para 01/")
    j.get_by_role("button", name="Abrir o calendário").locator("visible=true").click()
    p.keyboard.press("Escape")
    expect(cal).to_be_hidden()
    expect(j).to_be_visible()


def test_calendario_respeita_o_limite(mesa):
    p = mesa
    p.get_by_role("button", name="Incluir conta").first.click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Dinheiro em espécie").click()
    j.locator(".abre-cal:visible").click()  # o saldo inicial não pode ser no futuro
    cal = j.locator(".cal:popover-open")
    cal.get_by_role("button", name="Próximo mês").click()
    assert cal.locator("[data-dia]:not(:disabled)").count() == 0


def test_gasto_no_cartao_da_compra_ao_pagamento(comeco):
    p = comeco
    j = nova(p)
    j.get_by_label("Valor em reais").press_sequentially("10000")
    j.get_by_label("Descrição").fill("Geladeira")
    j.get_by_label("Categoria").select_option(label="Moradia")
    expect(j.locator(".entra:visible")).to_contain_text("Conta nos gastos de")
    expect(j.locator(".entra:visible")).to_contain_text(f"Banco Azul: R${NB}10.000,00 → R${NB}9.900,00")
    medir(p, "gasto-conta")
    j.get_by_role("button", name="Cartão de crédito").click()
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_have_text("Cadastre um cartão para continuar.")
    c = cadastrar(p, j, "Nubank Ana", 10, 3)
    expect(c.locator(".entra")).to_contain_text("Compra em 02/03")
    expect(c).to_contain_text("O app não pede o número do cartão.")
    medir(p, "cadastro-cartao")
    c.get_by_role("button", name="Salvar").click()
    expect(c).to_have_count(0)
    expect(j.get_by_label("Cartão", exact=False).locator("option:checked").first).to_have_text("Nubank Ana")
    j.get_by_role("button", name="Parcelado").click()
    j.get_by_label("Parcelas").select_option(value="3")
    expect(j.locator(".entra:visible")).to_contain_text("A primeira entra na fatura que vence em")
    expect(j.locator(".entra:visible li")).to_have_count(3)
    expect(j.locator(".entra:visible li").first).to_contain_text("33,34")
    expect(j.locator(".entra:visible")).to_contain_text("Cada parcela conta nos gastos do mês em que a fatura dela vence.")
    medir(p, "gasto-cartao")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert saldo(p) == 1500000
    linha = p.locator(".it").filter(has_text="Geladeira, 1 de 3")
    expect(linha).to_contain_text("Nubank Ana")
    expect(linha).to_contain_text("No cartão, vence em 10/")
    expect(linha).to_contain_text("33,34")
    por_dia_lancado(p)
    expect(p.locator(".nums")).not_to_contain_text("no cartão")  # só conta como gasto no mês da fatura
    # a fatura
    p.get_by_role("link", name="Cartões").click()
    expect(p.locator(".cc")).to_contain_text("Vence dia 10. Melhor dia de compra: 3")
    p.locator(".fat button").first.click()
    expect(p.locator(".fat li").first).to_contain_text("Geladeira, 1 de 3")
    medir(p, "cartoes", "main")
    p.get_by_role("button", name="Pagar fatura: Nubank Ana").click()
    j = p.get_by_role("dialog", name="Pagar fatura")
    medir(p, "pagar")
    j.get_by_role("button", name="Pagar", exact=True).click()
    expect(aviso(p)).to_contain_text("Fatura paga")
    assert saldo(p) == 1500000 - 3334
    expect(p.locator(".fat")).to_have_count(2)
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator(".fat")).to_have_count(3)
    assert saldo(p) == 1500000
    # já estava paga antes do app: não mexe no saldo, e dá para reabrir
    p.get_by_role("button", name="Pagar fatura: Nubank Ana").click()
    j.get_by_label("Já paguei antes").check()
    j.get_by_role("button", name="Marcar como paga").click()
    expect(p.locator(".fat")).to_have_count(2)
    assert saldo(p) == 1500000
    p.get_by_text("Faturas pagas").click()
    p.get_by_role("button", name="Reabrir").click()
    expect(p.locator(".fat")).to_have_count(3)


def test_editar_e_excluir_a_compra_inteira(comeco):
    p = comeco
    j = nova(p)
    j.get_by_label("Valor em reais").press_sequentially("9000")
    j.get_by_label("Descrição").fill("Tênis")
    j.get_by_role("button", name="Cartão de crédito").click()
    cadastrar(p, j, "Roxo", 10, 3).get_by_role("button", name="Salvar").click()
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    p.locator("main").get_by_role("button", name="Tênis").click()
    e = p.get_by_role("dialog", name="Editar compra no cartão")
    expect(e.get_by_label("Valor em reais")).to_have_value("90,00")
    e.get_by_role("button", name="Parcelado").click()
    e.get_by_label("Parcelas").select_option(value="2")
    e.get_by_role("button", name="Salvar").click()
    expect(p.locator(".it").filter(has_text="Tênis, 1 de 2")).to_contain_text("45,00")
    p.locator("main").get_by_role("button", name="Tênis, 1 de 2").click()
    p.get_by_role("dialog").get_by_role("button", name="Excluir").click()
    expect(p.locator(".it").filter(has_text="Tênis")).to_have_count(0)
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator(".it").filter(has_text="Tênis")).to_have_count(1)


def test_receita_diz_de_onde_veio_e_reembolso_diminui_o_gasto(comeco):
    p = comeco
    lancar(p, "30000", "Consulta", categoria="Saúde")
    j = nova(p, "Receita")
    j.get_by_label("Valor em reais").press_sequentially("500000")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_have_text("Escolha de onde veio.")
    assert "Alimentação" not in j.get_by_label("De onde veio").inner_text()
    j.get_by_label("De onde veio").select_option(label="Salário")
    expect(j).to_contain_text("Salário, pró-labore ou aposentadoria.")
    medir(p, "receita")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    j = nova(p, "Receita")
    j.get_by_label("Valor em reais").press_sequentially("10000")
    j.get_by_label("Descrição").fill("Plano devolveu")
    j.get_by_label("De onde veio").select_option(label="Reembolso")
    j.get_by_label("Devolve um gasto de").select_option(label="Saúde")
    expect(j.locator(".entra:visible")).to_contain_text("Diminui os gastos em Saúde. Não conta como receita.")
    medir(p, "reembolso")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    por_dia_lancado(p)
    nums = p.locator(".nums")
    expect(nums).to_contain_text(f"R${NB}5.000,00")
    expect(nums).to_contain_text(f"R${NB}200,00")
    p.locator("main").get_by_role("button", name="Plano devolveu").click()
    j = p.get_by_role("dialog")
    expect(j.get_by_label("De onde veio").locator("option:checked")).to_have_text("Reembolso")
    expect(j.get_by_label("Devolve um gasto de").locator("option:checked")).to_have_text("Saúde")


def test_cartao_sem_internet_sobe_depois(comeco):
    p = comeco
    j = nova(p)
    j.get_by_role("button", name="Cartão de crédito").click()
    cadastrar(p, j, "Roxo", 10, 3).get_by_role("button", name="Salvar").click()
    j.get_by_role("button", name="Cancelar").click()
    p.context.set_offline(True)
    p.reload()
    expect(p.get_by_text("Sem conexão. Você pode incluir")).to_be_visible()
    j = nova(p)
    j.get_by_label("Valor em reais").press_sequentially("5000")
    j.get_by_label("Descrição").fill("Livro")
    j.get_by_role("button", name="Cartão de crédito").click()
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    p.context.set_offline(False)
    expect(p.get_by_text("Aguardando envio")).to_have_count(0)
    assert [(i["descricao"], i["cartao"]) for i in itens(p)] == [("Livro", "Roxo")]


def test_lancamentos_em_colunas(comeco):
    """A tela que a pessoa mandou: filtros juntos e cada informação na própria coluna."""
    p = comeco
    futuro = p.evaluate("new Date(Date.now() + 2 * 864e5).toISOString().slice(0, 10)")
    lancar(p, "74320", "Condomínio", categoria="Moradia", data=futuro)
    lancar(p, "28000", "Curso", categoria="Lazer")
    lancar(p, "50000", "", tipo="Transferência")
    p.get_by_role("button", name="Tudo").click()
    expect(p.locator(".lan:not(.titulos)")).to_have_count(3)
    for largura in (1280, 820, 390, 320):
        p.set_viewport_size(dict(width=largura, height=900))
        cabe(p)
        direita = p.evaluate("[...document.querySelectorAll('.lan:not(.titulos) .valor-l')].map(e => Math.round(e.getBoundingClientRect().right))")
        assert len(set(direita)) == 1, (largura, direita)
        foto(p, f"colunas-{largura}")
    p.set_viewport_size(dict(width=1280, height=900))
    caixas = p.evaluate("[...document.querySelectorAll('.busca-l .field')].map(e => { const r = e.getBoundingClientRect(); return [r.top, r.left, r.right]; })")
    assert len({round(c[0]) for c in caixas}) == 1 and all(b[1] - a[2] <= 32 for a, b in zip(caixas, caixas[1:]))  # na mesma linha e juntos
    for coluna in (".est", ".onde"):
        esquerda = p.evaluate("s => [...document.querySelectorAll('.lan:not(.titulos) ' + s)].map(e => Math.round(e.getBoundingClientRect().left))", coluna)
        assert len(set(esquerda)) == 1, coluna
    expect(p.locator(".lan").filter(has_text="Dinheiro guardado")).to_have_count(1)
    confirmar(p, "Condomínio")
    expect(aviso(p)).to_contain_text("Condomínio: pago")
    p.get_by_label("Busca").fill("curso")
    expect(p.locator(".lan:not(.titulos)")).to_have_count(1)


def test_fatura_aparece_em_hoje_e_pode_ser_paga_dali(comeco):
    p = comeco
    p.evaluate("""async () => {
      const u = (c, d) => fetch('/api/' + c, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(d)}).then(r => r.json());
      const i = await fetch('/api/inicio').then(r => r.json()), c = await u('cartoes', {nome: 'Roxo', vence: 31, melhor: 31, conta_id: i.contas[0].id});
      await u('lancamentos', {tipo: 'gasto', valor: 12345, data: i.hoje, descricao: 'Mercado', cartao_id: c.id, vezes: 1, pedido: 'compra-de-hoje'});
    }""")
    p.goto("/#hoje")
    p.reload()
    linha = p.locator(".quadro tr").filter(has_text="Fatura Roxo")
    expect(linha).to_contain_text("123,45")
    medir(p, "hoje-fatura", "main")
    linha.get_by_role("button", name="Pagar fatura").click()
    j = p.get_by_role("dialog", name="Pagar fatura")
    expect(j).to_contain_text(f"Banco Azul: R${NB}10.000,00 → R${NB}9.876,55")
    j.get_by_role("button", name="Pagar", exact=True).click()
    expect(linha).to_have_count(0)
    assert saldo(p) == 1500000 - 12345
    abrir = p.locator("summary", has_text="Últimos lançamentos")
    abrir.click()
    expect(p.locator("main li").filter(has_text="Mercado")).to_contain_text("Cartão Roxo")
