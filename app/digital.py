"""Digital para entrar: o celular confirma quem é, e o servidor só responde depois disso. Regras em docs/plano-digital.md."""
import base64
import binascii
import hashlib
import json
import secrets
import time
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import load_der_public_key

from . import datas
from .banco import gravar
from .login import _resumo
from .regras import Recusa

ESPERAS = (0, 2, 10)  # minutos fora do app antes de pedir de novo
FOLGA = 90  # com o app aberto, a tela dá sinal a cada 30 segundos
DESAFIO = 300
LIVRES = ("/api/digital/desafio", "/api/digital/abrir", "/api/digital/saiu")  # o que responde com o app trancado
PRESENTE, CONFERIDA, COM_CREDENCIAL = 1, 4, 64  # marcas que o aparelho assina


def _agora() -> int:
    return int(time.time())


def _sessao(con, codigo: str):
    return con.execute("SELECT s.*, d.espera FROM sessoes s LEFT JOIN digitais d ON d.id = s.digital_id WHERE s.resumo = ?", (_resumo(codigo),)).fetchone()


def trancada(con, codigo: str, abrindo: bool = False) -> bool:
    """Passou do tempo fora do app? Se não passou, anota que a pessoa continua nele."""
    s, agora = _sessao(con, codigo), _agora()
    if not s or not s["digital_id"]:
        return False
    espera = s["espera"] * 60
    if abrindo and not espera:  # "sempre que eu abrir" não depende do aviso de saída, que pode não chegar
        con.execute("UPDATE sessoes SET saiu_em = ? WHERE resumo = ?", (agora, s["resumo"]))
        return True
    if s["visto_em"] is None or agora - s["visto_em"] > espera + FOLGA or (s["saiu_em"] is not None and agora - s["saiu_em"] >= espera):
        return True
    if s["saiu_em"] is not None or agora - s["visto_em"] >= 10:
        con.execute("UPDATE sessoes SET visto_em = ?, saiu_em = NULL WHERE resumo = ?", (agora, s["resumo"]))
    return False


def saiu(con, codigo: str) -> None:
    con.execute("UPDATE sessoes SET saiu_em = ? WHERE resumo = ? AND saiu_em IS NULL", (_agora(), _resumo(codigo)))


def na_tela(con, pessoa: int, codigo: str) -> dict:
    s = _sessao(con, codigo)
    return dict(ligada=bool(s["digital_id"]), espera=s["espera"], aparelhos=[dict(id=d["id"], desde=d["desde"], este=d["id"] == s["digital_id"])
                for d in con.execute("SELECT id, desde FROM digitais WHERE usuario_id = ? ORDER BY id", (pessoa,))])


# ---------- o que o celular assina ----------

class _Errada(Exception):
    pass


def _bytes(texto: str) -> bytes:
    return base64.b64decode(texto + "=" * (-len(texto) % 4), altchars=b"-_", validate=True)


def novo_desafio(con, codigo: str) -> dict:
    """Um número que só vale uma vez. A resposta do celular precisa ser para ele."""
    desafio = secrets.token_urlsafe(32)
    con.execute("UPDATE sessoes SET desafio = ?, desafio_ate = ? WHERE resumo = ?", (desafio, _agora() + DESAFIO, _resumo(codigo)))
    d = con.execute("SELECT d.credencial FROM digitais d JOIN sessoes s ON s.digital_id = d.id WHERE s.resumo = ?", (_resumo(codigo),)).fetchone()
    return dict(desafio=desafio, credencial=d and d["credencial"])


def _conferir(con, url: str, codigo: str, d: dict, tipo: str) -> tuple[bytes, bytes]:
    """O desafio é o nosso, o endereço é o do app e o aparelho conferiu a digital, o rosto ou a senha."""
    s = _sessao(con, codigo)
    con.execute("UPDATE sessoes SET desafio = NULL WHERE resumo = ?", (s["resumo"],))
    dados, cliente = _bytes(d["dados"]), _bytes(d["cliente"])
    c = json.loads(cliente)
    if not s["desafio"] or s["desafio_ate"] < _agora() or c["type"] != tipo or c["origin"] != url or not secrets.compare_digest(str(c["challenge"]).encode(), s["desafio"].encode()):
        raise _Errada
    if len(dados) < 37 or dados[:32] != hashlib.sha256(urlsplit(url).hostname.encode()).digest() or dados[32] & (PRESENTE | CONFERIDA) != PRESENTE | CONFERIDA:
        raise _Errada
    return dados, cliente


