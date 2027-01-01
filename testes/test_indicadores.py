import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import indicadores

AGORA = datetime(2026, 12, 31, 2, 20, tzinfo=timezone.utc)  # 30/12, 23h20 em Brasília


def segundos(*a):
    return str(int(datetime(*a, tzinfo=timezone.utc).timestamp()))


def meses(ate, valor, n=25):
    ano, mes = ate
    lista = []
    for _ in range(n):
        lista.append(dict(data=f"01/{mes:02}/{ano}", valor=str(valor)))
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
    return lista[::-1]


def focus(data="2026-12-24", Mediana=0, **campos):
    return dict(Data=data, Mediana=Mediana, Minimo=Mediana - 1, Maximo=Mediana + 1) | campos


class Fontes:
    """A internet de mentira. `fora` são os trechos de endereço que não respondem."""
    def __init__(self):
        self.pedidos, self.fora = [], ()
        moeda = lambda bid, pct: dict(bid=bid, pctChange=pct, timestamp=segundos(2026, 12, 30, 21, 0, 2))
        historico = lambda v: [dict(bid=v, timestamp=segundos(2026, 12, 30, 21)), dict(bid="5.0", timestamp=segundos(2026, 12, 29, 21)), dict(bid="4.0", timestamp=segundos(2025, 6, 1, 21))]
        # nas moedas, o Yahoo marca cada dia pela meia-noite de Londres, que ainda é a véspera em Brasília
        reserva = lambda v, pct: dict(chart=dict(result=[dict(meta=dict(regularMarketPrice=v, regularMarketChangePercent=pct, regularMarketTime=int(segundos(2026, 12, 30, 20))),
            timestamp=[int(segundos(2026, 7, 1, 23)), int(segundos(2026, 12, 29))], indicators=dict(quote=[dict(close=[v, v])]))]))
        self.respostas = {
            "json/last/": dict(USDBRL=moeda("5.7164", "0.745494"), EURBRL=moeda("6.0544", "-0.43"), BTCUSD=moeda("50955.07", "5.958")),
            "daily/USD": historico("5.71"), "daily/EUR": historico("6.05"), "daily/BTC-USD": historico("50900"),
            "b3.com.br": dict(TradgFlr=dict(date="2026-12-30", scty=dict(lstQtn=[
                dict(closPric=168283.63, dtTm="10:02:01", prcFlcn=0.03), dict(closPric=168104.04, dtTm="18:20:00", prcFlcn=-0.0718)]))),
            "USDBRL=X": reserva(5.71, 0.19), "EURBRL=X": reserva(6.04, -0.18), "BTC-USD?": reserva(50800, 1.9),
            "%5EBVSP": dict(chart=dict(result=[dict(
                meta=dict(regularMarketPrice=168104.05, regularMarketChangePercent=-0.072, regularMarketTime=int(segundos(2026, 12, 30, 21, 20))),
                timestamp=[int(segundos(2026, 12, 28, 13)), int(segundos(2026, 12, 29, 13)), int(segundos(2026, 12, 30, 13))],
                indicators=dict(quote=[dict(close=[168000.0, None, 168104.05])]))])),
            "sgs.432/": [dict(data="30/11/2026", valor="14.00"), dict(data="30/12/2026", valor="13.75"), dict(data="27/01/2027", valor="13.75")],
            "sgs.4389/": [dict(data="28/12/2026", valor="13.65"), dict(data="29/12/2026", valor="13.65")],
            "sgs.195/": [dict(data="01/11/2026", valor="0.66"), dict(data="02/11/2026", valor="0.1"), dict(data="28/12/2026", valor="0.6714")],
            "sgs.433/": meses((2026, 11), 0.4), "sgs.189/": meses((2026, 12), 0.5), "sgs.188/": meses((2026, 11), -0.1),
            "MercadoAnuais": dict(value=[focus(Indicador=i, DataReferencia=str(a), Mediana=m) for i, ms in (
                ("Câmbio", (5.675, 5.55, 5.6)), ("IPCA", (5.2133, 5.3818, 4.0952)), ("IGP-M", (6.7748, 4.7684, 4.0)), ("Selic", (None, 12.75, 11.0)))
                for a, m in zip((2026, 2027, 2028), ms) if m] + [focus("2026-12-23", Indicador="IPCA", DataReferencia="2027", Mediana=5.37)]),
            "MercadoMensais": dict(value=[focus(Indicador="Câmbio", DataReferencia=f"{m:02}/2027", Mediana=5.6) for m in (2, 1)] + [focus(Indicador="Câmbio", DataReferencia="12/2026", Mediana=5.675)]),
            "MercadoSelic": dict(value=[focus(Indicador="Selic", Reuniao=r, Mediana=m) for r, m in (("R8/2027", 12.75), ("R1/2027", 13.75), ("R5/2027", 13.5))]),
        }

    def __call__(self, url):
        self.pedidos.append(url)
        if any(t in url for t in self.fora):
            raise OSError("fora do ar")
        [r] = [r for t, r in self.respostas.items() if t in url]
        return json.loads(json.dumps(r))


