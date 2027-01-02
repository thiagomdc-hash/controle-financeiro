"""Os achados da revisão geral de 01/01/2027 nas telas. Cada teste repete o caso que dava errado. Tudo inventado."""
import json
import re
from datetime import date, timedelta

import pytest

from testes.test_navegador import abrir_conta, aviso, expect, foto, incluir_conta, itens, lancar, pagina, por_dia_lancado, servidor  # noqa: F401
from testes.test_navegador_abertura import historia
from testes.test_navegador_agenda import encher_mes
from testes.test_navegador_cartoes import cadastrar, mesa, nova  # noqa: F401
from testes.test_navegador_historico import cabe
from testes.test_navegador_painel import enviar

pytestmark = pytest.mark.navegador


def conta_pronta(p, nome, saldo, tipo="corrente"):
    """Pelo servidor, sem passar pela tela."""
    return enviar(p, "contas", dict(nome=nome, tipo=tipo, dia_a_dia=tipo == "corrente", saldo_inicial=saldo, data_inicial="2026-01-01"))


def voltar(p):
    """O que acontece quando a pessoa volta para a aba."""
    p.evaluate("dispatchEvent(new Event('online'))")


@pytest.mark.parametrize("tela", ["rendimento", "lancamentos"])
def test_trocar_de_pessoa_em_outra_aba_nao_mostra_o_dinheiro_da_primeira(pagina, servidor, tela):
    p = pagina
    historia(p, Banco_Azul=(100000, 7777777))
    conta_pronta(p, "Carteira da Ana", 500000)
    p.reload()
    lancar(p, "3250", "Segredo da Ana")
    p.goto(f"/#{tela}")
    da_ana = p.locator("main").get_by_text("Segredo da Ana" if tela == "lancamentos" else "Banco Azul").first
    expect(da_ana).to_be_visible()
    outra = p.context.new_page()
    outra.goto("/entrar?email=bia@exemplo.com")
    expect(outra.get_by_role("heading", name="Hoje", level=1)).to_be_visible()
    vistos = []

    def devagar(rota):
        p.wait_for_timeout(700)
        vistos.append(da_ana.is_visible())
        rota.continue_()
    p.route("**/api/rendimento/*" if tela == "rendimento" else "**/api/lancamentos?*", devagar)
    voltar(p)
    p.wait_for_timeout(1800)
    assert vistos and not any(vistos)
    outra.close()


def test_sessao_vencida_apaga_os_nomes_do_aparelho(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "100000")
    guardados = """() => new Promise(ok => { const a = indexedDB.open('financas', 1); a.onsuccess = () => {
        const r = a.result.transaction('guardado').objectStore('guardado').get('nomes'); r.onsuccess = () => { a.result.close(); ok(Boolean(r.result)); }; }; })"""
    assert p.evaluate(guardados)
    p.context.clear_cookies()
    voltar(p)
    expect(p.get_by_role("link", name="Fazer login com o Google")).to_be_visible()
    assert not p.evaluate(guardados)


def test_o_que_falta_preencher_aparece_em_contas_cadastradas(pagina):
    p = pagina
    historia(p, Banco_Azul=(100000, None))
    for largura in (390, 820, 1280):
        p.set_viewport_size(dict(width=largura, height=900))
        p.goto("/#contas")
        p.reload()
        p.get_by_role("button", name="Contas cadastradas").click()
        for texto in ("Titular a preencher", "Agência e conta a preencher"):
            expect(p.get_by_text(texto)).to_be_visible()
        assert p.get_by_text("Titular a preencher").evaluate("e => e.getBoundingClientRect().height < 24 && !e.closest('.filtra')")


