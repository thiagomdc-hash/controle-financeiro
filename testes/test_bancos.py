"""Lista de bancos, ícones, apelido e N/A. Pessoas e valores fictícios; os nomes dos bancos são públicos."""
import base64
import hashlib
import io
import json
import tarfile
import zipfile

import pytest

from app import bancos, exportar, historico, regras
from app.regras import Recusa
from testes.test_api import ana as ana_web, app, bia as bia_web, config  # noqa: F401
from testes.test_exportar_e_backup import ler_csv

ITAU, NUBANK = "60701190", "18236120"
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 40
IMAGEM = "data:image/png;base64," + base64.b64encode(PNG).decode()
CONTA = dict(nome="", tipo="corrente", dia_a_dia=True, saldo_inicial=1000, data_inicial="2027-01-10", instituicao=ITAU, apelido="", titular="Ana", sem_dados=False)
FICHA = dict(nome="", titular="Ana", agencia="", numero="", mudancas=[], instituicao=ITAU, apelido="", sem_dados=False)


@pytest.fixture(autouse=True)
def lista_do_app():
    yield
    bancos.carregar(None)


# ---------- a lista ----------

def test_a_lista_ja_vem_com_o_app():
    l = {b["id"]: b for b in bancos.listar()}
    assert len(l) > 400 and l[ITAU] | dict(nome="Itaú", codigo="341", popular=True, icone=True) == l[ITAU]
    assert l["brasilprev"]["nome"] == "BrasilPrev" and l["brasilprev"]["icone"]
    assert bancos.icone(ITAU).startswith(b"\x89PNG") and bancos.icone("brasilprev").startswith(b"\x89PNG") and bancos.icone("../app") is None
    assert bancos.nome(ITAU) == "Itaú" and bancos.nome("Banco da Vila") == "Banco da Vila"
    assert bancos.achar(" itau ") == ITAU and bancos.achar("Banco  da Vila") == "Banco da Vila" and bancos.achar(" ") == ""


def test_quem_nao_e_banco_tambem_tem_icone(tmp_path):
    """Previdência, corretora, seguradora e cripto não estão na fonte dos bancos: vêm em outro arquivo, que a atualização semanal não mexe."""
    nomes = ["BrasilPrev", "Clear", "Rico", "Binance", "Avenue", "Icatu", "Nomad", "Wise", "Porto"]
    ids = [bancos.achar(n) for n in nomes]
    pedir, _ = pacote(MUITOS)
    for _ in range(2):
        l = {b["id"]: b for b in bancos.listar()}
        assert [l[i]["nome"] for i in ids] == nomes
        assert all(l[i]["icone"] and bancos.icone(i).startswith(b"\x89PNG") and len(bancos.icone(i)) < bancos.ICONE_MAXIMO for i in ids)
        bancos.atualizar(tmp_path, pedir)
    with zipfile.ZipFile(tmp_path / bancos.ARQUIVO) as z:
        assert "brasilprev.png" not in z.namelist()


def pacote(itens, estragar=False, host="registry.npmjs.org"):
    tgz = io.BytesIO()
    with tarfile.open(fileobj=tgz, mode="w:gz") as t:
        dados = dict(banks=[dict(ispb=f"{i:08}", compe=None, name=n, shortName=n, displayName=n, logo=dict(png=f"logos/png/{i:08}.png")) for i, n in itens])
        for nome, c in [("package/data/bancos.json", json.dumps(dados).encode())] + [(f"package/logos/png/{i:08}.png", PNG) for i, _ in itens]:
            info = tarfile.TarInfo(nome)
            info.size = len(c)
            t.addfile(info, io.BytesIO(c))
    tgz = tgz.getvalue()
    selo = "sha512-" + base64.b64encode(hashlib.sha512(tgz).digest()).decode()
    endereco = f"https://{host}/logos-bancos-br/-/x.tgz"
    respostas = {bancos.FONTE: json.dumps(dict(version="9.9.9", dist=dict(tarball=endereco, integrity=selo))).encode(), endereco: tgz + b"x" * estragar}
    pedidos = []
    return lambda url: pedidos.append(url) or respostas[url], pedidos


