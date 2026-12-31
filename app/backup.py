"""Cópias do banco. Uso: python -m app.backup [criar | listar | restaurar ARQUIVO]"""
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import datas
from .banco import copiar

DIARIAS = 30


class CopiaInvalida(Exception):
    pass


def diaria(banco: Path, pasta: Path) -> bool:
    destino = pasta / f"diaria-{datas.hoje().isoformat()}.db"
    if destino.exists():
        return False
    copiar(banco, destino)
    return True


def limpar(pasta: Path) -> None:
    for velha in sorted(pasta.glob("diaria-*.db"))[:-DIARIAS]:
        velha.unlink()


def ultima(pasta: Path) -> Path | None:
    return max(pasta.glob("diaria-*.db"), default=None)


def conferir(arquivo: Path) -> None:
    if not arquivo.is_file():
        raise CopiaInvalida(f"Arquivo não encontrado: {arquivo}")
    try:
        with closing(sqlite3.connect(arquivo)) as c:
            integro = c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            versao = c.execute("PRAGMA user_version").fetchone()[0]
            c.execute("SELECT count(*) FROM usuarios, contas, lancamentos LIMIT 1").fetchone()
    except sqlite3.Error as e:
        raise CopiaInvalida(f"Este arquivo não é uma cópia do app: {e}")
    if not integro or versao < 1:
        raise CopiaInvalida("A cópia está com defeito.")


def restaurar(banco: Path, arquivo: Path, pasta: Path) -> Path | None:
    """Troca o banco pela cópia. Antes, guarda o estado atual e devolve onde ficou."""
    conferir(arquivo)
    seguranca = None
    if banco.exists():
        seguranca = pasta / f"antes-de-restaurar-{datetime.now():%Y%m%d-%H%M%S}.db"
        copiar(banco, seguranca)
    banco.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(arquivo)) as de, closing(sqlite3.connect(banco, timeout=10)) as para:
        de.backup(para)
    conferir(banco)
    return seguranca


def principal(args: list[str]) -> int:
    dados = Path(os.environ.get("DADOS") or "dados")
    banco, pasta = dados / "app.db", dados / "copias"
    if args == ["criar"]:
        destino = pasta / f"manual-{datetime.now():%Y%m%d-%H%M%S}.db"
        copiar(banco, destino)
        print("Cópia criada:", destino.name)
    elif args == ["listar"]:
        for p in sorted(pasta.glob("*.db")):
            print(p.name)
    elif len(args) == 2 and args[0] == "restaurar":
        try:
            antes = restaurar(banco, pasta / args[1], pasta)
        except CopiaInvalida as e:
            print("Nada foi mudado.", e)
            return 1
        print("Restaurado.", f"O banco anterior ficou em {antes.name}." if antes else "")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
