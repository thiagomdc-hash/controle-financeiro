"""Os números do painel de Hoje: saldo, resultado, gastos por categoria, compromissos e a comparação com o mês anterior."""
from datetime import date, timedelta

from . import datas, historico, regras

CATEGORIAS, COMPROMISSOS = 6, 6  # o que passa de seis categorias vira Outras
_FEITOS = "FROM lancamentos l WHERE l.usuario_id = ? AND l.situacao = 'realizado' AND l.excluido_em IS NULL"


def _mes_anterior(hoje: date) -> tuple[str, date]:
    """O mês anterior e até que dia comparar: o mesmo dia de hoje ou, no último dia do mês, o mês inteiro."""
    fim = hoje.replace(day=1) - timedelta(days=1)
    ultimo = hoje == datas.limites_do_mes(hoje.isoformat()[:7])[1]
    return fim.isoformat()[:7], fim if ultimo else fim.replace(day=min(hoje.day, fim.day))


def _somas(con, usuario: int, de: str, ate: str) -> dict:
    linhas = con.execute(f"SELECT l.tipo, l.categoria_id, sum(l.valor) AS valor {_FEITOS} AND l.tipo IN ('receita','gasto') AND l.data BETWEEN ? AND ? GROUP BY l.tipo, l.categoria_id",
                         (usuario, de, ate)).fetchall()
    por = {l["categoria_id"]: -l["valor"] for l in linhas if l["tipo"] == "gasto"}
    entradas, gastos = sum(l["valor"] for l in linhas if l["tipo"] == "receita"), sum(por.values())
    return dict(entradas=entradas, gastos=gastos, resultado=entradas - gastos, por=por)


def _categorias(con, usuario: int, agora: dict, antes: dict) -> list[dict]:
    nomes = {c["id"]: c["nome"] for c in regras.listar_categorias(con, usuario)}
    l = sorted((dict(nome=nomes.get(i, "Sem categoria"), valor=agora.get(i, 0), antes=antes.get(i, 0)) for i in agora.keys() | antes.keys()),
               key=lambda c: (-c["valor"], -c["antes"], c["nome"]))
    if len(l) <= CATEGORIAS:
        return l
    resto = l[CATEGORIAS - 1:]
    return l[:CATEGORIAS - 1] + [dict(nome="Outras", valor=sum(c["valor"] for c in resto), antes=sum(c["antes"] for c in resto))]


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


def ver(con, usuario: int) -> dict:
    hoje = datas.hoje()
    inicio, fim = datas.limites_do_mes(hoje.isoformat()[:7])
    agora = _somas(con, usuario, inicio.isoformat(), fim.isoformat())
    anterior, corte = _mes_anterior(hoje)
    primeiro = con.execute(f"SELECT min(l.data) {_FEITOS}", (usuario,)).fetchone()[0]
    # Quem começou a lançar depois da primeira semana não tem um mês que sirva de comparação
    antes = _somas(con, usuario, f"{anterior}-01", corte.isoformat()) if primeiro and primeiro <= f"{anterior}-07" else None

    saldo = sum(c["saldo"] for c in regras.listar_contas(con, usuario) if c["dia_a_dia"])
    previstos, muda = regras.listar_lancamentos(con, usuario, situacao="previsto", limite=10**6)["itens"], _no_dia_a_dia(con, usuario)
    depois = saldo
    for p in previstos:
        depois += muda[p["id"]]
        p["saldo_apos"] = depois
    return {k: agora[k] for k in ("entradas", "gastos", "resultado")} | dict(
        saldo=saldo, fim=fim.isoformat(), previsto=saldo + sum(muda[p["id"]] for p in previstos if p["data"] <= fim.isoformat()),
        antes=antes and {k: antes[k] for k in ("entradas", "gastos", "resultado")} | dict(mes=anterior, dia=corte.day),
        categorias=_categorias(con, usuario, agora["por"], antes["por"] if antes else {}),
        compromissos=previstos[:COMPROMISSOS], tem_mais=len(previstos) > COMPROMISSOS, patrimonio=_patrimonio(con, usuario, inicio.isoformat()[:7], anterior))