MUITOS = [(90000000 + i, f"Banco Novo {i}") for i in range(350)]


def test_atualiza_uma_vez_por_semana_e_guarda_os_antigos(tmp_path):
    pedir, pedidos = pacote(MUITOS)
    bancos.atualizar(tmp_path, pedir)
    assert bancos.nome("90000001") == "Banco Novo 1" and bancos.icone("90000001") == PNG
    assert bancos.nome(ITAU) == "Itaú" and bancos.icone(ITAU)  # banco que sumiu da lista nova continua nas contas antigas
    bancos.atualizar(tmp_path, pedir)
    assert len(pedidos) == 2
    bancos.carregar(None)
    assert bancos.nome("90000001") == "90000001"
    bancos.carregar(tmp_path)  # o app religou
    assert bancos.nome("90000001") == "Banco Novo 1"


@pytest.mark.parametrize("ruim", [dict(itens=MUITOS, estragar=True), dict(itens=MUITOS[:3]), dict(itens=MUITOS, host="exemplo.com")])
def test_lista_nova_com_defeito_nao_entra(tmp_path, ruim):
    pedir, _ = pacote(**ruim)
    with pytest.raises(ValueError):
        bancos.atualizar(tmp_path, pedir)
    assert bancos.nome("90000001") == "90000001" and bancos.nome(ITAU) == "Itaú"
    bancos.atualizar(tmp_path, pedir)  # falhou há pouco: espera antes de tentar de novo


def test_arquivo_guardado_com_defeito_volta_a_lista_do_app(tmp_path):
    (tmp_path / bancos.ARQUIVO).write_bytes(b"quebrado")
    bancos.carregar(tmp_path)
    assert bancos.nome(ITAU) == "Itaú"


# ---------- duas contas no mesmo banco ----------

def test_mesmo_banco_com_titulares_ou_apelidos_diferentes(con, ana, bia):
    nomes = lambda: [c["nome"] for c in regras.listar_contas(con, ana)]
    regras.criar_conta(con, ana, CONTA)
    regras.criar_conta(con, ana, CONTA | dict(titular="Bruno"))
    with pytest.raises(Recusa, match="Bruno já tem uma conta neste banco. Dê um apelido"):
        regras.criar_conta(con, ana, CONTA | dict(titular=" Bruno "))
    regras.criar_conta(con, ana, CONTA | dict(titular="Bruno", apelido="conjunta"))
    regras.criar_conta(con, ana, CONTA | dict(titular=""))
    with pytest.raises(Recusa, match="sem titular"):
        regras.criar_conta(con, ana, CONTA | dict(titular=""))
    assert nomes() == ["Itaú, Ana", "Itaú, Bruno", "Itaú, conjunta, Bruno", "Itaú"]
    regras.criar_conta(con, bia, CONTA)


def test_sem_banco_vale_o_nome(con, ana):
    c = regras.criar_conta(con, ana, CONTA | dict(instituicao="", apelido="Bolso"))
    assert (c["nome"], c["instituicao"], c["titular"]) == ("Bolso", "", "Ana")
    with pytest.raises(Recusa):
        regras.criar_conta(con, ana, CONTA | dict(instituicao="", apelido="bolso"))
    with pytest.raises(Recusa, match="Escolha o banco ou dê um nome"):
        regras.criar_conta(con, ana, CONTA | dict(instituicao=" ", apelido=" "))


def test_banco_fora_da_lista_apelido_enorme_e_carteira(con, ana):
    assert regras.criar_conta(con, ana, CONTA | dict(instituicao=" Banco  da Vila "))["nome"] == "Banco da Vila, Ana"
    assert regras.criar_conta(con, ana, CONTA | dict(instituicao="nubank"))["instituicao"] == NUBANK
    for d in (dict(apelido="x" * 61), dict(instituicao="x" * 61)):
        with pytest.raises(Recusa):
            regras.criar_conta(con, ana, CONTA | d)
    c = regras.criar_conta(con, ana, CONTA | dict(tipo="carteira", apelido="Bolso", sem_dados=True))
    assert (c["nome"], c["instituicao"], c["sem_dados"]) == ("Bolso", "", False)


