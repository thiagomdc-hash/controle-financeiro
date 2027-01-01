"""Histórico de saldos: quanto havia em cada banco no fim de cada mês. Regras em docs/plano-historico.md."""
import io
import math
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

import openpyxl

from .banco import gravar, normalizar
from .regras import Recusa

PARTES = {"corrente": "Conta corrente", "investimento": "Investimentos"}
COLUNAS = ("Data", "Banco", *PARTES.values())
ARQUIVO_MAXIMO, ABERTA_MAXIMO = 5_000_000, 40_000_000  # o .xlsx é compactado: o segundo limite vale para ele aberto
LINHAS_MAXIMO = 20_000
NOME_MAXIMO = 60
VALOR_MAXIMO = 10**13


def _arredondar(v: Decimal) -> int:
    return int(v.quantize(Decimal(1), ROUND_HALF_UP))


def seguinte(mes: str) -> str:
    a, m = map(int, mes.split("-"))
    return f"{a}-{m + 1:02}" if m < 12 else f"{a + 1}-01"


def _sequencia(meses) -> list[str]:
    """Todos os meses do primeiro ao último, com os que faltam."""
    if not meses:
        return []
    lista, ultimo = [min(meses)], max(meses)
    while lista[-1] < ultimo:
        lista.append(seguinte(lista[-1]))
    return lista


# ---------- planilha ----------

def _abrir(conteudo: bytes) -> list[tuple]:
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            aberta = sum(i.file_size for i in z.infolist())
        if aberta <= ABERTA_MAXIMO:
            livro = openpyxl.load_workbook(io.BytesIO(conteudo), data_only=True, read_only=True)
            aba = livro.worksheets[0]
            aba.reset_dimensions()  # alguns programas gravam o tamanho errado
            linhas = [r for _, r in zip(range(LINHAS_MAXIMO + 1), aba.iter_rows(values_only=True))]
    except Exception:  # arquivo de fora: qualquer defeito vira a mesma resposta
        raise Recusa("Não consegui abrir. Envie um arquivo do Excel (.xlsx).") from None
    if aberta > ABERTA_MAXIMO or len(linhas) > LINHAS_MAXIMO:
        raise Recusa("A planilha é grande demais.")
    return linhas


def ler_planilha(conteudo: bytes, previdencia: bool) -> tuple[dict, dict]:
    """Devolve {(banco, parte, mes): centavos} e o resumo da leitura. Não grava nada."""
    linhas = _abrir(conteudo)
    topo = next((i for i, r in enumerate(linhas[:20]) if set(COLUNAS) <= set(r)), None)
    if topo is None:
        raise Recusa("Não achei as colunas Data, Banco, Conta corrente e Investimentos.")
    onde = {n: linhas[topo].index(n) for n in COLUNAS}
    celula = lambda r, n: r[onde[n]] if onde[n] < len(r) else None
    limpo = lambda b: " ".join(str(b).split())
    saldos, vistos, avisos, lidas = {}, set(), [], 0
    jeitos = defaultdict(Counter)  # o mesmo banco escrito de mais de um jeito fica com o mais usado
    for n, r in enumerate(linhas[topo + 1:], topo + 2):
        data, banco = celula(r, "Data"), celula(r, "Banco")
        if data is None and banco is None:
            continue
        if not isinstance(data, datetime) or banco is None or not limpo(banco) or len(limpo(banco)) > NOME_MAXIMO:
            avisos.append(f"Linha {n}: sem data ou sem nome de banco válido. Ficou de fora.")
            continue
        lidas += 1
        fim = data - timedelta(days=1) if data.day == 1 else data  # o dia 1º é o fechamento do mês anterior
        mes, banco = f"{fim:%Y-%m}", limpo(banco)
        chave = normalizar(banco)
        if (chave, mes) in vistos:
            avisos.append(f"Linha {n}: {banco} já apareceu em {fim:%m/%Y}. Ficou de fora.")
            continue
        vistos.add((chave, mes))
        jeitos[chave][banco] += 1
        for parte, coluna in PARTES.items():
            v = celula(r, coluna)
            if v is None:
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) * 100 >= VALOR_MAXIMO:
                avisos.append(f"Linha {n}: {banco}, {fim:%m/%Y}, tem “{str(v)[:40]}” em {coluna}. Não é um valor válido e ficou de fora.")
                continue
            destino = "investimento" if previdencia and "prev" in chave else parte
            saldos[chave, destino, mes] = saldos.get((chave, destino, mes), 0) + _arredondar(Decimal(str(v)) * 100)
    usadas = {k[:2] for k, v in saldos.items() if v}  # quem nunca teve saldo não entra
    sigla = lambda b: b.upper() if len(b) <= 3 and b.islower() else b
    nomes = {c: sigla(q.most_common(1)[0][0]) for c, q in jeitos.items()}
    saldos = {(nomes[c], parte, mes): v for (c, parte, mes), v in saldos.items() if (c, parte) in usadas}
    if not saldos:
        raise Recusa("Não encontrei nenhum saldo nesta planilha.")
    com = {k[2] for k in saldos}
    ultimo = max(com)
    return saldos, dict(
        lidas=lidas, saldos=len(saldos), bancos=len({k[0] for k in saldos}), avisos=avisos,
        previdencia=sorted({nomes[c] for c, _ in usadas if "prev" in c}), faltam=[m for m in _sequencia(com) if m not in com],
        primeiro=min(com), ultimo=dict(mes=ultimo, **{p: sum(v for k, v in saldos.items() if k[1:] == (p, ultimo)) for p in PARTES}))


