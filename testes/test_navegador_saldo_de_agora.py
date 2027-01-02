"""O gráfico de Contas mostra a abertura do mês e, no mês atual, também o saldo de agora."""
import pytest
from playwright.sync_api import expect

from testes.test_navegador import expect, foto, incluir_conta, lancar, pagina, servidor  # noqa: F401,F811
from testes.test_navegador_abertura import historia
from testes.test_navegador_tipos import por_dialogo

pytestmark = pytest.mark.navegador
R = "R$\u00a0"


def em_hoje(p, *bancos):
    p.goto("/#do-historico")
    for b in bancos:
        p.get_by_role("checkbox", name=b).check()
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(p.locator("main .kpis, main .hero").first).to_be_visible()


def aba(p, nome):
    p.get_by_role("group", name="O que mostrar").get_by_role("button", name=nome).click()


def alturas(p):
    """Altura de cada pedaço da barra do mês atual, em relação à maior."""
    return p.locator(".pes button").last.evaluate("b => [...b.querySelectorAll('i')].map(i => [i.className, +i.style.getPropertyValue('--h')])")


def test_gasto_do_mes_aparece_tracejado(pagina):
    p = pagina
    historia(p, Banco_Azul=(500000, 2000000))
    em_hoje(p, "Banco Azul")
    lancar(p, "100000", "Mercado", categoria="Alimentação")
    p.goto("/#contas")
    aba(p, "Conta corrente")
    topo = p.locator(".mes-aberto")
    expect(topo.locator(".hero")).to_have_text("R$5.000,00")  # a abertura não muda
    expect(topo.locator(".agora-m")).to_have_text(f"Agora: {R}4.000,00▼ 1.000,00 desde a abertura")
    assert alturas(p) == [["dif desce", 0.2], ["corrente", 0.8]]
    expect(p.locator(".chave-m")).to_have_text("Saiu desde a abertura")
    expect(p.locator(".pes button").last).to_have_attribute("aria-label", f"{p.locator('.pes button').last.get_attribute('aria-label').split(':')[0]}: {R}5.000,00, agora {R}4.000,00")
    aba(p, "Investimentos")
    expect(topo.locator(".agora-m")).to_have_count(0)  # nada mudou nos investimentos
    expect(p.locator(".chave-m, .pes .dif")).to_have_count(0)
    aba(p, "Patrimônio")
    expect(topo.locator(".agora-m")).to_contain_text(f"Agora: {R}24.000,00")
    for largura in (320, 390, 820, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        foto(p, f"agora-desce-{largura}")
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    p.get_by_role("button", name="Esconder os valores").click()
    expect(topo).not_to_contain_text("24.000")
    expect(topo).not_to_contain_text("1.000")


def test_conta_fora_do_historico_entra_e_e_avisada(pagina):
    p = pagina
    incluir_conta(p, "Banco Novo", "200000")
    incluir_conta(p, "Bolso", "10000", tipo="Carteira")
    historia(p, Banco_Azul=(500000, None), Banco_Lilas=(300000, None))
    em_hoje(p, "Banco Azul", "Banco Lilas")
    p.goto("/#contas")
    topo = p.locator(".mes-aberto")
    aba(p, "Patrimônio")
    expect(topo.locator(".agora-m")).to_contain_text(f"Agora: {R}10.100,00▲ 2.100,00 desde a abertura")
    expect(topo).to_contain_text(f"Inclui {R}2.100,00 de contas que não estão no histórico.")
    aba(p, "Conta corrente")  # dinheiro em espécie não é conta corrente
    expect(topo.locator(".agora-m")).to_contain_text(f"Agora: {R}10.000,00▲ 2.000,00 desde a abertura")
    assert alturas(p) == [["dif sobe", 0.2], ["corrente", 0.8]]  # a barra de agora passa a ser a maior
    foto(p, "agora-sobe-390")
    p.locator(".mc").get_by_role("button", name="Banco Azul", exact=True).click()  # só uma conta: nada de fora entra
    expect(topo.locator(".hero")).to_have_text("R$5.000,00")
    expect(topo.locator(".agora-m")).to_have_count(0)
    expect(topo).not_to_contain_text("não estão no histórico")


def test_passar_para_investimento_nao_muda_o_patrimonio(pagina):
    p = pagina
    historia(p, Banco_Azul=(500000, 2000000))
    em_hoje(p, "Banco Azul")
    p.goto("/#contas")
    p.get_by_role("button", name="Contas cadastradas").click()
    p.get_by_role("button", name="Transferir: Banco Azul").click()
    por_dialogo(p, ("Banco Azul", "Conta corrente"), ("Banco Azul", "Investimento"), "100000").get_by_role("button", name="Transferir").click()
    expect(p.get_by_role("dialog")).to_have_count(0)
    p.get_by_role("button", name="Voltar").click()
    aba(p, "Conta corrente")
    expect(p.locator(".agora-m")).to_contain_text(f"Agora: {R}4.000,00")
    aba(p, "Investimentos")
    expect(p.locator(".agora-m")).to_contain_text(f"Agora: {R}21.000,00")
    aba(p, "Patrimônio")
    expect(p.locator(".agora-m, .pes .dif")).to_have_count(0)
