"""Histórico de saldos: quanto havia em cada banco na abertura de cada mês. Regras em docs/plano-historico.md."""
import io
import math
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

import openpyxl

from . import datas, regras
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
        mes, banco = f"{data:%Y-%m}", limpo(banco)
        chave = normalizar(banco)
        if (chave, mes) in vistos:
            avisos.append(f"Linha {n}: {banco} já apareceu em {data:%m/%Y}. Ficou de fora.")
            continue
        vistos.add((chave, mes))
        jeitos[chave][banco] += 1
        for parte, coluna in PARTES.items():
            v = celula(r, coluna)
            if v is None:
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) * 100 >= VALOR_MAXIMO:
                avisos.append(f"Linha {n}: {banco}, {data:%m/%Y}, tem “{str(v)[:40]}” em {coluna}. Não é um valor válido e ficou de fora.")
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
        _religar(con, usuario)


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
        _religar(con, usuario)


def apagar(con, usuario: int) -> None:
    """As contas ligadas ficam com o saldo de agora: o que a abertura corrigia passa para o saldo inicial."""
    with gravar(con):
        for c in regras.listar_contas(con, usuario, arquivadas=True):
            if c["abertura"]:
                inicial = c["abertura"]["saldo"] - _movimento(con, usuario, c["id"], "", c["abertura"]["mes"] + "-01")
                con.execute("UPDATE contas SET saldo_inicial = ? WHERE usuario_id = ? AND id = ?", (inicial, usuario, c["id"]))
        con.execute("UPDATE contas SET banco = NULL WHERE usuario_id = ?", (usuario,))
        con.execute("DELETE FROM saldos_mensais WHERE usuario_id = ?", (usuario,))
        con.execute("DELETE FROM dados_do_banco WHERE usuario_id = ?", (usuario,))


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
    return dict(meses=meses, partes=partes, bancos=dados_dos_bancos(con, usuario), marcas=marcas(con, usuario))


def dados_dos_bancos(con, usuario: int) -> dict[str, dict]:
    """O que a pessoa escreveu sobre cada banco. Não muda os saldos nem cria conta."""
    nomes = _nomes(con, usuario)
    publico = lambda d: {k: d[k] for k in ("nome", "agencia", "numero")} | regras.ficha(d)
    ditos = {nomes[d["chave"]]: publico(d) for d in con.execute("SELECT * FROM dados_do_banco WHERE usuario_id = ? ORDER BY chave", (usuario,)) if d["chave"] in nomes}
    # a conta do app foi arquivada: o banco continua no histórico, com o que ela dizia
    for c in con.execute("SELECT * FROM contas WHERE usuario_id = ? AND banco IS NOT NULL AND arquivada_em IS NOT NULL ORDER BY id DESC", (usuario,)):
        if c["banco"] in nomes.values():
            ditos.setdefault(c["banco"], publico(c))
    return ditos


def _inicio(con, usuario: int, banco: str) -> str:
    """Dia em que o banco aparece com saldo pela primeira vez."""
    mes = con.execute("SELECT coalesce(min(CASE WHEN saldo <> 0 THEN mes END), min(mes)) FROM saldos_mensais WHERE usuario_id = ? AND banco = ?", (usuario, banco)).fetchone()[0]
    return f"{mes}-01"


def _nome_livre(con, usuario: int, nome: str, menos: str | None) -> None:
    """Nenhum outro banco do histórico nem conta do app pode ter este nome."""
    ditos, contas = dados_dos_bancos(con, usuario), [c for c in regras.listar_contas(con, usuario) if not menos or c["banco"] != menos]
    ligados = {c["banco"] for c in contas}
    outros = {normalizar(ditos[b]["nome"] if b in ditos else b) for b in _nomes(con, usuario).values() if b != menos and b not in ligados}
    if normalizar(nome) in outros | {normalizar(c["nome"]) for c in contas}:
        raise Recusa("Já existe uma conta com esse nome.", 409)


CORES_DA_MARCA = ("dourado", "verde", "azul", "terra", "lilas", "agua", "bege", "cinza")


def marcas(con, usuario: int) -> dict[str, dict]:
    """O marcador de cada titular: uma cor e até 2 letras."""
    return {m["titular"]: dict(cor=m["cor"], letras=m["letras"]) for m in con.execute("SELECT * FROM marcas_do_titular WHERE usuario_id = ? ORDER BY titular", (usuario,))}


