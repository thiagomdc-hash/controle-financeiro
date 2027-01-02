"""Cartão de crédito: em que fatura cada compra entra, as parcelas e o pagamento. Regras em docs/plano-cartao.md."""
import re
from datetime import date, timedelta

from . import datas, regras
from .banco import gravar, normalizar
from .regras import Recusa

VEZES_MAXIMO = 24


# ---------- as datas ----------

def _somar(mes: str, n: int) -> str:
    total = int(mes[:4]) * 12 + int(mes[5:7]) - 1 + n
    return f"{total // 12}-{total % 12 + 1:02}"


def vencimento(mes: str, dia: int) -> str:
    """O dia no mês. Em mês mais curto, o último dia."""
    return f"{mes}-{min(dia, datas.limites_do_mes(mes)[1].day):02}"


def _proximo(dia: int, depois_de: str) -> str:
    neste = vencimento(depois_de[:7], dia)
    return neste if neste > depois_de else vencimento(_somar(depois_de[:7], 1), dia)


def fatura_da_compra(vence: int, melhor: int, data: str) -> str:
    """Antes do melhor dia, a compra entra no próximo vencimento. No melhor dia ou depois, só no seguinte."""
    return _proximo(vence, _proximo(melhor, data))[:7]


def parcelar(vence: int, melhor: int, valor: int, vezes: int, data: str, primeira: str | None = None) -> list[dict]:
    """Uma parcela em cada fatura, com os centavos que sobram na primeira. Ela conta no dia da compra, e as outras uma por mês."""
    cada, primeira = valor // vezes, primeira or fatura_da_compra(vence, melhor, data)
    return [dict(numero=k + 1, valor=cada if k else valor - cada * (vezes - 1), data=f"{_somar(data[:7], k)}-01" if k else data, fatura=_somar(primeira, k)) for k in range(vezes)]


# ---------- cartões ----------

def _cartao(con, usuario: int, id_: int, ativo=True):
    c = con.execute("SELECT * FROM cartoes WHERE usuario_id = ? AND id = ?", (usuario, id_)).fetchone()
    if not c:
        raise Recusa("Cartão não encontrado.", 404)
    if ativo and c["arquivado_em"]:
        raise Recusa(f"O cartão {c['nome']} está arquivado. Reative o cartão e tente de novo.")
    return c


def _conta_que_paga(con, usuario: int, id_: int) -> int:
    c = regras._conta_ativa(con, usuario, id_)
    if c["tipo"] == "investimento":
        raise Recusa("A fatura não pode sair de um investimento. Faça o resgate para uma conta e pague por ela.")
    return c["id"]


def _validar(con, usuario: int, d: dict, id_: int | None = None) -> tuple:
    nome = regras._nome(d["nome"])
    if re.search(r"\d{8}", re.sub(r"[ .-]", "", nome)):
        raise Recusa("Não escreva o número do cartão. Basta um nome, como Nubank.")
    if not all(type(d[k]) is int and 1 <= d[k] <= 31 for k in ("vence", "melhor")):
        raise Recusa("Escolha um dia de 1 a 31.")
    outros = con.execute("SELECT nome FROM cartoes WHERE usuario_id = ? AND arquivado_em IS NULL AND id IS NOT ?", (usuario, id_)).fetchall()
    if normalizar(nome) in {normalizar(o["nome"]) for o in outros}:
        raise Recusa("Já existe um cartão com esse nome.", 409)
    return nome, d["vence"], d["melhor"], _conta_que_paga(con, usuario, d["conta_id"])


