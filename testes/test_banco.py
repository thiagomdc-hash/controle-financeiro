import shutil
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


def test_historico_gravado_passa_do_fechamento_para_a_abertura(tmp_path):
    """O fim de dezembro é a abertura de janeiro: o mês anda um, o valor e a origem não mudam."""
    p, antiga = tmp_path / "a.db", tmp_path / "m"
    antiga.mkdir()
    for arquivo in sorted(banco.MIGRACOES.glob("00[123]_*.sql")):
        shutil.copy(arquivo, antiga)
    banco.migrar(p, tmp_path / "copias", antiga)
    c = banco.conectar(p)
    c.execute("INSERT INTO usuarios (google_id, email, nome) VALUES ('a','a','a'), ('b','b','b')")
    c.executemany("INSERT INTO saldos_mensais VALUES (?,?,'corrente',?,?,?)", [
        (1, "Azul", "2026-11", 100, "planilha"), (1, "Azul", "2026-12", 200, "manual"), (1, "Azul", "2027-01", 300, "estimado"), (2, "Azul", "2026-12", 900, "manual")])
    c.close()
    banco.migrar(p, tmp_path / "copias")
    banco.migrar(p, tmp_path / "copias")  # ligar de novo não anda outro mês
    c = banco.conectar(p)
    assert [tuple(l) for l in c.execute("SELECT usuario_id, mes, saldo, origem FROM saldos_mensais ORDER BY 1, 2")] == [
        (1, "2026-12", 100, "planilha"), (1, "2027-01", 200, "manual"), (1, "2027-02", 300, "estimado"), (2, "2027-01", 900, "manual")]
    c.close()