def _gravar_marcas(con, usuario: int, novas: dict[str, dict] | None) -> None:
    for quem, m in (novas or {}).items():
        quem, letras = regras._titular(quem), m["letras"].strip().upper()
        if not quem or m["cor"] not in CORES_DA_MARCA or not 1 <= len(letras) <= 2:
            raise Recusa("Escolha uma cor da lista e até 2 letras para o marcador.")
        con.execute("INSERT OR REPLACE INTO marcas_do_titular (usuario_id, titular, cor, letras) VALUES (?,?,?,?)", (usuario, quem, m["cor"], letras))


def editar_ficha(con, usuario: int, id_: int, d: dict) -> dict:
    """Nome, titular, agência, número e situação de uma conta do app. Não muda o saldo."""
    with gravar(con):
        regras._conta_ativa(con, usuario, id_)
        c, nome = regras._conta_por_id(con, usuario, id_), regras._nome(d["nome"])
        if normalizar(nome) != normalizar(c["nome"]):
            _nome_livre(con, usuario, nome, c["banco"])
        inicio = min(c["data_inicial"], _inicio(con, usuario, c["banco"])) if c["banco"] else c["data_inicial"]
        agencia, numero = ("", "") if c["tipo"] == "carteira" else (regras.numero_no_banco(d["agencia"]), regras.numero_no_banco(d["numero"]))
        con.execute("UPDATE contas SET nome = ?, titular = ?, agencia = ?, numero = ?, mudancas = ? WHERE usuario_id = ? AND id = ?",
                    (nome, regras._titular(d["titular"]), agencia, numero, regras._mudancas(d["mudancas"], inicio), usuario, id_))
        _gravar_marcas(con, usuario, d.get("marcas"))
    return regras._conta_por_id(con, usuario, id_)


def _gravar_dados(con, usuario: int, banco: str, d: dict) -> None:
    con.execute("INSERT OR REPLACE INTO dados_do_banco (usuario_id, chave, nome, agencia, numero, titular, mudancas, continua) VALUES (?,?,?,?,?,?,?,?)",
                (usuario, normalizar(banco), d["nome"], d["agencia"], d["numero"], d["titular"], ",".join(d["mudancas"]), d["continua"]))


def _vazio(banco: str) -> dict:
    return dict(nome=banco, agencia="", numero="", titular=None, mudancas=[], continua="")


def continua_ativa(con, usuario: int, banco: str) -> None:
    """A pessoa disse que a conta sem saldo não parou. Se ela tiver saldo de novo e parar, o app volta a perguntar."""
    with gravar(con):
        banco = _nomes(con, usuario).get(normalizar(banco))
        if not banco:
            raise Recusa("Este banco não está no histórico.", 404)
        mes = con.execute("SELECT coalesce(max(mes), '') FROM saldos_mensais WHERE usuario_id = ? AND banco = ? AND saldo <> 0", (usuario, banco)).fetchone()[0]
        if not con.execute("UPDATE contas SET continua = ? WHERE usuario_id = ? AND banco = ? AND arquivada_em IS NULL", (mes, usuario, banco)).rowcount:
            _gravar_dados(con, usuario, banco, dados_dos_bancos(con, usuario).get(banco, _vazio(banco)) | dict(continua=mes))


def editar_banco(con, usuario: int, banco: str, d: dict) -> None:
    with gravar(con):
        nomes, chave, nome = _nomes(con, usuario), normalizar(banco), regras._nome(d["nome"])
        if chave not in nomes:
            raise Recusa("Este banco não está no histórico.", 404)
        banco = nomes[chave]
        _nome_livre(con, usuario, nome, banco)
        antes = dados_dos_bancos(con, usuario).get(banco, _vazio(banco))
        novo = dict(nome=nome, agencia=regras.numero_no_banco(d["agencia"]), numero=regras.numero_no_banco(d["numero"]))
        if d.get("titular") is not None:
            novo["titular"] = regras._titular(d["titular"])
        if d.get("mudancas") is not None:
            novo["mudancas"] = [m for m in regras._mudancas(d["mudancas"], _inicio(con, usuario, banco)).split(",") if m]
        _gravar_dados(con, usuario, banco, antes | novo)
        _gravar_marcas(con, usuario, d.get("marcas"))


# ---------- o histórico nas contas ----------

def _religar(con, usuario: int) -> None:
    """O nome do banco pode voltar escrito de outro jeito: a conta acompanha."""
    nomes = _nomes(con, usuario)
    for c in con.execute("SELECT id, banco FROM contas WHERE usuario_id = ? AND banco IS NOT NULL", (usuario,)).fetchall():
        con.execute("UPDATE contas SET banco = ? WHERE usuario_id = ? AND id = ?", (nomes.get(normalizar(c["banco"]), c["banco"]), usuario, c["id"]))


