"""Acesso compartilhado: quem mais usa a base, e o que cada pessoa pode fazer."""
import re

from . import datas
from .banco import gravar
from .regras import Recusa

NO_MAXIMO = 10
SO_DONO = re.compile(r"/api/(acessos|conexoes|investimentos)(/|$)")


def pode(u: dict, metodo: str, caminho: str) -> str | None:
    """O motivo da recusa, ou nada. Vale no servidor, antes de olhar o resto do pedido."""
    if u["papel"] == "dono":
        return None
    if SO_DONO.match(caminho) or (metodo == "DELETE" and caminho == "/api/historico"):
        return f"Só {u['dona']} pode fazer isso."
    if u["papel"] == "ve" and metodo not in ("GET", "HEAD") and caminho != "/api/sair" and not caminho.startswith("/api/digital"):  # a digital é da pessoa, não da base
        return "Seu acesso é só para ver."
    return None


def na_tela(con, u: dict) -> dict:
    """Quem entrou. O número muda junto com a base: uma tela aberta na antiga não grava na nova."""
    return dict(id=codigo(u), nome=u["nome"], email=u["email"], papel=u["papel"], dona=u["dona"], compartilhada=_compartilhada(con, u["id"]))


def codigo(u: dict) -> int | str:
    return u["id"] if u["papel"] == "dono" else f"{u['eu']}-{u['id']}"


def _compartilhada(con, base: int) -> bool:
    return bool(con.execute("""SELECT EXISTS (SELECT 1 FROM acessos WHERE base_id = ?) OR EXISTS (SELECT 1 FROM lancamentos WHERE usuario_id = ? AND autor_id <> usuario_id)
        OR EXISTS (SELECT 1 FROM compras WHERE usuario_id = ? AND autor_id <> usuario_id)""", (base, base, base)).fetchone()[0])


def listar(con, base: int) -> list[dict]:
    return [dict(id=a["id"], email=a["email"], nome=a["nome"] or a["email"].split("@")[0], pode=a["pode"], entrou=bool(a["nome"])) for a in con.execute(
        "SELECT a.*, u.nome FROM acessos a LEFT JOIN usuarios u ON u.email = a.email WHERE a.base_id = ? ORDER BY a.id", (base,))]


def convidar(con, dono: dict, email: str, pode: str) -> list[dict]:
    email = email.strip().lower()
    if not re.fullmatch(r"[^\s@,]+@[^\s@,]+\.[^\s@,]+", email):
        raise Recusa("Escreva o Gmail da pessoa.")
    if email == dono["email"].lower():
        raise Recusa("Este é o seu próprio e-mail.", 409)
    with gravar(con):
        ja = con.execute("SELECT base_id FROM acessos WHERE email = ?", (email,)).fetchone()
        if ja:
            raise Recusa("Esta pessoa já tem acesso." if ja["base_id"] == dono["id"] else "Esta pessoa já usa outra base.", 409)
        if con.execute("SELECT count(*) FROM acessos WHERE base_id = ?", (dono["id"],)).fetchone()[0] >= NO_MAXIMO:
            raise Recusa(f"Cada base aceita até {NO_MAXIMO} pessoas.", 409)
        # quem já tem a própria base deixaria de ver os próprios dados
        if con.execute("""SELECT 1 FROM usuarios u WHERE u.email = ? AND (EXISTS (SELECT 1 FROM contas WHERE usuario_id = u.id) OR EXISTS (SELECT 1 FROM acessos WHERE base_id = u.id)
                OR EXISTS (SELECT 1 FROM saldos_mensais WHERE usuario_id = u.id) OR EXISTS (SELECT 1 FROM conexoes WHERE usuario_id = u.id))""", (email,)).fetchone():
            raise Recusa("Esta pessoa já usa o app com a própria base.", 409)
        con.execute("INSERT INTO acessos (base_id, email, pode, desde) VALUES (?,?,?,?)", (dono["id"], email, pode, datas.hoje().isoformat()))
    return listar(con, dono["id"])


def _um(con, base: int, id_: int, sql: str, *valores) -> list[dict]:
    with gravar(con):
        if not con.execute(f"{sql} WHERE id = ? AND base_id = ?", (*valores, id_, base)).rowcount:
            raise Recusa("Acesso não encontrado.", 404)
    return listar(con, base)


def mudar(con, base: int, id_: int, pode: str) -> list[dict]:
    return _um(con, base, id_, "UPDATE acessos SET pode = ?", pode)


def tirar(con, base: int, id_: int) -> list[dict]:
    return _um(con, base, id_, "DELETE FROM acessos")
