"""Assinaturas no cartão: a cobrança entra sozinha em cada fatura. Regras em docs/plano-cartao.md."""
import re

from . import cartoes, datas, regras
from .banco import gravar
from .regras import Recusa

FATURAS = 3  # quantas faturas depois deste mês já mostram a cobrança


def _mes(texto: str) -> str:
    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", texto):
        raise Recusa("Escolha um mês válido.")
    return texto


def _uma(con, usuario: int, id_: int):
    s = con.execute("SELECT * FROM assinaturas WHERE usuario_id = ? AND id = ?", (usuario, id_)).fetchone()
    if not s:
        raise Recusa("Assinatura não encontrada.", 404)
    return s


def _meses(s, depois_de: str = ""):
    """Os meses de cobrança, em ordem e sem fim. Quem chama decide onde parar."""
    mes, passo = s["inicio"][:7], 12 if s["repete"] == "ano" else 1
    while True:
        if mes > depois_de:
            yield mes
        mes = cartoes._somar(mes, passo)


def _dia(s, mes: str) -> str:
    return cartoes.vencimento(mes, int(s["inicio"][8:]))


def _gerar(con, s) -> None:
    """Cria as cobranças que faltam até as próximas faturas. A que foi excluída não volta."""
    c = con.execute("SELECT * FROM cartoes WHERE id = ?", (s["cartao_id"],)).fetchone()
    limite, ate = cartoes._somar(datas.hoje().isoformat()[:7], FATURAS), s["gerada_ate"]
    for mes in _meses(s, ate):
        data = _dia(s, mes)
        if c["arquivado_em"] or (s["fim"] and mes > s["fim"]) or cartoes.fatura_da_compra(c["vence"], c["melhor"], data) > limite:
            break
        nova = con.execute("INSERT OR IGNORE INTO compras (usuario_id, cartao_id, valor, vezes, data, descricao, categoria_id, lancado_em, autor_id, assinatura_id, cobranca) VALUES (?,?,?,1,?,?,?,?,?,?,?)",
                           (s["usuario_id"], c["id"], s["valor"], data, s["descricao"], s["categoria_id"], s["lancado_em"], s["autor_id"], s["id"], mes))
        if nova.rowcount:
            cartoes._gravar_parcelas(con, c, nova.lastrowid, s["valor"], 1, data)
        ate = mes
    con.execute("UPDATE assinaturas SET gerada_ate = ? WHERE id = ?", (ate, s["id"]))


def completar(con) -> None:
    """De tempos em tempos, para todas as pessoas: o mês virou, e mais uma fatura passa a mostrar as cobranças."""
    with gravar(con):
        for s in con.execute("SELECT * FROM assinaturas WHERE fim IS NULL OR fim > gerada_ate").fetchall():
            _gerar(con, s)


def _proxima(con, s, c) -> dict | None:
    hoje = datas.hoje().isoformat()
    x = con.execute("""SELECT x.id AS compra_id, x.data, x.cobranca AS mes, x.valor, p.fatura FROM compras x JOIN parcelas p ON p.compra_id = x.id
        WHERE x.assinatura_id = ? AND x.excluido_em IS NULL AND x.data >= ? ORDER BY x.data LIMIT 1""", (s["id"], hoje)).fetchone()
    if x:
        return dict(data=x["data"], mes=x["mes"], valor=x["valor"], vence=cartoes.vencimento(x["fatura"], c["vence"]), compra_id=x["compra_id"])
    mes = next(m for m in _meses(s, s["gerada_ate"]) if _dia(s, m) >= hoje)
    if s["fim"] and mes > s["fim"]:
        return None
    data = _dia(s, mes)
    return dict(data=data, mes=mes, valor=s["valor"], vence=cartoes.vencimento(cartoes.fatura_da_compra(c["vence"], c["melhor"], data), c["vence"]), compra_id=None)