def _movimento(con, usuario: int, conta: int, de: str, antes: str = "9") -> int:
    """Soma do que entrou e saiu da conta a partir de um dia, sem chegar ao outro."""
    return con.execute("""SELECT coalesce(sum(valor), 0) FROM lancamentos WHERE usuario_id = ? AND conta_id = ? AND situacao = 'realizado'
        AND excluido_em IS NULL AND data >= ? AND data < ?""", (usuario, conta, de, antes)).fetchone()[0]


def _ultimo_mes(con, usuario: int) -> str | None:
    """Última abertura informada que já chegou. Estimativa não conta."""
    return con.execute("SELECT max(mes) FROM saldos_mensais WHERE usuario_id = ? AND origem <> 'estimado' AND mes <= ?",
                       (usuario, datas.hoje().isoformat()[:7])).fetchone()[0]


def opcoes(con, usuario: int) -> dict:
    """Bancos com conta corrente no último mês informado, e as contas do app que podem ser o mesmo banco."""
    mes = _ultimo_mes(con, usuario)
    ativas = regras.listar_contas(con, usuario)
    ligadas = {c["banco"]: c for c in ativas if c["banco"]}
    livres = [c for c in ativas if c["tipo"] == "corrente" and not c["banco"]]
    mesmo_nome = {normalizar(c["nome"]): c["id"] for c in livres}
    linhas = con.execute("SELECT banco, saldo FROM saldos_mensais WHERE usuario_id = ? AND mes = ? AND parte = 'corrente' AND origem <> 'estimado' "
                         "ORDER BY saldo = 0, saldo DESC, banco", (usuario, mes)).fetchall()
    bancos = []
    for l in linhas:
        ligada = ligadas.get(l["banco"])
        bancos.append(dict(banco=l["banco"], saldo=l["saldo"], conta_id=ligada and ligada["id"], conta=ligada and ligada["nome"],
                           dia_a_dia=bool(ligada and ligada["dia_a_dia"]), sugestao=None if ligada else mesmo_nome.get(normalizar(l["banco"]))))
    return dict(mes=mes, bancos=bancos, contas=[
        {k: c[k] for k in ("id", "nome", "saldo", "data_inicial")} | {"movimento": _movimento(con, usuario, c["id"], f"{mes}-01")} for c in livres])


def ligar(con, usuario: int, escolhas: list[dict]) -> None:
    """Cada banco marcado vira conta do dia a dia, nova ou uma que já existe. Desmarcado, sai de Hoje e continua nas contas."""
    with gravar(con):
        agora, ditos = opcoes(con, usuario), dados_dos_bancos(con, usuario)
        bancos, livres = {b["banco"]: b for b in agora["bancos"]}, {c["id"] for c in agora["contas"]}
        for e in escolhas:
            b = bancos.pop(e["banco"], None)
            if b is None:
                raise Recusa("O histórico mudou. Abra esta tela de novo.")
            if b["conta_id"]:
                con.execute("UPDATE contas SET dia_a_dia = ? WHERE usuario_id = ? AND id = ?", (int(e["usar"]), usuario, b["conta_id"]))
            elif e["usar"]:
                con.execute("UPDATE contas SET banco = NULL WHERE usuario_id = ? AND banco = ? AND arquivada_em IS NOT NULL", (usuario, b["banco"]))
                id_, dito = e["conta_id"], ditos.get(b["banco"], _vazio(b["banco"]))
                if id_ is None:
                    campos = regras._validar_conta(con, usuario, dict(nome=dito["nome"], tipo="corrente", dia_a_dia=True, saldo_inicial=b["saldo"], data_inicial=f"{agora['mes']}-01"))
                    id_ = con.execute("INSERT INTO contas (nome, tipo, dia_a_dia, saldo_inicial, data_inicial, usuario_id, agencia, numero) VALUES (?,?,?,?,?,?,?,?)", (*campos, usuario, dito["agencia"], dito["numero"])).lastrowid
                elif id_ not in livres:
                    raise Recusa("Cada banco precisa de uma conta corrente só dele.")
                livres.discard(id_)
                con.execute("""UPDATE contas SET banco = ?, dia_a_dia = 1, titular = coalesce(titular, ?), mudancas = CASE mudancas WHEN '' THEN ? ELSE mudancas END,
                    continua = CASE continua WHEN '' THEN ? ELSE continua END WHERE usuario_id = ? AND id = ?""",
                            (b["banco"], dito["titular"], ",".join(dito["mudancas"]), dito["continua"], usuario, id_))
                con.execute("DELETE FROM dados_do_banco WHERE usuario_id = ? AND chave = ?", (usuario, normalizar(b["banco"])))


