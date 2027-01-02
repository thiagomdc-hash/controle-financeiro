"""Digital para entrar: um celular de mentira assina como o de verdade, e o servidor só abre com a assinatura certa."""
import base64
import hashlib
import json
import secrets

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app import digital
from testes.test_api import URL, ana, app, bia, config, entrar, nova_conta  # noqa: F401

b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()


@pytest.fixture
def agora(monkeypatch):
    t = dict(t=1_900_000_000)
    monkeypatch.setattr(digital, "_agora", lambda: t["t"])
    return t


class Celular:
    """O que o sensor do aparelho faz: guarda a chave e assina o desafio."""
    def __init__(self, dominio="dinheiro.exemplo.com", origem=URL, marcas=0x45):
        self.chave, self.id, self.dominio, self.origem, self.marcas, self.conta = ec.generate_private_key(ec.SECP256R1()), secrets.token_bytes(20), dominio, origem, marcas, 0

    def _cliente(self, tipo, desafio):
        return json.dumps(dict(type=tipo, challenge=desafio, origin=self.origem)).encode()

    def _dados(self, marcas):
        return hashlib.sha256(self.dominio.encode()).digest() + bytes([marcas]) + self.conta.to_bytes(4, "big")

    def cadastro(self, desafio):
        publica = self.chave.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        dados = self._dados(self.marcas) + bytes(16) + len(self.id).to_bytes(2, "big") + self.id + b"chave"
        return dict(credencial=b64(self.id), chave=b64(publica), algoritmo=-7, dados=b64(dados), cliente=b64(self._cliente("webauthn.create", desafio)))

    def confirmar(self, desafio, marcas=None):
        self.conta += 1
        dados, cliente = self._dados(marcas or self.marcas & 0x3F), self._cliente("webauthn.get", desafio)
        return dict(credencial=b64(self.id), dados=b64(dados), cliente=b64(cliente), assinatura=b64(self.chave.sign(dados + hashlib.sha256(cliente).digest(), ec.ECDSA(hashes.SHA256()))))


desafio = lambda c: c.post("/api/digital/desafio").json()["desafio"]
tentar = lambda c, cel, **m: c.post("/api/digital/abrir", json=cel.confirmar(desafio(c)) | m).status_code
inicio = lambda c: c.get("/api/inicio").status_code


def ligar(c, cel=None):
    cel = cel or Celular()
    r = c.post("/api/digital", json=cel.cadastro(desafio(c)))
    assert r.status_code == 200, r.text
    return cel


def test_liga_tranca_depois_do_tempo_e_abre_com_a_digital(ana, agora):
    cel = ligar(ana)
    d = ana.get("/api/inicio").json()["digital"]
    assert (d["ligada"], d["espera"], len(d["aparelhos"])) == (True, 2, 1)
    ana.post("/api/digital/saiu")
    agora["t"] += 100
    assert inicio(ana) == 200  # voltou antes de 2 minutos
    ana.post("/api/digital/saiu")
    agora["t"] += 120
    assert inicio(ana) == 423
    assert ana.get("/api/exportar").status_code == 423 and ana.post("/api/sair").status_code == 423
    agora["t"] += 5
    assert inicio(ana) == 423  # tentar não abre
    assert tentar(ana, cel) == 200 and inicio(ana) == 200


def test_sem_aviso_de_saida_tambem_tranca(ana, agora):
    """O aparelho fechou o app sem avisar: vale a última vez em que ele falou com o servidor."""
    ligar(ana)
    for _ in range(5):
        agora["t"] += 150
        assert inicio(ana) == 200
    agora["t"] += 2 * 60 + 91
    assert inicio(ana) == 423


def test_sempre_que_abrir(ana, agora):
    cel = ligar(ana)
    assert ana.put("/api/digital", json=dict(espera=0)).status_code == 200
    assert inicio(ana) == 200
    ana.post("/api/digital/saiu")
    assert inicio(ana) == 423
    assert tentar(ana, cel) == 200 and inicio(ana) == 200
    assert ana.put("/api/digital", json=dict(espera=7)).status_code == 422


def test_sempre_que_abrir_nao_depende_do_aviso_de_saida(ana, agora):
    """App fechado à força ou sem sinal: o aviso não chega, e a abertura tranca assim mesmo."""
    abrindo = lambda: ana.get("/api/inicio?abrindo=1").status_code
    cel = ligar(ana)
    assert abrindo() == 200  # com espera de 2 minutos, abrir logo em seguida não pede
    ana.put("/api/digital", json=dict(espera=0))
    assert abrindo() == 423
    assert inicio(ana) == 423 and ana.get("/api/exportar").status_code == 423  # e continua trancado
    assert tentar(ana, cel) == 200 and inicio(ana) == 200


