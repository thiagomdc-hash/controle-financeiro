"""Hoje partindo da abertura do mês, no Chrome, com bancos e valores inventados."""
import pytest

from testes.test_navegador import abrir, aviso, expect, foto, incluir_conta, lancar, pagina, servidor  # noqa: F401
from testes.test_navegador_historico import cabe

pytestmark = pytest.mark.navegador
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()


def historia(p, **bancos):
    """Grava a abertura deste mês. Devolve o nome do mês."""
    mes = p.evaluate("fetch('/api/inicio').then(r => r.json())")["hoje"][:7]
    saldos = [dict(banco=b.replace("_", " "), parte=parte, saldo=v) for b, (c, i) in bancos.items() for parte, v in (("corrente", c), ("investimento", i)) if v is not None]
    usuario = p.evaluate("fetch('/api/inicio').then(r => r.json())")["usuario"]["id"]
    r = p.evaluate("""([m, saldos, u]) => fetch('/api/historico/abertura/' + m, { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-Usuario': String(u) }, body: JSON.stringify({ saldos }) }).then(r => r.status)""", [mes, saldos, usuario])
    assert r == 200
    p.goto("/#hoje")
    p.reload()
    return MESES[int(mes[5:]) - 1]


def valor(p, rotulo):
    return p.locator("main .stats div").filter(has=p.locator("dt", has_text=rotulo)).first.locator("dd")


def test_escolher_contas_e_ver_o_saldo_partir_da_abertura(pagina):
    p = pagina
    mes = historia(p, Banco_Azul=(500000, 9000000), Banco_Verde=(120000, None), Banco_Lilas=(0, 100))
    expect(p.locator("main")).to_contain_text("O histórico tem a abertura do mês em 2 contas correntes")
    expect(p.locator(".saldos .total-s")).to_have_text("R$\u00a096.201,00")
    foto(p, "abertura-convite-390")
    p.get_by_role("link", name="Escolher o que entra em Hoje").click()
    expect(p.get_by_label("Banco Azul")).to_be_checked()
    expect(p.get_by_label("Banco Lilas")).not_to_be_checked()
    p.get_by_label("Banco Verde").uncheck()
    expect(valor(p, "1 conta marcada")).to_have_text("R$\u00a05.000,00")
    cabe(p)
    foto(p, "abertura-escolher-390")
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(aviso(p)).to_contain_text("Saldo de Hoje atualizado")
    expect(p.locator("main .hero")).to_have_text("R$5.000,00")
    lancar(p, "3250", "Padaria", categoria="Alimentação")
    expect(p.locator("main .hero")).to_have_text("R$4.967,50")
    expect(p.locator(".saldos")).to_contain_text(f"-R$\u00a032,50 desde a abertura de {mes}")
    for largura in (320, 390, 768, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"abertura-hoje-{largura}")
    abrir(p, "Saldos e contas")
    expect(p.locator(".conta-s").filter(has_text="Banco Azul")).to_contain_text("-R$\u00a032,50 no mês")
    p.get_by_role("link", name="Ver desde").click()
    expect(p.get_by_role("group", name="O que mostrar")).to_be_visible()


def test_trazer_mais_um_banco_depois_e_desmarcar(pagina):
    p = pagina
    historia(p, Banco_Azul=(500000, None), Banco_Verde=(120000, None))
    p.goto("/#do-historico")
    p.get_by_label("Banco Verde").uncheck()
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(p.locator("main .hero")).to_have_text("R$5.000,00")
    p.goto("/#contas")
    p.get_by_role("link", name="O que entra em Hoje").click()
    expect(p.get_by_role("button", name="Usar em Hoje")).to_be_disabled()
    p.get_by_label("Banco Verde").check()
    p.get_by_label("Banco Azul").uncheck()
    expect(p.locator("main")).to_contain_text("Sai do saldo de Hoje. A conta e os lançamentos continuam em Contas.")
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(p.locator("main .hero")).to_have_text("R$1.200,00")


