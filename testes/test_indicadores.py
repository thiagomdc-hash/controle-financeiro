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
            "Expectativas": dict(value=[dict(Data="2026-12-24", Mediana=5.3818), dict(Data="2026-12-23", Mediana=5.37)]),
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
    assert set(itens) == {"dolar", "euro", "bitcoin_usd", "ibovespa", "selic", "cdi", "poupanca", "juro_real", "ipca", "igpm", "inpc", "previsao"}
    assert itens["dolar"]["valor"] == 5.7164 and itens["dolar"]["variacao"] == pytest.approx(0.745494)
    assert itens["ibovespa"]["valor"] == 168104.04
    assert itens["bitcoin_usd"]["valor"] == 50955.07 and itens["bitcoin_usd"]["serie"][-1][1] == 50955.07
    assert itens["selic"]["valor"] == 13.75
    assert itens["previsao"]["valor"] == 5.3818 and itens["previsao"]["ano"] == 2027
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
    assert len(fontes.pedidos) == 13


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
    assert len(ler(tmp_path)) == 12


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
