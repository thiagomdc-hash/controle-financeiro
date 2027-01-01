"""Investimentos: total aplicado, aportes, resgates e rendimento, no Chrome. Bancos e valores inventados."""
import pytest

from testes.test_navegador import abrir, expect, foto, pagina, servidor  # noqa: F401
from testes.test_navegador_abertura import MESES, historia, valor
from testes.test_navegador_historico import cabe
from testes.test_navegador_tipos import lado

pytestmark = pytest.mark.navegador
R = "R$\u00a0"


def transferir(p, valor_, de, para):
    j = p.get_by_role("dialog")
    j.get_by_label("Valor em reais").press_sequentially(valor_)
    lado(j, "De", *de)
    lado(j, "Para", *para)
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)


def test_do_aporte_ao_rendimento(pagina):
    p = pagina
    mes = historia(p, Banco_Azul=(2000000, 5000000), Banco_Verde=(None, 3000000))
    seguinte = f"01/{MESES.index(mes) + 2:02}" if mes != MESES[11] else "01/01"
    total = p.locator(".saldos .total-s")
    expect(total).to_have_text("R$\u00a0100.000,00")  # todos os bancos, mesmo antes de virarem conta
    abrir(p, "Saldos e contas")
    p.get_by_role("link", name="Ver investimentos").click()
    main = p.locator("main")
    expect(main.locator(".hero")).to_have_text("R$80.000,00")
    expect(main).to_contain_text("Nenhum aporte ou resgate neste mês.")

    p.get_by_role("button", name="Incluir", exact=True).click()
    transferir(p, "1000000", ("Banco Azul", "Conta corrente"), ("Banco Azul", "Investimento"))
    expect(main.locator(".hero")).to_have_text("R$90.000,00")
    expect(valor(p, "Aportes")).to_have_text(f"+{R}10.000,00")
    aporte = main.locator("li").filter(has_text="Aporte")
    expect(aporte).to_contain_text("Vale por")
    for largura in (320, 820, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"rendimento-aberto-{largura}")

    p.get_by_role("button", name=f"Informar saldo de {seguinte}").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro")).to_have_text("Digite o saldo de pelo menos um investimento.")
    azul, verde = j.get_by_label("Banco Azul"), j.get_by_label("Banco Verde")
    azul.press_sequentially("0")
    expect(azul).to_have_value("0,00")  # resgatou tudo
    azul.press("Backspace")
    expect(azul).to_have_value("")
    azul.press_sequentially("6050000")
    expect(j).to_contain_text(f"até aqui: +{R}500,00")
    foto(p, "rendimento-informar-390")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(main).to_contain_text(f"Falta o saldo de {seguinte} de Banco Verde.")

    p.get_by_role("button", name=f"Informar saldo de {seguinte}").click()
    expect(azul).to_have_value("60.500,00")
    verde.press_sequentially("2980000")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(main.locator("h3").first).to_have_text(f"Rendimento de {mes}")
    expect(main.locator(".hero")).to_have_text("R$300,00")
    expect(valor(p, "Rendimento")).to_have_text(f"+{R}300,00")
    expect(main.locator("li").filter(has_text="Banco Verde").first).to_contain_text(f"-{R}200,00")
    for largura in (320, 820, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"rendimento-fechado-{largura}")
    main.locator("button.linha").filter(has_text="Banco Azul").first.click()
    expect(j).to_contain_text("Na média do mês, havia")
    j.get_by_role("button", name="Fechar").click()

    aporte.locator("button").click()  # corrigir o aporte refaz a conta
    j.get_by_label("Valor em reais").fill("")
    j.get_by_label("Valor em reais").press_sequentially("1020000")
    j.get_by_role("button", name="Salvar").click()
    expect(main.locator(".hero")).to_have_text("R$100,00")

    p.goto("/#hoje")
    expect(total).to_have_text(f"{R}100.000,00")
    expect(p.locator(".partes-s > div").filter(has_text="Aplicado").locator("dd").first).to_have_text(f"{R}90.200,00")
    for largura in (320, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"hoje-agora-{largura}")


def test_chega_por_contas_e_sem_investimento(pagina):
    p = pagina
    historia(p, Banco_Azul=(2000000, None))
    p.goto("/#contas")
    p.get_by_role("button", name="Rendimento", exact=True).click()
    expect(p.locator("main")).to_contain_text("Nenhum investimento neste mês.")
    p.get_by_role("link", name="Ver contas").first.click()
    expect(p.get_by_role("group", name="O que mostrar")).to_be_visible()