def listar(con, usuario: int) -> list[dict]:
    """A que cobra antes vem primeiro. `proxima` vazia: encerrada."""
    lista = []
    for s in con.execute("SELECT * FROM assinaturas WHERE usuario_id = ? ORDER BY id", (usuario,)).fetchall():
        c = con.execute("SELECT * FROM cartoes WHERE id = ?", (s["cartao_id"],)).fetchone()
        ultima = con.execute("SELECT max(data) FROM compras WHERE assinatura_id = ? AND excluido_em IS NULL AND data <= ?", (s["id"], datas.hoje().isoformat())).fetchone()[0]
        lista.append({k: s[k] for k in ("id", "cartao_id", "valor", "descricao", "categoria_id", "inicio", "repete", "fim")} | dict(cartao=c["nome"], proxima=_proxima(con, s, c), ultima=ultima))
    return sorted(lista, key=lambda s: (s["proxima"] is None, (s["proxima"] or s)["data" if s["proxima"] else "inicio"], s["id"]))


def _por_id(con, usuario: int, id_: int) -> dict:
    return next(s for s in listar(con, usuario) if s["id"] == id_)


def criar(con, usuario: int, d: dict) -> dict:
    with gravar(con):
        ja = d.get("pedido") and con.execute("SELECT id FROM assinaturas WHERE usuario_id = ? AND pedido = ?", (usuario, d["pedido"])).fetchone()
        if ja:
            return _por_id(con, usuario, ja["id"])
        c, valor, inicio, fim = cartoes._cartao(con, usuario, d["cartao_id"]), regras._centavos(d["valor"], 1), regras._data(d["data"]), d["fim"] and _mes(d["fim"])
        if cartoes.vencimento(cartoes.fatura_da_compra(c["vence"], c["melhor"], inicio), c["vence"]) < datas.hoje().isoformat():
            raise Recusa("A fatura dessa cobrança já venceu. Use a data da próxima cobrança.")
        if fim and fim < inicio[:7]:
            raise Recusa("O último mês precisa ser depois da primeira cobrança.")
        regras._validar_categoria_do(con, usuario, "gasto", d["categoria_id"], None)
        id_ = con.execute("INSERT INTO assinaturas (usuario_id, cartao_id, valor, descricao, categoria_id, inicio, repete, fim, pedido, lancado_em, autor_id) VALUES (?,?,?,?,?,?,?,?,?,?,autor())",
                          (usuario, c["id"], valor, regras._descricao(d["descricao"]), d["categoria_id"], inicio, d["repete"], fim, d.get("pedido"), datas.hoje().isoformat())).lastrowid
        _gerar(con, _uma(con, usuario, id_))
    return _por_id(con, usuario, id_)


def _cobrancas(con, usuario: int, s, filtro: str, *valores) -> list:
    """As que vão mudar ou sair. Nenhuma pode estar em fatura paga."""
    linhas = con.execute(f"SELECT * FROM compras WHERE assinatura_id = ? AND excluido_em IS NULL AND {filtro} ORDER BY cobranca", (s["id"], *valores)).fetchall()
    for x in linhas:
        cartoes._livre(con, usuario, x)
    return linhas


def editar(con, usuario: int, id_: int, d: dict) -> dict:
    """Nome e categoria valem para todas. Sem `valor`, nenhum valor muda. O valor novo vale só para a cobrança escolhida ou dela em diante."""
    with gravar(con):
        s, mes, valor, fim = _uma(con, usuario, id_), _mes(d["cobranca"]), None if d["valor"] is None else regras._centavos(d["valor"], 1), d["fim"] and _mes(d["fim"])
        regras._validar_categoria_do(con, usuario, "gasto", d["categoria_id"], s["categoria_id"])
        x = con.execute("SELECT valor FROM compras WHERE assinatura_id = ? AND cobranca = ? AND excluido_em IS NULL", (id_, mes)).fetchone()
        if valor is not None and valor != (x or s)["valor"]:
            if d["vale"] == "uma" and not x:
                raise Recusa("Esta cobrança ainda não está em nenhuma fatura. Mude o valor desta e das próximas.")
            for c in _cobrancas(con, usuario, s, "cobranca = ?" if d["vale"] == "uma" else "cobranca >= ?", mes):
                con.execute("UPDATE compras SET valor = ? WHERE id = ?", (valor, c["id"]))
                con.execute("UPDATE parcelas SET valor = ? WHERE compra_id = ?", (valor, c["id"]))
            if d["vale"] == "todas":
                con.execute("UPDATE assinaturas SET valor = ? WHERE id = ?", (valor, id_))
        quem = (regras._descricao(d["descricao"]), d["categoria_id"], id_)
        con.execute("UPDATE assinaturas SET descricao = ?, categoria_id = ? WHERE id = ?", quem)
        con.execute("UPDATE compras SET descricao = ?, categoria_id = ? WHERE assinatura_id = ?", quem)
        if fim != s["fim"]:
            if fim and fim < s["inicio"][:7]:
                raise Recusa("O último mês precisa ser depois da primeira cobrança.")
            _mudar_fim(con, usuario, _uma(con, usuario, id_), fim)
    return _por_id(con, usuario, id_)


