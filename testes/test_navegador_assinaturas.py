"""Assinaturas no cartão: incluir, ver, mudar e encerrar, no Chrome. Tudo inventado."""
import pytest

from testes.test_navegador import aviso, expect, foto, pagina, servidor  # noqa: F401
from testes.test_navegador_cartoes import NB, medir, nova
from testes.test_navegador_fatura import inicio, roxo  # noqa: F401
from testes.test_navegador_revisao import enviar

pytestmark = pytest.mark.navegador
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()


def somar(mes, n):
    t = int(mes[:4]) * 12 + int(mes[5:]) - 1 + n
    return f"{t // 12}-{t % 12 + 1:02d}"


def dd(iso):
    return f"{iso[8:]}/{iso[5:7]}"


def assinar(p, k, **mais):
    return enviar(p, "assinaturas", dict(cartao_id=k, valor=3990, data=inicio(p)["hoje"], repete="mes", fim=None, descricao="Filmes", categoria_id=None, pedido="assina-0001") | mais)


def em_cartoes(p):
    p.goto("/#cartoes")
    p.reload()
    return p.locator(".assina")


def test_incluir_pelo_lancamento_e_desfazer(roxo):  # noqa: F811
    p, _ = roxo
    hoje = inicio(p)["hoje"]
    j = nova(p)
    j.get_by_role("button", name="Cartão de crédito").click()
    expect(j.get_by_label("Até quando")).to_be_hidden()
    j.get_by_role("button", name="Assinatura", exact=True).click()
    j.get_by_label("Valor em reais").press_sequentially("3990")
    j.get_by_label("Descrição").fill("Filmes")
    expect(j.get_by_label("Parcelas")).to_be_hidden()
    expect(j.get_by_label("Primeira cobrança")).to_have_value(hoje)
    expect(j.locator(".entra:visible")).to_contain_text(f"Entra sozinha todo mês, no dia {int(hoje[8:])}")
    expect(j.locator(".entra:visible li")).to_have_count(3)
    j.get_by_label("Até quando").select_option(value=somar(hoje[:7], 1))
    expect(j.locator(".entra:visible li")).to_have_count(2)
    j.get_by_role("button", name="Todo ano").click()
    expect(j.locator(".entra:visible")).to_contain_text("Entra sozinha todo ano")
    j.get_by_role("button", name="Todo mês").click()
    j.get_by_label("Até quando").select_option(value="")
    medir(p, "assinatura-incluir")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    expect(aviso(p)).to_contain_text("Filmes: entra sozinha todo mês")
    [s] = inicio(p)["assinaturas"]
    assert (s["valor"], s["inicio"], s["repete"], s["fim"]) == (3990, hoje, "mes", None)
    aviso(p).get_by_role("button", name="Desfazer").click()
    p.wait_for_function("fetch('/api/inicio').then(r => r.json()).then(d => !d.assinaturas.length)")
    assert inicio(p)["assinaturas"] == []


def test_erros_ao_incluir(roxo):  # noqa: F811
    p, _ = roxo
    a = em_cartoes(p)
    expect(a).to_contain_text("Nenhuma assinatura ainda")
    a.get_by_role("button", name="Incluir assinatura").click()
    j = p.get_by_role("dialog", name="Incluir lançamento")
    expect(j.get_by_role("button", name="Assinatura", exact=True)).to_have_attribute("aria-pressed", "true")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_have_text("Digite um valor maior que zero.")
    j.get_by_label("Valor em reais").press_sequentially("1000")
    j.get_by_label("Primeira cobrança").fill("2020-01-10")
    j.get_by_role("button", name="Salvar").click()
    expect(j.locator(".erro:visible")).to_contain_text("já venceu")


def test_lista_grafico_e_mudanca_de_valor(roxo):  # noqa: F811
    p, k = roxo
    hoje = inicio(p)["hoje"]
    mes = [somar(hoje[:7], n) for n in range(4)]
    assinar(p, k)
    assinar(p, k, valor=12000, repete="ano", descricao="Antivírus", pedido="assina-0002")
    a = em_cartoes(p)
    expect(a).to_contain_text(f"R${NB}39,90 por mês")
    expect(a).to_contain_text(f"Além disso, R${NB}120,00 por ano.")
    expect(a).to_contain_text(f"Todo dia {int(hoje[8:])}, Roxo")
    faturas = p.get_by_role("group", name="Próximas faturas")
    expect(faturas.get_by_role("button")).to_have_count(4)
    faturas.get_by_role("button", name=f"Fatura de {MESES[int(mes[1][5:]) - 1]}: R${NB}159,90").click()
    itens = p.locator(".itens-f")
    expect(itens.get_by_role("button")).to_have_count(2)
    expect(itens.locator(".selo-a")).to_have_count(2)
    medir(p, "assinaturas", ".cadastro")

    # o valor novo só desta cobrança
    a.get_by_role("button", name="Filmes").click()
    j = p.get_by_role("dialog", name="Editar assinatura")
    expect(j).to_contain_text(f"Cobrança de {dd(hoje)}")
    expect(j.get_by_role("group", name="O valor novo vale para")).to_be_hidden()
    j.get_by_label("Valor em reais").fill("")
    j.get_by_label("Valor em reais").press_sequentially("4990")
    expect(j).to_contain_text("em diante")
    medir(p, "assinatura-editar")
    j.get_by_role("button", name="Só esta").click()
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    f = {x["mes"]: x["assinaturas"] for x in inicio(p)["cartoes"][0]["faturas"]}
    assert (f[mes[1]], f[mes[2]]) == (4990 + 12000, 3990)

    # e dali em diante, pela cobrança de outra fatura
    faturas.get_by_role("button", name=f"Fatura de {MESES[int(mes[2][5:]) - 1]}").click()
    itens.get_by_role("button", name="Filmes").click()
    j.get_by_label("Valor em reais").fill("")
    j.get_by_label("Valor em reais").press_sequentially("6000")
    j.get_by_label("Descrição").fill("Filmes e séries")
    j.get_by_role("button", name="Salvar").click()
    expect(j).to_be_hidden()
    f = {x["mes"]: x["assinaturas"] for x in inicio(p)["cartoes"][0]["faturas"]}
    assert (f[mes[1]], f[mes[2]], f[mes[3]]) == (4990 + 12000, 6000, 6000)
    expect(a.get_by_role("button", name="Filmes e séries")).to_be_visible()


def test_encerrar_desfazer_e_ver_encerradas(roxo):  # noqa: F811
    p, k = roxo
    assinar(p, k)
    a = em_cartoes(p)
    a.get_by_role("button", name="Filmes").click()
    p.get_by_role("dialog").get_by_role("button", name="Encerrar").click()
    expect(aviso(p)).to_contain_text("Filmes: encerrada")
    expect(a.locator("summary")).to_have_text("Encerradas (1)")
    assert inicio(p)["assinaturas"][0]["proxima"] is None
    aviso(p).get_by_role("button", name="Desfazer").click()
    expect(a.locator("summary")).to_have_count(0)
    assert inicio(p)["assinaturas"][0]["proxima"]


def test_a_cobranca_abre_a_assinatura_em_lancamentos(roxo):  # noqa: F811
    p, k = roxo
    assinar(p, k)
    p.goto("/#lancamentos")
    p.reload()
    linha = p.locator(".agenda").get_by_role("button", name="Filmes").first
    expect(linha).to_contain_text("assinatura")
    linha.click()
    expect(p.get_by_role("dialog", name="Editar assinatura")).to_be_visible()
    expect(p.get_by_role("dialog").get_by_label("Até quando")).to_have_value("")
