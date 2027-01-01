"""O histórico de saldos no Chrome, com bancos e valores inventados."""
import json

import pytest

from testes.test_historico import dia, planilha
from testes.test_navegador import aviso, expect, foto, pagina, servidor  # noqa: F401

pytestmark = pytest.mark.navegador
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# jan/2026 a jan/2027, sem maio
LINHAS = [l for n in range(13) if n != 4 for a, m in [(2026 + n // 12, n % 12 + 1)] for l in (
    [dia(a, m), "Banco Azul", 1000 + 100 * n, 50000 + 1000 * n], [dia(a, m), "Banco Verde", 500, None], [dia(a, m), "SolPrev", 7000, None])]
PLANILHA = planilha(*LINHAS, [dia(2027, 1, 1), "Banco Roxo", ";", None])


def enviar(p, conteudo=PLANILHA):
    p.goto("/#historico")
    p.locator("input[type=file]").set_input_files(dict(name="saldos.xlsx", mimeType=EXCEL, buffer=conteudo))


def importar(p):
    enviar(p)
    p.get_by_role("button", name="Gravar 48 saldos").click()
    expect(p.get_by_role("group", name="O que mostrar")).to_be_visible()


def cabe(p):
    assert p.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    cortados = p.evaluate("""[...document.querySelectorAll('main :is(b, span, small, dd, td, .hero)')].filter(e => e.offsetParent && !e.closest('.rolavel') && e.scrollWidth > e.clientWidth + 1
        && !['inline', 'contents'].includes(getComputedStyle(e).display) && e.clientWidth).map(e => e.textContent)""")
    assert cortados == []


def test_enviar_conferir_e_gravar(pagina):
    p = pagina
    p.goto("/#contas")
    p.get_by_role("link", name="Trazer histórico").click()
    expect(p.locator("main")).to_contain_text("O saldo de cada linha é o da abertura do mês")
    cabe(p)
    enviar(p, b"nao e excel")
    expect(p.get_by_role("alert")).to_have_text("Não consegui abrir. Envie um arquivo do Excel (.xlsx).")
    enviar(p)
    painel = p.locator("main")
    expect(painel).to_contain_text("01/2026 a 01/2027")
    expect(painel).to_contain_text("Meses sem registro: 05/2026")
    expect(painel).to_contain_text("Banco Roxo, 01/2027, tem “;”")
    linha = lambda nome: painel.locator(".stats div").filter(has_text=nome).locator("dd")
    expect(linha("Conta corrente em 01/2027")).to_have_text("R$\u00a02.700,00")
    p.get_by_label("SolPrev é investimento").uncheck()
    expect(linha("Conta corrente em 01/2027")).to_have_text("R$\u00a09.700,00")
    p.get_by_label("SolPrev é investimento").check()
    expect(linha("Investimentos em 01/2027")).to_have_text("R$\u00a069.000,00")
    cabe(p)
    foto(p, "historico-conferir-390")
    assert p.evaluate("fetch('/api/historico').then(r => r.json())")["meses"] == []
    p.get_by_role("button", name="Gravar 48 saldos").click()
    expect(aviso(p)).to_contain_text("Histórico gravado")
    expect(p.locator("main .hero")).to_have_text("R$71.700,00")


def linhas(p):
    """Nome e total de cada conta, na ordem da tela."""
    return p.locator(".mc").evaluate_all("ls => ls.map(l => [l.querySelector('b').textContent, l.querySelector('.tot').textContent])")


def test_celular_mostra_os_meses_no_alto_e_as_contas_embaixo(pagina):
    p = pagina
    importar(p)
    colunas = p.locator(".pes button")
    expect(colunas).to_have_count(12)  # abre nos últimos 12 meses: em janeiro, o ano novo teria uma coluna só
    expect(colunas.last).to_have_attribute("aria-label", "Janeiro de 2027: R$\u00a071.700,00")
    expect(colunas.first).to_have_attribute("aria-label", "Fevereiro de 2026: R$\u00a059.600,00")
    assert p.locator(".mc").first.bounding_box()["y"] < 844 - 58  # a primeira conta aparece sem rolar
    p.get_by_role("button", name="2026", exact=True).click()
    expect(colunas).to_have_count(12)
    expect(p.locator(".pes .vago")).to_have_count(1)
    p.get_by_role("button", name="Agosto: R$").click()
    aberto = p.locator(".mes-aberto")
    expect(aberto).to_contain_text("Abertura de agosto de 2026")
    expect(aberto.locator(".hero")).to_have_text("R$66.200,00")
    expect(p.locator(".divisao b")).to_have_text(["2.200,00", "64.000,00"])
    expect(p.get_by_role("heading", name="Contas em agosto de 2026")).to_be_visible()
    assert linhas(p) == [["Banco Azul", "58.700,00"], ["SolPrev", "7.000,00"], ["Banco Verde", "500,00"]]
    expect(p.locator(".mc").first).to_contain_text("Conta corrente 1.700,00")
    expect(p.locator(".soma .tot")).to_have_text("66.200,00")
    expect(aberto).to_contain_text("▲ 1.100,00 desde o mês anterior")
    foto(p, "historico-celular")
    p.get_by_role("button", name="Maio: R$").click()
    expect(aberto).to_contain_text("Estimado")
    expect(p.get_by_role("button", name="Informar o valor real")).to_be_visible()
    for parte, valor in (("Conta corrente", "1.900,00"), ("Investimentos", "61.000,00")):
        p.get_by_role("group", name="O que mostrar").get_by_role("button", name=parte).click()
        expect(aberto.locator(".hero")).to_have_text("R$" + valor)
        expect(p.locator(".soma .tot")).to_have_text(valor)
    p.get_by_role("button", name="Tudo", exact=True).click()
    expect(colunas).to_have_count(2)
    p.set_viewport_size(dict(width=190, height=844))  # como quem tem muitos anos: o escolhido continua à vista
    p.get_by_role("button", name="2026", exact=True).click()
    p.wait_for_function("(() => { const f = document.querySelector('.rola').getBoundingClientRect(), s = document.querySelector('.rola [aria-pressed=true]').getBoundingClientRect(); return s.left >= f.left && s.right <= f.right; })()")
    p.get_by_role("button", name="Tudo", exact=True).click()
    p.locator(".mc").get_by_role("button", name="Banco Azul", exact=True).click()  # o gráfico passa a mostrar só esta conta
    expect(aberto.locator(".hero")).to_have_text("R$62.000,00")
    expect(aberto).to_contain_text("Banco Azul")
    for largura in (390, 320):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
    p.get_by_role("button", name="Ver todas as contas").click()
    expect(aberto.locator(".hero")).to_have_text("R$69.000,00")
    p.get_by_role("button", name="Esconder os valores").click()
    assert not any(v in p.locator("#app").inner_text() for v in ("62.000", "1.000,00", "69.000"))


def test_computador_mostra_conta_investimentos_e_total(pagina):
    p = pagina
    importar(p)
    p.set_viewport_size(dict(width=1280, height=800))
    expect(p.locator(".pes button")).to_have_count(12)
    azul = p.locator(".mc").first
    expect(azul.locator(".n")).to_have_text(["2.200,00", "62.000,00", "64.200,00"])
    expect(p.locator(".soma .n")).to_have_text(["2.700,00", "69.000,00", "71.700,00"])
    direita = p.evaluate("[...document.querySelectorAll('.mc, .soma')].map(l => Math.round(l.querySelector('.tot').getBoundingClientRect().right))")
    assert len(set(direita)) == 1, direita  # os totais ficam na mesma coluna
    foto(p, "historico-1280-12meses")
    for largura in (1280, 1100, 820, 600):
        p.set_viewport_size(dict(width=largura, height=800))
        for parte in ("Patrimônio", "Conta corrente"):
            p.get_by_role("group", name="O que mostrar").get_by_role("button", name=parte).click()
            cabe(p)
            foto(p, f"historico-{largura}-{parte[:5]}")
    p.set_viewport_size(dict(width=1280, height=800))
    p.get_by_role("group", name="O que mostrar").get_by_role("button", name="Patrimônio").click()
    p.get_by_role("button", name="Ver a tabela").click()
    expect(p.locator("tbody tr").first).to_have_text("01/2027Banco AzulConta corrente2.200,00Planilha")
    expect(p.locator("tbody tr")).to_have_count(50)
    p.get_by_role("button", name="Próximas").click()
    expect(p.locator("main")).to_contain_text("51 a 52")


def test_mes_a_mes_no_computador(pagina):
    p = pagina
    importar(p)
    expect(p.get_by_role("button", name="Mês a mês")).to_have_count(0)  # no celular não cabe
    p.set_viewport_size(dict(width=1280, height=800))
    p.get_by_role("button", name="Mês a mês").click()
    expect(p.locator(".fecho b")).to_have_count(12)
    expect(p.locator(".fecho b").first).to_have_text("Janeiro de 2027")
    p.get_by_role("button", name="2026", exact=True).click()
    dezembro = p.locator(".fecho").first
    expect(dezembro.locator(".n")).to_have_text(["2.600,00", "68.000,00", "70.600,00"])
    dezembro.click()
    bancos = p.locator(".abertos .lc")
    expect(bancos.nth(0).locator("span")).to_have_text(["Banco Azul", "2.100,00", "61.000,00", "63.100,00"])
    expect(p.locator(".abertos .muda .n")).to_have_text(["+100,00", "+1.000,00", "+1.100,00"])
    cabe(p)
    foto(p, "historico-mes-a-mes")
    p.set_viewport_size(dict(width=390, height=800))
    expect(p.locator(".pes")).to_be_visible()


def test_editar_banco_que_nao_e_conta_do_app(pagina):
    p = pagina
    importar(p)
    p.get_by_role("button", name="Editar: SolPrev").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Nome").fill("Banco Azul")
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert")).to_have_text("Já existe uma conta com esse nome.")
    j.get_by_label("Nome").fill("Previdência")
    j.get_by_label("Número da conta").fill("77-1")
    j.get_by_role("button", name="Salvar").click()
    linha = p.locator(".mc").filter(has_text="Previdência")
    expect(linha).to_contain_text("Conta 77-1")
    expect(p.get_by_role("button", name="Editar: Previdência")).to_be_focused()
    p.get_by_role("button", name="Informar saldo de fevereiro").click()
    expect(p.get_by_label("Previdência, Investimentos")).to_be_visible()


def test_informar_o_saldo_do_mes(pagina):
    p = pagina
    importar(p)
    p.get_by_role("button", name="Informar saldo de fevereiro").click()
    expect(p.locator("main")).to_contain_text("É o saldo no começo do dia 1º, igual ao do fim do mês anterior.")
    azul = p.get_by_label("Banco Azul, Conta corrente")
    gravar = p.locator("main .btn.primary")
    expect(gravar).to_be_disabled()
    azul.fill("1234.56")
    gravar.click()
    expect(p.get_by_role("alert")).to_contain_text("Escreva o valor como 1.234,56")
    expect(azul).to_be_focused()
    azul.fill("2.345,60")
    expect(p.locator("main")).to_contain_text("Sem preencher: Banco Azul, SolPrev, Banco Verde")
    p.evaluate("dispatchEvent(new Event('redesenhar'))")  # voltar ao app redesenha a tela: o que foi digitado fica
    expect(azul).to_have_value("2.345,60")
    p.get_by_role("button", name="Repetir o saldo anterior nos vazios").click()
    expect(p.get_by_label("Banco Azul, Investimentos")).to_have_value("62.000,00")
    p.get_by_label("Outro banco").fill("Banco Novo")
    p.get_by_label("Outro banco").press("Enter")
    expect(p.get_by_label("Banco Novo, Conta corrente")).to_be_focused()
    p.get_by_label("Banco Novo, Conta corrente").fill("-50")
    for largura in (320, 390, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"historico-digitar-{largura}")
    p.set_viewport_size(dict(width=390, height=844))
    p.get_by_role("button", name="Gravar 5 saldos").click()
    expect(p.locator(".mes-aberto")).to_contain_text("Abertura de fevereiro de 2027")
    expect(p.locator(".mes-aberto .hero")).to_have_text("R$71.795,60")
    d = p.evaluate("fetch('/api/historico').then(r => r.json())")
    assert d["partes"]["corrente"]["Banco Novo"]["saldos"][-1] == -5000 and d["partes"]["corrente"]["Banco Azul"]["origens"][-1] == "manual"


def test_sem_conexao_ao_gravar_nao_perde_o_digitado(pagina):
    p = pagina
    importar(p)
    p.get_by_role("button", name="Informar saldo de fevereiro").click()
    p.get_by_label("Banco Azul, Conta corrente").fill("10")
    p.route("**/api/historico/abertura/2027-02", lambda r: r.abort())
    p.get_by_role("button", name="Gravar 1 saldo").click()
    expect(p.get_by_role("alert")).to_contain_text("Sem conexão")
    expect(p.get_by_label("Banco Azul, Conta corrente")).to_have_value("10")


def test_comecar_sem_planilha(pagina):
    p = pagina
    p.goto("/#historico")
    p.get_by_role("button", name="Digitar sem planilha").click()
    p.get_by_label("Outro banco").fill("<b>Banco</b>")
    p.get_by_role("button", name="Adicionar").click()
    p.get_by_label("<b>Banco</b>, Conta corrente").fill("100")
    p.get_by_role("button", name="Gravar 1 saldo").click()
    expect(p.locator(".mes-aberto .hero")).to_have_text("R$100,00")
    assert linhas(p) == [["<b>Banco</b>", "100,00"]]


def test_apagar_pede_confirmacao_e_outra_pessoa_nao_ve(pagina):
    p = pagina
    importar(p)
    p.goto("/entrar?email=bia@exemplo.com")
    p.goto("/#historico")
    expect(p.get_by_role("button", name="Digitar sem planilha")).to_be_visible()
    assert "Banco Azul" not in p.locator("#app").inner_text()
    p.goto("/entrar?email=ana@exemplo.com")
    p.goto("/#historico")
    p.get_by_role("button", name="Apagar o histórico").click()
    j = p.get_by_role("dialog")
    expect(j).to_contain_text("Não dá para desfazer")
    j.get_by_role("button", name="Fechar").click()
    expect(p.locator(".pes button").first).to_be_visible()
    p.get_by_role("button", name="Apagar o histórico").click()
    j.get_by_role("button", name="Apagar", exact=True).click()
    expect(p.get_by_role("button", name="Digitar sem planilha")).to_be_visible()
