import sqlite3

import pytest

from app import banco


def test_banco_recusa_centavo_quebrado(con, ana):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO contas (usuario_id,nome,tipo,dia_a_dia,saldo_inicial,data_inicial) VALUES (?,?,?,?,?,?)",
                    (ana, "X", "corrente", 1, 10.5, "2027-01-01"))


def test_migrar_duas_vezes_nao_muda_nada(tmp_path):
    p = tmp_path / "a.db"
    banco.migrar(p, tmp_path / "copias")
    banco.migrar(p, tmp_path / "copias")
    assert not list((tmp_path / "copias").glob("*"))


def test_copia_antes_de_mudar_versao(tmp_path):
    p, copias, migr = tmp_path / "a.db", tmp_path / "copias", tmp_path / "m"
    migr.mkdir()
    (migr / "001_a.sql").write_text("CREATE TABLE t (x INTEGER) STRICT; INSERT INTO t VALUES (7);")
    banco.migrar(p, copias, migr)
    (migr / "002_b.sql").write_text("DELETE FROM t;")
    banco.migrar(p, copias, migr)
    [copia] = copias.glob("antes-da-versao-2-*.db")
    c = sqlite3.connect(copia)
    assert c.execute("SELECT x FROM t").fetchall() == [(7,)]
    c.close()


def test_migracao_com_erro_nao_deixa_pela_metade(tmp_path):
    p, migr = tmp_path / "a.db", tmp_path / "m"
    migr.mkdir()
    (migr / "001_a.sql").write_text("CREATE TABLE t (x INTEGER) STRICT;")
    banco.migrar(p, tmp_path / "copias", migr)
    (migr / "002_b.sql").write_text("CREATE TABLE u (x INTEGER) STRICT; INSERT INTO nao_existe VALUES (1);")
    with pytest.raises(sqlite3.Error):
        banco.migrar(p, tmp_path / "copias", migr)
    c = sqlite3.connect(p)
    assert c.execute("PRAGMA user_version").fetchone() == (1,)
    assert c.execute("SELECT count(*) FROM sqlite_master WHERE name='u'").fetchone() == (0,)
    c.close()


def test_recusa_banco_de_versao_mais_nova(tmp_path):
    p = tmp_path / "a.db"
    c = sqlite3.connect(p)
    c.execute("PRAGMA user_version=99")
    c.close()
    with pytest.raises(RuntimeError):
        banco.migrar(p, tmp_path / "copias")
