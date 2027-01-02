"""Contas repetidas e exclusão de conta no Chrome, com bancos e valores inventados."""
import pytest

from testes.test_navegador import abrir, aviso, expect, foto, incluir_conta, pagina, servidor  # noqa: F401
from testes.test_navegador_abertura import historia
from testes.test_navegador_cartoes import medir
from testes.test_navegador_entra_em import contas

pytestmark = pytest.mark.navegador
R = "R$\u00a0"


def patrimonio(p):
    return p.evaluate("fetch('/api/inicio').then(r => r.json())")["resumo"]["patrimonio"]


def desde_o_dia_1(p):
    """As contas nascem com a data de hoje. Aqui elas já existiam na abertura, seja qual for o dia em que o teste roda."""
    assert p.evaluate("""async () => { const i = await (await fetch('/api/inicio')).json(), r = [];
        for (const { nome, tipo, dia_a_dia, saldo_inicial, id } of i.contas) r.push((await fetch('/api/contas/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-Usuario': String(i.usuario.id) },
          body: JSON.stringify({ nome, tipo, dia_a_dia, saldo_inicial, data_inicial: i.hoje.slice(0, 7) + '-01' }) })).status);
        return r; }""") == [200, 200]


def test_avisa_mostra_e_junta_sem_contar_em_dobro(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "90000")
    incluir_conta(p, "Banco Verde", "70000")
    desde_o_dia_1(p)
    historia(p, Banco_Azul=(100000, 500000), Banco_Lilas=(70000, None), Banco_Sol=(None, 30000))
    assert patrimonio(p) == 860000
    expect(p.locator("main")).to_contain_text("2 contas podem estar contadas duas vezes no patrimônio")
    expect(p.get_by_role("link", name="Escolher o que entra em Hoje")).to_have_count(0)  # uma pergunta de cada vez
    medir(p, "dobro-aviso", "main")
    p.get_by_role("link", name="Conferir as contas").click()
    lilas, azul = p.get_by_label("Banco Lilas, Conta corrente"), p.get_by_label("Banco Azul, Conta corrente")
    assert [s.evaluate("s => s.selectedOptions[0].textContent") for s in (lilas, azul)] == ["Banco Verde", "Banco Azul"]
    expect(p.locator("main")).to_contain_text(f"No app, {R}900,00. Na abertura, {R}1.000,00. Fica {R}1.000,00.")
    expect(p.locator("main .stats")).to_contain_text(f"{R}7.000,00")  # 8.600 - 900 - 700
    lilas.select_option(label="É outra conta")
    expect(p.locator("main .stats")).to_contain_text(f"{R}7.700,00")
    medir(p, "dobro", "main")
    p.get_by_role("button", name="Salvar").click()
    expect(aviso(p)).to_contain_text("Contas conferidas")
    expect(p.locator("main")).not_to_contain_text("duas vezes")
    assert patrimonio(p) == 770000
    assert contas(p)["Banco Azul", "corrente"] == 100000


def test_excluir_conta_pede_confirmacao_e_com_lancamento_so_arquiva(pagina):
    p = pagina
    incluir_conta(p, "Banco Azul", "90000")
    incluir_conta(p, "Banco Verde", "70000")
    historia(p, Banco_Sol=(None, 30000))
    p.goto("/#contas")
    p.get_by_role("button", name="Contas cadastradas").first.click()
    p.get_by_role("button", name="Editar: Banco Azul").click()
    j = p.get_by_role("dialog", name="Editar conta")
    expect(j.get_by_role("button", name="Arquivar")).to_be_visible()
    j.get_by_role("button", name="Excluir").click()
    c = p.get_by_role("dialog", name="Excluir Banco Azul")
    expect(c).to_contain_text(f"{R}900,00 saem do patrimônio")
    expect(c).to_contain_text("Não dá para desfazer.")
    medir(p, "excluir-conta")
    c.get_by_role("button", name="Excluir").click()
    expect(aviso(p)).to_contain_text("Banco Azul: excluída")
    assert set(contas(p)) == {("Banco Verde", "corrente")}
    d = p.evaluate("fetch('/api/inicio').then(r => r.json())")
    from testes.test_navegador_cartoes import nova
    p.goto("/#hoje")
    j = nova(p)
    j.get_by_label("Valor em reais").press_sequentially("1000")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_have_count(0)
    assert d["contas"][0]["usos"] == 0
    p.goto("/#contas")
    p.get_by_role("button", name="Contas cadastradas").first.click()
    p.get_by_role("button", name="Editar: Banco Verde").click()
    j = p.get_by_role("dialog", name="Editar conta")
    expect(j.get_by_role("button", name="Arquivar")).to_be_visible()
    expect(j.get_by_role("button", name="Excluir")).to_have_count(0)