def test_so_a_digital_certa_abre(ana, agora):
    cel = ligar(ana)
    ana.post("/api/digital/saiu")
    agora["t"] += 999
    outro = Celular()
    outro.id = cel.id
    assert tentar(ana, outro) == 403  # assinatura de outra chave
    assert tentar(ana, Celular()) == 403
    for muda in (dict(dominio="outro.com"), dict(origem="https://outro.com")):
        falso = Celular(**muda)
        falso.chave, falso.id, falso.conta = cel.chave, cel.id, 50
        assert tentar(ana, falso) == 403, muda
    assert ana.post("/api/digital/abrir", json=cel.confirmar(desafio(ana), marcas=0x01)).status_code == 403  # tocou, mas sem digital nem senha
    velho = desafio(ana)
    agora["t"] += 301
    assert ana.post("/api/digital/abrir", json=cel.confirmar(velho)).status_code == 403
    for lixo in (dict(dados="%%%"), dict(cliente=b64(b"[]")), dict(cliente=b64(b"x")), dict(assinatura=""), dict(dados=b64(b"x"))):
        assert tentar(ana, cel, **lixo) in (403, 422), lixo
    assert inicio(ana) == 423
    certo = cel.confirmar(desafio(ana))
    assert ana.post("/api/digital/abrir", json=certo).status_code == 200
    assert ana.post("/api/digital/abrir", json=certo).status_code == 403  # o mesmo desafio não vale duas vezes


def test_cadastro_errado_nao_liga(ana, agora):
    for cel in (Celular(marcas=0x41), Celular(dominio="outro.com"), Celular(origem="https://outro.com")):
        assert ana.post("/api/digital", json=cel.cadastro(desafio(ana))).status_code == 403
    assert ana.post("/api/digital", json=Celular().cadastro("inventado")).status_code == 403
    assert ana.post("/api/digital", json=Celular().cadastro(desafio(ana)) | dict(chave=b64(b"x"))).status_code == 403
    assert ana.get("/api/inicio").json()["digital"]["ligada"] is False


def test_entrar_de_novo_com_o_google_continua_pedindo(app, ana, agora, monkeypatch):
    """Quem pega o celular desbloqueado tem a conta Google à mão: por ela não se pula a digital."""
    cel = ligar(ana)
    de_novo = entrar(app, monkeypatch)
    assert inicio(de_novo) == 200  # outro aparelho, sem digital
    import testes.test_api as t
    from urllib.parse import parse_qs, urlparse
    nonce = parse_qs(urlparse(ana.get("/entrar").headers["location"]).query)
    monkeypatch.setattr(t.login, "_trocar_codigo", lambda *_: t.token(nonce["nonce"][0]))
    ana.cookies.delete("__Host-sessao")
    ana.get("/entrar/retorno", params=dict(code="x", state=nonce["state"][0]))
    assert inicio(ana) == 423
    assert tentar(ana, cel) == 200 and inicio(ana) == 200


def test_desligar(app, ana, agora, monkeypatch):
    cel = ligar(ana)
    id_ = ana.get("/api/inicio").json()["digital"]["aparelhos"][0]["id"]
    agora["t"] += 130
    assert inicio(ana) == 200
    assert ana.delete(f"/api/digital/{id_}").status_code == 403  # no próprio celular, pede a digital na hora
    assert tentar(ana, cel) == 200
    assert ana.delete(f"/api/digital/{id_}").status_code == 200
    agora["t"] += 9999
    assert inicio(ana) == 200
    # por outro aparelho da mesma pessoa: é a saída para quem não consegue mais usar a digital
    ligar(ana)
    computador = entrar(app, monkeypatch)
    d = computador.get("/api/inicio").json()["digital"]
    assert (d["ligada"], [a["este"] for a in d["aparelhos"]]) == (False, [False])
    agora["t"] += 9999
    assert inicio(ana) == 423
    assert computador.delete(f"/api/digital/{d['aparelhos'][0]['id']}").status_code == 200
    assert inicio(ana) == 200


def test_cada_pessoa_com_a_sua(ana, bia, agora):
    cel = ligar(ana)
    id_ = ana.get("/api/inicio").json()["digital"]["aparelhos"][0]["id"]
    assert bia.get("/api/inicio").json()["digital"]["aparelhos"] == []
    assert bia.delete(f"/api/digital/{id_}").status_code == 404
    ligar(bia)
    bia.post("/api/digital/saiu")
    agora["t"] += 200
    assert inicio(bia) == 423 and tentar(bia, cel) == 403


def test_quem_so_ve_tambem_usa(app, ana, agora, monkeypatch):
    assert ana.post("/api/acessos", json=dict(email="caio@exemplo.com", pode="ve")).status_code == 200
    caio = entrar(app, monkeypatch, sub="3", email="caio@exemplo.com", name="Caio")
    cel = ligar(caio)
    assert ana.get("/api/inicio").json()["digital"]["aparelhos"] == []
    caio.post("/api/digital/saiu")
    agora["t"] += 200
    assert inicio(caio) == 423 and tentar(caio, cel) == 200 and inicio(caio) == 200