def test_ficha_troca_o_banco_sem_mexer_no_dinheiro(con, ana):
    historico.importar(con, ana, {("Azul | Ana", "corrente", "2027-03"): 700, ("Sol", "investimento", "2027-03"): 900, ("Lua", "investimento", "2027-03"): 50})
    historico.ligar(con, ana, [dict(banco="Azul | Ana", usar=True, conta_id=None)])
    c, antes = regras.listar_contas(con, ana)[0], regras.resumo(con, ana, "2027-03")
    assert (c["instituicao"], c["apelido"], c["sem_dados"]) == (None, "", False)  # nunca informado: a tela sugere
    c = historico.editar_ficha(con, ana, c["id"], FICHA)
    assert (c["nome"], c["banco"], c["instituicao"]) == ("Itaú, Ana", "Azul | Ana", ITAU)
    with pytest.raises(Recusa, match="Ana já tem uma conta neste banco"):
        historico.editar_banco(con, ana, "Sol", FICHA)
    historico.editar_banco(con, ana, "Sol", FICHA | dict(apelido="reserva"))
    b = historico.ver(con, ana)["bancos"]["Sol"]
    assert (b["nome"], b["instituicao"], b["apelido"]) == ("Itaú, reserva, Ana", ITAU, "reserva")
    assert regras.resumo(con, ana, "2027-03") == antes
    historico.editar_banco(con, ana, "Lua", FICHA | dict(instituicao="", apelido="Lua nova"))
    assert historico.ver(con, ana)["bancos"]["Lua"]["nome"] == "Lua nova"


def test_tela_antiga_nao_apaga_o_banco(con, ana):
    c = regras.criar_conta(con, ana, CONTA)
    antiga = {k: CONTA[k] for k in ("tipo", "dia_a_dia", "saldo_inicial", "data_inicial")} | dict(nome="Outro")
    c = regras.editar_conta(con, ana, c["id"], antiga)
    assert (c["nome"], c["instituicao"], c["titular"]) == ("Itaú, Ana", ITAU, "Ana")
    c = historico.editar_ficha(con, ana, c["id"], dict(nome="Outro", titular="Bruno", agencia="", numero="", mudancas=[]))
    assert (c["nome"], c["titular"]) == ("Itaú, Bruno", "Bruno")
    regras.ajustar_saldo(con, ana, c["id"], 0, None)
    regras.arquivar_conta(con, ana, c["id"], True)
    regras.criar_conta(con, ana, CONTA | dict(titular="Bruno"))
    with pytest.raises(Recusa):
        regras.arquivar_conta(con, ana, c["id"], False)


def test_nome_longo_passa_do_historico_para_a_conta_e_volta(con, ana):
    historico.importar(con, ana, {("Azul", "corrente", "2027-03"): 0})
    historico.editar_banco(con, ana, "Azul", FICHA | dict(apelido="a" * 60, sem_dados=True))
    historico.ligar(con, ana, [dict(banco="Azul", usar=True, conta_id=None)])
    c, = regras.listar_contas(con, ana)
    assert (c["nome"], c["instituicao"], c["apelido"], c["sem_dados"]) == ("Itaú, " + "a" * 60 + ", Ana", ITAU, "a" * 60, True)
    regras.arquivar_conta(con, ana, c["id"], True)
    b = historico.ver(con, ana)["bancos"]["Azul"]
    assert (b["instituicao"], b["apelido"], b["sem_dados"]) == (ITAU, "a" * 60, True)


# ---------- N/A ----------

