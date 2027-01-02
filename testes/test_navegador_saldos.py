"""Saldos e contas em Hoje: patrimônio, evolução e contas com ícone, no Chrome. Bancos e valores inventados."""
import pytest

from testes.test_navegador import abrir, expect, foto, incluir_conta, lancar, pagina, servidor  # noqa: F401
from testes.test_navegador_abertura import MESES
from testes.test_navegador_historico import cabe
from testes.test_navegador_painel import enviar

pytestmark = pytest.mark.navegador
R = "R$\u00a0"


def inicio(p):
    return p.evaluate("fetch('/api/inicio').then(r => r.json())")


def antes(mes, n):
    t = int(mes[:4]) * 12 + int(mes[5:]) - 1 - n
    return f"{t // 12}-{t % 12 + 1:02}"


def gravar(p, mes, *saldos):
    d = inicio(p)
    r = p.evaluate("""([m, saldos, u]) => fetch('/api/historico/abertura/' + m, { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-Usuario': String(u) }, body: JSON.stringify({ saldos }) }).then(r => r.status)""",
                   [mes, [dict(banco=b, parte=parte, saldo=v) for b, parte, v in saldos], d["usuario"]["id"]])
    assert r == 200


def painel(p, aberto=True):
    """Três meses de aberturas, duas contas com saldo e uma zerada."""
    mes = inicio(p)["hoje"][:7]
    for n, soma in ((2, 0), (1, 400000), (0, 1000000)):
        gravar(p, antes(mes, n), ("Itaú | Ana", "corrente", 1000000), ("Nubank | Bruno", "corrente", 500000), ("Inter | Ana", "corrente", 0), ("XP Investimentos | Ana", "investimento", 8000000 + soma))
    p.goto("/#do-historico")
    p.reload()
    p.get_by_label("Inter | Ana").check()
    p.get_by_role("button", name="Usar em Hoje").click()
    expect(p.locator("main .hero")).to_have_text("R$15.000,00")
    if aberto:
        abrir(p, "Saldos e contas")
    return mes


def test_painel_de_saldos_e_contas(pagina):
    p = pagina
    mes = painel(p)
    s, contas = p.locator(".saldos"), p.locator(".conta-s")
    nome = MESES[int(mes[5:]) - 1]
    expect(s.locator(".total-s")).to_have_text("R$\u00a0105.000,00")
    expect(s).to_contain_text(f"Sem mudança desde a abertura de {nome}")
    expect(s.locator(".partes-s > div")).to_have_text([f"Dia a dia, 14%{R}15.000,00", f"Aplicado, 86%{R}90.000,00"])
    expect(s.locator(".evo-s")).to_contain_text(f"+10,5% desde {MESES[int(antes(mes, 2)[5:]) - 1]}")
    expect(s.locator(".evo-s svg")).to_have_attribute("aria-label", f"Patrimônio de {MESES[int(antes(mes, 2)[5:]) - 1]} até agora: de R$ 95 mil para R$ 105 mil")
    expect(contas).to_have_count(2)  # da maior para a menor, e a zerada fica recolhida
    expect(contas.first).to_contain_text("Itaú")
    expect(contas.first.get_by_role("img", name="Titular: Ana")).to_be_visible()
    expect(contas.first).to_contain_text("Sem mudança no mês")
    expect(contas.first.locator("img.logo")).to_be_visible()
    for largura in (320, 390, 768, 800, 820, 1024, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        cortados = p.evaluate("""() => [...document.querySelectorAll('.saldos *')].filter(e => e.offsetWidth && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.textContent)""")
        assert cortados == [], (largura, cortados)
        foto(p, f"saldos-{largura}")
    zeradas = p.get_by_role("button", name="Mostrar 1 conta zerada")
    zeradas.click()
    expect(contas).to_have_count(3)
    p.get_by_role("button", name="Esconder as contas zeradas").click()
    expect(contas).to_have_count(2)
    p.get_by_role("link", name="Ver desde").click()
    expect(p.get_by_role("group", name="O que mostrar")).to_be_visible()


def test_mudanca_do_mes_e_conta_nova(pagina):
    p = pagina
    mes = painel(p)
    nome = MESES[int(mes[5:]) - 1]
    d = inicio(p)
    conta = next(c for c in d["contas"] if "Nubank" in c["nome"])["id"]
    enviar(p, "lancamentos", dict(tipo="gasto", conta_id=conta, destino_id=None, valor=120000, data=d["hoje"], descricao="Mercado", categoria_id=None, previsto=False, pedido="pedido-saldos-1"))
    enviar(p, "contas", dict(nome="Cofre", tipo="corrente", dia_a_dia=True, saldo_inicial=30000, data_inicial=d["hoje"]))
    p.reload()
    abrir(p, "Saldos e contas")
    expect(p.locator(".conta-s").filter(has_text="Nubank")).to_contain_text(f"-{R}1.200,00 no mês")
    expect(p.locator(".conta-s").filter(has_text="Cofre")).to_contain_text(f"Incluída em {nome}")
    expect(p.locator(".saldos")).to_contain_text(f"-{R}900,00 desde a abertura de {nome}")


def test_sem_historico_so_mostra_o_que_existe(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    p.goto("/#hoje")
    abrir(p, "Saldos e contas")
    expect(p.locator(".saldos .total-s")).to_have_text("R$\u00a01.000,00")
    expect(p.locator(".evo-s")).to_have_count(0)
    expect(p.locator(".saldos")).not_to_contain_text("desde a abertura")
    lancar(p, "150000", "Conserto", categoria="Moradia")  # saldo negativo não tem barra
    expect(p.locator(".conta-s")).to_contain_text(f"-{R}500,00")
    expect(p.locator(".conta-s .barra-s")).to_have_count(0)
    foto(p, "saldos-negativo-390")


def test_icone_enviado_pela_pessoa_aparece_em_hoje(pagina):
    p = pagina
    ponto = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    enviar(p, "contas", dict(nome="Cofre", tipo="corrente", dia_a_dia=True, saldo_inicial=30000, data_inicial=inicio(p)["hoje"], instituicao="Banco Cofre", imagem=ponto))
    p.goto("/#hoje")
    p.reload()
    abrir(p, "Saldos e contas")
    expect(p.locator(".conta-s img.logo")).to_have_attribute("src", ponto)


def test_valores_escondidos_em_saldos(pagina):
    p = pagina
    painel(p, aberto=False)
    p.get_by_role("button", name="Esconder os valores").click()
    abrir(p, "Saldos e contas")
    s = p.locator(".saldos")
    expect(s).to_contain_text("••••")
    expect(s).not_to_contain_text(",00")
    expect(s).not_to_contain_text("mil")
    assert "mil" not in s.inner_html()


def test_conta_corrente_e_investimento_tem_a_mesma_cor_em_todo_o_app(pagina):
    p = pagina
    painel(p)
    cor = lambda sel: p.locator(sel).first.evaluate("e => getComputedStyle(e).backgroundColor")
    em_hoje = [cor(".partes-s > div:nth-child(1) dt i"), cor(".partes-s > div:nth-child(2) dt i")]
    assert p.locator(".area-s polyline").evaluate("e => getComputedStyle(e).stroke") == em_hoje[0]
    p.goto("/#contas")
    expect(p.locator(".divisao i.corrente")).to_be_visible()
    assert em_hoje == [cor(".divisao i.corrente"), cor(".divisao i.investimento")]
