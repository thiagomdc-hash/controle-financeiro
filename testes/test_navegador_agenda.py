"""A agenda do mês em Lançamentos, com em aberto, agendado e pago. Tudo inventado."""
from datetime import timedelta

import pytest

from testes.test_navegador import aviso, expect, foto, itens, pagina, saldo, servidor  # noqa: F401
from testes.test_navegador_datas import abrir, medir
from testes.test_navegador_painel import enviar

pytestmark = pytest.mark.navegador


def encher_mes(p):
    """Tudo no mês de hoje, qualquer que seja o dia: um agendado, um em aberto, um pago, uma receita e uma transferência."""
    hoje = abrir(p)
    enviar(p, "contas", dict(nome="Cofre", tipo="poupanca", dia_a_dia=False, saldo_inicial=0, data_inicial=(hoje - timedelta(days=200)).isoformat()))
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    c, cofre = d["contas"][0]["id"], d["contas"][1]["id"]
    cat = next(x["id"] for x in d["categorias"] if x["nome"] == "Moradia")
    origem = next(x["id"] for x in d["categorias"] if x["nome"] == "Salário")
    def por(nome, valor, tipo="gasto", categoria=cat, **mais):
        enviar(p, "lancamentos", dict(tipo=tipo, conta_id=c, destino_id=None, categoria_id=categoria, valor=valor, data=hoje.isoformat(), descricao=nome, pedido=f"pedido-{nome}") | mais)
    por("Aluguel", 180000, vencimento=hoje.isoformat())
    por("Energia", 23900, previsto=True)
    por("Condomínio", 75000, agendado=True, vencimento=hoje.isoformat())
    por("Salário de janeiro", 500000, "receita", origem)
    por("Para guardar", 10000, "transferencia", None, destino_id=cofre)
    p.reload()
    expect(p.locator(".it")).to_have_count(5)
    return hoje


def visivel(p, nome):
    return p.locator(".it").filter(has_text=nome)


def test_agenda_com_filtro_e_o_dia_de_hoje_preenchido(pagina):
    p = pagina
    encher_mes(p)
    expect(p.locator(".falta")).to_contain_text("989,00")  # 239 + 750: receita e transferência não entram
    expect(p.locator(".dia-a.hoje .folha")).to_contain_text("hoje")
    assert p.locator(".dia-a.hoje").evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(251, 243, 220)"
    for largura in (320, 390, 820, 1024, 1280):
        p.set_viewport_size(dict(width=largura, height=900))
        direita = p.evaluate("[...document.querySelectorAll('.it .valor-a')].map(e => Math.round(e.getBoundingClientRect().right))")
        assert len(set(direita)) == 1, (largura, direita)
        faixa = p.locator(".dia-a.hoje").bounding_box()
        assert faixa["width"] >= p.locator(".filtra").bounding_box()["width"]  # a linha inteira
    medir(p, "agenda")
    for nome, ficam in (("Em aberto", ["Energia"]), ("Agendado", ["Condomínio"]), ("Todas", None)):
        p.locator(".grupos").get_by_role("button", name=nome).click()
        expect(p.locator(".grupos [aria-pressed=true]")).to_contain_text(nome)
        if ficam:
            assert p.locator(".it b").all_inner_texts() == ficam
    expect(p.locator(".it")).to_have_count(5)
    p.set_viewport_size(dict(width=390, height=844))
    expect(p.get_by_label("Busca")).to_be_hidden()
    p.get_by_role("button", name="Conta, categoria e busca").click()
    p.get_by_label("Busca").fill("energia")
    expect(p.locator(".it")).to_have_count(1)
    medir(p, "agenda-busca")
    p.get_by_label("Busca").fill("nada disso")
    expect(p.locator("main")).to_contain_text("Nada encontrado com esses filtros.")


