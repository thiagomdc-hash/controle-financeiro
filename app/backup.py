"""Cópias do banco. Uso: python -m app.backup [criar | listar | restaurar ARQUIVO]"""
import os
import re
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from . import datas
from .banco import copiar

DIARIAS = 30
DIAS_DAS_AUTOMATICAS = 90


class CopiaInvalida(Exception):
    pass


def diaria(banco: Path, pasta: Path) -> bool:
    destino = pasta / f"diaria-{datas.hoje().isoformat()}.db"
    if destino.exists():
        return False
    copiar(banco, destino)
    return True


def limpar(pasta: Path) -> None:
    """Saem as diárias além das 30 últimas e as feitas antes de uma versão ou restauração há mais de 90 dias. As manuais ficam."""
    for velha in sorted(pasta.glob("diaria-*.db"))[:-DIARIAS]:
        velha.unlink()
    limite = datas.hoje() - timedelta(days=DIAS_DAS_AUTOMATICAS)
    for copia in pasta.glob("antes-d*"):
        dia = re.fullmatch(r"antes-d(?:a-versao-[0-9]+|e-restaurar)-([0-9]{8})-[0-9]{6}\.(?:db|defeito(?:-wal|-shm)?)", copia.name)
        if dia and date.fromisoformat(dia[1]) < limite:
            copia.unlink()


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
        try:
            copiar(banco, seguranca)
        except (sqlite3.Error, RuntimeError):  # é para isto que a cópia serve: o banco de agora está estragado
            seguranca = seguranca.with_suffix(".defeito")
            for fim in ("", "-wal", "-shm"):  # vão juntos: ainda pode haver algo para recuperar neles
                if (parte := banco.with_name(banco.name + fim)).exists():
                    parte.replace(seguranca.with_name(seguranca.name + fim))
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
