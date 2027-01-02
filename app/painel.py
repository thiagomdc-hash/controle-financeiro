"""Os números do painel de Hoje: saldo, resultado, gastos por categoria, compromissos e a comparação com o mês anterior."""
from datetime import date, timedelta

from . import cartoes, datas, historico, regras

CATEGORIAS, COMPROMISSOS = 9, 6  # as 8 maiores categorias e "Outras"
SEM_CATEGORIA, OUTRAS, SEM_DETALHE = "#4c4c47", "#b5b2a6", "#d9d5c9"  # dois cinzas e o bege de --falta, que não estão entre as cores prontas


def _mes_anterior(hoje: date) -> tuple[str, date]:
    """O mês anterior e até que dia comparar: o mesmo dia de hoje ou, no último dia do mês, o mês inteiro."""
    fim = hoje.replace(day=1) - timedelta(days=1)
    ultimo = hoje == datas.limites_do_mes(hoje.isoformat()[:7])[1]
    return fim.isoformat()[:7], fim if ultimo else fim.replace(day=min(hoje.day, fim.day))


def _somas(con, usuario: int, de: str, ate: str) -> dict:
    linhas = con.execute("SELECT tipo, categoria_id, sum(valor) AS valor FROM contabil WHERE usuario_id = ? AND data BETWEEN ? AND ? GROUP BY tipo, categoria_id",
                         (usuario, de, min(ate, datas.hoje().isoformat()))).fetchall()
    por = {l["categoria_id"]: -l["valor"] for l in linhas if l["tipo"] == "gasto"}
    _juntar(por, cartoes.gastos(con, usuario, de, ate), "pago")
    entradas, gastos = sum(l["valor"] for l in linhas if l["tipo"] == "receita"), sum(por.values())
    return dict(entradas=entradas, gastos=gastos, resultado=entradas - gastos, por=por)


def _juntar(por: dict, do_cartao: list[dict], o_que: str) -> None:
    for g in do_cartao:
        if g[o_que]:
            por[g["categoria"]] = por.get(g["categoria"], 0) + g[o_que]


def _previstas(con, usuario: int, de: str, ate: str) -> dict:
    """O que falta pagar e receber até o fim do mês, também o atrasado de outros meses: ele conta no mês em que for pago.
    A fatura conta sempre no mês em que vence."""
    linhas = con.execute("""SELECT CASE WHEN reembolso = 1 THEN 'gasto' ELSE tipo END AS o_que, categoria_id, sum(valor) AS valor FROM lancamentos
        WHERE usuario_id = ? AND tipo IN ('gasto','receita') AND situacao = 'previsto' AND excluido_em IS NULL AND data <= ? GROUP BY o_que, categoria_id""", (usuario, ate)).fetchall()
    por = {l["categoria_id"]: -l["valor"] for l in linhas if l["o_que"] == "gasto"}
    _juntar(por, cartoes.gastos(con, usuario, de, ate), "previsto")
    return dict(entradas=sum(l["valor"] for l in linhas if l["o_que"] == "receita"), gastos=sum(por.values()), por=por)


def _categorias(con, usuario: int, agora: dict, previsto: dict, antes: dict) -> list[dict]:
    minhas = {c["id"]: c for c in regras.listar_categorias(con, usuario)} | {None: dict(nome="Sem categoria", cor=SEM_CATEGORIA), cartoes.SEM_DETALHE: dict(nome="Cartão sem detalhe", cor=SEM_DETALHE)}
    l = sorted((dict(nome=minhas[i]["nome"], cor=minhas[i]["cor"], valor=agora.get(i, 0), previsto=previsto.get(i, 0), antes=antes.get(i, 0)) for i in (agora.keys() | previsto.keys() | antes.keys()) - {cartoes.SEM_DETALHE}),
               key=lambda c: (-c["valor"] - c["previsto"], -c["antes"], c["nome"]))
    i = cartoes.SEM_DETALHE  # fica por último e à vista: é o que falta a pessoa lançar
    sem = [minhas[i] | dict(sem_detalhe=True, valor=agora.get(i, 0), previsto=previsto.get(i, 0), antes=antes.get(i, 0))] if i in agora or i in previsto or i in antes else []
    cabem = CATEGORIAS - len(sem)
    if len(l) <= cabem:
        return l + sem
    resto = l[cabem - 1:]
    return l[:cabem - 1] + [dict(nome="Outras", cor=OUTRAS) | {k: sum(c[k] for c in resto) for k in ("valor", "previsto", "antes")}] + sem


def _no_dia_a_dia(con, usuario: int) -> dict[int, int]:
    """Quanto cada previsto muda no saldo do dia a dia. Numa transferência contam as duas pontas."""
    return dict(con.execute("""SELECT l.id, (SELECT coalesce(sum(p.valor), 0) FROM lancamentos p JOIN contas c ON c.usuario_id = p.usuario_id AND c.id = p.conta_id
            WHERE p.usuario_id = l.usuario_id AND (p.id = l.id OR p.transferencia_id = l.transferencia_id) AND c.dia_a_dia = 1 AND c.arquivada_em IS NULL)
        FROM lancamentos l WHERE l.usuario_id = ? AND l.situacao = 'previsto' AND l.excluido_em IS NULL""", (usuario,)).fetchall())