def test_cadastrar_um_pagamento_agendado(pagina):
    p, hoje = pagina, abrir(pagina)
    p.get_by_role("button", name="Incluir lançamento").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Valor em reais").press_sequentially("75000")
    j.get_by_label("Descrição").fill("Condomínio")
    j.get_by_role("button", name="Agendado").click()
    expect(j.get_by_role("button", name="Agendado")).to_be_focused()
    expect(j.get_by_label("Pago em")).to_be_hidden()
    dia, vence = hoje + timedelta(days=5), hoje + timedelta(days=3)
    j.get_by_label("Agendado para").fill((hoje - timedelta(days=1)).isoformat())
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert")).to_contain_text("não pode ter data passada")
    j.get_by_label("Agendado para").fill(dia.isoformat())
    j.get_by_label("Vence em").fill(vence.isoformat())
    expect(j.locator(".entra:visible")).to_contain_text("2 dias depois do vencimento")
    medir(p, "agendar")
    j.get_by_role("button", name="Salvar").click()
    expect(aviso(p)).to_contain_text("agendado")
    l = itens(p)[0]
    assert (l["situacao"], l["agendado"], l["data"], l["vencimento"]) == ("previsto", 1, dia.isoformat(), vence.isoformat())
    assert saldo(p) == 900000
    p.goto("/#hoje")
    c = p.get_by_role("button", name="Mudar a situação: Condomínio")
    expect(c).to_contain_text(f"Agendado para {dia:%d/%m}, vence em {vence:%d/%m}")
    medir(p, "agendado-hoje")


def test_mudar_a_situacao_e_desfazer(pagina):
    p = pagina
    hoje = encher_mes(p)
    antes = saldo(p)
    visivel(p, "Energia").get_by_role("button").click()
    j = p.get_by_role("dialog", name="Situação: Energia")
    expect(j.get_by_role("button", name="Em aberto")).to_have_attribute("aria-pressed", "true")
    j.get_by_role("button", name="Agendado").click()
    medir(p, "situacao")
    j.get_by_role("button", name="Salvar").click()
    expect(visivel(p, "Energia")).to_contain_text(f"Agendado para {hoje:%d/%m}")
    assert saldo(p) == antes
    visivel(p, "Energia").get_by_role("button").click()
    j.get_by_role("button", name="Pago", exact=True).click()
    j.get_by_role("button", name="Salvar").click()
    expect(visivel(p, "Energia")).to_contain_text("Pago em")
    assert saldo(p) == antes - 23900
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(visivel(p, "Energia")).to_contain_text("Agendado para")
    assert saldo(p) == antes
    # dali dá para corrigir o resto
    visivel(p, "Energia").get_by_role("button").click()
    j.get_by_role("button", name="Editar lançamento").click()
    e = p.get_by_role("dialog", name="Editar gasto")
    expect(e.get_by_role("button", name="Agendado")).to_have_attribute("aria-pressed", "true")
    e.get_by_label("Valor em reais").fill("25000")
    e.get_by_role("button", name="Salvar").click()
    expect(visivel(p, "Energia")).to_contain_text("250,00")
    expect(visivel(p, "Energia")).to_contain_text("Agendado para")


def test_passado_o_dia_o_app_pergunta_se_saiu(pagina):
    p, hoje = pagina, abrir(pagina)
    conta = p.evaluate("fetch('/api/inicio').then(r => r.json())")["contas"][0]["id"]
    ontem = (hoje - timedelta(days=1)).isoformat()
    # como se tivesse sido agendado anteontem, e um que venceu sem pagar
    base = dict(tipo="gasto", conta_id=conta, destino_id=None, categoria_id=None, valor=21000)
    enviar(p, "lancamentos", base | dict(data=ontem, vencimento=hoje.isoformat(), descricao="Seguro", agendado=True, pedido="pedido-seguro", lancado_em=(hoje - timedelta(days=2)).isoformat()))
    enviar(p, "lancamentos", base | dict(data=ontem, descricao="Internet", previsto=True, pedido="pedido-internet"))
    p.goto("/#hoje")
    p.reload()
    expect(p.locator(".band")).to_contain_text("1 previsto atrasado, 1 para confirmar")
    c = p.get_by_role("button", name="Mudar a situação: Seguro")
    expect(c).to_contain_text("Saiu em")
    expect(p.get_by_role("button", name="Mudar a situação: Internet")).to_contain_text("Atrasado há 1 dia, venceu em")
    medir(p, "conferir-hoje")
    c.click()
    j = p.get_by_role("dialog", name="Situação: Seguro")
    expect(j.get_by_label("Pago em")).to_have_value(ontem)  # já sugere o dia agendado
    j.get_by_role("button", name="Salvar").click()
    expect(c).to_have_count(0)
    assert saldo(p) == 900000 - 21000


