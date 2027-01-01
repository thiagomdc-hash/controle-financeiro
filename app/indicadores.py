"""Indicadores do mercado e da economia: busca nas fontes, guarda em arquivo e entrega para a tela.

São dados públicos. As regras estão em docs/plano-indicadores.md.
"""
import json
import logging
import math
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import httpx

from .datas import BRASILIA

log = logging.getLogger("uvicorn.error")
ARQUIVO = "indicadores.json"
RAPIDO, DIARIO = timedelta(minutes=15), timedelta(days=1)
TENTAR_DE_NOVO = timedelta(minutes=15)
RAPIDOS = {"dolar", "euro", "bitcoin_usd", "ibovespa"}
ATRASO = {True: timedelta(minutes=45), False: timedelta(days=2)}


def _pedir(url: str):
    r = httpx.get(url, timeout=10, headers={"User-Agent": "FinUP/1.0"})
    r.raise_for_status()
    return r.json()


def _motivo(e: Exception) -> str:
    return f"resposta {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__


# ---------- leitura das respostas ----------

def _numero(v) -> float:
    n = float(v)
    if not math.isfinite(n):
        raise ValueError(f"Número inválido: {v}")
    return n


def _preco(v) -> float:
    n = _numero(v)
    if n <= 0:
        raise ValueError(f"Preço inválido: {v}")
    return n


def _instante(segundos) -> datetime:
    return datetime.fromtimestamp(int(segundos), timezone.utc)


def _dia(instante: datetime) -> str:
    return instante.astimezone(BRASILIA).date().isoformat()


def _um_ano_antes(agora: datetime) -> str:
    return (agora.astimezone(BRASILIA).date() - timedelta(days=365)).isoformat()


def _por_dia(pontos, agora) -> list:
    """Um ponto por dia: vale o mais recente. Só os últimos 12 meses."""
    dias = {_dia(quando): valor for quando, valor in sorted(pontos)}
    return [[d, v] for d, v in sorted(dias.items()) if d >= _um_ano_antes(agora)]


# ---------- fontes: cada uma devolve {indicador: campos} ----------

def _yahoo(pedir, codigo="%5EBVSP"):
    return pedir(f"https://query1.finance.yahoo.com/v8/finance/chart/{codigo}?range=1y&interval=1d")["chart"]["result"][0]


MOEDAS = {"dolar": ("USDBRL", "USDBRL=X"), "euro": ("EURBRL", "EURBRL=X"), "bitcoin_usd": ("BTCUSD", "BTC-USD")}


def _cambio(pedir, agora):
    try:
        r = pedir("https://economia.awesomeapi.com.br/json/last/USD-BRL,EUR-BRL,BTC-USD")
        return {nome: dict(valor=_preco(r[par]["bid"]), variacao=_numero(r[par]["pctChange"]), quando=_instante(r[par]["timestamp"]).isoformat())
                for nome, (par, _) in MOEDAS.items()}
    except Exception as e:
        log.warning("Câmbio: a AwesomeAPI não respondeu (%s). Usando a reserva.", _motivo(e))
    itens = {}
    for nome, (_, codigo) in MOEDAS.items():
        try:
            m = _yahoo(pedir, codigo)["meta"]
            # no bitcoin, a variação do Yahoo não é a de 24 horas que a tela promete
            variacao = None if nome == "bitcoin_usd" else _numero(m["regularMarketChangePercent"])
            itens[nome] = dict(valor=_preco(m["regularMarketPrice"]), variacao=variacao, quando=_instante(m["regularMarketTime"]).isoformat())
        except Exception as e:
            log.warning("Câmbio: a reserva de %s falhou (%s)", nome, _motivo(e))
    if not itens:
        raise ValueError("nenhuma moeda")
    return itens


def _historico_do_cambio(nome, moeda, em="BRL"):
    def buscar(pedir, agora):
        try:
            r = pedir(f"https://economia.awesomeapi.com.br/json/daily/{moeda}-{em}/360")
            pontos = [(_instante(q["timestamp"]), _preco(q["bid"])) for q in r]
        except Exception as e:
            log.warning("Câmbio: a AwesomeAPI não deu o histórico (%s). Usando a reserva.", _motivo(e))
            r = _yahoo(pedir, MOEDAS[nome][1])
            # cada dia vem marcado pela meia-noite de Londres; o meio-dia evita cair na véspera
            meio_dia = lambda t: (_instante(t) + timedelta(hours=2)).replace(hour=12, minute=0, second=0)
            pontos = [(meio_dia(t), _preco(v)) for t, v in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if v is not None]
        return {nome: dict(serie=_por_dia(pontos, agora))}
    return buscar


