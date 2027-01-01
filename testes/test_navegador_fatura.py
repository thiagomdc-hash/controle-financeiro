"""O cartão em Hoje: valor informado, compras dentro dele, próximas faturas e o gasto que vira fatura, no Chrome. Tudo inventado."""
from datetime import date, timedelta

import pytest

from testes.test_navegador import aviso, expect, foto, incluir_conta, pagina, servidor  # noqa: F401
from testes.test_navegador_cartoes import NB, medir
from testes.test_navegador_revisao import enviar

pytestmark = pytest.mark.navegador


def inicio(p):
    return p.evaluate("fetch('/api/inicio').then(r => r.json())")


@pytest.fixture
def roxo(pagina):
    """Melhor dia 1 e vencimento no último: o que se comprou no mês passado vence neste."""
    p = pagina
    incluir_conta(p, "Banco Azul", "2000000")
    conta = inicio(p)["contas"][0]["id"]
    k = enviar(p, "cartoes", dict(nome="Roxo", vence=31, melhor=1, conta_id=conta))["id"]
    p.goto("/#hoje")
    p.reload()
    expect(p.locator(".cartao-h")).to_contain_text("Roxo")
    return p, k


def test_valor_informado_compras_e_proximas(roxo):
    p, k = roxo
    bloco, mes = p.locator(".cartao-h"), inicio(p)["hoje"][:7]
    expect(bloco).to_contain_text("Nenhum valor nesta fatura ainda")
    bloco.get_by_role("button", name="Informar valor").click()
    j = p.get_by_role("dialog", name="Valor da fatura")
    expect(j.get_by_label("Fatura de")).to_have_value(mes)
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_have_text("Digite o valor da fatura.")
    j.get_by_label("Valor em reais").press_sequentially("1000000")
    expect(j.locator(".entra")).to_contain_text(f"Sem detalhe: R${NB}10.000,00")
    medir(p, "valor-da-fatura")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(bloco.locator(".vlr")).to_have_text(f"R${NB}10.000,00")
    expect(p.locator(".quadro").first).to_contain_text("Cartão sem detalhe")
    cat = next(c["id"] for c in inicio(p)["categorias"] if c["nome"] == "Moradia")
    enviar(p, "lancamentos", dict(tipo="gasto", valor=600000, data=(date.fromisoformat(f"{mes}-01") - timedelta(days=1)).isoformat(), descricao="Telhado", cartao_id=k, vezes=3, categoria_id=cat, pedido="telhado-em-tres"))
    p.reload()
    expect(bloco.locator(".lg2")).to_contain_text(f"LançadosR${NB}2.000,00")
    expect(bloco.locator(".lg2")).to_contain_text(f"FaltamR${NB}8.000,00")
    assert bloco.locator(".col-h b").all_inner_texts() == ["10.000", "2.000", "2.000", "0"]
    bloco.get_by_role("button", name="Ver compras").click()
    expect(bloco.locator("li").filter(has_text="Telhado, 1 de 3")).to_be_visible()
    medir(p, "cartao-em-hoje", ".painel, .cartao-h")
    p.get_by_role("button", name="Esconder os valores").click()
    assert "10.000" not in bloco.inner_text()


def test_gasto_na_categoria_cartao_vira_o_valor(roxo):
    p, k = roxo
    d = inicio(p)
    cat = enviar(p, "categorias", dict(nome="Cartão", cor="#123456", tipo="gasto"))["id"]
    enviar(p, "lancamentos", dict(tipo="gasto", valor=900000, data=d["hoje"], descricao="", conta_id=d["contas"][0]["id"], categoria_id=cat, pedido="fatura-inteira", previsto=True))
    p.reload()
    previsto = lambda: inicio(p)["painel"]["previsto"]
    antes = previsto()
    p.get_by_role("button", name="Ver o que muda").click()
    j = p.get_by_role("dialog", name="Usar como valor da fatura")
    expect(j).to_contain_text(f"R${NB}9.000,00")
    expect(j).to_contain_text("O total do mês e o saldo não mudam")
    medir(p, "gasto-vira-fatura")
    j.get_by_role("button", name="Usar este valor").click()
    expect(j).to_have_count(0)
    expect(p.locator(".cartao-h .vlr")).to_have_text(f"R${NB}9.000,00")
    expect(p.get_by_role("button", name="Ver o que muda")).to_have_count(0)
    assert previsto() == antes
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.get_by_role("button", name="Ver o que muda")).to_be_visible()
    assert previsto() == antes


def test_tirar_o_valor_na_tela_cartoes(roxo):
    p, k = roxo
    p.evaluate("([c, d]) => fetch(c, { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-App': '1' }, body: JSON.stringify(d) }).then(r => { if (!r.ok) throw r.status; })", [f"/api/cartoes/{k}/faturas/{inicio(p)['hoje'][:7]}", dict(valor=50000)])
    p.goto("/#cartoes")
    p.reload()
    expect(p.locator(".fat")).to_contain_text(f"R${NB}500,00 sem detalhe")
    p.get_by_role("button", name="Valor da fatura: Roxo").click()
    j = p.get_by_role("dialog", name="Valor da fatura")
    expect(j.get_by_label("Valor em reais")).to_have_value("500,00")
    j.get_by_role("button", name="Tirar o valor").click()
    expect(p.locator(".fat")).to_have_count(0)
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator(".fat")).to_have_count(1)


def test_marcar_como_ja_paga_avisa_e_da_para_reabrir_em_hoje(roxo):
    p, k = roxo
    bloco = p.locator(".cartao-h")
    bloco.get_by_role("button", name="Informar valor").click()
    p.get_by_label("Valor em reais").press_sequentially("50000")
    p.get_by_role("dialog").get_by_role("button", name="Salvar").click()
    expect(bloco).to_contain_text("Vence em")  # só informar o valor deixa em aberto, como os outros gastos
    expect(p.locator(".quadro").nth(1)).to_contain_text("Em aberto")
    p.locator(".comp").filter(has_text="Fatura Roxo").click()
    j = p.get_by_role("dialog", name="Pagar fatura")
    j.get_by_label("Já paguei antes de usar o app").check()
    expect(j).to_contain_text("Use só se o dinheiro já saiu da conta. A fatura conta como paga, e o saldo não muda.")
    medir(p, "ja-paga")
    j.get_by_role("button", name="Marcar como paga").click()
    expect(bloco).to_contain_text("Marcada como paga")
    medir(p, "reabrir-em-hoje", ".painel, .cartao-h")
    bloco.get_by_role("button", name="Ainda não paguei").click()
    expect(bloco).to_contain_text("Vence em")
    f = inicio(p)["cartoes"][0]["faturas"][0]
    assert (f["resto"], f["informada"]) == (50000, 50000) and inicio(p)["painel"]["gastos"] == 0