@pytest.fixture
def fontes():
    return Fontes()


def ler(pasta, agora=AGORA):
    return indicadores.ler(pasta, agora)["itens"]


def test_busca_tudo_e_guarda(tmp_path, fontes):
    assert ler(tmp_path) == {}
    indicadores.atualizar(tmp_path, fontes, AGORA)
    itens = ler(tmp_path)
    assert set(itens) == {"dolar", "euro", "bitcoin_usd", "ibovespa", "selic", "cdi", "poupanca", "juro_real", "ipca", "igpm", "inpc"}
    assert itens["dolar"]["valor"] == 5.7164 and itens["dolar"]["variacao"] == pytest.approx(0.745494)
    assert itens["ibovespa"]["valor"] == 168104.04
    assert itens["bitcoin_usd"]["valor"] == 50955.07 and itens["bitcoin_usd"]["serie"][-1][1] == 50955.07
    assert itens["selic"]["valor"] == 13.75
    assert not any(i["atrasado"] for i in itens.values())


def test_hora_da_cotacao_e_a_da_fonte(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, AGORA)
    itens = ler(tmp_path)
    assert itens["dolar"]["quando"] == "2026-12-30T21:00:02+00:00"  # 18h00 em Brasília
    assert itens["ibovespa"]["quando"] == "2026-12-30T21:20:00+00:00"  # a B3 informa 18:20 no horário de Brasília
    assert itens["cdi"]["quando"] == "2026-12-29" and itens["ipca"]["quando"] == "2026-11-01"
    assert itens["selic"]["quando"] == "2026-12-30"  # o Banco Central já publica datas futuras
    assert {i["buscado"] for i in itens.values()} == {AGORA.isoformat()}


def test_inflacao_de_12_meses_e_juro_real(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, AGORA)
    itens = ler(tmp_path)
    ipca = (1.004 ** 12 - 1) * 100
    assert itens["ipca"]["valor"] == pytest.approx(ipca, abs=0.005) and itens["ipca"]["no_mes"] == 0.4
    assert itens["inpc"]["valor"] == pytest.approx((0.999 ** 12 - 1) * 100, abs=0.005)
    assert itens["juro_real"]["valor"] == pytest.approx((1.1375 / (1 + ipca / 100) - 1) * 100, abs=0.01)
    assert len(itens["ipca"]["serie"]) == 13 and itens["ipca"]["serie"][-1][0] == "2026-11-01"


def test_falta_de_um_mes_nao_vira_conta_errada(tmp_path, fontes):
    del fontes.respostas["sgs.433/"][-3]
    indicadores.atualizar(tmp_path, fontes, AGORA)
    assert "ipca" not in ler(tmp_path)