def _chave(texto: str, algoritmo: int):
    chave = load_der_public_key(_bytes(texto))
    if not (algoritmo == -7 and isinstance(chave, ec.EllipticCurvePublicKey) or algoritmo == -257 and isinstance(chave, rsa.RSAPublicKey)):
        raise _Errada
    return chave


ERROS = (_Errada, InvalidSignature, binascii.Error, ValueError, KeyError, TypeError, AttributeError)


def ligar(con, url: str, pessoa: int, codigo: str, d: dict) -> str:
    """Guarda a chave pública deste celular. Devolve o código que o navegador guarda para reconhecer o aparelho depois."""
    if _sessao(con, codigo)["digital_id"]:
        raise Recusa("A digital já está ligada neste celular.", 409)
    try:
        dados, _ = _conferir(con, url, codigo, d, "webauthn.create")
        _chave(d["chave"], d["algoritmo"])
        tamanho = int.from_bytes(dados[53:55], "big")
        if not dados[32] & COM_CREDENCIAL or not tamanho or dados[55:55 + tamanho] != _bytes(d["credencial"]):
            raise _Errada
    except ERROS:
        raise Recusa("O celular não confirmou a digital. Tente de novo.", 403)
    aparelho = secrets.token_urlsafe(32)
    with gravar(con):
        if con.execute("SELECT 1 FROM digitais WHERE credencial = ?", (d["credencial"],)).fetchone():
            raise Recusa("O celular não confirmou a digital. Tente de novo.", 403)
        id_ = con.execute("INSERT INTO digitais (usuario_id, credencial, chave, algoritmo, contador, aparelho, desde) VALUES (?,?,?,?,?,?,?)",
                          (pessoa, d["credencial"], d["chave"], d["algoritmo"], int.from_bytes(dados[33:37], "big"), _resumo(aparelho), datas.hoje().isoformat())).lastrowid
        con.execute("UPDATE sessoes SET digital_id = ?, visto_em = ?, saiu_em = NULL, confirmada_em = ? WHERE resumo = ?", (id_, _agora(), _agora(), _resumo(codigo)))
    return aparelho


def abrir(con, url: str, codigo: str, d: dict) -> None:
    s = _sessao(con, codigo)
    dona = con.execute("SELECT * FROM digitais WHERE id = ?", (s["digital_id"],)).fetchone()
    try:
        dados, cliente = _conferir(con, url, codigo, d, "webauthn.get")
        contador = int.from_bytes(dados[33:37], "big")
        if not dona or d["credencial"] != dona["credencial"] or (contador or dona["contador"]) and contador <= dona["contador"]:
            raise _Errada
        chave, assinado = _chave(dona["chave"], dona["algoritmo"]), dados + hashlib.sha256(cliente).digest()
        if dona["algoritmo"] == -7:
            chave.verify(_bytes(d["assinatura"]), assinado, ec.ECDSA(SHA256()))
        else:
            chave.verify(_bytes(d["assinatura"]), assinado, padding.PKCS1v15(), SHA256())
    except ERROS:
        raise Recusa("A digital não foi confirmada. Tente de novo.", 403)
    with gravar(con):
        con.execute("UPDATE digitais SET contador = ? WHERE id = ?", (contador, dona["id"]))
        con.execute("UPDATE sessoes SET visto_em = ?, saiu_em = NULL, confirmada_em = ? WHERE resumo = ?", (_agora(), _agora(), s["resumo"]))


def mudar_espera(con, codigo: str, espera: int) -> None:
    con.execute("UPDATE digitais SET espera = ? WHERE id = ?", (espera, _sessao(con, codigo)["digital_id"]))


def desligar(con, pessoa: int, codigo: str, id_: int) -> None:
    """No próprio celular, pede a digital na hora. Em outro aparelho da mesma pessoa, não: é a saída para quem não consegue mais usá-la."""
    s = _sessao(con, codigo)
    if not con.execute("SELECT 1 FROM digitais WHERE id = ? AND usuario_id = ?", (id_, pessoa)).fetchone():
        raise Recusa("Aparelho não encontrado.", 404)
    if s["digital_id"] == id_ and _agora() - (s["confirmada_em"] or 0) > 60:
        raise Recusa("Confirme a digital para desligar.", 403)
    con.execute("DELETE FROM digitais WHERE id = ?", (id_,))


def reconhecer(con, codigo: str, aparelho: str | None) -> None:
    """Quem entra de novo com o Google no mesmo celular continua com a digital ligada, e trancado até confirmar."""
    if aparelho:
        con.execute("UPDATE sessoes SET digital_id = (SELECT id FROM digitais d WHERE d.aparelho = ? AND d.usuario_id = sessoes.usuario_id) WHERE resumo = ?", (_resumo(aparelho), _resumo(codigo)))
