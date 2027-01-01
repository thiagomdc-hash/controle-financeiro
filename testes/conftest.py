from datetime import date

import pytest

from app import banco, datas, regras

HOJE = date(2027, 3, 18)


@pytest.fixture
def relogio(monkeypatch):
    atual = {"dia": HOJE}
    monkeypatch.setattr(datas, "hoje", lambda: atual["dia"])
    return atual


@pytest.fixture
def con(tmp_path, relogio):
    caminho = tmp_path / "app.db"
    banco.migrar(caminho, tmp_path / "copias")
    c = banco.conectar(caminho)
    yield c
    c.close()


def novo_usuario(con, email):
    with banco.gravar(con):
        u = con.execute("INSERT INTO usuarios (google_id, email, nome) VALUES (?,?,?)", ("g-" + email, email, email)).lastrowid
        regras.criar_categorias_iniciais(con, u)
    return u


@pytest.fixture
def ana(con):
    return novo_usuario(con, "ana@exemplo.com")


@pytest.fixture
def bia(con):
    return novo_usuario(con, "bia@exemplo.com")


@pytest.fixture(scope="session")
def chrome():
    """Um só para todos os testes de tela."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        yield b
        b.close()
