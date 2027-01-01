"""Histórico de saldos: planilha antiga, saldo digitado e estimativa dos meses que faltam. Tudo fictício."""
import io
from datetime import datetime

import openpyxl
import pytest

from app import exportar, historico
from app.regras import Recusa
from testes.test_api import URL, ana as ana_web, app, bia as bia_web, config  # noqa: F401
from testes.test_exportar_e_backup import ler_csv

COLUNAS = ["Data", "Banco", "Conta corrente", "Investimentos"]


def planilha(*linhas, colunas=COLUNAS, antes=()):
    livro = openpyxl.Workbook()
    for linha in (*antes, colunas, *linhas):
        livro.active.append(linha)
    saida = io.BytesIO()
    livro.save(saida)
    return saida.getvalue()


dia = lambda a, m, d=1: datetime(a, m, d)
SIMPLES = planilha([dia(2027, 1, 1), "Banco Azul", 100.5, 1000], [dia(2027, 2, 1), "Banco Azul", 200, 1100.10])


def importar(con, u, conteudo, previdencia=True):
    historico.importar(con, u, historico.ler_planilha(conteudo, previdencia)[0])


def saldo(con, u, banco, parte, mes):
    d = historico.ver(con, u)
    if mes not in d["meses"] or banco not in d["partes"][parte]:
        return None
    i = d["meses"].index(mes)
    return d["partes"][parte][banco]["saldos"][i], d["partes"][parte][banco]["origens"][i]


# ---------- ler a planilha ----------

def test_dia_primeiro_e_a_abertura_do_proprio_mes():
    saldos, _ = historico.ler_planilha(SIMPLES, True)
    assert saldos == {("Banco Azul", "corrente", "2027-01"): 10050, ("Banco Azul", "investimento", "2027-01"): 100000,
                      ("Banco Azul", "corrente", "2027-02"): 20000, ("Banco Azul", "investimento", "2027-02"): 110010}


def test_outro_dia_vale_para_o_proprio_mes():
    saldos, _ = historico.ler_planilha(planilha([dia(2027, 1, 31), "Azul", 10, None]), True)
    assert saldos == {("Azul", "corrente", "2027-01"): 1000}


def test_centavos_sem_erro_de_arredondamento():
    saldos, _ = historico.ler_planilha(planilha([dia(2027, 2, 1), "Azul", 0.1 + 0.2, 1.005]), True)
    assert sorted(saldos.values()) == [30, 101]


def test_acha_o_cabecalho_mais_abaixo_e_em_outra_ordem():
    c = planilha([5, "Azul", dia(2027, 2, 1), 7], colunas=["Investimentos", "Banco", "Data", "Conta corrente"], antes=(["Meus saldos"], [None]))
    assert historico.ler_planilha(c, True)[0] == {("Azul", "corrente", "2027-02"): 700, ("Azul", "investimento", "2027-02"): 500}


def test_valor_que_nao_e_numero_fica_de_fora_com_aviso():
    saldos, r = historico.ler_planilha(planilha([dia(2027, 2, 1), "Azul", 10, ";"], [None, "Azul", 1, 1]), True)
    assert saldos == {("Azul", "corrente", "2027-02"): 1000}
    assert len(r["avisos"]) == 2 and "Linha 2" in r["avisos"][0] and "Linha 3" in r["avisos"][1]


def test_linha_repetida_nao_soma_duas_vezes():
    saldos, r = historico.ler_planilha(planilha([dia(2027, 2, 1), "Azul", 10, None], [dia(2027, 2, 1), "azul", 10, None]), True)
    assert saldos == {("Azul", "corrente", "2027-02"): 1000} and len(r["avisos"]) == 1


def test_mesmo_banco_escrito_de_dois_jeitos_vira_um(relogio):
    saldos, _ = historico.ler_planilha(planilha([dia(2027, 1, 1), "itau", 1, None], [dia(2027, 2, 1), "Itaú", 2, None], [dia(2027, 3, 1), "Itaú ", 3, None]), True)
    assert {k[0] for k in saldos} == {"Itaú"} and len(saldos) == 3


def test_sigla_minuscula_vira_maiuscula():
    saldos, _ = historico.ler_planilha(planilha([dia(2027, 1, 1), "xyz", 1, None], [dia(2027, 1, 1), "azul", 1, None]), True)
    assert {k[0] for k in saldos} == {"XYZ", "azul"}


def test_conta_que_nunca_teve_saldo_fica_de_fora_mas_zero_no_meio_fica():
    saldos, _ = historico.ler_planilha(planilha([dia(2027, 1, 1), "Azul", 5, 0], [dia(2027, 2, 1), "Azul", 0, 0]), True)
    assert saldos == {("Azul", "corrente", "2027-01"): 500, ("Azul", "corrente", "2027-02"): 0}