def _faturas(con, usuario: int, c) -> list[dict]:
    """Todas as faturas do cartão, da mais antiga à mais nova. O pagamento agendado também conta como pago."""
    linhas = con.execute("""SELECT mes, sum(detalhado) AS detalhado, sum(assinaturas) AS assinaturas, sum(compras) AS compras, sum(pago) AS pago, sum(agendado) AS agendado, max(quitada) AS quitada, max(informada) AS informada FROM (
          SELECT p.fatura AS mes, p.valor AS detalhado, CASE WHEN x.assinatura_id IS NULL THEN 0 ELSE p.valor END AS assinaturas, 1 AS compras, 0 AS pago, 0 AS agendado, 0 AS quitada, NULL AS informada FROM parcelas p JOIN compras x ON x.id = p.compra_id
            WHERE x.usuario_id = :u AND x.cartao_id = :c AND x.excluido_em IS NULL
          UNION ALL SELECT fatura, 0, 0, 0, -valor, CASE WHEN situacao = 'previsto' THEN -valor ELSE 0 END, 0, NULL FROM lancamentos WHERE usuario_id = :u AND cartao_id = :c AND excluido_em IS NULL
          UNION ALL SELECT fatura, 0, 0, 0, valor, 0, 1, NULL FROM faturas_quitadas WHERE usuario_id = :u AND cartao_id = :c
          UNION ALL SELECT fatura, 0, 0, 0, 0, 0, 0, valor FROM faturas_informadas WHERE usuario_id = :u AND cartao_id = :c)
        GROUP BY mes ORDER BY mes""", dict(u=usuario, c=c["id"])).fetchall()
    return [_fatura(c, l) for l in linhas]


def _fatura(c, l) -> dict:
    """O total é o valor informado. Se as compras passam dele, vale a soma delas. `falta`: o que está na fatura e ainda não tem compra lançada."""
    informada, detalhado = l["informada"], l["detalhado"]
    total = max(informada or 0, detalhado)
    return dict(mes=l["mes"], vence=vencimento(l["mes"], c["vence"]), total=total, pago=l["pago"], agendado=l["agendado"], resto=total - l["pago"], compras=l["compras"], quitada=bool(l["quitada"]),
                informada=informada, detalhado=detalhado, assinaturas=l["assinaturas"], falta=total - detalhado, passou=total - informada if informada else 0)


def listar(con, usuario: int) -> list[dict]:
    return [{k: c[k] for k in ("id", "nome", "vence", "melhor", "conta_id")} | dict(arquivado=bool(c["arquivado_em"]), faturas=_faturas(con, usuario, c))
            for c in con.execute("SELECT * FROM cartoes WHERE usuario_id = ? ORDER BY id", (usuario,)).fetchall()]


def _por_id(con, usuario: int, id_: int) -> dict:
    return next(c for c in listar(con, usuario) if c["id"] == id_)


def criar(con, usuario: int, d: dict) -> dict:
    with gravar(con):
        id_ = con.execute("INSERT INTO cartoes (nome, vence, melhor, conta_id, usuario_id) VALUES (?,?,?,?,?)", (*_validar(con, usuario, d), usuario)).lastrowid
    return _por_id(con, usuario, id_)


def editar(con, usuario: int, id_: int, d: dict) -> dict:
    """O vencimento novo vale para todas as faturas. O melhor dia novo, para as próximas compras."""
    with gravar(con):
        antes = _cartao(con, usuario, id_)
        con.execute("UPDATE cartoes SET nome = ?, vence = ?, melhor = ?, conta_id = ? WHERE usuario_id = ? AND id = ?", (*_validar(con, usuario, d, id_), usuario, id_))
        if (antes["vence"], antes["melhor"]) != (d["vence"], d["melhor"]):
            from . import assinaturas  # assinaturas usa este arquivo
            assinaturas.refazer_faturas(con, usuario, _cartao(con, usuario, id_))
    return _por_id(con, usuario, id_)


def arquivar(con, usuario: int, id_: int, sim: bool) -> dict:
    with gravar(con):
        from . import assinaturas
        c = _cartao(con, usuario, id_, ativo=False)
        if sim and (n := assinaturas.vivas(con, usuario, id_)):
            raise Recusa(f"Este cartão tem {n} {'assinatura' if n == 1 else 'assinaturas'}. Encerre antes de arquivar.", 409)
        if sim and any(f["resto"] > 0 for f in _faturas(con, usuario, c)):
            raise Recusa("Este cartão tem fatura em aberto. Pague antes de arquivar.")
        if not sim and con.execute("SELECT 1 FROM cartoes WHERE usuario_id = ? AND arquivado_em IS NULL AND id <> ? AND normalizar(nome) = ?", (usuario, id_, normalizar(c["nome"]))).fetchone():
            raise Recusa("Já existe um cartão com esse nome.", 409)
        con.execute("UPDATE cartoes SET arquivado_em = ? WHERE usuario_id = ? AND id = ?", (datas.hoje().isoformat() if sim else None, usuario, id_))
    return _por_id(con, usuario, id_)


# ---------- compras ----------