def _patrimonio(con, usuario: int, mes: str, anterior: str) -> dict | None:
    """De uma abertura à outra. Só com todos os bancos informados nas duas, sem estimativa."""
    linhas = [l for l in historico.listar(con, usuario) if l["mes"] in (anterior, mes)]
    tem = lambda m: {(l["banco"], l["parte"]) for l in linhas if l["mes"] == m}
    soma = lambda m: sum(l["saldo"] for l in linhas if l["mes"] == m)
    com_saldo = {(l["banco"], l["parte"]) for l in linhas if l["mes"] == anterior and l["saldo"]}
    if not tem(mes) or com_saldo - tem(mes) or any(l["origem"] == "estimado" for l in linhas) or soma(anterior) <= 0:
        return None
    return dict(mes=anterior, antes=soma(anterior), depois=soma(mes))


def _dia(l) -> str:
    """O dia na agenda é o do vencimento. Se ele cai em outro mês, vale o dia do dinheiro: o mês é sempre o em que a conta pesa."""
    return l["vencimento"] if (l["vencimento"] or "")[:7] == l["data"][:7] else l["data"]


def _a_acontecer(con, usuario: int, saldo: int) -> list[dict]:
    """Tudo o que falta, na ordem do vencimento, com o saldo do dia a dia depois de cada um."""
    previstos, muda = regras.listar_lancamentos(con, usuario, situacao="previsto", limite=10**6)["itens"], _no_dia_a_dia(con, usuario)
    todos = sorted([p | dict(dia=_dia(p), muda=muda[p["id"]]) for p in previstos]
                   + [f | dict(muda=f["valor"] * f["no_dia"]) for f in cartoes.compromissos(con, usuario)], key=lambda p: (p["dia"], p["id"] or 0))
    for p in todos:
        saldo += p["muda"]
        p["saldo_apos"] = saldo
    return todos


def _dia_a_dia(con, usuario: int) -> int:
    return sum(c["saldo"] for c in regras.listar_contas(con, usuario) if c["dia_a_dia"])


def agenda(con, usuario: int, mes: str, conta: int | list[int] | None = None, categoria=None, busca="", cartao=None) -> dict:
    """O mês dia a dia. O atual traz também o que ficou atrasado de antes. O saldo depois segue todos os previstos, mesmo com filtro, até o mês que vem:
    daí em diante faltam faturas, e a conta enganaria."""
    lidos = lambda mes, **q: regras.listar_lancamentos(con, usuario, mes, conta, categoria, busca, limite=10**6, cartao=cartao, **q)["itens"]
    itens, procura, atual = lidos(mes, cartoes=True), regras.normalizar(busca), mes == datas.hoje().isoformat()[:7]
    faturas, contas = cartoes.compromissos(con, usuario, mes), conta if isinstance(conta, list) else [conta] if conta else []
    if atual:
        itens += [l for l in lidos(None, situacao="previsto") if l["data"][:7] < mes]
        faturas += [f for f in cartoes.compromissos(con, usuario) if f["fatura"] < mes]
    itens = [l | dict(dia=_dia(l)) for l in itens]
    if not categoria:
        itens += [f for f in faturas if (not contas or f["conta_id"] in contas) and cartao in (None, f["cartao_id"]) and procura in regras.normalizar(f["descricao"])]
    chave = lambda l: (l["tipo"] == "fatura", l["cartao_id"] if l["tipo"] == "fatura" else l["id"], l["fatura"])
    depois = {chave(p): p["saldo_apos"] for p in _a_acontecer(con, usuario, _dia_a_dia(con, usuario))} if mes <= cartoes.ate_quando() else {}
    sem_previsao = lambda l: l["situacao"] != "previsto" or l["compra_id"]
    itens = [l | dict(saldo_apos=None if sem_previsao(l) else depois.get(chave(l))) for l in itens]
    return dict(itens=sorted(itens, key=lambda l: (l["dia"], l["id"] or 0)), tem_mais=False)


def ver(con, usuario: int) -> dict:
    hoje = datas.hoje()
    inicio, fim = datas.limites_do_mes(hoje.isoformat()[:7])
    agora = _somas(con, usuario, inicio.isoformat(), fim.isoformat())
    falta = _previstas(con, usuario, inicio.isoformat(), fim.isoformat())
    anterior, corte = _mes_anterior(hoje)
    primeiro = con.execute("""SELECT min(data) FROM (SELECT data FROM lancamentos WHERE usuario_id = ? AND situacao = 'realizado' AND excluido_em IS NULL
        UNION ALL SELECT data FROM compras WHERE usuario_id = ? AND excluido_em IS NULL)""", (usuario, usuario)).fetchone()[0]
    # Quem começou a lançar depois da primeira semana não tem um mês que sirva de comparação
    antes = _somas(con, usuario, f"{anterior}-01", corte.isoformat()) if primeiro and primeiro <= f"{anterior}-07" else None

    saldo = _dia_a_dia(con, usuario)
    previstos = _a_acontecer(con, usuario, saldo)
    return {k: agora[k] for k in ("entradas", "gastos", "resultado")} | dict(
        saldo=saldo, fim=fim.isoformat(), previsto=saldo + sum(p["muda"] for p in previstos if p["data"] <= fim.isoformat()),
        antes=antes and {k: antes[k] for k in ("entradas", "gastos", "resultado")} | dict(mes=anterior, dia=corte.day),
        gastos_previstos=falta["gastos"], entradas_previstas=falta["entradas"],
        categorias=_categorias(con, usuario, agora["por"], falta["por"], antes["por"] if antes else {}),
        compromissos=previstos[:COMPROMISSOS], tem_mais=len(previstos) > COMPROMISSOS, patrimonio=_patrimonio(con, usuario, inicio.isoformat()[:7], anterior))
