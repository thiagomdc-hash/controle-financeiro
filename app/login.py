"""Login com Google e sessões."""
import base64
import hashlib
import json
import secrets
import time
from functools import lru_cache
from urllib.parse import urlencode

import httpx
import jwt

from .banco import gravar
from .config import Config
from .regras import criar_categorias_iniciais

DURACAO = 60 * 24 * 3600


class LoginRecusado(Exception):
    """O texto é o código do erro, que a tela traduz."""


def _resumo(codigo: str) -> str:
    return hashlib.sha256(codigo.encode()).hexdigest()


def comecar(config: Config) -> tuple[str, str]:
    """Endereço do Google e o que guardar no navegador até a volta."""
    estado, nonce, verificador = (secrets.token_urlsafe(32) for _ in range(3))
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    endereco = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(dict(
        client_id=config.google_id, redirect_uri=config.url + "/entrar/retorno", response_type="code", scope="openid email profile",
        state=estado, nonce=nonce, code_challenge=desafio, code_challenge_method="S256", prompt="select_account"))
    return endereco, ".".join((estado, nonce, verificador))


def _trocar_codigo(config: Config, codigo: str, verificador: str) -> str:
    r = httpx.post("https://oauth2.googleapis.com/token", timeout=10, data=dict(
        client_id=config.google_id, client_secret=config.google_segredo, code=codigo, code_verifier=verificador,
        grant_type="authorization_code", redirect_uri=config.url + "/entrar/retorno"))
    r.raise_for_status()
    return r.json()["id_token"]


@lru_cache
def _chaves() -> jwt.PyJWKClient:
    return jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=10)


def _chave_do_google(token: str):
    return _chaves().get_signing_key_from_jwt(token).key


def terminar(config: Config, guardado: str, estado: str, codigo: str) -> dict:
    partes = guardado.split(".")
    if len(partes) != 3 or not codigo or not secrets.compare_digest(partes[0].encode(), estado.encode()):
        raise LoginRecusado("tente-de-novo")
    try:
        token = _trocar_codigo(config, codigo, partes[2])
        dados = jwt.decode(token, _chave_do_google(token), algorithms=["RS256"], audience=config.google_id, leeway=10,
                           issuer=["https://accounts.google.com", "accounts.google.com"], options={"require": ["exp", "sub", "aud", "iss"]})
    except (httpx.HTTPError, jwt.PyJWTError, KeyError, json.JSONDecodeError):
        raise LoginRecusado("tente-de-novo")
    if not secrets.compare_digest(str(dados.get("nonce", "")).encode(), partes[1].encode()):
        raise LoginRecusado("tente-de-novo")
    if dados.get("email_verified") is not True:
        raise LoginRecusado("nao-permitido")
    return dados


def abrir_sessao(con, config: Config, google_id: str, email: str, nome: str) -> str:
    email = email.lower()
    if email not in config.emails and not _convite(con, config, email):
        raise LoginRecusado("nao-permitido")
    with gravar(con):
        u = con.execute("SELECT * FROM usuarios WHERE google_id=? OR email=? ORDER BY google_id=? DESC", (google_id, email, google_id)).fetchall()
        if len(u) > 1 or (u and u[0]["google_id"] != google_id):
            raise LoginRecusado("nao-permitido")  # o e-mail já pertence a outra identidade
        if u:
            usuario = u[0]["id"]
            con.execute("UPDATE usuarios SET email=?, nome=? WHERE id=?", (email, nome or email, usuario))
        else:
            usuario = con.execute("INSERT INTO usuarios (google_id,email,nome) VALUES (?,?,?)", (google_id, email, nome or email)).lastrowid
            criar_categorias_iniciais(con, usuario)
        codigo = secrets.token_urlsafe(32)
        con.execute("INSERT INTO sessoes (resumo, usuario_id, expira_em) VALUES (?,?,?)", (_resumo(codigo), usuario, int(time.time()) + DURACAO))
    return codigo


def _convite(con, config: Config, email: str) -> dict | None:
    """A base de outra pessoa que este e-mail usa. Só vale enquanto a dona dela também pode entrar."""
    a = con.execute("SELECT a.base_id, a.pode, u.nome, u.email FROM acessos a JOIN usuarios u ON u.id=a.base_id WHERE a.email=?", (email,)).fetchone()
    return dict(a) if a and a["email"] in config.emails else None


def quem_e(con, config: Config, codigo: str | None) -> dict | None:
    """`id`: a base que a pessoa usa. `eu`: a própria pessoa. `papel`: dono, lanca ou ve."""
    u = codigo and con.execute("SELECT u.id, u.nome, u.email FROM sessoes s JOIN usuarios u ON u.id=s.usuario_id WHERE s.resumo=? AND s.expira_em>?",
                               (_resumo(codigo), int(time.time()))).fetchone()
    if not u:
        return None
    if c := _convite(con, config, u["email"]):
        return dict(id=c["base_id"], eu=u["id"], nome=u["nome"], email=u["email"], papel=c["pode"], dona=c["nome"])
    return dict(id=u["id"], eu=u["id"], nome=u["nome"], email=u["email"], papel="dono", dona=u["nome"]) if u["email"] in config.emails else None


def fechar_sessao(con, codigo: str) -> None:
    con.execute("DELETE FROM sessoes WHERE resumo=?", (_resumo(codigo),))


def limpar_vencidas(con) -> None:
    con.execute("DELETE FROM sessoes WHERE expira_em<=?", (int(time.time()),))