def _compra(con, usuario: int, id_: int, excluida=False):
    x = con.execute("SELECT * FROM compras WHERE usuario_id = ? AND id = ?", (usuario, id_)).fetchone()
    if not x:
        raise Recusa("Compra não encontrada.", 404)
    if bool(x["excluido_em"]) != excluida:
        raise Recusa("Esta compra já foi excluída." if x["excluido_em"] else "Esta compra não está excluída.", 409)
    return x


def _ver_compra(con, usuario: int, id_: int) -> dict:
    return dict(con.execute(regras.PARCELAS + " AND x.id = ? AND p.numero = 1", (datas.hoje().isoformat(), usuario, id_)).fetchone())


def _validar_compra(con, usuario: int, d: dict, categoria_atual=None) -> tuple:
    c = _cartao(con, usuario, d["cartao_id"])
    valor, data, vezes = regras._centavos(d["valor"], 1), regras._data(d["data"]), d["vezes"]
    if type(vezes) is not int or not 1 <= vezes <= VEZES_MAXIMO:
        raise Recusa(f"Escolha de 1 a {VEZES_MAXIMO} parcelas.")
    if valor < vezes:
        raise Recusa("O valor é baixo demais para dividir assim.")
    if data > datas.hoje().isoformat():
        raise Recusa("A compra no cartão não pode ter data futura.")
    regras._validar_categoria_do(con, usuario, "gasto", d["categoria_id"], categoria_atual)
    return c, valor, vezes, data, regras._descricao(d["descricao"])


def _gravar_parcelas(con, c, compra: int, valor: int, vezes: int, data: str, primeira: str | None = None) -> None:
    con.execute("DELETE FROM parcelas WHERE compra_id = ?", (compra,))
    con.executemany("INSERT INTO parcelas (compra_id, numero, valor, data, fatura) VALUES (?,?,?,?,?)",
                    [(compra, p["numero"], p["valor"], p["data"], p["fatura"]) for p in parcelar(c["vence"], c["melhor"], valor, vezes, data, primeira)])


def comprar(con, usuario: int, d: dict) -> dict:
    with gravar(con):
        ja = d.get("pedido") and con.execute("SELECT id FROM compras WHERE usuario_id = ? AND pedido = ?", (usuario, d["pedido"])).fetchone()
        if ja:
            return _ver_compra(con, usuario, ja["id"])
        if ja := regras._ja_gravado(con, usuario, d.get("pedido")):  # já entrou como gasto de uma conta
            return regras._lancamento_por_id(con, usuario, ja)
        c, valor, vezes, data, descricao = _validar_compra(con, usuario, d)
        id_ = con.execute("INSERT INTO compras (usuario_id, cartao_id, valor, vezes, data, descricao, categoria_id, pedido, lancado_em, autor_id) VALUES (?,?,?,?,?,?,?,?,?,autor())",
                          (usuario, c["id"], valor, vezes, data, descricao, d["categoria_id"], d.get("pedido"), regras._dia_lancado(d))).lastrowid
        _gravar_parcelas(con, c, id_, valor, vezes, data)
    return _ver_compra(con, usuario, id_)


def _livre(con, usuario: int, x) -> None:
    """Compra com parcela em fatura paga não muda de valor nem sai: o pagamento deixaria de bater. Se o valor informado cobre o pagamento, pode."""
    pagas = {f["mes"] for f in _faturas(con, usuario, _cartao(con, usuario, x["cartao_id"], ativo=False)) if f["pago"] > (f["informada"] or 0)}
    for p in con.execute("SELECT fatura FROM parcelas WHERE compra_id = ? ORDER BY numero", (x["id"],)).fetchall():
        if p["fatura"] in pagas:
            raise Recusa(f"A fatura de {datas.mes_por_extenso(p['fatura'])}, que tem esta compra, já foi paga. Exclua o pagamento antes.", 409)


