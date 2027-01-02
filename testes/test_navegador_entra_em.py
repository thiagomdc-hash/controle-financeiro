"""Receita no Chrome: conta e tipo em dois campos. Valores inventados."""
import pytest

from testes.test_navegador import abrir, aviso, expect, foto, incluir_conta, pagina, servidor  # noqa: F401
from testes.test_navegador_abertura import historia
from testes.test_navegador_cartoes import medir, nova

pytestmark = pytest.mark.navegador
NB = "\u00a0"


def tipo(j):
    return j.get_by_label("Tipo de conta que recebe")


def contas(p):
    return {(c["titulo"], c["tipo"]): c["saldo"] for c in p.evaluate("fetch('/api/inicio').then(r => r.json())")["contas"]}


def receita(p, conta, qual, origem="Salário", valor="100000"):
    j = nova(p, "Receita")
    j.get_by_label("Valor em reais").press_sequentially(valor)
    j.get_by_label("De onde veio").select_option(label=origem)
    j.get_by_role("combobox", name="Banco que recebe", exact=True).select_option(label=conta)
    tipo(j).select_option(label=qual)
    return j


def test_receita_escolhe_a_conta_e_depois_o_tipo(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "200000")
    historia(p, Banco_Sol=(1000, 50000))
    j = nova(p, "Receita")
    assert tipo(j).evaluate("s => s.selectedOptions[0].textContent") == "Conta corrente"
    nomes = j.get_by_role("combobox", name="Banco que recebe", exact=True).locator("option").all_inner_texts()
    assert [n.strip() for n in nomes] == ["Escolha o banco", "Banco Azul", "Banco Sol"]
    j.get_by_role("button", name="Cancelar").click()
    j = receita(p, "Banco Azul", "Investimento")
    expect(j.locator(".entra:visible")).to_contain_text("Entra como aporte no total aplicado, e não como rendimento.")
    expect(j.locator(".entra:visible")).to_contain_text(f"Banco Azul: Investimento: R${NB}0,00 → R${NB}1.000,00")
    medir(p, "receita-tipo")
    j.get_by_label("De onde veio").select_option(label="Juros e dividendos")
    expect(j.locator(".entra:visible")).to_contain_text("Faz parte do rendimento deste investimento.")
    j.get_by_label("De onde veio").select_option(label="Salário")
    tipo(j).select_option(label="Poupança")
    expect(j.locator(".entra:visible")).to_contain_text("Fica guardado, fora do saldo do dia a dia.")
    tipo(j).select_option(label="Investimento")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert contas(p) == {("Banco Azul", "corrente"): 200000, ("Banco Azul", "investimento"): 100000}
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(aviso(p)).to_be_hidden()
    assert contas(p)["Banco Azul", "investimento"] == 0


def test_banco_com_dois_tipos_pede_a_escolha_e_corrigir_troca_o_tipo(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "200000")
    historia(p, Banco_Sol=(1000, 50000))
    j = nova(p, "Receita")
    j.get_by_label("Valor em reais").press_sequentially("100000")
    j.get_by_label("De onde veio").select_option(label="Salário")
    j.get_by_role("combobox", name="Banco que recebe", exact=True).select_option(label="Banco Sol")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_have_text("Escolha o tipo de conta.")
    tipo(j).select_option(label="Conta corrente")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert contas(p)["Banco Sol", "corrente"] == 101000
    p.goto("/#lancamentos")
    p.locator("[data-foco^=l]").filter(has_text="Salário").click()
    j = p.get_by_role("dialog")
    assert tipo(j).evaluate("s => s.selectedOptions[0].textContent") == "Conta corrente"
    tipo(j).select_option(label="Investimento")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert contas(p)["Banco Sol", "corrente"] == 1000 and contas(p)["Banco Sol", "investimento"] == 150000