def test_serie_tem_um_ponto_por_dia_ate_12_meses_e_termina_no_valor_atual(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, AGORA)
    itens = ler(tmp_path)
    assert itens["dolar"]["serie"] == [["2026-12-29", 5.0], ["2026-12-30", 5.7164]]
    assert itens["ibovespa"]["serie"] == [["2026-12-28", 168000.0], ["2026-12-30", 168104.04]]
    assert itens["poupanca"]["serie"] == [["2026-11-01", 0.66], ["2026-12-28", 0.6714]]  # um por mês, e o último


def test_rapidos_a_cada_15_minutos_e_o_resto_por_dia(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, AGORA)
    fontes.pedidos.clear()
    indicadores.atualizar(tmp_path, fontes, AGORA + timedelta(minutes=14))
    assert fontes.pedidos == []
    indicadores.atualizar(tmp_path, fontes, AGORA + timedelta(minutes=15))
    assert len(fontes.pedidos) == 2 and "json/last/" in fontes.pedidos[0] and "b3.com.br" in fontes.pedidos[1]
    fontes.pedidos.clear()
    indicadores.atualizar(tmp_path, fontes, AGORA + timedelta(days=1))
    assert len(fontes.pedidos) == 15


def test_fonte_fora_do_ar_mantem_o_ultimo_valor_com_a_hora_dele(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, AGORA)
    fontes.fora = ("awesomeapi", "=X", "BTC-USD?")
    depois = AGORA + timedelta(hours=1)
    indicadores.atualizar(tmp_path, fontes, depois)
    itens = ler(tmp_path, depois)
    assert itens["dolar"]["valor"] == 5.7164 and itens["dolar"]["buscado"] == AGORA.isoformat() and itens["dolar"]["atrasado"]
    assert not itens["ibovespa"]["atrasado"] and itens["ibovespa"]["buscado"] == depois.isoformat()
    fontes.pedidos.clear()
    indicadores.atualizar(tmp_path, fontes, depois + timedelta(minutes=5))
    assert fontes.pedidos == []  # não insiste sem parar
    fontes.fora = ()
    indicadores.atualizar(tmp_path, fontes, depois + timedelta(minutes=15))
    assert not ler(tmp_path, depois + timedelta(minutes=15))["dolar"]["atrasado"]


def test_ibovespa_usa_a_reserva(tmp_path, fontes):
    fontes.fora = ("b3.com.br",)
    indicadores.atualizar(tmp_path, fontes, AGORA)
    ibov = ler(tmp_path)["ibovespa"]
    assert ibov["valor"] == 168104.05 and ibov["quando"] == "2026-12-30T21:20:00+00:00" and not ibov["atrasado"]


def test_moedas_usam_a_reserva(tmp_path, fontes):
    """A AwesomeAPI pode recusar o servidor. Sem reserva, dólar, euro e bitcoin sumiam da tela."""
    fontes.fora = ("awesomeapi",)
    indicadores.atualizar(tmp_path, fontes, AGORA)
    itens = ler(tmp_path)
    assert [itens[n]["valor"] for n in ("dolar", "euro", "bitcoin_usd")] == [5.71, 6.04, 50800]
    assert itens["dolar"]["variacao"] == 0.19 and itens["dolar"]["quando"] == "2026-12-30T20:00:00+00:00"
    assert itens["bitcoin_usd"]["variacao"] is None  # a do Yahoo não é a de 24 horas
    assert itens["dolar"]["serie"] == [["2026-07-02", 5.71], ["2026-12-29", 5.71], ["2026-12-30", 5.71]]


def test_uma_moeda_sem_reserva_nao_derruba_as_outras(tmp_path, fontes):
    fontes.fora = ("awesomeapi", "EURBRL=X")
    indicadores.atualizar(tmp_path, fontes, AGORA)
    assert {"dolar", "bitcoin_usd"} <= set(ler(tmp_path)) and "euro" not in ler(tmp_path)
    assert indicadores.ler(tmp_path, AGORA)["faltam"] == ["euro"]


