"""Quanto está aplicado e quanto rendeu em cada mês. Regras em docs/plano-historico.md."""
from fractions import Fraction

from . import datas, historico, regras
from .banco import gravar
from .regras import Recusa

QUEM = ("nome", "titular", "instituicao", "apelido", "numero")


def _investimentos(con, usuario: int) -> list[dict]:
    """Cada investimento uma vez: as contas do app e as partes da planilha que ainda não são conta."""
    contas = [c for c in regras.listar_contas(con, usuario, arquivadas=True) if c["tipo"] == "investimento"]
    saldos = {}
    for l in historico.listar(con, usuario):
        if l["origem"] != "estimado":
            saldos.setdefault((l["banco"], l["parte"]), {})[l["mes"]] = l["saldo"]
    lista = [dict(conta=c, conta_id=c["id"], banco=c["banco"], aberturas=saldos.get((c["banco"], c["parte"]), {}), **({k: c[k] for k in QUEM} | dict(nome=c["titulo"]))) for c in contas]
    ja = {(c["banco"], c["parte"]) for c in regras.listar_contas(con, usuario, arquivadas=True)}
    juntas = {c["banco"]: c for c in regras.listar_contas(con, usuario) if c["banco"]}
    ditos = historico.dados_dos_bancos(con, usuario)
    for (banco, parte), meses in saldos.items():
        if parte == "investimento" and (banco, parte) not in ja:
            c = juntas.get(banco)
            ficha = c | dict(nome=c["titulo"]) if c else ditos.get(banco, historico._vazio(banco))
            lista.append(dict(conta=None, conta_id=None, banco=banco, aberturas=meses, **{k: ficha[k] for k in QUEM}))
    return lista


def _inicial(con, usuario: int, i: dict, mes: str, desde: str) -> tuple[int | None, bool, str]:
    """O saldo no começo do mês, se ele foi informado, e desde que dia vale. Sem registro, segue pelos lançamentos."""
    dia1, c = f"{mes}-01", i["conta"]
    if mes in i["aberturas"]:
        return i["aberturas"][mes], True, dia1
    antes = max((m for m in i["aberturas"] if m < mes), default=None)
    if c and (not antes or f"{antes}-01" < c["data_inicial"]):  # a conta começou depois: o saldo antigo da planilha já não vale
        if c["data_inicial"][:7] > mes:
            return None, False, dia1
        comecou = c["data_inicial"][:7] == mes
        return c["saldo_inicial"] + historico._movimento(con, usuario, c["id"], "", dia1), comecou, c["data_inicial"] if comecou else dia1
    if not antes or (not c and antes < desde):
        return None, False, dia1
    return i["aberturas"][antes] + (historico._movimento(con, usuario, c["id"], f"{antes}-01", dia1) if c else 0), False, dia1


def _taxa(rendeu: int, medio: Fraction) -> float | None:
    return round(float(rendeu / medio), 6) if medio > 0 else None


def _apurar(con, usuario: int, i: dict, mes: str, desde: str) -> tuple[dict, Fraction] | None:
    inicial, certo, dia = _inicial(con, usuario, i, mes, desde)
    inicio, fim = datas.limites_do_mes(mes)
    dias = lambda d: Fraction(fim.day - int(d[8:]) + 1, fim.day)  # a parte do mês em que o dinheiro ficou aplicado
    soma, medio = dict(aporte=0, resgate=0, entre=0), (inicial or 0) * dias(dia)
    for l in regras.listar_lancamentos(con, usuario, mes, i["conta_id"], situacao="realizado", limite=10**6)["itens"] if i["conta"] else []:
        if l["tipo"] == "transferencia" or l["terceiro"] or l["movimento"]:  # dividendo, gasto e ajuste na própria conta fazem parte do que ela rendeu
            soma[l["movimento"] or ("resgate" if l["terceiro"] else "entre")] += l["valor"]
            medio += l["valor"] * dias(l["data"])
    final = i["aberturas"].get(historico.seguinte(mes))
    if not any((inicial, final, *soma.values())):
        return None
    aplicado = (inicial or 0) + sum(soma.values())
    rendeu = final - aplicado if final is not None and certo else None
    return dict({k: i[k] for k in (*QUEM, "conta_id", "banco")}, inicial=inicial or 0, inicial_certo=certo, aportes=soma["aporte"], resgates=-soma["resgate"], entre=soma["entre"],
                aplicado=aplicado, final=final, rendeu=rendeu, medio=round(medio), taxa=None if rendeu is None else _taxa(rendeu, medio)), medio


