"""As três datas do lançamento e as cores das categorias, na tela. Tudo inventado."""
from datetime import timedelta

import pytest

from testes.test_navegador import aviso, confirmar, expect, foto, incluir_conta, itens, lancar, pagina, servidor  # noqa: F401
from testes.test_navegador_historico import cabe
from testes.test_navegador_painel import dia_de, encher, enviar, linha

pytestmark = pytest.mark.navegador
LARGURAS = (320, 390, 820, 1024, 1280)
br = lambda d: d.strftime("%d/%m/%Y")


def medir(p, nome):
    for largura in LARGURAS:
        p.set_viewport_size(dict(width=largura, height=900))
        cabe(p)
        foto(p, f"{nome}-{largura}")
    p.set_viewport_size(dict(width=1280, height=900))


def abrir(p, conta="Banco Azul"):
    hoje = dia_de(p)
    enviar(p, "contas", dict(nome=conta, tipo="corrente", dia_a_dia=True, saldo_inicial=900000, data_inicial=(hoje - timedelta(days=200)).isoformat()))
    p.goto("/#lancamentos")
    p.reload()
    return hoje


def test_lancar_com_pagamento_e_vencimento(pagina):
    p, hoje = pagina, abrir(pagina)
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Valor em reais").press_sequentially("5000")
    j.get_by_label("Descrição").fill("Energia")
    expect(j.get_by_label("Pago em")).to_have_value(hoje.isoformat())
    expect(j.locator(".datas")).to_contain_text(br(hoje))
    j.get_by_label("Vence em").fill((hoje - timedelta(days=7)).isoformat())
    expect(j).to_contain_text("Conta nos gastos de")
    expect(j).to_contain_text("Pago 7 dias depois do vencimento.")
    medir(p, "datas-janela")
    j.get_by_label("Pago em").fill((hoje + timedelta(days=1)).isoformat())
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert")).to_contain_text("não pode ter data futura")
    j.get_by_label("Pago em").fill(hoje.isoformat())
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    l = itens(p)[0]
    assert (l["data"], l["vencimento"], l["lancado_em"]) == (hoje.isoformat(), (hoje - timedelta(days=7)).isoformat(), hoje.isoformat())
    # depois, a pessoa percebe que ainda não pagou
    p.locator(".it").filter(has_text="Energia").get_by_role("button").first.click()
    j.get_by_role("button", name="Em aberto").click()
    expect(j.get_by_label("Pago em")).to_be_hidden()
    expect(j).to_contain_text("Atrasado há 7 dias")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    assert itens(p)[0]["situacao"] == "previsto"


def test_marcar_como_pago_pergunta_o_dia_e_a_lista_mostra_a_diferenca(pagina):
    p, hoje = pagina, abrir(pagina)
    conta = p.evaluate("fetch('/api/inicio').then(r => r.json())")["contas"][0]["id"]
    vence = hoje + timedelta(days=12)
    enviar(p, "lancamentos", dict(tipo="gasto", conta_id=conta, destino_id=None, categoria_id=None, valor=7000, data=vence.isoformat(), descricao="Escola", previsto=True, pedido="pedido-escola"))
    p.goto("/#hoje")
    p.reload()
    p.get_by_role("button", name="Mudar a situação: Escola").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Pago", exact=True).click()
    expect(j.get_by_label("Pago em")).to_have_value(hoje.isoformat())
    expect(j).to_contain_text("12 dias antes do vencimento.")
    medir(p, "datas-pagar")
    j.get_by_role("button", name="Cancelar").click()
    assert itens(p)[0]["situacao"] == "previsto"
    confirmar(p, "Escola")
    p.goto("/#lancamentos")
    p.get_by_role("button", name="Tudo", exact=True).click()
    l = p.locator(".lan:not(.titulos)").filter(has_text="Escola")
    expect(l.locator(".est")).to_contain_text("12 dias antes")
    p.get_by_role("button", name="Por dia lançado").click()
    expect(l.locator(".est")).to_contain_text(f"Pago em {hoje:%d/%m}")
    expect(p.locator(".lan.titulos")).to_contain_text("Lançado")
    expect(p.locator("main")).not_to_contain_text("Pago0")
    medir(p, "datas-lista")
    p.goto("/#hoje")
    assert itens(p)[0]["vencimento"] == vence.isoformat()