def test_nao_se_aplica_tira_agencia_e_numero(con, ana):
    c = regras.criar_conta(con, ana, CONTA | dict(agencia="0001", numero="1-2", sem_dados=True))
    assert (c["agencia"], c["numero"], c["sem_dados"]) == ("", "", True)
    c = historico.editar_ficha(con, ana, c["id"], FICHA | dict(agencia="0001", numero="1-2"))
    assert (c["agencia"], c["numero"], c["sem_dados"]) == ("0001", "1-2", False)
    historico.importar(con, ana, {("Sol", "investimento", "2027-03"): 900})
    historico.editar_banco(con, ana, "Sol", FICHA | dict(instituicao="brasilprev", sem_dados=True, agencia="1"))
    historico.continua_ativa(con, ana, "Sol")  # não perde o que já foi dito
    b = historico.ver(con, ana)["bancos"]["Sol"]
    assert (b["nome"], b["agencia"], b["sem_dados"]) == ("BrasilPrev, Ana", "", True)


def test_sai_no_csv(con, ana):
    regras.criar_conta(con, ana, CONTA | dict(apelido="=1+1", sem_dados=True))
    historico.importar(con, ana, {("Sol", "investimento", "2027-03"): 900})
    historico.editar_banco(con, ana, "Sol", FICHA | dict(instituicao="brasilprev"))
    z = exportar.gerar_zip(con, ana)
    c, = ler_csv(z, "contas.csv")
    assert (c["Instituição"], c["Apelido"], c["Sem agência nem conta"]) == ("Itaú", "'=1+1", "sim")
    b, = ler_csv(z, "bancos.csv")
    assert (b["Instituição"], b["Sem agência nem conta"]) == ("BrasilPrev", "não")


# ---------- imagem enviada ----------

def test_imagem_enviada_vale_para_o_banco_e_so_para_quem_enviou(con, ana, bia):
    c = regras.criar_conta(con, ana, CONTA | dict(instituicao="brasilprev", imagem=IMAGEM))
    assert historico.ver(con, ana)["imagens"] == {"brasilprev": IMAGEM} and historico.ver(con, bia)["imagens"] == {}
    nova = "data:image/png;base64," + base64.b64encode(PNG + b"y").decode()
    historico.editar_ficha(con, ana, c["id"], FICHA | dict(instituicao="brasilprev", imagem=nova))
    historico.editar_ficha(con, ana, c["id"], FICHA | dict(instituicao="brasilprev"))  # sem imagem no pedido, nada muda
    assert historico.ver(con, ana)["imagens"] == {"brasilprev": nova}


@pytest.mark.parametrize("ruim", ["data:image/svg+xml;base64,PHN2Zz4=", "data:image/png;base64,PHN2Zz4=", "data:image/png;base64,%%%", "https://exemplo.com/x.png",
                                  "data:image/png;base64," + base64.b64encode(PNG + b"x" * 90_000).decode()])
def test_recusa_imagem_que_nao_serve_sem_gravar_a_conta(con, ana, ruim):
    with pytest.raises(Recusa):
        regras.criar_conta(con, ana, CONTA | dict(instituicao="brasilprev", imagem=ruim))
    assert regras.listar_contas(con, ana) == []


# ---------- rotas ----------

def test_rotas(ana_web, bia_web, app):  # noqa: F811
    from fastapi.testclient import TestClient
    c = ana_web.post("/api/contas", json=CONTA | dict(data_inicial="2026-01-10", imagem=IMAGEM, instituicao="brasilprev")).json()
    assert c["nome"] == "BrasilPrev, Ana"
    assert ana_web.put(f"/api/contas/{c['id']}/ficha", json=FICHA).json()["nome"] == "Itaú, Ana"
    ana_web.put("/api/historico/abertura/2026-03", json=dict(saldos=[dict(banco="Sol", parte="investimento", saldo=100)]))
    assert ana_web.put("/api/historico/banco", json=FICHA | dict(banco="Sol", apelido="reserva")).json()["bancos"]["Sol"]["nome"] == "Itaú, reserva, Ana"
    assert any(b["id"] == ITAU for b in ana_web.get("/api/bancos").json())
    fora = TestClient(app)
    assert fora.get("/api/bancos").status_code == 401
    r = fora.get(f"/bancos/{ITAU}.png")
    assert (r.status_code, r.headers["content-type"]) == (200, "image/png") and "max-age" in r.headers["cache-control"]
    assert fora.get("/bancos/nao-existe.png").status_code == 404