def test_juntar_com_a_conta_que_ja_existe_mostra_o_antes_e_o_depois(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "90000")
    p.goto("/#hoje")
    lancar(p, "1000", "Padaria", categoria="Alimentação")
    mes = historia(p, Banco_Azul=(500000, None))
    conta = p.evaluate("fetch('/api/inicio').then(r => r.json())")["contas"][0]
    dia1 = conta["data_inicial"][8:] == "01"
    p.goto("/#do-historico")
    escolha = p.get_by_label("Banco Azul no app")
    expect(escolha.locator("option:checked")).to_have_text("Juntar com Banco Azul")
    expect(p.locator(".traz")).to_contain_text("Fica: R$\u00a04.990,00" if dia1 else "depois da abertura. O saldo continua R$\u00a0890,00")
    escolha.select_option(label="Criar conta nova")
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(p.get_by_role("alert")).to_have_text("Já existe uma conta com esse nome.")
    p.get_by_label("Banco Azul no app").select_option(label="Juntar com Banco Azul")
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(p.locator("main .hero")).to_have_text("R$4.990,00" if dia1 else "R$890,00")
    if dia1:
        p.goto("/#contas")
        expect(p.locator(".mc").filter(has_text="Banco Azul")).to_contain_text("Agora: R$\u00a04.990,00")
        p.get_by_role("button", name="Editar: Banco Azul").click()
        p.get_by_role("button", name="Detalhes: Conta corrente").click()
        expect(p.get_by_role("dialog")).to_contain_text(f"O saldo parte da abertura de {mes}")


def test_contas_e_historico_numa_pagina_so(pagina):
    p = pagina
    menu = p.get_by_role("navigation", name="Telas").get_by_role("link", name="Contas")
    menu.click()
    expect(p.get_by_role("link", name="Trazer histórico")).to_be_visible()  # sem saldos ainda, só a lista
    incluir_conta(p, "Bolso", "12000", tipo="Carteira")
    historia(p, Banco_Azul=(500000, 9000000), Banco_Lilas=(0, None))
    menu.click()
    grafico = p.get_by_role("group", name="O que mostrar")
    expect(grafico).to_be_visible()
    expect(menu).to_have_attribute("aria-current", "page")
    expect(p.locator(".mc b").first).to_have_text("Banco Azul")
    outras = p.locator(".linhas li").filter(has_text="Bolso")  # conta que não está no histórico também aparece
    expect(outras).to_contain_text("R$\u00a0120,00")
    expect(valor(p, "Saldo de todas as contas")).to_have_text("R$\u00a095.120,00")  # com os bancos do histórico
    p.get_by_role("button", name="Ver a tabela").click()
    expect(grafico).to_have_count(0)
    menu.click()  # já estando nesta parte, volta ao começo dela
    expect(grafico).to_be_visible()
    p.get_by_role("button", name="Informar saldo de").click()
    p.goto("/#hoje")
    menu.click()
    expect(grafico).to_be_visible()
    for largura in (320, 390, 820, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"contas-historico-{largura}")


def test_editar_e_ajustar_na_pagina_unica(pagina):
    p = pagina
    historia(p, Banco_Azul=(500000, None), Banco_Lilas=(0, None))
    p.get_by_role("link", name="Escolher o que entra em Hoje").click()
    p.get_by_label("Banco Lilas").check()
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(aviso(p)).to_contain_text("Saldo de Hoje atualizado")
    p.goto("/#contas")
    expect(p.get_by_role("heading", name="Sem saldo neste mês")).to_be_visible()
    expect(p.get_by_role("button", name="Editar: Banco Lilas")).to_be_visible()
    editar = p.get_by_role("button", name="Editar: Banco Azul")
    editar.click()
    j = p.get_by_role("dialog")
    j.get_by_label("Nome").fill("Azul da casa")
    j.get_by_label("Agência").fill("0001")
    j.get_by_role("button", name="Salvar").click()
    linha = p.locator(".mc").filter(has_text="Azul da casa")
    expect(linha).to_contain_text("Ag. 0001")
    p.get_by_role("button", name="Esconder os valores").click()
    expect(linha).not_to_contain_text("0001")
    p.get_by_role("button", name="Esconder os valores").click()
    p.get_by_role("button", name="Editar: Azul da casa").click()
    j.get_by_role("button", name="Detalhes: Conta corrente").click()
    j.get_by_role("button", name="Ajustar saldo").click()
    ajuste = p.get_by_role("dialog", name="Ajustar saldo: Azul da casa")
    ajuste.get_by_label("Saldo em reais").fill("")
    ajuste.get_by_label("Saldo em reais").press_sequentially("510000")
    ajuste.get_by_role("button", name="Ajustar", exact=True).click()
    expect(linha).to_contain_text("Agora: R$\u00a05.100,00")
    expect(linha.locator(".tot")).to_have_text("5.000,00")  # a abertura do mês não muda