def test_categoria_nova_no_lancamento_e_cor_montada(pagina):
    p = pagina
    abrir(p)
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.locator("dialog").first
    j.get_by_label("Valor em reais").press_sequentially("9000")
    j.get_by_label("Descrição").fill("Ração")
    j.get_by_role("button", name="Nova categoria").click()
    c = p.locator("dialog").last
    c.get_by_label("Nome").fill("Pets")
    expect(c.locator(".cores [aria-pressed=true]")).to_have_attribute("aria-label", "Turquesa")  # a primeira livre
    c.get_by_role("button", name="Azul, já usada em Moradia").click()
    expect(c).to_contain_text("as duas ficam iguais no gráfico")
    c.get_by_role("button", name="Turquesa").click()
    medir(p, "cor-pronta")
    c.get_by_role("button", name="Salvar").click()
    expect(p.locator("dialog")).to_have_count(1)
    expect(j.get_by_label("Categoria").locator("option:checked")).to_have_text("Pets")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    expect(p.locator(".it .tag")).to_have_text("Pets")
    # trocar a cor de uma categoria que já existe, fora das prontas
    p.goto("/#ajustes")
    p.get_by_role("button", name="Trocar a cor: Pets").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Outra cor").click()
    j.get_by_label("Código").fill("#12")
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert")).to_contain_text("O código tem # e 6")
    j.get_by_label("Código").fill("#1f7a8c")
    expect(j).to_contain_text("Cor montada por você")
    medir(p, "cor-montada")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    expect(p.locator(".cats li").filter(has_text="Pets")).to_contain_text("Cor montada por você")
    medir(p, "cor-ajustes")
    p.goto("/#hoje")
    assert p.evaluate("getComputedStyle(document.querySelector('.anel path[data-cor]')).fill") == "rgb(31, 122, 140)"


def test_grafico_com_a_cor_de_cada_categoria(pagina):
    p = pagina
    encher(p)
    cores = {c["nome"]: c["cor"] for c in p.evaluate("fetch('/api/inicio').then(r => r.json())")["categorias"] if c["tipo"] == "gasto"}
    for nome in ("Moradia", "Mercado"):
        assert linha(p, nome).first.locator("i.cor").evaluate("e => e.style.getPropertyValue('--c')") == cores[nome]
    medir(p, "cor-hoje")


def test_excluir_categoria_so_sem_lancamentos(pagina):
    p = pagina
    abrir(p)
    hoje, d = dia_de(p), p.evaluate("fetch('/api/inicio').then(r => r.json())")
    mercado = next(c["id"] for c in d["categorias"] if c["nome"] == "Mercado")
    enviar(p, "lancamentos", dict(tipo="gasto", conta_id=d["contas"][0]["id"], destino_id=None, categoria_id=mercado, valor=7000, data=hoje.isoformat(), descricao="Feira", previsto=False, pedido="pedido-feira"))
    p.goto("/#ajustes")
    p.reload()
    j, lazer = p.get_by_role("dialog"), p.locator(".cats li").filter(has_text="Lazer")
    p.get_by_role("button", name="Editar nome e cor: Mercado").click()
    expect(j).to_contain_text("Tem 1 lançamento. Por isso, só dá para arquivar.")
    expect(j.get_by_role("button", name="Excluir")).to_have_count(0)
    foto(p, "categoria-usada-390")
    j.get_by_role("button", name="Arquivar").click()
    arquivada = p.locator(".cats li").filter(has_text="Mercado")
    expect(arquivada).to_contain_text("Arquivada")
    expect(arquivada.get_by_role("button", name="Excluir")).to_have_count(0)
    p.get_by_role("button", name="Editar nome e cor: Lazer").click()
    expect(j).to_contain_text("Não tem lançamentos")
    foto(p, "categoria-livre-390")
    j.get_by_role("button", name="Excluir").click()
    expect(lazer).to_have_count(0)
    p.locator("#aviso").get_by_role("button", name="Desfazer").click()
    expect(lazer).to_have_count(1)
    expect(lazer).to_contain_text("Dourado")
    i = next(c["id"] for c in p.evaluate("fetch('/api/inicio').then(r => r.json())")["categorias"] if c["nome"] == "Lazer")
    enviar(p, f"categorias/{i}/arquivar", {})
    p.reload()
    for largura in (320, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), largura
        foto(p, f"categorias-{largura}")
    p.get_by_role("button", name="Excluir: Lazer").click()
    expect(lazer).to_have_count(0)
