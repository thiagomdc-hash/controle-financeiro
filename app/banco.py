"""Conexão, transação e mudança de versão do banco."""
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

MIGRACOES = Path(__file__).parent / "migracoes"


def normalizar(texto: str | None) -> str:
    """Sem acento, sem diferença de maiúscula, para busca e comparação."""
    decomposto = unicodedata.normalize("NFD", (texto or "").strip().casefold())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def conectar(caminho: Path) -> sqlite3.Connection:
    con = sqlite3.connect(caminho, timeout=10, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.create_function("normalizar", 1, normalizar, deterministic=True)
    quem_lanca(con, None)
    return con


def quem_lanca(con: sqlite3.Connection, pessoa: int | None) -> None:
    """Quem está usando esta conexão. Vai junto em cada lançamento novo."""
    con.create_function("autor", 0, lambda: pessoa)


@contextmanager
def gravar(con: sqlite3.Connection):
    """Tudo ou nada. Chamada dentro de outra, vale a de fora."""
    if con.in_transaction:
        yield con
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


def copiar(origem: Path, destino: Path) -> None:
    """Cópia íntegra mesmo com o app em uso. Só aparece no destino quando está pronta."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    parcial.unlink(missing_ok=True)
    de, para = sqlite3.connect(origem), sqlite3.connect(parcial)
    try:
        de.backup(para)
        para.execute("PRAGMA journal_mode=DELETE")
        if para.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("A cópia do banco saiu com defeito")
    except BaseException:
        de.close()
        para.close()
        parcial.unlink(missing_ok=True)
        raise
    de.close()
    para.close()
    parcial.replace(destino)


def migrar(caminho: Path, pasta_copias: Path, pasta: Path = MIGRACOES) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    versoes = {int(p.name[:3]): p for p in sorted(pasta.glob("*.sql"))}
    con = conectar(caminho)
    try:
        atual = existia = con.execute("PRAGMA user_version").fetchone()[0]
        if atual > max(versoes):
            raise RuntimeError(f"O banco é da versão {atual}, mais nova que este app. Use a versão mais recente do app.")
        for versao in (v for v in sorted(versoes) if v > atual):
            if existia:  # banco novo não tem o que copiar
                copiar(caminho, pasta_copias / f"antes-da-versao-{versao}-{datetime.now():%Y%m%d-%H%M%S}.db")
            sql = versoes[versao].read_text(encoding="utf-8")
            try:
                con.executescript(f"BEGIN IMMEDIATE;\n{sql}\nPRAGMA user_version={versao};\nCOMMIT;")
            except sqlite3.Error:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise
            atual = versao
    finally:
        con.close()