def test_editar_nome_agencia_e_numero(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "90000")
    p.get_by_role("button", name="Editar: Banco Azul").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Nome").fill("Azul da casa")
    j.get_by_label("Agência").fill("0001")
    j.get_by_label("Número da conta").fill("conta")
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert")).to_contain_text("Use só números")
    j.get_by_label("Número da conta").fill("12345-6")
    cabe(p)
    foto(p, "conta-editar-390")
    j.get_by_role("button", name="Salvar").click()
    linha = p.locator(".linhas li").filter(has_text="Azul da casa")
    expect(linha).to_contain_text("Ag. 0001, conta 12345-6")
    for largura in (320, 390, 1100, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        alinhado = linha.evaluate("""li => { const x = (e, lado) => Math.round(e.getBoundingClientRect()[lado]), r = document.createRange();
            r.selectNodeContents(li.querySelector('[data-foco^=editar]')); return [x(li, 'right') - x(li.querySelector('.valor'), 'right'), x(r, 'left') - x(li.querySelector('b'), 'left')]; }""")
        assert alinhado == [0, 0]
        foto(p, f"contas-lista-{largura}")
    p.get_by_role("button", name="Esconder os valores").click()
    expect(linha).not_to_contain_text("12345-6")
    p.get_by_role("button", name="Esconder os valores").click()
    p.get_by_role("button", name="Editar: Azul da casa").click()
    expect(j.get_by_label("Agência")).to_have_value("0001")
    j.get_by_role("button", name="Detalhes: Conta corrente").click()
    j.get_by_label("Tipo").select_option(label="Dinheiro em espécie")
    j.get_by_role("button", name="Salvar").click()
    expect(linha).to_contain_text("Dinheiro em espécie")
    p.get_by_role("button", name="Editar: Azul da casa").click()
    expect(j.get_by_label("Agência")).to_be_hidden()


def test_parte_sem_registro_aparece_como_zero(pagina):
    p = pagina
    historia(p, Banco_Azul=(500000, None), Banco_Verde=(None, 300000))
    p.set_viewport_size(dict(width=1280, height=844))
    p.goto("/#contas")
    numeros = lambda nome: p.locator(".mc").filter(has_text=nome).locator(".n").all_inner_texts()
    expect(p.locator(".mc").first).to_be_visible()
    assert numeros("Banco Azul") == ["5.000,00", "0,00", "5.000,00"]
    assert numeros("Banco Verde") == ["0,00", "3.000,00", "3.000,00"]
    corrigir, entra = (p.get_by_role(tipo, name=nome).bounding_box() for tipo, nome in (("button", "Corrigir este mês"), ("link", "O que entra em Hoje")))
    assert entra["y"] >= corrigir["y"] + corrigir["height"]  # um embaixo do outro, sem grudar
    foto(p, "contas-zero-1280")
    p.get_by_role("button", name="Mês a mês").click()
    if not p.locator(".abertos").count():
        p.locator("button.lc").first.click()
    expect(p.locator(".abertos .lc").first).to_be_visible()
    assert "" not in p.locator("main .lc .n").all_inner_texts()
    cabe(p)
    foto(p, "contas-zero-tabela-1280")