# ---------- guardar ----------

def _nomes(con, usuario: int) -> dict[str, str]:
    """"inter" e "Inter" são o mesmo banco: vale o nome que já está guardado."""
    return {normalizar(b): b for b, in con.execute("SELECT DISTINCT banco FROM saldos_mensais WHERE usuario_id = ?", (usuario,))}


def _estimar(con, usuario: int) -> None:
    """Mês que a planilha pulou: cada banco recebe o valor intermediário entre o mês anterior e o seguinte."""
    linhas = con.execute("SELECT banco, parte, mes, saldo, origem FROM saldos_mensais WHERE usuario_id = ?", (usuario,)).fetchall()
    saldos = {(l["banco"], l["parte"], l["mes"]): l["saldo"] for l in linhas}
    da_planilha = {l["mes"] for l in linhas if l["origem"] == "planilha"}
    todos, contas = _sequencia(da_planilha), {k[:2] for k in saldos}
    for i, mes in enumerate(todos):
        if mes in da_planilha:
            continue
        a = next(j for j in range(i, -1, -1) if todos[j] in da_planilha)
        d = next(j for j in range(i, len(todos)) if todos[j] in da_planilha)
        for conta in contas:
            antes, depois = saldos.get((*conta, todos[a])), saldos.get((*conta, todos[d]))
            if antes is not None and depois is not None and (*conta, mes) not in saldos:
                con.execute("INSERT INTO saldos_mensais VALUES (?,?,?,?,?,'estimado')",
                            (usuario, *conta, mes, _arredondar(antes + Decimal((depois - antes) * (i - a)) / (d - a))))


def importar(con, usuario: int, saldos: dict) -> None:
    """Troca o que veio de outra planilha. O que foi digitado fica."""
    with gravar(con):
        con.execute("DELETE FROM saldos_mensais WHERE usuario_id = ? AND origem <> 'manual'", (usuario,))
        nomes = _nomes(con, usuario)
        con.executemany("INSERT INTO saldos_mensais VALUES (?,?,?,?,?,'planilha') ON CONFLICT DO NOTHING",
                        [(usuario, nomes.get(normalizar(b), b), parte, mes, v) for (b, parte, mes), v in saldos.items()])
        _estimar(con, usuario)


def gravar_mes(con, usuario: int, mes: str, saldos: list[tuple[str, str, int | None]]) -> None:
    """Recebe só o que mudou: (banco, parte, centavos). Sem valor, tira o registro."""
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", mes):
        raise Recusa("Mês inválido.")
    with gravar(con):
        primeiro, ultimo = con.execute("SELECT min(mes), max(mes) FROM saldos_mensais WHERE usuario_id = ?", (usuario,)).fetchone()
        if ultimo and not primeiro <= mes <= seguinte(ultimo):
            raise Recusa("Preencha um mês de cada vez, sem pular.")
        nomes = _nomes(con, usuario)
        con.execute("DELETE FROM saldos_mensais WHERE usuario_id = ? AND origem = 'estimado'", (usuario,))
        for banco, parte, saldo in saldos:
            banco = " ".join(banco.split())
            if not banco:
                raise Recusa("Escreva o nome do banco.")
            banco = nomes.setdefault(normalizar(banco), banco)
            if saldo is None:
                con.execute("DELETE FROM saldos_mensais WHERE (usuario_id, banco, parte, mes) = (?,?,?,?)", (usuario, banco, parte, mes))
            else:
                con.execute("INSERT INTO saldos_mensais VALUES (?,?,?,?,?,'manual') ON CONFLICT DO UPDATE SET saldo = excluded.saldo, origem = 'manual' "
                            "WHERE saldo <> excluded.saldo", (usuario, banco, parte, mes, saldo))
        _estimar(con, usuario)


def apagar(con, usuario: int) -> None:
    con.execute("DELETE FROM saldos_mensais WHERE usuario_id = ?", (usuario,))


def listar(con, usuario: int) -> list:
    return con.execute("SELECT banco, parte, mes, saldo, origem FROM saldos_mensais WHERE usuario_id = ? ORDER BY mes, banco, parte", (usuario,)).fetchall()


def ver(con, usuario: int) -> dict:
    """Uma lista por banco, na mesma ordem dos meses. Sem registro vem vazio."""
    linhas = listar(con, usuario)
    meses = _sequencia({l["mes"] for l in linhas})
    lugar, partes = {m: i for i, m in enumerate(meses)}, {p: {} for p in PARTES}
    for l in linhas:
        b = partes[l["parte"]].setdefault(l["banco"], dict(saldos=[None] * len(meses), origens=[None] * len(meses)))
        b["saldos"][lugar[l["mes"]]], b["origens"][lugar[l["mes"]]] = l["saldo"], l["origem"]
    return dict(meses=meses, partes=partes)