def test_diz_o_que_nunca_chegou(tmp_path, fontes):
    assert indicadores.ler(tmp_path, AGORA)["faltam"] == []  # ainda nem buscou
    fontes.fora = ("awesomeapi", "=X", "BTC-USD?", "sgs.433/")
    indicadores.atualizar(tmp_path, fontes, AGORA)
    assert indicadores.ler(tmp_path, AGORA)["faltam"] == ["dolar", "euro", "bitcoin_usd", "ipca", "juro_real"]


@pytest.mark.parametrize("ruim", ["abc", "NaN", "0", "-5", None])
def test_resposta_estranha_nao_estraga_o_que_ja_havia(tmp_path, fontes, ruim):
    indicadores.atualizar(tmp_path, fontes, AGORA)
    fontes.respostas["json/last/"]["USDBRL"]["bid"] = ruim
    fontes.respostas["USDBRL=X"]["chart"]["result"][0]["meta"]["regularMarketPrice"] = ruim
    indicadores.atualizar(tmp_path, fontes, AGORA + timedelta(minutes=20))
    assert ler(tmp_path)["dolar"]["valor"] == 5.7164


def test_arquivo_estragado_comeca_de_novo(tmp_path, fontes):
    (tmp_path / "indicadores.json").write_text("{quebrado", encoding="utf-8")
    assert ler(tmp_path) == {}
    indicadores.atualizar(tmp_path, fontes, AGORA)
    assert len(ler(tmp_path)) == 11


def test_parar_no_meio(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, AGORA, parar=lambda: len(fontes.pedidos) >= 2)
    assert len(fontes.pedidos) == 2


def test_banco_central_responde_304_sem_motivo(tmp_path, fontes):
    """Defeito conhecido da fonte: para um intervalo exato de datas, ela diz "nada mudou" a quem nunca perguntou."""
    negados = []

    def pedir(url):
        if "sgs.4389/" in url and not negados:
            negados.append(url)
            raise httpx.HTTPStatusError("304", request=httpx.Request("GET", url), response=httpx.Response(304))
        return fontes(url)
    indicadores.atualizar(tmp_path, pedir, AGORA)
    assert ler(tmp_path)["cdi"]["valor"] == 13.65
    [outro] = [u for u in fontes.pedidos if "sgs.4389/" in u]
    assert outro != negados[0]


# ---------- projeções do boletim Focus ----------

ANO_NOVO = datetime(2027, 1, 1, 15, tzinfo=timezone.utc)