def editar_compra(con, usuario: int, id_: int, d: dict) -> dict:
    with gravar(con):
        x = _compra(con, usuario, id_)
        if x["assinatura_id"]:
            raise Recusa("Esta compra é de uma assinatura. Mude pela assinatura, em Cartões.", 409)
        c, valor, vezes, data, descricao = _validar_compra(con, usuario, d, x["categoria_id"])
        if (c["id"], valor, vezes, data) != (x["cartao_id"], x["valor"], x["vezes"], x["data"]):
            _livre(con, usuario, x)
            mesma = (c["id"], data) == (x["cartao_id"], x["data"])  # mudar só o valor não troca a fatura, mesmo que o melhor dia do cartão seja outro
            primeira = con.execute("SELECT fatura FROM parcelas WHERE compra_id = ? AND numero = 1", (id_,)).fetchone()[0] if mesma else None
            con.execute("UPDATE compras SET cartao_id = ?, valor = ?, vezes = ?, data = ? WHERE id = ?", (c["id"], valor, vezes, data, id_))
            _gravar_parcelas(con, c, id_, valor, vezes, data, primeira)
        con.execute("UPDATE compras SET descricao = ?, categoria_id = ? WHERE id = ?", (descricao, d["categoria_id"], id_))
    return _ver_compra(con, usuario, id_)


def excluir_compra(con, usuario: int, id_: int) -> None:
    with gravar(con):
        _livre(con, usuario, _compra(con, usuario, id_))
        con.execute("UPDATE compras SET excluido_em = ? WHERE id = ?", (datas.hoje().isoformat(), id_))


def restaurar_compra(con, usuario: int, id_: int) -> dict:
    with gravar(con):
        _cartao(con, usuario, _compra(con, usuario, id_, excluida=True)["cartao_id"])
        con.execute("UPDATE compras SET excluido_em = NULL WHERE id = ?", (id_,))
    return _ver_compra(con, usuario, id_)


# ---------- faturas ----------

def _mes(texto: str) -> str:
    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", texto):
        raise Recusa("Fatura inválida.")
    return texto


def itens(con, usuario: int, id_: int, mes: str) -> list[dict]:
    _cartao(con, usuario, id_, ativo=False)
    return [dict(l) for l in con.execute(regras.PARCELAS + " AND x.excluido_em IS NULL AND x.cartao_id = ? AND p.fatura = ? ORDER BY x.data, x.id", (datas.hoje().isoformat(), usuario, id_, _mes(mes)))]


def _aberta(con, usuario: int, id_: int, mes: str) -> tuple:
    c = _cartao(con, usuario, id_, ativo=False)
    f = next((f for f in _faturas(con, usuario, c) if f["mes"] == _mes(mes)), None)
    if not f or f["resto"] <= 0:
        raise Recusa("Esta fatura não tem nada em aberto.", 409)
    return c, f


def pagar(con, usuario: int, id_: int, mes: str, d: dict) -> dict:
    """Paga o que falta. Com data futura, fica agendado e só mexe no saldo quando a pessoa confirmar."""
    with gravar(con):
        _cartao(con, usuario, id_, ativo=False)
        feito = regras._ja_gravado(con, usuario, d["pedido"])
        if feito is None:
            c, f = _aberta(con, usuario, id_, mes)
            data, conta = regras._data(d["data"]), regras._conta_ativa(con, usuario, _conta_que_paga(con, usuario, d["conta_id"]))
            regras._depois_do_comeco(conta, data)
            futuro = data > datas.hoje().isoformat()
            feito = regras._inserir(con, usuario, conta["id"], "ajuste", -f["resto"], data, "previsto" if futuro else "realizado",
                                    f"Fatura {c['nome']}", pedido=d["pedido"], vencimento=f["vence"], agendado=futuro)
            con.execute("UPDATE lancamentos SET cartao_id = ?, fatura = ? WHERE id = ?", (id_, mes, feito))
    return regras._lancamento_por_id(con, usuario, feito)


def quitar(con, usuario: int, id_: int, mes: str) -> dict:
    """A fatura já estava paga antes de a pessoa usar o app."""
    with gravar(con):
        _, f = _aberta(con, usuario, id_, mes)
        con.execute("INSERT INTO faturas_quitadas (usuario_id, cartao_id, fatura, valor) VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET valor = valor + excluded.valor", (usuario, id_, mes, f["resto"]))
    return _por_id(con, usuario, id_)