def test_janelas_respeitam_os_valores_escondidos(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "7777777")
    lancar(p, "4321", "Padaria")
    p.get_by_role("button", name="Esconder os valores").click()
    p.goto("/#contas")
    abrir_conta(p, "Banco Azul")
    p.get_by_role("button", name="Ajustar saldo: Banco Azul").click()
    campo = p.get_by_role("dialog").locator("input").first
    assert campo.get_attribute("type") == "password"
    p.get_by_role("button", name="Cancelar").click()
    p.goto("/#lancamentos")
    p.locator(".it button").filter(has_text="Padaria").click()
    j = p.get_by_role("dialog")
    if j.get_by_role("button", name="Editar lançamento").count():
        j.get_by_role("button", name="Editar lançamento").click()
    valor = p.get_by_role("dialog").get_by_label("Valor em reais")
    assert valor.get_attribute("type") == "password"
    p.get_by_role("button", name="Cancelar").click()
    p.get_by_role("button", name="Incluir lançamento").click()
    assert p.get_by_label("Valor em reais").get_attribute("type") != "password", "o que se digita agora precisa aparecer"


def test_categoria_escolhida_nao_se_perde_ao_trocar_o_tipo(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    incluir_conta(p, "Cofre", "0", "Guardado")
    j = nova(p)
    j.get_by_label("Categoria").select_option(label="Saúde")
    for tipo in ("Receita", "Gasto"):
        j.get_by_role("button", name=tipo, exact=True).click()
    assert j.get_by_label("Categoria").locator("option:checked").inner_text() == "Saúde"
    j.get_by_role("button", name="Cancelar").click()
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    lazer = next(c["id"] for c in d["categorias"] if c["nome"] == "Lazer")
    enviar(p, "lancamentos", dict(tipo="gasto", conta_id=d["contas"][0]["id"], categoria_id=lazer, valor=1000, data=d["hoje"], descricao="Presente", terceiro="José", pedido="pedido-terceiro"))
    p.goto("/#lancamentos")
    p.reload()
    p.locator("[data-foco^=l]").filter(has_text="Presente").click()
    j = p.get_by_role("dialog")
    caixa = j.get_by_label("Conta de terceiro")
    caixa.uncheck()
    caixa.check()
    p.wait_for_timeout(500)
    assert j.get_by_label("Categoria").locator("option:checked").inner_text() == "Lazer"


def test_esc_enquanto_salva_nao_esconde_a_recusa(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")

    def recusa(rota):
        p.wait_for_timeout(600)
        rota.fulfill(status=422, content_type="application/json", body=json.dumps(dict(erro="Recusado de teste")))
    p.route("**/api/lancamentos", recusa)
    j = nova(p)
    j.get_by_label("Valor em reais").press_sequentially("1000")
    j.get_by_role("button", name="Salvar").click(no_wait_after=True)
    p.keyboard.press("Escape")
    p.keyboard.press("Escape")
    expect(p.get_by_text("Recusado de teste")).to_be_visible()


def test_erro_do_servidor_ao_salvar_avisa_que_ficou_guardado(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    p.route("**/api/lancamentos", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
    j = nova(p)
    j.get_by_label("Valor em reais").press_sequentially("1000")
    j.get_by_role("button", name="Salvar").click()
    expect(aviso(p)).to_contain_text("guardado neste aparelho")


def test_desfazer_ja_estava_paga_volta_ao_que_faltava(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    k = enviar(p, "cartoes", dict(nome="Roxo", vence=10, melhor=3, conta_id=d["contas"][0]["id"]))["id"]
    compra = lambda v: enviar(p, "lancamentos", dict(tipo="gasto", cartao_id=k, valor=v, data=d["hoje"], descricao="", pedido=f"pedido-{v}-x"))
    compra(14590)
    mes = p.evaluate("fetch('/api/inicio').then(r => r.json())")["cartoes"][0]["faturas"][0]["mes"]
    enviar(p, f"cartoes/{k}/faturas/{mes}/quitar", {})
    compra(5000)
    p.goto("/#cartoes")
    p.reload()
    p.get_by_role("button", name="Pagar fatura: Roxo").click()
    p.get_by_label("Já paguei antes de usar o app").check()
    p.get_by_role("button", name="Marcar como paga").click()
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(p.locator("section.cartao .tot")).to_contain_text("50,00")


def outro_dia(p, hoje):
    def muda(rota):
        r = rota.fetch()
        rota.fulfill(response=r, json=r.json() | dict(hoje=hoje))
    p.route("**/api/inicio", muda)
    voltar(p)


def test_janela_aberta_a_meia_noite_aceita_o_dia_novo(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    hoje = date.fromisoformat(p.evaluate("fetch('/api/inicio').then(r => r.json())")["hoje"])
    proximo = (hoje.replace(day=28) + timedelta(days=5)).replace(day=1)
    p.goto("/#lancamentos")
    antes = p.locator(".mes h2").inner_text()
    j = nova(p)
    j.get_by_label("Valor em reais").press_sequentially("1000")
    outro_dia(p, proximo.isoformat())
    expect(p.locator(".mes h2")).not_to_have_text(antes)  # a tela passou para o mês novo
    j.get_by_label("Pago em").fill(proximo.isoformat())
    with p.expect_request(lambda r: r.method == "POST" and r.url.endswith("/api/lancamentos")):
        j.get_by_role("button", name="Salvar").click()


def test_banco_com_aspas_no_nome_nao_quebra_a_atualizacao(pagina):
    p = pagina
    historia(p, **{'Banco_"Aspas"': (100000, None)})
    p.goto("/#contas")
    p.get_by_role("button", name=re.compile("Corrigir|Saldo do mês|Informar")).first.click()
    campo = p.locator("[data-foco*=Aspas], [data-foco*=aspas]").first
    campo.focus()
    foco = campo.get_attribute("data-foco")
    voltar(p)
    p.wait_for_timeout(600)
    assert p.evaluate("document.activeElement.dataset.foco") == foco


def sem_sobrepor(p, seletor):
    """Nenhum filho encosta em outro, e nada passa da borda de quem está em volta."""
    return p.locator(seletor).evaluate("""e => { const f = [...e.children].filter(x => x.offsetParent).map(x => { const r = document.createRange(); r.selectNodeContents(x); return r.getBoundingClientRect(); });
        const bate = (a, b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 5 && b.top < a.bottom - 5;
        return !f.some((a, i) => f.slice(i + 1).some(b => bate(a, b))) && f.every(r => r.right <= e.parentElement.getBoundingClientRect().right + 1); }""")


def test_valores_grandes_cabem(pagina):
    p = pagina
    historia(p, Banco_Azul=(900000000, 1234567890))
    conta_pronta(p, "Carteira", 900000000)
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    conta = next(c["id"] for c in d["contas"])
    for v, mais in ((123456789, dict(previsto=True)), (20716895, {})):
        enviar(p, "lancamentos", dict(tipo="gasto", conta_id=conta, valor=v, data=d["hoje"], descricao=f"Gasto {v}", pedido=f"pedido-{v}") | mais)
    for largura in (320, 360, 390, 820, 1024, 1280):
        p.set_viewport_size(dict(width=largura, height=900))
        p.goto("/#rendimento")
        p.reload()
        heroi = p.locator("main .hero")
        expect(heroi).to_contain_text("12.345.678")
        assert heroi.evaluate("e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().right <= e.parentElement.getBoundingClientRect().right + 1; }"), largura
        foto(p, f"rev-rendimento-{largura}")
        p.goto("/#lancamentos")
        expect(p.locator(".it").first).to_be_visible()
        if largura < 800:
            assert sem_sobrepor(p, ".filtra .falta"), largura
        cabe(p)
        foto(p, f"rev-lancamentos-{largura}")


def test_situacao_da_compra_no_cartao_fica_alinhada(mesa):
    p = mesa
    incluir_conta(p, "Banco Azul", "1000000")
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    k = enviar(p, "cartoes", dict(nome="Roxo", vence=10, melhor=3, conta_id=d["contas"][0]["id"]))["id"]
    enviar(p, "lancamentos", dict(tipo="gasto", cartao_id=k, valor=1000, data=d["hoje"], descricao="Livro", pedido="pedido-livro"))
    p.goto("/#lancamentos")
    p.reload()
    por_dia_lancado(p)
    est = p.locator(".lan .est").last
    icone, texto = est.locator(".marca-s").bounding_box(), est.locator(".sit-t").bounding_box()
    assert abs((icone["y"] + icone["height"] / 2) - (texto["y"] + texto["height"] / 2)) < 4


def test_toque_de_44_e_titulo_longe_da_linha(pagina):
    p = pagina
    historia(p, Banco_Azul=(100000, None))
    conta_pronta(p, "Carteira", 1000)
    for largura in (320, 375, 390, 430):
        p.set_viewport_size(dict(width=largura, height=844))
        p.goto("/#contas")
        p.reload()
        p.get_by_role("button", name="Contas cadastradas").click()
        folga = p.evaluate("""() => { const r = document.createRange(); r.selectNodeContents(document.querySelector('.band h2'));
            return r.getBoundingClientRect().top - document.querySelector('.progress').getBoundingClientRect().bottom; }""")
        assert folga >= 2, (largura, folga)
        foto(p, f"rev-cadastradas-{largura}")
    p.goto("/#lancamentos")
    j = nova(p)
    assert j.get_by_role("button", name="Nova categoria").bounding_box()["height"] >= 44
    j.get_by_role("button", name="Cartão de crédito").click()
    assert j.get_by_role("button", name="Cadastrar cartão").bounding_box()["height"] >= 44


def test_cartao_de_nome_comprido_cabe_na_janela(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    enviar(p, "cartoes", dict(nome="Nubank Maria Aparecida Ultravioleta Internacional", vence=10, melhor=3, conta_id=d["contas"][0]["id"]))
    p.set_viewport_size(dict(width=320, height=700))
    p.reload()
    j = nova(p)
    j.get_by_role("button", name="Cartão de crédito").click()
    lista, janela = j.get_by_role("combobox", name="Cartão"), j.locator("form").bounding_box()
    c = lista.bounding_box()
    assert c["width"] >= 180 and c["x"] + c["width"] <= janela["x"] + janela["width"]
    foto(p, "rev-cartao-320")


def test_depois_de_excluir_o_foco_fica_no_titulo(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    lancar(p, "1000", "Padaria")
    p.goto("/#lancamentos")
    p.locator(".it button").filter(has_text="Padaria").click()
    j = p.get_by_role("dialog")
    if j.get_by_role("button", name="Editar lançamento").count():
        j.get_by_role("button", name="Editar lançamento").click()
    p.get_by_role("dialog").last.get_by_role("button", name="Excluir").click()
    expect(p.locator(".it")).to_have_count(0)
    p.wait_for_timeout(300)
    assert p.evaluate("document.activeElement.tagName") == "H1"


def test_endereco_estranho_abre_hoje(pagina):
    p = pagina
    p.goto("/#constructor")
    p.reload()
    expect(p.get_by_role("heading", name="Hoje", level=1)).to_be_visible()


def test_corrigir_o_valor_mostra_a_fatura_em_que_a_compra_ja_esta(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "1000000")
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    conta, dia = d["contas"][0]["id"], int(d["hoje"][8:])
    # o melhor dia começa depois da compra e passa a ser o próprio dia dela
    k = enviar(p, "cartoes", dict(nome="Roxo", vence=15, melhor=dia + 1 if dia < 28 else 1, conta_id=conta))["id"]
    enviar(p, "lancamentos", dict(tipo="gasto", cartao_id=k, valor=1000, data=d["hoje"], descricao="Livro", pedido="pedido-livro"))
    vence = p.evaluate("fetch('/api/inicio').then(r => r.json())")["cartoes"][0]["faturas"][0]["vence"]
    p.evaluate("""async ([k, d]) => { const u = (await (await fetch('/api/inicio')).json()).usuario.id;
        await fetch('/api/cartoes/' + k, { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-Usuario': String(u) }, body: JSON.stringify(d) }); }""", [k, dict(nome="Roxo", vence=15, melhor=dia, conta_id=conta)])
    p.goto("/#lancamentos")
    p.reload()
    p.locator("[data-foco^=l]").filter(has_text="Livro").first.click()
    j = p.get_by_role("dialog")
    expect(j.locator(".entra").last).to_contain_text(f"{vence[8:]}/{vence[5:7]}/{vence[:4]}")
