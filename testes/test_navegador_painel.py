"""O painel de Hoje: executivo no computador e em lista no celular. Tudo inventado."""
from datetime import date, timedelta

import pytest

from testes.test_navegador import aviso, confirmar, expect, foto, incluir_conta, lancar, pagina, servidor  # noqa: F401
from testes.test_navegador_historico import cabe

pytestmark = pytest.mark.navegador
R = "R$\u00a0"


def enviar(p, caminho, corpo):
    r = p.evaluate("""async ([c, d]) => { const u = (await (await fetch('/api/inicio')).json()).usuario.id;
        const r = await fetch('/api/' + c, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario': String(u) }, body: JSON.stringify(d) }); return [r.status, await r.json()]; }""", [caminho, corpo])
    assert r[0] == 200, r
    return r[1]


def dia_de(p):
    return date.fromisoformat(p.evaluate("fetch('/api/inicio').then(r => r.json())")["hoje"])


def encher(p, antes=True):
    """Um mês com entradas, gastos e dois previstos, e o dia 1 do mês anterior para comparar."""
    hoje = dia_de(p)
    passado = (hoje.replace(day=1) - timedelta(days=1)).replace(day=1)
    conta = enviar(p, "contas", dict(nome="Banco Azul", tipo="corrente", dia_a_dia=True, saldo_inicial=930000, data_inicial=passado.isoformat()))["id"]
    cats = {c["nome"]: c["id"] for c in p.evaluate("fetch('/api/inicio').then(r => r.json())")["categorias"]}

    def por(tipo, valor, dia, nome, categoria=None, previsto=False):
        enviar(p, "lancamentos", dict(tipo=tipo, conta_id=conta, destino_id=None, valor=valor, data=dia.isoformat(), descricao=nome, categoria_id=cats.get(categoria), previsto=previsto, pedido=f"pedido-{nome}-{dia}"))
    if antes:
        por("receita", 500000, passado, "Salário")
        por("gasto", 200000, passado, "Aluguel", "Moradia")
        por("gasto", 50000, passado, "Feira", "Mercado")
    por("receita", 720000, hoje, "Salário do mês")
    por("gasto", 270000, hoje, "Aluguel do mês", "Moradia")
    por("gasto", 40000, hoje, "Feira do mês", "Mercado")
    por("gasto", 12000, hoje + timedelta(days=40), "Internet", "Moradia", True)
    por("receita", 150000, hoje + timedelta(days=45), "Projeto extra", previsto=True)
    p.goto("/#hoje")
    p.reload()
    return hoje, passado


def kpi(p, nome):
    return p.locator(".kpis > *").filter(has_text=nome)


def linha(p, texto):
    return p.locator(".quadro tbody tr").filter(has_text=texto)


def test_painel_com_comparacao(pagina):
    p = pagina
    encher(p)
    expect(p.locator("main .hero")).to_have_text("R$15.900,00")  # 9.300 + 2.500 do mês anterior + 4.100 deste
    expect(kpi(p, "Resultado do mês")).to_contain_text(f"+{R}4.100,00")
    expect(kpi(p, "Resultado do mês").locator(".var")).to_have_text("+64,0%")
    expect(kpi(p, "Gastos do mês")).to_contain_text(f"{R}3.100,00")
    expect(kpi(p, "Gastos do mês").locator(".var")).to_have_text("+24,0%")
    expect(kpi(p, "Gastos do mês").locator(".var")).to_have_class("var ruim")
    expect(linha(p, "Moradia")).to_contain_text("+35,0%")
    expect(linha(p, "Mercado").locator(".var")).to_have_class("var bom")
    expect(linha(p, "Total")).to_contain_text(f"{R}3.100,00")
    expect(linha(p, "Internet")).to_contain_text(f"{R}15.780,00")
    expect(linha(p, "Projeto extra")).to_contain_text(f"{R}17.280,00")
    expect(p.locator(".nota-v")).to_contain_text("até o dia" if dia_de(p).day < 28 else "contra")