def reabrir(con, usuario: int, id_: int, mes: str, valor: int | None = None) -> dict:
    """Com `valor`, desfaz só a última marcação. Sem ele, a fatura inteira volta a ficar em aberto."""
    with gravar(con):
        _cartao(con, usuario, id_, ativo=False)
        qual = (usuario, id_, _mes(mes))
        sobrou = valor is not None and con.execute("UPDATE faturas_quitadas SET valor = valor - ? WHERE usuario_id = ? AND cartao_id = ? AND fatura = ? AND valor > ?",
                                                   (regras._centavos(valor, 1), *qual, valor)).rowcount
        if not sobrou:
            con.execute("DELETE FROM faturas_quitadas WHERE usuario_id = ? AND cartao_id = ? AND fatura = ?", qual)
    return _por_id(con, usuario, id_)


def informar(con, usuario: int, id_: int, mes: str, valor: int | None) -> dict:
    """O valor que veio na fatura. Sem ele, a fatura volta a ser só a soma das compras."""
    with gravar(con):
        _cartao(con, usuario, id_, ativo=False)
        _gravar_valor(con, usuario, id_, _mes(mes), valor)
    return _por_id(con, usuario, id_)


def _gravar_valor(con, usuario: int, id_: int, mes: str, valor: int | None) -> None:
    f = _da_fatura(con, usuario, id_, mes)
    if f and f["pago"] > max(f["detalhado"], 0 if valor is None else regras._centavos(valor, 1)):
        raise Recusa("Esta fatura já foi paga por um valor maior. Exclua o pagamento antes.", 409)
    if valor is None:
        con.execute("DELETE FROM faturas_informadas WHERE usuario_id = ? AND cartao_id = ? AND fatura = ?", (usuario, id_, mes))
    else:
        con.execute("INSERT INTO faturas_informadas (usuario_id, cartao_id, fatura, valor) VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET valor = excluded.valor", (usuario, id_, mes, regras._centavos(valor, 1)))


def _da_fatura(con, usuario: int, id_: int, mes: str) -> dict | None:
    return next((f for f in _faturas(con, usuario, _cartao(con, usuario, id_, ativo=False)) if f["mes"] == mes), None)


# ---------- a fatura lançada como gasto, numa categoria de cartão ----------

def faturas_como_gasto(con, usuario: int) -> list[dict]:
    """Os gastos deste mês em diante, na categoria Cartão ou Fatura, que parecem ser a fatura inteira. Quem decide é a pessoa."""
    ativos = [c for c in listar(con, usuario) if not c["arquivado"]]
    if not ativos:
        return []
    com_valor = {(c["id"], f["mes"]) for c in ativos for f in c["faturas"] if f["informada"] or f["pago"]}
    linhas = con.execute("""SELECT l.id, -l.valor AS valor, coalesce(l.vencimento, l.data) AS data, l.situacao FROM lancamentos l JOIN categorias k ON k.id = l.categoria_id
        WHERE l.usuario_id = ? AND l.tipo = 'gasto' AND l.excluido_em IS NULL AND (normalizar(k.nome) LIKE 'cartao%' OR normalizar(k.nome) LIKE 'cartoes%' OR normalizar(k.nome) LIKE 'fatura%')
          AND coalesce(l.vencimento, l.data) >= ? ORDER BY 3, l.id""", (usuario, datas.hoje().isoformat()[:7] + "-01")).fetchall()
    achados = []
    for l in linhas:
        mes, livres = l["data"][:7], [c for c in ativos if (c["id"], l["data"][:7]) not in com_valor]
        if livres:  # de preferência, o cartão que vence nesse dia
            c = next((c for c in livres if vencimento(mes, c["vence"]) == l["data"]), livres[0])
            achados.append(dict(id=l["id"], valor=l["valor"], mes=mes, data=l["data"], cartao_id=c["id"], situacao=l["situacao"]))
    return achados