def _bolsa(pedir, agora):
    try:
        r = pedir("https://cotacao.b3.com.br/mds/api/v1/DailyFluctuationHistory/IBOV")["TradgFlr"]
        q = max(r["scty"]["lstQtn"], key=lambda q: q["dtTm"])
        quando = datetime.fromisoformat(f"{r['date']}T{q['dtTm']}").replace(tzinfo=BRASILIA).astimezone(timezone.utc)
        valor, variacao = _preco(q["closPric"]), _numero(q["prcFlcn"])
    except Exception as e:
        log.warning("Ibovespa: a B3 não respondeu (%s). Usando a reserva.", _motivo(e))
        m = _yahoo(pedir)["meta"]
        quando, valor, variacao = _instante(m["regularMarketTime"]), _preco(m["regularMarketPrice"]), _numero(m["regularMarketChangePercent"])
    return {"ibovespa": dict(valor=valor, variacao=variacao, quando=quando.isoformat())}


def _historico_da_bolsa(pedir, agora):
    r = _yahoo(pedir)
    pontos = zip(r["timestamp"], r["indicators"]["quote"][0]["close"])
    return {"ibovespa": dict(serie=_por_dia([(_instante(t), _preco(v)) for t, v in pontos if v is not None], agora))}


def _serie_do_bc(pedir, agora, codigo, dias) -> list:
    hoje = agora.astimezone(BRASILIA).date()
    for extra in range(3):  # às vezes o Banco Central responde 304 sem motivo; com outra data inicial, responde certo
        try:
            r = pedir(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json"
                      f"&dataInicial={hoje - timedelta(days=dias + extra):%d/%m/%Y}&dataFinal={hoje:%d/%m/%Y}")
            break
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 304 or extra == 2:
                raise
    pontos = sorted([datetime.strptime(q["data"], "%d/%m/%Y").date().isoformat(), _numero(q["valor"])] for q in r)
    return [p for p in pontos if p[0] <= hoje.isoformat()]


def _taxa(nome, codigo, so_um_por_mes=False):
    def buscar(pedir, agora):
        s = _serie_do_bc(pedir, agora, codigo, 365)
        quando, valor = s[-1]
        if so_um_por_mes:
            s = [p for p in s[:-1] if p[0].endswith("-01")] + s[-1:]
        return {nome: dict(valor=valor, quando=quando, serie=s)}
    return buscar


def _inflacao(nome, codigo):
    """O Banco Central publica a variação de cada mês; o acumulado de 12 meses é calculado aqui."""
    def buscar(pedir, agora):
        s = _serie_do_bc(pedir, agora, codigo, 800)
        ordem = [int(d[:4]) * 12 + int(d[5:7]) for d, _ in s]
        if len(s) < 12 or ordem != list(range(ordem[0], ordem[0] + len(s))):
            raise ValueError("Falta mês na série")
        acumulado = [[s[i][0], round((math.prod(1 + v / 100 for _, v in s[i - 11:i + 1]) - 1) * 100, 2)] for i in range(11, len(s))][-13:]
        return {nome: dict(valor=acumulado[-1][1], no_mes=s[-1][1], quando=s[-1][0], serie=acumulado)}
    return buscar


# ---------- projeções do boletim Focus: a mediana, a menor e a maior previsão dos analistas ----------

PROJETADOS = {"dolar": "Câmbio", "selic": "Selic", "ipca": "IPCA", "igpm": "IGP-M"}
# o Focus numera as oito reuniões do ano, sem dizer a data. Estas são aproximadas e só servem para desenhar a linha
REUNIOES = ("01-28", "03-18", "05-06", "06-17", "08-05", "09-16", "11-04", "12-09")