def test_computador_tem_circulo_e_celular_tem_barra(pagina):
    p = pagina
    encher(p)
    for largura in (320, 360, 390, 768, 800, 820, 1024, 1100, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        celular = largura < 800
        expect(p.locator(".tira")).to_be_visible(visible=celular)
        expect(p.locator(".anel")).to_be_visible(visible=not celular)
        cabe(p)
        cortados = p.evaluate("""() => [...document.querySelectorAll('.kpis *, .quadro *, .tira-l *')].filter(e => e.offsetWidth && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.textContent)""")
        assert cortados == [], (largura, cortados)
        foto(p, f"painel-{largura}")
    expect(p.locator(".anel")).to_contain_text("43%")


def test_sem_mes_anterior_nao_inventa_comparacao(pagina):
    p = pagina
    encher(p, antes=False)
    expect(p.locator("main .hero")).to_have_text("R$13.400,00")
    expect(p.locator(".kpis .var")).to_have_count(0)
    expect(p.locator(".quadro").first).not_to_contain_text("Variação")
    expect(linha(p, "Moradia")).to_contain_text("87,1%")
    expect(p.locator(".nota-v")).to_contain_text("A comparação aparece quando o mês anterior estiver lançado desde o começo.")
    foto(p, "painel-sem-comparacao-390")


def test_mes_sem_gasto_e_sem_previsto(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    p.goto("/#hoje")
    expect(p.locator("main")).to_contain_text("Nenhum gasto em")
    expect(p.locator("main")).to_contain_text("Nada previsto.")
    lancar(p, "3250", "Padaria", categoria="Alimentação")  # gasto sem nenhuma entrada no mês
    expect(linha(p, "Alimentação")).to_contain_text("32,50")
    expect(p.locator(".tira-l")).to_contain_text("Sem entradas no mês")


def test_confirmar_pelo_painel(pagina):
    p = pagina
    encher(p)
    confirmar(p, "Internet")
    expect(p.locator("main .hero")).to_have_text("R$15.780,00")
    expect(linha(p, "Internet")).to_have_count(0)
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator("main .hero")).to_have_text("R$15.900,00")
    expect(linha(p, "Internet")).to_have_count(1)


def test_detalhes_ficam_abertos_depois_de_lancar(pagina):
    p = pagina
    encher(p)
    aluguel = p.get_by_role("button", name="Aluguel do mês")
    expect(aluguel).to_be_hidden()
    p.locator("summary", has_text="Últimos lançamentos").click()
    expect(aluguel).to_be_visible()
    lancar(p, "1000", "Café")
    expect(p.get_by_role("button", name="Café")).to_be_visible()
    p.locator("summary", has_text="Saldos e contas").click()
    expect(p.get_by_role("link", name="Ver investimentos")).to_be_visible()
    for largura in (320, 390, 820, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"painel-detalhes-{largura}")
    kpi(p, "Patrimônio").click()
    expect(p).to_have_url(p.evaluate("location.origin") + "/#rendimento")


def test_valores_escondidos_no_painel(pagina):
    p = pagina
    encher(p)
    p.get_by_role("button", name="Esconder os valores").click()
    for trecho in (".kpis", ".quadro >> nth=0", ".quadro >> nth=1"):
        expect(p.locator(trecho)).to_contain_text("••••")
        expect(p.locator(trecho)).not_to_contain_text(",00")


def prever(p, *previstos):
    """Previstos com a data de hoje: valem em qualquer dia do mês."""
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    conta, cats = d["contas"][0]["id"], {c["nome"]: c["id"] for c in d["categorias"]}
    for tipo, valor, nome, categoria in previstos:
        enviar(p, "lancamentos", dict(tipo=tipo, conta_id=conta, destino_id=None, valor=valor, data=d["hoje"], descricao=nome, categoria_id=cats.get(categoria), previsto=True, pedido=f"previsto-{nome}-hoje"))
    p.reload()


def test_gasto_pago_e_previsto_no_mesmo_grafico(pagina):
    p = pagina
    encher(p)
    prever(p, ("gasto", 80000, "Condomínio", "Moradia"), ("gasto", 95000, "Escola", "Saúde"), ("receita", 80000, "Extra", None))
    R0, moradia = f"{R}0,00", linha(p, "Moradia")
    expect(moradia.locator("td")).to_have_text(["Moradia", f"{R}2.700,00", "+35,0%", f"{R}800,00", f"{R}3.500,00"])
    expect(linha(p, "Saúde").locator("td")).to_have_text(["Saúde", R0, "", f"{R}950,00", f"{R}950,00"])
    expect(linha(p, "Total").locator("td")).to_have_text(["Total", f"{R}3.100,00", "+24,0%", f"{R}1.750,00", f"{R}4.850,00"])
    expect(kpi(p, "Gastos do mês").locator("b")).to_have_text(f"{R}4.850,00")  # o destaque é o total do mês
    expect(kpi(p, "Gastos do mês")).to_contain_text(f"Já pago: {R}3.100,00")
    expect(kpi(p, "Resultado do mês").locator("b")).to_have_text(f"+{R}3.150,00")  # 8.000 menos 4.850
    expect(kpi(p, "Resultado do mês")).to_contain_text(f"Até hoje: {R}4.100,00")
    for largura in (320, 390, 800, 820, 1024, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        cortados = p.evaluate("""() => [...document.querySelectorAll('.kpis *, .quadro *, .tira-l *, .chave-p *')].filter(e => e.offsetWidth && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.textContent)""")
        assert cortados == [], (largura, cortados)
        assert p.evaluate("[...document.querySelectorAll('.quadro tbody .cor')].every(e => e.parentElement.offsetHeight < 45)"), largura  # o nome cabe numa linha
        foto(p, f"previsao-{largura}")
    assert p.evaluate("[...document.querySelectorAll('.anel path:not(.traco)')].every(e => getComputedStyle(e).stroke === 'none')")
    expect(p.locator(".anel")).to_contain_text("39%")  # 3.100 de 8.000
    expect(p.locator(".anel")).to_contain_text("61% com o previsto")
    # a mesma categoria fica junta: o previsto começa onde o pago termina
    assert p.evaluate("[...document.querySelectorAll('.anel path')].map(e => `${e.dataset.cor ?? ''}${e.getAttribute('class') ?? ''}`).join(' ')") == "resto 0 0previsto 0traco 1previsto 1traco 2"
    confirmar(p, "Escola")
    expect(linha(p, "Saúde").locator("td")).to_have_text(["Saúde", f"{R}950,00", "Novo", R0, f"{R}950,00"])
    expect(linha(p, "Total").locator("td").last).to_have_text(f"{R}4.850,00")


def test_so_previsto_ja_mostra_o_grafico(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    prever(p, ("gasto", 3000, "Luz", "Moradia"))
    p.goto("/#hoje")
    expect(linha(p, "Moradia").locator("td")).to_have_text(["Moradia", f"{R}0,00", f"{R}30,00", f"{R}30,00"])
    expect(p.locator(".tira .prev")).to_have_count(1)
    expect(p.locator(".tira-l")).to_contain_text("Sem entradas no mês")


def test_numeros_e_compromissos_alinhados(pagina):
    p = pagina
    encher(p)
    prever(p, ("gasto", 80000, "Condomínio", "Moradia"))

    def conferir(nome, larguras):
        for largura in larguras:
            p.set_viewport_size(dict(width=largura, height=844))
            cabe(p)
            if largura < 800:  # em lista, os números param todos na margem direita
                sobra = p.evaluate("""() => { const d = document.querySelector('.kpis').getBoundingClientRect().right;
                    return [...document.querySelectorAll('.kpi:not(.principal-k) > b')].map(e => Math.round(d - e.getBoundingClientRect().right)); }""")
                assert sobra == [0, 0, 0], (largura, sobra)
            desvio = p.evaluate("""() => { const base = (e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getClientRects()[0].bottom; };
                return [...document.querySelectorAll('.quadro tr:has(.comp)')].flatMap(l => [...l.querySelectorAll('td')].slice(1).map(c => Math.abs(base(c) - base(l.querySelector('.comp b'))))); }""")
            assert desvio and max(desvio) <= 1, (largura, desvio)
            foto(p, f"{nome}-{largura}")
    expect(linha(p, "Condomínio")).to_have_count(1)
    conferir("alinhado", (320, 390, 768, 820, 1280))
    expect(kpi(p, "Gastos do mês").locator(".var")).to_be_visible()