def _mudar_fim(con, usuario: int, s, fim: str | None) -> None:
    """Acabar antes tira as cobranças que sobram. Acabar depois traz de volta as que tinham saído e cria as que faltam."""
    antes, ate = s["fim"], s["gerada_ate"]
    if fim and (not antes or fim < antes):
        for x in _cobrancas(con, usuario, s, "cobranca > ?", fim):
            con.execute("UPDATE compras SET excluido_em = ? WHERE id = ?", (datas.hoje().isoformat(), x["id"]))
    elif antes:
        con.execute("UPDATE compras SET excluido_em = NULL WHERE assinatura_id = ? AND cobranca > ? AND (? IS NULL OR cobranca <= ?)", (s["id"], antes, fim, fim))
        ate = min(ate, antes)
    con.execute("UPDATE assinaturas SET fim = ?, gerada_ate = ? WHERE id = ?", (fim, ate, s["id"]))
    _gerar(con, _uma(con, usuario, s["id"]))


def encerrar(con, usuario: int, id_: int, mes: str) -> dict:
    """A cobrança desse mês e as próximas saem. As anteriores ficam."""
    with gravar(con):
        s, fim = _uma(con, usuario, id_), cartoes._somar(_mes(mes), -1)
        if not s["fim"] or fim < s["fim"]:
            _mudar_fim(con, usuario, s, fim)
    return _por_id(con, usuario, id_)


def reabrir(con, usuario: int, id_: int, fim: str | None) -> dict:
    """Desfaz o encerramento, com o fim que a assinatura tinha."""
    with gravar(con):
        cartoes._cartao(con, usuario, _uma(con, usuario, id_)["cartao_id"])
        _mudar_fim(con, usuario, _uma(con, usuario, id_), fim and _mes(fim))
    return _por_id(con, usuario, id_)


def excluir(con, usuario: int, id_: int) -> None:
    """Desfaz a inclusão: a assinatura sai com todas as cobranças."""
    with gravar(con):
        _cobrancas(con, usuario, _uma(con, usuario, id_), "1")
        con.execute("DELETE FROM compras WHERE assinatura_id = ?", (id_,))
        con.execute("DELETE FROM assinaturas WHERE id = ?", (id_,))


def vivas(con, usuario: int, cartao: int) -> int:
    return sum(1 for s in listar(con, usuario) if s["cartao_id"] == cartao and s["proxima"])


def refazer_faturas(con, usuario: int, cartao) -> None:
    """Os dias do cartão mudaram: as cobranças que ainda vão acontecer seguem os dias novos. As de fatura paga ficam."""
    pagas = {f["mes"] for f in cartoes._faturas(con, usuario, cartao) if f["pago"] > 0}
    for x in con.execute("SELECT x.id, x.data, x.valor, p.fatura FROM compras x JOIN parcelas p ON p.compra_id = x.id WHERE x.usuario_id = ? AND x.cartao_id = ? AND x.assinatura_id IS NOT NULL AND x.data > ?",
                         (usuario, cartao["id"], datas.hoje().isoformat())).fetchall():
        if not {x["fatura"], cartoes.fatura_da_compra(cartao["vence"], cartao["melhor"], x["data"])} & pagas:
            cartoes._gravar_parcelas(con, cartao, x["id"], x["valor"], 1, x["data"])
    for s in con.execute("SELECT * FROM assinaturas WHERE usuario_id = ? AND cartao_id = ? AND (fim IS NULL OR fim > gerada_ate)", (usuario, cartao["id"])).fetchall():
        _gerar(con, s)