def usar_gasto(con, usuario: int, id_: int, mes: str, lancamento: int) -> dict:
    """O gasto sai da lista e vira o valor da fatura. Se já estava pago ou agendado, o pagamento continua, agora como pagamento da fatura."""
    with gravar(con):
        c, l = _cartao(con, usuario, id_), con.execute("SELECT * FROM lancamentos WHERE usuario_id = ? AND id = ? AND excluido_em IS NULL", (usuario, lancamento)).fetchone()
        if not l:
            raise Recusa("Lançamento não encontrado.", 404)
        if l["tipo"] != "gasto":
            raise Recusa("Só um gasto pode virar o valor da fatura.")
        f = _da_fatura(con, usuario, id_, _mes(mes))
        if f and (f["informada"] or f["pago"]):
            raise Recusa("Esta fatura já tem um valor ou um pagamento.", 409)
        if f and f["detalhado"] > -l["valor"]:
            raise Recusa("As compras desta fatura já somam mais que esse gasto.", 409)
        _gravar_valor(con, usuario, id_, mes, -l["valor"])
        con.execute("UPDATE lancamentos SET excluido_em = ? WHERE id = ?", (datas.hoje().isoformat(), lancamento))
        pagamento = None
        if l["situacao"] == "realizado" or l["agendado"]:
            pagamento = regras._inserir(con, usuario, l["conta_id"], "ajuste", l["valor"], l["data"], l["situacao"], f"Fatura {c['nome']}", vencimento=vencimento(mes, c["vence"]), agendado=bool(l["agendado"]))
            con.execute("UPDATE lancamentos SET cartao_id = ?, fatura = ? WHERE id = ?", (id_, mes, pagamento))
    return dict(pagamento_id=pagamento)


def desfazer_gasto(con, usuario: int, id_: int, mes: str, lancamento: int, pagamento: int | None) -> None:
    with gravar(con):
        _cartao(con, usuario, id_, ativo=False)
        if pagamento:
            con.execute("UPDATE lancamentos SET excluido_em = ? WHERE usuario_id = ? AND id = ? AND cartao_id = ? AND fatura = ?", (datas.hoje().isoformat(), usuario, pagamento, id_, _mes(mes)))
        _gravar_valor(con, usuario, id_, _mes(mes), None)
        regras._mudar(con, usuario, regras._pontas(con, usuario, lancamento, excluido=True), "excluido_em=NULL")


# ---------- o que conta como gasto ----------

SEM_DETALHE = "sem detalhe"  # no lugar da categoria, para a parte da fatura sem compra lançada


def gastos(con, usuario: int, de: str, ate: str) -> list[dict]:
    """O gasto no cartão conta no mês em que a fatura vence: previsto até o pagamento sair, e pago depois. `de` e `ate` limitam o vencimento.
    Um pagamento em parte cobre primeiro as compras mais antigas."""
    partes = {}
    for p in con.execute("""SELECT x.cartao_id, p.fatura, x.categoria_id, p.valor FROM parcelas p JOIN compras x ON x.id = p.compra_id
            WHERE x.usuario_id = ? AND x.excluido_em IS NULL AND p.fatura BETWEEN ? AND ? ORDER BY x.data, x.id""", (usuario, de[:7], ate[:7])):
        partes.setdefault((p["cartao_id"], p["fatura"]), []).append((p["categoria_id"], p["valor"]))
    saida = []
    for c in listar(con, usuario):
        for f in c["faturas"]:
            if de <= f["vence"] <= ate:
                coberto = f["pago"] - f["agendado"]
                for categoria, valor in partes.get((c["id"], f["mes"]), []) + [(SEM_DETALHE, f["falta"])] * (f["falta"] > 0):
                    pago = min(valor, max(0, coberto))
                    coberto -= pago
                    saida.append(dict(categoria=categoria, pago=pago, previsto=valor - pago))
    return saida


def ate_quando() -> str:
    """O último mês que entra na previsão do saldo: o que vem."""
    return _somar(datas.hoje().isoformat()[:7], 1)


def compromissos(con, usuario: int, mes: str | None = None) -> list[dict]:
    """As faturas em aberto até o fim do mês que vem, ou só as de um mês, no formato dos lançamentos previstos."""
    limite, contas = ate_quando(), {c["id"]: c for c in regras.listar_contas(con, usuario)}
    conta = lambda id_, o_que, falta: contas[id_][o_que] if id_ in contas else falta
    return [dict(id=None, tipo="fatura", situacao="previsto", descricao=f"Fatura {c['nome']}", valor=-f["resto"], data=f["vence"], dia=f["vence"], cartao_id=c["id"], cartao=c["nome"], fatura=f["mes"],
                 agendado=0, vencimento=f["vence"], lancado_em=None, compra_id=None, categoria=None, conta_id=c["conta_id"], conta=conta(c["conta_id"], "nome", ""), no_dia=conta(c["conta_id"], "dia_a_dia", True))
            for c in listar(con, usuario) for f in c["faturas"] if f["resto"] > 0 and (f["mes"] == mes if mes else f["mes"] <= limite)]