def test_previdencia_sai_da_conta_corrente():
    c = planilha([dia(2027, 2, 1), "SolPrev", 50, None], [dia(2027, 2, 1), "Azul", 1, None])
    saldos, r = historico.ler_planilha(c, True)
    assert saldos[("SolPrev", "investimento", "2027-02")] == 5000 and r["previdencia"] == ["SolPrev"]
    assert historico.ler_planilha(c, False)[0][("SolPrev", "corrente", "2027-02")] == 5000


def test_diz_quais_meses_faltam(relogio):
    _, r = historico.ler_planilha(planilha([dia(2027, 1, 1), "Azul", 1, None], [dia(2027, 4, 1), "Azul", 1, None]), True)
    assert r["faltam"] == ["2027-02", "2027-03"]


@pytest.mark.parametrize("conteudo", [b"", b"nao e excel", planilha(colunas=["Data", "Banco"]), planilha(), planilha([dia(2027, 1, 1), "Azul", None, None])])
def test_planilha_que_nao_serve_e_recusada(conteudo):
    with pytest.raises(Recusa):
        historico.ler_planilha(conteudo, True)


def test_planilha_que_incha_ao_abrir_e_recusada():
    import zipfile
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (historico.ABERTA_MAXIMO + 1))
    assert len(saida.getvalue()) < 1_000_000
    with pytest.raises(Recusa, match="grande"):
        historico.ler_planilha(saida.getvalue(), True)


# ---------- guardar ----------

def test_importar_de_novo_troca_sem_repetir_e_respeita_o_digitado(con, ana):
    importar(con, ana, SIMPLES)
    historico.gravar_mes(con, ana, "2027-02", [("Banco Azul", "corrente", 99900)])
    importar(con, ana, planilha([dia(2027, 1, 1), "Banco Azul", 1, None], [dia(2027, 2, 1), "BANCO AZUL", 2, 3]))
    assert saldo(con, ana, "Banco Azul", "corrente", "2027-01") == (100, "planilha")
    assert saldo(con, ana, "Banco Azul", "corrente", "2027-02") == (99900, "manual")
    assert saldo(con, ana, "Banco Azul", "investimento", "2027-02") == (300, "planilha")
    assert saldo(con, ana, "Banco Azul", "investimento", "2027-01") == (None, None)


def test_cada_pessoa_ve_so_o_seu(con, ana, bia):
    importar(con, ana, SIMPLES)
    importar(con, bia, planilha([dia(2027, 2, 1), "Da Bia", 7, None]))
    historico.gravar_mes(con, bia, "2027-02", [("Da Bia", "corrente", 800)])
    assert list(historico.ver(con, bia)["partes"]["corrente"]) == ["Da Bia"]
    historico.apagar(con, bia)
    assert historico.ver(con, bia)["meses"] == [] and saldo(con, ana, "Banco Azul", "corrente", "2027-02") == (20000, "planilha")


# ---------- digitar o mês ----------

def test_digitar_o_mes_seguinte_e_corrigir(con, ana):
    importar(con, ana, SIMPLES)
    historico.gravar_mes(con, ana, "2027-03", [("banco azul", "corrente", 30000), ("Banco Novo", "investimento", -500)])
    assert saldo(con, ana, "Banco Azul", "corrente", "2027-03") == (30000, "manual")
    assert saldo(con, ana, "Banco Novo", "investimento", "2027-03") == (-500, "manual")
    assert saldo(con, ana, "Banco Azul", "investimento", "2027-03") == (None, None)  # vazio não é zero


def test_gravar_valor_igual_nao_muda_a_origem(con, ana):
    importar(con, ana, SIMPLES)
    historico.gravar_mes(con, ana, "2027-02", [("Banco Azul", "corrente", 20000)])
    assert saldo(con, ana, "Banco Azul", "corrente", "2027-02") == (20000, "planilha")


def test_vazio_tira_o_registro(con, ana):
    importar(con, ana, SIMPLES)
    historico.gravar_mes(con, ana, "2027-02", [("Banco Azul", "corrente", None)])
    assert saldo(con, ana, "Banco Azul", "corrente", "2027-02") == (None, None)


@pytest.mark.parametrize("mes", ["2027-04", "2026-12", "2027-13", "1999-01", "janeiro"])
def test_mes_fora_da_sequencia_e_recusado(con, ana, mes):
    importar(con, ana, SIMPLES)
    with pytest.raises(Recusa):
        historico.gravar_mes(con, ana, mes, [("Banco Azul", "corrente", 1)])
    assert historico.ver(con, ana)["meses"] == ["2027-01", "2027-02"]


def test_comecar_sem_planilha(con, ana):
    historico.gravar_mes(con, ana, "2027-03", [("Azul", "corrente", 100)])
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "corrente", 200)])
    assert historico.ver(con, ana)["meses"] == ["2027-03", "2027-04"]


# ---------- estimar o que falta ----------