def test_projecao_de_quatro_indicadores(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    itens = ler(tmp_path, ANO_NOVO)
    assert {n for n, i in itens.items() if "projecao" in i} == {"dolar", "selic", "ipca", "igpm"}
    p = itens["ipca"]["projecao"]
    assert p["quando"] == "2026-12-24"  # vale a pesquisa mais recente, não a de 23/12
    assert p["anos"] == [[2027, 5.3818, pytest.approx(4.3818), pytest.approx(6.3818)], [2028, 4.0952, pytest.approx(3.0952), pytest.approx(5.0952)]]
    # dezembro de 2026 ainda não saiu: a linha passa por ele, mas o destaque é dos dois anos à frente
    assert [q[0] for q in p["pontos"]] == ["2026-12-31", "2027-12-31", "2028-12-31"]


def test_projecao_comeca_depois_do_ultimo_numero_real(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    itens = ler(tmp_path, ANO_NOVO)
    assert [q[0] for q in itens["igpm"]["projecao"]["pontos"]] == ["2027-12-31", "2028-12-31"]  # o IGP-M de dezembro já saiu
    for n in ("dolar", "selic", "ipca", "igpm"):
        assert itens[n]["projecao"]["pontos"][0][0] > itens[n]["serie"][-1][0]


def test_dolar_vai_mes_a_mes_e_selic_por_reuniao(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    itens = ler(tmp_path, ANO_NOVO)
    assert [(q[0], q[1], q[4]) for q in itens["dolar"]["projecao"]["pontos"]] == [("2027-01-31", 5.6, "01/2027"), ("2027-02-28", 5.6, "02/2027"), ("2027-12-31", 5.55, "2027"), ("2028-12-31", 5.6, "2028")]
    s = itens["selic"]["projecao"]["pontos"]
    assert [(q[1], q[4]) for q in s] == [(13.75, "R1/2027"), (13.5, "R5/2027"), (12.75, "R8/2027"), (12.75, "2027"), (11.0, "2028")]
    assert [q[0] for q in s] == sorted(q[0] for q in s)


def test_em_dezembro_o_ano_atual_ainda_conta(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, AGORA)
    itens = ler(tmp_path)
    anos = lambda n: [a[0] for a in itens[n]["projecao"]["anos"]]
    assert anos("ipca") == [2026, 2027]
    assert anos("igpm") == [2027, 2028]  # dezembro já é número real
    assert anos("selic") == [2027, 2028]  # depois da última reunião, o Focus não traz mais o ano


@pytest.mark.parametrize("fora", ["MercadoMensais", "MercadoSelic"])
def test_sem_o_detalhe_vale_o_fim_de_cada_ano(tmp_path, fontes, fora):
    fontes.fora = (fora,)
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    n = "dolar" if fora == "MercadoMensais" else "selic"
    assert [q[4] for q in ler(tmp_path, ANO_NOVO)[n]["projecao"]["pontos"]] == ["2027", "2028"]


def test_sem_projecao_os_valores_continuam_e_a_tela_avisa(tmp_path, fontes):
    fontes.fora = ("Expectativa",)
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    r = indicadores.ler(tmp_path, ANO_NOVO)
    assert r["itens"]["ipca"]["valor"] and "projecao" not in r["itens"]["ipca"]
    assert r["faltam"] == ["projecao"]


def test_focus_estranho_nao_apaga_a_projecao_que_havia(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    antes = ler(tmp_path, ANO_NOVO)["ipca"]["projecao"]
    fontes.respostas["MercadoAnuais"] = dict(value=[])
    depois = ANO_NOVO + timedelta(days=2)
    indicadores.atualizar(tmp_path, fontes, depois)
    assert ler(tmp_path, depois)["ipca"]["projecao"] == antes


def test_projecao_de_ano_que_ja_passou_some(tmp_path, fontes):
    """Sem resposta do Focus por muito tempo, uma previsão vencida não pode continuar como futuro."""
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    itens = ler(tmp_path, datetime(2028, 2, 1, tzinfo=timezone.utc))
    assert [a[0] for a in itens["dolar"]["projecao"]["anos"]] == [2028]
    assert all(q[0] > "2028-01-31" for q in itens["dolar"]["projecao"]["pontos"])
    assert "projecao" not in ler(tmp_path, datetime(2029, 2, 1, tzinfo=timezone.utc))["dolar"]


def test_a_previsao_antiga_guardada_nao_volta(tmp_path, fontes):
    indicadores.atualizar(tmp_path, fontes, ANO_NOVO)
    arquivo = tmp_path / "indicadores.json"
    d = json.loads(arquivo.read_text(encoding="utf-8"))
    d["itens"]["previsao"] = dict(valor=5.38, quando="2026-12-24", ano=2027, serie=[], buscado=ANO_NOVO.isoformat())
    d["fontes"]["previsao"] = dict(ok=ANO_NOVO.isoformat())
    arquivo.write_text(json.dumps(d), encoding="utf-8")
    r = indicadores.ler(tmp_path, ANO_NOVO)
    assert "previsao" not in r["itens"] and r["faltam"] == []
