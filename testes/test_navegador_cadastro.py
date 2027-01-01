"""Contas cadastradas no Chrome, com bancos e pessoas inventados."""
import pytest

from testes.test_historico import dia, planilha
from testes.test_navegador import aviso, expect, foto, pagina, servidor  # noqa: F401
from testes.test_navegador_historico import cabe, enviar

pytestmark = pytest.mark.navegador
# jan/2026 a jan/2027: Azul dividida por pessoa, Cinza sem registro desde setembro, Roxo zerado só em janeiro
PLANILHA = planilha(*[l for n in range(13) for a, m in [(2026 + n // 12, n % 12 + 1)] for l in (
    [dia(a, m), "Azul | Ana", 2000, 50000], [dia(a, m), "Azul | Bruno", 1000, None], [dia(a, m), "Roxo", 300 if n < 12 else 0, None],
    *([[dia(a, m), "Cinza", 400, None]] if n < 8 else []))])


@pytest.fixture
def cadastro(pagina):
    p = pagina
    enviar(p, PLANILHA)
    p.get_by_role("button", name="Gravar ").click()
    p.get_by_role("button", name="Contas cadastradas").click()
    expect(p.get_by_role("heading", name="Contas cadastradas")).to_be_visible()
    return p


def conta(p, nome):
    return p.locator(".cad").filter(has=p.get_by_text(nome, exact=True))


def test_lista_o_que_veio_do_historico(cadastro):
    p = cadastro
    assert p.locator(".cad b").all_inner_texts() == ["Azul | Ana", "Azul | Bruno", "Cinza", "Roxo"]
    expect(conta(p, "Azul | Ana")).to_contain_text("R$\u00a052.000,00")
    expect(conta(p, "Azul | Ana").locator(".tit")).to_contain_text("Ana")  # sugestão tirada do nome
    expect(conta(p, "Cinza")).to_contain_text("Titular a preencher")
    expect(conta(p, "Cinza")).to_contain_text("Sem registro")
    expect(p.locator(".pergunta")).to_have_count(1)  # Roxo parou só neste mês: ainda é cedo para perguntar
    expect(p.locator(".pergunta")).to_contain_text("Cinza: sem saldo desde setembro de 2026")
    p.get_by_role("group", name="Titular").get_by_role("button", name="Bruno").click()
    expect(p.locator(".cad b")).to_have_text(["Azul | Bruno"])
    p.get_by_role("group", name="Titular").get_by_role("button", name="Todos").click()
    for largura in (320, 390, 820, 1100, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"cadastro-{largura}")


def test_edita_para_e_reativa_com_data(cadastro):
    p = cadastro
    p.get_by_role("button", name="Marcar como inativa").click()
    j = p.get_by_role("dialog", name="Editar conta")
    expect(j.get_by_label("Inativa desde")).to_have_value("2026-09-01")
    j.get_by_label("Nome").fill("Cinza antiga")
    assert j.locator("datalist option").evaluate_all("os => os.map(o => o.value)") == ["Ana", "Bruno"]
    j.get_by_label("Titular").fill("Ana")
    j.get_by_label("Agência").fill("0001")
    j.get_by_label("Número da conta").fill("77-1")
    foto(p, "cadastro-janela-390")
    j.get_by_role("button", name="Salvar").click()
    expect(aviso(p)).to_contain_text("Cinza antiga: mudança salva")
    expect(p.locator(".pergunta")).to_have_count(0)
    p.get_by_role("button", name="Inativas (1)").click()
    c = conta(p, "Cinza antiga")
    for texto in ("Ana", "Ag. 0001, conta 77-1", "Inativa desde 01/09/2026"):
        expect(c).to_contain_text(texto)
    p.reload()  # ficou gravado
    p.get_by_role("button", name="Contas cadastradas").click()
    p.get_by_role("button", name="Inativas (1)").click()
    p.get_by_role("button", name="Editar: Cinza antiga").click()
    j.get_by_role("button", name="Reativar a conta").click()
    j.get_by_label("Reativada em").fill("2026-08-01")
    j.get_by_role("button", name="Salvar").click()
    expect(j.get_by_role("alert")).to_have_text("Cada data precisa ser depois da anterior.")
    j.get_by_label("Reativada em").fill("2026-12-10")
    for largura in (320, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        assert j.evaluate("d => d.scrollWidth <= d.clientWidth")
    j.get_by_role("button", name="Salvar").click()
    p.get_by_role("button", name="Ativas (4)", exact=True).click()
    expect(conta(p, "Cinza antiga")).to_contain_text("Reativada em 10/12/2026")
    p.get_by_role("button", name="Editar: Cinza antiga").click()
    j.get_by_role("button", name="Tirar a última mudança").click()
    expect(j.get_by_label("Reativada em")).to_have_count(0)


def test_continua_ativa_nao_pergunta_de_novo(cadastro):
    p = cadastro
    p.get_by_role("button", name="Continua ativa").click()
    expect(p.locator(".pergunta")).to_have_count(0)
    p.reload()
    p.get_by_role("button", name="Contas cadastradas").click()
    expect(p.locator(".cad:not(.titulos)")).to_have_count(4)
    expect(p.locator(".pergunta")).to_have_count(0)


def test_conta_inativa_nao_e_pedida_no_saldo_do_mes(cadastro):
    p = cadastro
    p.get_by_role("button", name="Editar: Azul | Bruno").click()
    j = p.get_by_role("dialog")
    j.get_by_role("button", name="Marcar como inativa").click()
    expect(j).to_contain_text("Esta conta ainda tem R$\u00a01.000,00")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    p.get_by_role("button", name="Voltar").click()
    expect(p.locator("main .hero")).to_have_text("R$53.000,00")  # o dinheiro não muda
    p.get_by_role("button", name="Informar saldo de fevereiro").click()
    expect(p.get_by_label("Azul | Ana, Conta corrente")).to_be_visible()
    expect(p.get_by_label("Azul | Bruno, Conta corrente")).to_have_count(0)


def test_conta_do_app_e_conta_fora_do_historico(cadastro):
    p = cadastro
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Nome").fill("Bolso")
    j.get_by_role("button", name="Dinheiro em espécie").click()
    j.get_by_role("button", name="Salvar").click()
    expect(conta(p, "Bolso")).to_contain_text("Dinheiro em espécie")
    p.get_by_role("button", name="Editar: Bolso").click()
    expect(j.get_by_label("Agência")).to_be_hidden()  # carteira não tem banco
    j.get_by_label("Titular").fill("Ana")
    j.get_by_role("button", name="Salvar").click()
    expect(conta(p, "Bolso").locator(".tit")).to_contain_text("Ana")
    p.get_by_role("button", name="Editar: Bolso").click()
    j.get_by_role("button", name="Tipo, uso e saldo inicial").click()
    expect(j.get_by_label("Tipo")).to_have_value("carteira")
    j.get_by_role("button", name="Cancelar").click()
    p.get_by_role("button", name="Esconder os valores").click()
    assert "52.000" not in p.locator("#app").inner_text()


def selos(p):
    """Letras e cor do marcador de cada linha. Sem titular, não há marcador."""
    return p.locator(".cad:not(.titulos) .selo").evaluate_all("ss => ss.map(s => [s.textContent, [...s.classList].find(c => c.startsWith('cor-')) ?? ''])")


def test_marcador_de_cada_titular(cadastro):
    p = cadastro
    assert selos(p) == [["A", "cor-dourado"], ["B", "cor-verde"]]  # sugestão, antes de alguém escolher
    p.get_by_role("button", name="Editar: Cinza").click()
    j = p.get_by_role("dialog")
    expect(j.locator(".marcador")).to_be_hidden()  # sem titular, não há o que marcar
    j.get_by_label("Titular").fill("Maria de Souza")
    expect(j.get_by_label("Letras do marcador")).to_have_value("MS")
    expect(j).to_contain_text("Vale para todas as contas de Maria de Souza.")
    expect(j.get_by_role("button", name="Azul", exact=True)).to_have_attribute("aria-pressed", "true")  # a primeira cor livre
    j.get_by_role("button", name="Dourado").click()
    expect(j.get_by_role("button", name="Dourado")).to_be_focused()
    j.get_by_label("Letras do marcador").fill("ma")
    for largura in (320, 1280, 390):
        p.set_viewport_size(dict(width=largura, height=844))
        assert j.evaluate("d => d.scrollWidth <= d.clientWidth")
        foto(p, f"marcador-janela-{largura}")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    # a cor que as outras pessoas já mostravam não muda por causa da nova
    assert selos(p) == [["A", "cor-dourado"], ["B", "cor-verde"], ["MA", "cor-dourado"]]
    p.get_by_role("button", name="Editar: Roxo").click()
    j.get_by_label("Titular").fill("Ana")
    j.get_by_role("button", name="Terracota").click()
    j.get_by_label("Letras do marcador").fill("")  # em branco, voltam as iniciais
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    certo = [["A", "cor-terra"], ["B", "cor-verde"], ["MA", "cor-dourado"], ["A", "cor-terra"]]
    assert selos(p) == certo
    for largura in (320, 390, 820, 1280):
        p.set_viewport_size(dict(width=largura, height=844))
        cabe(p)
        foto(p, f"marcador-{largura}")
    p.reload()
    p.get_by_role("button", name="Contas cadastradas").click()
    assert selos(p) == certo


def test_marcador_tambem_na_janela_aberta_por_contas(cadastro):
    p = cadastro
    p.get_by_role("button", name="Voltar").click()
    p.get_by_role("button", name="Editar: Azul | Bruno").click()
    j = p.get_by_role("dialog")
    expect(j.get_by_label("Letras do marcador")).to_have_value("B")
    expect(j.get_by_role("button", name="Verde")).to_have_attribute("aria-pressed", "true")
    assert j.locator("datalist option").count() == 2
    j.get_by_role("button", name="Lilás").click()
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    p.get_by_role("button", name="Contas cadastradas").click()
    assert selos(p)[:2] == [["A", "cor-dourado"], ["B", "cor-lilas"]]


def test_marcador_em_conta_do_app(cadastro):
    p = cadastro
    p.get_by_role("button", name="Incluir conta").click()
    j = p.get_by_role("dialog")
    j.get_by_label("Nome").fill("Bolso")
    j.get_by_role("button", name="Dinheiro em espécie").click()
    j.get_by_role("button", name="Salvar").click()
    p.get_by_role("button", name="Editar: Bolso").click()
    j.get_by_label("Titular").fill("Zeca")
    j.get_by_role("button", name="Água").click()
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    expect(conta(p, "Bolso").locator(".selo")).to_have_class("selo cor-agua mini")