def test_o_que_ficou_de_outro_mes_e_a_fatura_aparecem(pagina):
    p, hoje = pagina, abrir(pagina)
    conta = p.evaluate("fetch('/api/inicio').then(r => r.json())")["contas"][0]["id"]
    antes = hoje.replace(day=1) - timedelta(days=3)
    enviar(p, "lancamentos", dict(tipo="gasto", conta_id=conta, destino_id=None, categoria_id=None, valor=12000, data=antes.isoformat(), descricao="Internet", previsto=True, pedido="pedido-antigo"))
    enviar(p, "cartoes", dict(nome="Roxo", vence=31, melhor=27, conta_id=conta))
    cartao = p.evaluate("fetch('/api/inicio').then(r => r.json())")["cartoes"][0]["id"]
    enviar(p, "lancamentos", dict(tipo="gasto", conta_id=None, destino_id=None, categoria_id=None, valor=5000, data=hoje.isoformat(), descricao="Mercado", cartao_id=cartao, vezes=1, pedido="pedido-cartao"))
    p.reload()
    expect(p.locator(".dia-a").first).to_contain_text("Atrasado há")
    expect(p.locator(".dia-a").first.locator(".folha")).to_contain_text(str(antes.day))
    expect(visivel(p, "Mercado")).to_contain_text("No cartão, vence em")
    expect(p.locator(".falta")).to_contain_text("170,00" if hoje.day < 27 else "120,00")  # a compra entra pela fatura, uma vez só
    medir(p, "agenda-fatura")
    if hoje.day < 27:
        p.get_by_role("button", name="Pagar fatura: Roxo").click()
        expect(p.get_by_role("dialog", name="Pagar fatura")).to_be_visible()


def test_receita_e_transferencia_tem_os_proprios_nomes(pagina):
    p, hoje = pagina, abrir(pagina)
    enviar(p, "contas", dict(nome="Cofre", tipo="poupanca", dia_a_dia=False, saldo_inicial=0, data_inicial=(hoje - timedelta(days=200)).isoformat()))
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    a, b = (c["id"] for c in d["contas"])
    origem = next(x["id"] for x in d["categorias"] if x["nome"] == "Salário")
    enviar(p, "lancamentos", dict(tipo="receita", conta_id=a, destino_id=None, categoria_id=origem, valor=500000, data=hoje.isoformat(), previsto=True, descricao="Pró-labore", pedido="pedido-receita"))
    enviar(p, "lancamentos", dict(tipo="transferencia", conta_id=a, destino_id=b, categoria_id=None, valor=1000, data=hoje.isoformat(), previsto=True, descricao="Guardar", pedido="pedido-transf"))
    p.reload()
    expect(visivel(p, "Pró-labore")).to_contain_text("A receber")
    visivel(p, "Pró-labore").get_by_role("button").click()
    j = p.get_by_role("dialog")
    assert j.get_by_role("group", name="Situação").get_by_role("button").all_inner_texts() == ["A receber", "Recebido"]
    j.get_by_role("button", name="Recebido").click()
    j.get_by_role("button", name="Salvar").click()
    expect(visivel(p, "Pró-labore")).to_contain_text("Recebido em")
    visivel(p, "Guardar").get_by_role("button").click()
    assert j.get_by_role("group", name="Situação").get_by_role("button").all_inner_texts() == ["A fazer", "Agendada", "Feita"]
    j.get_by_role("button", name="Agendada").click()
    medir(p, "situacao-transferencia")
    j.get_by_role("button", name="Salvar").click()
    expect(visivel(p, "Guardar")).to_contain_text("Agendada para")
    assert saldo(p) == 1400000