COM_FALHA = planilha([dia(2027, 1, 1), "Azul", 100, 10], [dia(2027, 4, 1), "Azul", 400, None], [dia(2027, 1, 1), "Saiu", 50, None], [dia(2027, 4, 1), "Entrou", 70, None])


def test_mes_que_a_planilha_pulou_e_estimado_banco_por_banco(con, ana):
    importar(con, ana, COM_FALHA)
    assert saldo(con, ana, "Azul", "corrente", "2027-02") == (20000, "estimado")
    assert saldo(con, ana, "Azul", "corrente", "2027-03") == (30000, "estimado")
    for banco, parte in (("Azul", "investimento"), ("Saiu", "corrente"), ("Entrou", "corrente")):  # sem as duas pontas, não se inventa
        assert saldo(con, ana, banco, parte, "2027-02") == (None, None)


def test_valor_digitado_vence_a_estimativa_e_ela_volta_quando_ele_sai(con, ana):
    importar(con, ana, COM_FALHA)
    historico.gravar_mes(con, ana, "2027-02", [("Azul", "corrente", 12345)])
    assert saldo(con, ana, "Azul", "corrente", "2027-02") == (12345, "manual")
    historico.gravar_mes(con, ana, "2027-02", [("Azul", "corrente", None)])
    assert saldo(con, ana, "Azul", "corrente", "2027-02") == (20000, "estimado")


def test_corrigir_a_ponta_refaz_a_estimativa(con, ana):
    importar(con, ana, COM_FALHA)
    historico.gravar_mes(con, ana, "2027-04", [("Azul", "corrente", 10000)])
    assert saldo(con, ana, "Azul", "corrente", "2027-02") == (10000, "estimado")


def test_falta_de_um_banco_num_mes_que_existe_nao_e_estimada(con, ana):
    importar(con, ana, planilha(*([dia(2027, m, 1), "Azul", 1, None] for m in (1, 2, 3)), [dia(2027, 1, 1), "Verde", 1, None], [dia(2027, 3, 1), "Verde", 9, None]))
    assert saldo(con, ana, "Verde", "corrente", "2027-02") == (None, None)


# ---------- planilha para baixar ----------

def test_csv_leva_o_historico(con, ana):
    importar(con, ana, COM_FALHA)
    linhas = ler_csv(exportar.gerar_zip(con, ana), "saldos-mensais.csv")
    assert dict(Mês="02/2027", Banco="Azul", Parte="Conta corrente", Saldo="200,00", Origem="estimado") in linhas


# ---------- pelo endereço do app ----------

TIPO = {"Content-Type": "application/octet-stream"}


def test_conferir_nao_grava_e_importar_grava(ana_web, bia_web):
    r = ana_web.post("/api/historico/conferir?previdencia=1", content=SIMPLES, headers=TIPO)
    assert r.status_code == 200 and (r.json()["saldos"], r.json()["lidas"], r.json()["bancos"]) == (4, 2, 1)
    assert r.json()["ultimo"] == dict(mes="2027-02", corrente=20000, investimento=110010) and r.json()["primeiro"] == "2027-01"
    assert ana_web.get("/api/historico").json()["meses"] == []
    d = ana_web.post("/api/historico/importar?previdencia=1", content=SIMPLES, headers=TIPO).json()
    assert d["meses"] == ["2027-01", "2027-02"] and d["partes"]["corrente"]["Banco Azul"]["saldos"] == [10050, 20000]
    assert bia_web.get("/api/historico").json()["meses"] == []


def test_gravar_o_mes_e_apagar(ana_web):
    d = ana_web.put("/api/historico/abertura/2027-03", json=dict(saldos=[dict(banco=" Azul  Claro ", parte="corrente", saldo=100)])).json()
    assert d["partes"]["corrente"] == {"Azul Claro": dict(saldos=[100], origens=["manual"])}
    assert ana_web.delete("/api/historico").json()["meses"] == []


@pytest.mark.parametrize("ruim", [dict(banco="  ", parte="corrente", saldo=1), dict(banco="A", parte="outra", saldo=1), dict(banco="A", parte="corrente", saldo=1.5),
                                  dict(banco="A" * 61, parte="corrente", saldo=1), dict(banco="A", parte="corrente", saldo=10**13)])
def test_saldo_invalido_e_recusado(ana_web, ruim):
    assert ana_web.put("/api/historico/abertura/2027-03", json=dict(saldos=[ruim])).status_code == 422
    assert ana_web.get("/api/historico").json()["meses"] == []


def test_arquivo_grande_demais_e_de_outro_endereco(ana_web):
    assert ana_web.post("/api/historico/importar", content=b"0" * (historico.ARQUIVO_MAXIMO + 1), headers=TIPO).status_code == 413
    assert ana_web.post("/api/historico/importar", content=SIMPLES, headers=TIPO | {"Origin": "https://outro.exemplo.com"}).status_code == 403
    ana_web.cookies.clear()
    assert ana_web.get("/api/historico").status_code == 401