def _desde(con, usuario: int) -> tuple[str, str]:
    """O último mês da planilha e o primeiro em que dá para separar aporte de rendimento: a planilha não guarda os aportes."""
    hoje = datas.hoje().isoformat()[:7]
    da_planilha, primeiro = con.execute("SELECT max(CASE WHEN origem = 'planilha' THEN mes END), min(mes) FROM saldos_mensais WHERE usuario_id = ? AND mes <= ?", (usuario, hoje)).fetchone()
    contas = con.execute("SELECT min(substr(data_inicial, 1, 7)) FROM contas WHERE usuario_id = ? AND tipo = 'investimento'", (usuario,)).fetchone()[0]
    aporte = con.execute("""SELECT min(substr(l.data, 1, 7)) FROM lancamentos l JOIN contas c ON c.id = l.conta_id WHERE l.usuario_id = ? AND c.tipo = 'investimento'
        AND l.tipo = 'transferencia' AND l.situacao = 'realizado' AND l.excluido_em IS NULL""", (usuario,)).fetchone()[0]
    inicio = min((m for m in (da_planilha or primeiro or contas, aporte) if m), default=hoje)
    return da_planilha or "", min(inicio, hoje)


def ver(con, usuario: int, mes: str) -> dict:
    try:
        if len(mes) != 7:
            raise ValueError
        datas.limites_do_mes(mes)
    except ValueError:
        raise Recusa("Escolha um mês válido.") from None
    desde, inicio = _desde(con, usuario)
    lista = _investimentos(con, usuario)
    apurados = [a for i in lista if (a := _apurar(con, usuario, i, mes, desde))]
    itens = sorted((a for a, _ in apurados), key=lambda a: -a["aplicado"])
    soma = lambda campo: sum(a[campo] for a in itens)
    prontos = [(a, m) for a, m in apurados if a["rendeu"] is not None]
    rendeu, medio = sum(a["rendeu"] for a, _ in prontos), sum((m for _, m in prontos), Fraction(0))
    total = {k: soma(k) for k in ("inicial", "aportes", "resgates", "entre", "aplicado")} | dict(
        final=soma("final") if itens and all(a["final"] is not None for a in itens) else None,
        rendeu=rendeu if prontos else None, medio=round(medio), taxa=_taxa(rendeu, medio) if prontos else None)
    nossas = {i["conta_id"] for i in lista if i["conta_id"]}
    lancamentos = [l for l in regras.listar_lancamentos(con, usuario, mes, situacao="realizado", limite=10**6)["itens"]
                   if (l["tipo"] == "transferencia" and {l["conta_id"], l["outra_conta_id"]} & nossas) or ((l["terceiro"] or l["movimento"]) and l["conta_id"] in nossas)]
    atual = datas.hoje().isoformat()[:7]
    return dict(mes=mes, meses=[m for m in historico._sequencia({inicio, atual})], seguinte=historico.seguinte(mes), itens=itens, total=total,
                faltam=[a["nome"] for a in itens if a["rendeu"] is None], lancamentos=lancamentos)


def informar(con, usuario: int, mes: str, saldos: list[dict]) -> dict:
    """O saldo de cada investimento no começo do mês seguinte. É a abertura dele, a mesma de Contas."""
    ver(con, usuario, mes)
    with gravar(con):
        linhas, ligar = [], []
        for s in saldos:
            if not s["conta_id"]:
                linhas.append((s["banco"], "investimento", s["saldo"]))
                continue
            regras._conta_ativa(con, usuario, s["conta_id"])
            c = regras._conta_por_id(con, usuario, s["conta_id"])
            if c["tipo"] != "investimento":
                raise Recusa("Escolha uma conta de investimento.")
            banco, parte = c["banco"], c["parte"]
            if not banco:  # conta feita no app: passa a ter uma abertura por mês, como as da planilha
                banco, parte = next((x["banco"] for x in regras.do_grupo(con, usuario, c["grupo"]) if x["banco"]), c["titulo"]), "investimento"
                ligar.append((c["id"], banco))
            linhas.append((banco, parte, s["saldo"]))
        historico.gravar_mes(con, usuario, historico.seguinte(mes), linhas)
        for id_, banco in ligar:
            historico._ligar_parte(con, usuario, id_, banco, "investimento")
    return ver(con, usuario, mes)