def _diferenca(con, usuario: int, c: dict) -> dict | None:
    """A abertura deste mês contra o que os lançamentos diziam, desde a abertura anterior da conta."""
    mes = c["abertura"]["mes"]
    antes = con.execute("""SELECT mes || '-01', saldo FROM saldos_mensais WHERE usuario_id = ? AND banco = ? AND parte = 'corrente' AND origem <> 'estimado'
        AND mes < ? AND mes || '-01' >= ? ORDER BY mes DESC LIMIT 1""", (usuario, c["banco"], mes, c["data_inicial"])).fetchone()
    if not antes and c["data_inicial"] >= f"{mes}-01":
        return None
    de, saldo = antes or ("", c["saldo_inicial"])
    esperado = saldo + _movimento(con, usuario, c["id"], de, f"{mes}-01")
    diferenca = c["abertura"]["saldo"] - esperado
    return dict(conta=c["nome"], esperado=esperado, abertura=c["abertura"]["saldo"], diferenca=diferenca) if diferenca else None


def _patrimonio(con, usuario: int) -> dict | None:
    mes = _ultimo_mes(con, usuario)
    if not mes:
        return None
    partes = {p: 0 for p in PARTES} | dict(con.execute("SELECT parte, sum(saldo) FROM saldos_mensais WHERE usuario_id = ? AND mes = ? GROUP BY parte", (usuario, mes)).fetchall())
    sem_saldo = con.execute("""SELECT DISTINCT a.banco FROM saldos_mensais a WHERE a.usuario_id = ? AND a.saldo <> 0
        AND a.mes = (SELECT max(mes) FROM saldos_mensais WHERE usuario_id = a.usuario_id AND mes < ?)
        AND NOT EXISTS (SELECT 1 FROM saldos_mensais d WHERE (d.usuario_id, d.banco, d.parte, d.mes) = (a.usuario_id, a.banco, a.parte, ?))""", (usuario, mes, mes)).fetchall()
    mudancas = {b: d["mudancas"] for b, d in dados_dos_bancos(con, usuario).items()} | {c["banco"]: c["mudancas"] for c in regras.listar_contas(con, usuario) if c["banco"]}
    faltam = sum(regras.ativa_em(mudancas.get(l["banco"], []), f"{mes}-01") for l in sem_saldo)
    desde = con.execute("SELECT min(mes) FROM saldos_mensais WHERE usuario_id = ?", (usuario,)).fetchone()[0]
    return dict(mes=mes, **partes, desde=desde, faltam=faltam)


def para_hoje(con, usuario: int) -> dict:
    """O que Hoje mostra do histórico: de onde vem o saldo, o que não bate e o patrimônio."""
    contas, mes = regras.listar_contas(con, usuario), datas.hoje().isoformat()[:7]
    ligadas, do_dia = [c for c in contas if c["abertura"]], [c for c in contas if c["dia_a_dia"]]
    dia = None
    if any(c["abertura"] for c in do_dia):
        somas = dict.fromkeys(("receita", "gasto", "outros"), 0)
        for tipo, valor in con.execute("""SELECT l.tipo, sum(l.valor) FROM lancamentos l JOIN contas c ON c.usuario_id = l.usuario_id AND c.id = l.conta_id
                WHERE l.usuario_id = ? AND c.dia_a_dia = 1 AND c.arquivada_em IS NULL AND l.situacao = 'realizado' AND l.excluido_em IS NULL
                AND l.data >= ? GROUP BY l.tipo""", (usuario, f"{mes}-01")):
            somas[tipo if tipo in somas else "outros"] += valor
        dia = dict(mes=mes, partida=sum(c["saldo"] for c in do_dia) - sum(somas.values()), entradas=somas["receita"], gastos=-somas["gasto"], outros=somas["outros"],
                   faltam=sum(1 for c in do_dia if c["abertura"] and c["abertura"]["mes"] < mes))
    ha_ligada = any(c["banco"] for c in contas)
    return dict(dia=dia, diferencas=[d for c in ligadas if c["abertura"]["mes"] == mes and (d := _diferenca(con, usuario, c))],
                patrimonio=_patrimonio(con, usuario), a_escolher=0 if ha_ligada else sum(1 for b in opcoes(con, usuario)["bancos"] if b["saldo"]))