def _focus(pedir, agora, recurso, filtro) -> list:
    """Só a pesquisa mais recente. Os 20 dias de folga cobrem feriado e atraso."""
    desde = agora.astimezone(BRASILIA).date() - timedelta(days=20)
    q = f"$top=900&$format=json&$orderby=Data desc&$filter=Data ge '{desde}' and baseCalculo eq 0 and ({filtro})"
    r = pedir(f"https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/{recurso}?{quote(q, safe="$=&'()")}")["value"]
    ultima = max(date.fromisoformat(x["Data"]).isoformat() for x in r)
    return [x for x in r if x["Data"] == ultima]


_previsto = lambda x: [_numero(x["Mediana"]), _numero(x["Minimo"]), _numero(x["Maximo"])]


def _projecao_anual(pedir, agora):
    r = _focus(pedir, agora, "ExpectativasMercadoAnuais", " or ".join(f"Indicador eq '{n}'" for n in PROJETADOS.values()))
    itens = {}
    for nome, no_focus in PROJETADOS.items():
        anos = sorted([int(x["DataReferencia"]), *_previsto(x)] for x in r if x["Indicador"] == no_focus)
        if not anos:
            raise ValueError(f"Focus sem {no_focus}")
        itens[nome] = dict(projetado_em=r[0]["Data"], projetado_anos=anos)
    return itens


def _projecao_do_dolar(pedir, agora):
    def ponto(x):
        mes, ano = (int(n) for n in x["DataReferencia"].split("/"))
        return [date(ano, mes, monthrange(ano, mes)[1]).isoformat(), *_previsto(x), x["DataReferencia"]]
    return {"dolar": dict(projetado_pontos=sorted(ponto(x) for x in _focus(pedir, agora, "ExpectativaMercadoMensais", "Indicador eq 'Câmbio'")))}


def _projecao_da_selic(pedir, agora):
    def ponto(x):
        reuniao, ano = x["Reuniao"][1:].split("/")
        return [f"{int(ano)}-{REUNIOES[int(reuniao) - 1]}", *_previsto(x), x["Reuniao"]]
    return {"selic": dict(projetado_pontos=sorted(ponto(x) for x in _focus(pedir, agora, "ExpectativasMercadoSelic", "Indicador eq 'Selic'")))}


FONTES = {
    "cambio": (RAPIDO, _cambio),
    "bolsa": (RAPIDO, _bolsa),
    "historico-dolar": (DIARIO, _historico_do_cambio("dolar", "USD")),
    "historico-euro": (DIARIO, _historico_do_cambio("euro", "EUR")),
    "historico-bitcoin-usd": (DIARIO, _historico_do_cambio("bitcoin_usd", "BTC", "USD")),
    "historico-bolsa": (DIARIO, _historico_da_bolsa),
    "selic": (DIARIO, _taxa("selic", 432)),
    "cdi": (DIARIO, _taxa("cdi", 4389)),
    "poupanca": (DIARIO, _taxa("poupanca", 195, so_um_por_mes=True)),
    "ipca": (DIARIO, _inflacao("ipca", 433)),
    "igpm": (DIARIO, _inflacao("igpm", 189)),
    "inpc": (DIARIO, _inflacao("inpc", 188)),
    "projecao": (DIARIO, _projecao_anual),
    "projecao-dolar": (DIARIO, _projecao_do_dolar),
    "projecao-selic": (DIARIO, _projecao_da_selic),
}


# ---------- guardar e entregar ----------

def _abrir(pasta: Path) -> dict:
    try:
        d = json.loads((pasta / ARQUIVO).read_text(encoding="utf-8"))
        return dict(fontes=dict(d["fontes"]), itens=dict(d["itens"]))
    except FileNotFoundError:
        pass
    except (ValueError, KeyError, TypeError):
        log.warning("O arquivo de indicadores estava com defeito e será refeito")
    return dict(fontes={}, itens={})


def _guardar(pasta: Path, d: dict) -> None:
    parcial = pasta / (ARQUIVO + ".parcial")
    parcial.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    parcial.replace(pasta / ARQUIVO)


def atualizar(pasta: Path, pedir=_pedir, agora: datetime | None = None, parar=lambda: False) -> None:
    """Busca só o que já venceu. Uma fonte com problema não atrapalha as outras nem apaga o que já havia."""
    agora = agora or datetime.now(timezone.utc)
    d = _abrir(pasta)
    for nome, (intervalo, buscar) in FONTES.items():
        f = d["fontes"].setdefault(nome, {})
        passou = lambda campo, tempo: campo not in f or agora - datetime.fromisoformat(f[campo]) >= tempo
        if not (passou("ok", intervalo) and passou("tentativa", TENTAR_DE_NOVO)):
            continue
        if parar():
            return
        f["tentativa"] = agora.isoformat()
        try:
            for item, campos in buscar(pedir, agora).items():
                if "valor" in campos:
                    campos["buscado"] = agora.isoformat()
                d["itens"][item] = d["itens"].get(item, {}) | campos
            f["ok"] = agora.isoformat()
        except Exception as e:
            log.warning("Indicadores: a fonte %s falhou (%s)", nome, _motivo(e))
        _guardar(pasta, d)


def _juro_real(selic: dict, ipca: dict) -> dict:
    real = lambda juro, inflacao: round(((1 + juro / 100) / (1 + inflacao / 100) - 1) * 100, 2)
    serie = []
    for mes, inflacao in ipca["serie"]:
        ate = [v for d, v in selic["serie"] if d[:7] <= mes[:7]]
        if ate:
            serie.append([mes, real(ate[-1], inflacao)])
    valor = real(selic["valor"], ipca["valor"])
    if serie:
        serie[-1][1] = valor
    return dict(valor=valor, quando=ipca["quando"], buscado=min(selic["buscado"], ipca["buscado"]), serie=serie)


def _projecao(i: dict, hoje: date) -> dict | None:
    """O que vem depois do último número real: este ano e o próximo, e o caminho até lá."""
    ultimo = i["serie"][-1][0] if i.get("serie") else i["quando"][:10]
    mensal = "no_mes" in i  # a inflação sai com atraso: a linha continua do último mês publicado
    falta = lambda d: (d[:7] > ultimo[:7] and d > (hoje - timedelta(days=75)).isoformat()) if mensal else d > hoje.isoformat()
    todos = {f"{a[0]}-12-31": a for a in i.pop("projetado_anos", []) if falta(f"{a[0]}-12-31")}
    detalhe, quando = i.pop("projetado_pontos", []), i.pop("projetado_em", None)
    anos = [a for a in todos.values() if a[0] >= hoje.year][:2]
    if not anos:
        return None
    pontos = {p[0]: p for p in detalhe if falta(p[0])} | {d: [d, *a[1:], str(a[0])] for d, a in todos.items()}
    return dict(quando=quando, anos=anos, pontos=[p for d, p in sorted(pontos.items()) if d <= f"{anos[-1][0]}-12-31"])


def ler(pasta: Path, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    d = _abrir(pasta)
    itens = {n: i for n, i in d["itens"].items() if "valor" in i and n != "previsao"}  # a previsão do IPCA virou projeção
    for i in itens.values():
        if "T" in i["quando"]:  # o gráfico termina na cotação mais recente
            dia = _dia(datetime.fromisoformat(i["quando"]))
            i["serie"] = [p for p in i.get("serie", []) if p[0] < dia] + [[dia, i["valor"]]]
    for i in itens.values():
        if p := _projecao(i, agora.astimezone(BRASILIA).date()):
            i["projecao"] = p
    if "selic" in itens and "ipca" in itens:
        itens["juro_real"] = _juro_real(itens["selic"], itens["ipca"])
    for n, i in itens.items():
        i["atrasado"] = agora - datetime.fromisoformat(i["buscado"]) > ATRASO[n in RAPIDOS]
    # o que já foi pedido e nunca chegou
    pedidos = [n for fonte in d["fontes"] if fonte in FONTES and not fonte.startswith(("historico", "projecao")) for n in {"cambio": MOEDAS, "bolsa": ["ibovespa"]}.get(fonte, [fonte])]
    faltam = [n for n in pedidos if n not in itens]
    sem_projecao = "projecao" in d["fontes"] and not any("projecao" in i for i in itens.values())
    return dict(itens=itens, faltam=faltam + ["juro_real"] * bool({"selic", "ipca"} & set(faltam)) + ["projecao"] * sem_projecao)
