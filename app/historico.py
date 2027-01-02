"""Histórico de saldos: quanto havia em cada banco na abertura de cada mês. Regras em docs/plano-historico.md."""
import io
import math
import re
import threading
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

import openpyxl

from . import bancos, datas, regras
from .banco import gravar, normalizar
from .regras import Recusa

PARTES = {"corrente": "Conta corrente", "investimento": "Investimentos"}
COLUNAS = ("Data", "Banco", *PARTES.values())
ARQUIVO_MAXIMO, ABERTA_MAXIMO = 5_000_000, 40_000_000  # o .xlsx é compactado: o segundo limite vale para ele aberto
LINHAS_MAXIMO, COLUNAS_MAXIMO = 20_000, 50
NOME_MAXIMO = 60
VALOR_MAXIMO = 10**13
_uma_por_vez = threading.Lock()  # abrir planilha usa memória: nunca duas juntas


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
            with _uma_por_vez:
                livro = openpyxl.load_workbook(io.BytesIO(conteudo), data_only=True, read_only=True)
                aba = livro.worksheets[0]
                aba.reset_dimensions()  # alguns programas gravam o tamanho errado
                linhas = [r for _, r in zip(range(LINHAS_MAXIMO + 1), aba.iter_rows(max_col=COLUNAS_MAXIMO, values_only=True))]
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
    limite = seguinte(datas.hoje().isoformat()[:7])
    jeitos = defaultdict(Counter)  # o mesmo banco escrito de mais de um jeito fica com o mais usado
    for n, r in enumerate(linhas[topo + 1:], topo + 2):
        data, banco = celula(r, "Data"), celula(r, "Banco")
        if data is None and banco is None:
            continue
        if not isinstance(data, datetime) or banco is None or not limpo(banco) or len(limpo(banco)) > NOME_MAXIMO:
            avisos.append(f"Linha {n}: sem data ou sem nome de banco válido. Ficou de fora.")
            continue
        mes, banco = f"{data.year:04}-{data.month:02}", limpo(banco)
        if not "2000-01" <= mes <= limite:  # ano digitado errado criaria milhares de meses
            avisos.append(f"Linha {n}: {banco} tem a data {mes[5:]}/{mes[:4]}. Confira o ano. Ficou de fora.")
            continue
        lidas += 1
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
    certos = [i for i, mes in enumerate(todos) if mes in da_planilha]
    for i, a, d in ((i, a, d) for a, d in zip(certos, certos[1:]) for i in range(a + 1, d)):
        mes = todos[i]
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
    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", mes):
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
    """As contas ligadas ficam com o saldo de agora: o que a abertura corrigia passa para o saldo inicial. O nome e a ficha dos bancos esperam a planilha voltar."""
    with gravar(con):
        for c in regras.listar_contas(con, usuario, arquivadas=True):
            if c["abertura"]:
                inicial = c["abertura"]["saldo"] - _movimento(con, usuario, c["id"], "", c["abertura"]["mes"] + "-01")
                con.execute("UPDATE contas SET saldo_inicial = ? WHERE usuario_id = ? AND id = ?", (inicial, usuario, c["id"]))
        con.execute("UPDATE contas SET banco_antes = banco, banco = NULL WHERE usuario_id = ? AND banco IS NOT NULL", (usuario,))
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
    return dict(meses=meses, partes=partes, bancos=dados_dos_bancos(con, usuario), marcas=regras.marcas(con, usuario), pessoas=regras.pessoas(con, usuario), imagens=regras.imagens(con, usuario))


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


def _nome_livre(con, usuario: int, quem: dict, menos: str | None = None, grupos=()) -> None:
    """Nenhum outro banco do histórico nem conta do app pode ter este nome."""
    todas = regras.listar_contas(con, usuario)
    if menos:
        grupos = {c["grupo"] for c in todas if c["banco"] == menos}
    ditos, contas = dados_dos_bancos(con, usuario), [c for c in todas if c["grupo"] not in grupos]
    ligados = {c["banco"] for c in contas}
    outros = {normalizar(ditos[b]["nome"] if b in ditos else b) for b in _nomes(con, usuario).values() if b != menos and b not in ligados}
    if normalizar(quem["nome"]) in outros | {normalizar(c["titulo"]) for c in contas}:
        raise regras.repetida(quem)


def editar_ficha(con, usuario: int, id_: int, d: dict) -> dict:
    """Nome, titular, agência, número, situação e os tipos de uma conta do app. Não muda o saldo dos tipos que ela já tem."""
    with gravar(con):
        regras._conta_ativa(con, usuario, id_)
        c = regras._conta_por_id(con, usuario, id_)
        grupo = regras.do_grupo(con, usuario, c["grupo"])
        banco = next((x["banco"] for x in grupo if x["banco"]), None)
        quem = regras.identificar(d | dict(tipo=c["tipo"]), c)
        if normalizar(quem["nome"]) != normalizar(c["titulo"]):
            _nome_livre(con, usuario, quem, banco, {c["grupo"]})
        inicio = min([x["data_inicial"] for x in grupo] + ([_inicio(con, usuario, banco)] if banco else []))
        con.execute("UPDATE contas SET mudancas = ? WHERE usuario_id = ? AND coalesce(grupo, id) = ?", (regras._mudancas(d["mudancas"], inicio), usuario, c["grupo"]))
        regras.gravar_cadastro(con, usuario, id_, quem, d, c["tipo"])
        _mudar_tipos(con, usuario, c["grupo"], banco, d)
    return regras._conta_por_id(con, usuario, id_)


def incluir(con, usuario: int, d: dict) -> list[dict]:
    """Conta nova com os tipos dela. O nome também não pode ser o de um banco que já está no histórico."""
    with gravar(con):
        _nome_livre(con, usuario, regras.identificar(d | dict(tipo=d["tipos"][0]["tipo"] if d["tipos"] else "")))
        return regras.criar_cadastro(con, usuario, d)


def _mudar_tipos(con, usuario: int, grupo: int, banco: str | None, d: dict) -> None:
    novos, tirar = d.get("novos") or [], d.get("tirar") or []
    if not novos and not tirar:
        return
    if banco:  # o que a planilha já sabe desta conta entra junto
        for parte in _partes_com_saldo(con, usuario, banco):
            _entrar(con, usuario, banco, parte)
    for n in novos:
        base = regras.do_grupo(con, usuario, grupo)[0]
        nova = regras.criar_conta(con, usuario, base | dict(nome=base["titulo"], tipo=n["tipo"], saldo_inicial=n["saldo"], data_inicial=d.get("data_inicial"),
                                                            dia_a_dia=n["tipo"] in regras.DO_DIA), grupo)
        if banco and n["tipo"] in PARTES:
            _ligar_parte(con, usuario, nova["id"], banco, n["tipo"])
            _conferir_abertura(con, usuario, nova["id"], n["saldo"])
    for c in regras.do_grupo(con, usuario, grupo):
        if c["tipo"] in tirar:
            if c["saldo"]:
                raise Recusa(f"{regras.TIPOS[c['tipo']]} ainda tem {regras.reais(c['saldo'])}{', pelo histórico da planilha' if c['abertura'] else ''}. Transfira o valor antes de tirar.")
            regras._arquivar(con, usuario, c)
    if not regras.do_grupo(con, usuario, grupo):
        raise Recusa("A conta precisa ficar com pelo menos um tipo.")


def _conferir_abertura(con, usuario: int, id_: int, saldo: int) -> None:
    """A planilha pode ter zero onde a pessoa acabou de dizer que há dinheiro: no dia da abertura, vale o que ela disse."""
    c = regras._conta_por_id(con, usuario, id_)
    a = c["abertura"]
    if not a or a["saldo"] == saldo:
        return
    if c["data_inicial"] != f"{a['mes']}-01":
        raise Recusa(f"O histórico já tem a abertura de {datas.br(a['mes'] + '-01')}. Escolha essa data ou uma depois dela.")
    gravar_mes(con, usuario, a["mes"], [(c["banco"], c["parte"], saldo)])


def _gravar_dados(con, usuario: int, banco: str, d: dict) -> None:
    con.execute("INSERT OR REPLACE INTO dados_do_banco (usuario_id, chave, nome, agencia, numero, titular, mudancas, continua, instituicao, apelido, sem_dados) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (usuario, normalizar(banco), d["nome"], d["agencia"], d["numero"], d["titular"], ",".join(d["mudancas"]), d["continua"], d["instituicao"], d["apelido"], int(d["sem_dados"])))


def _vazio(banco: str) -> dict:
    return dict(nome=banco, agencia="", numero="", titular=None, mudancas=[], continua="", instituicao=None, apelido="", sem_dados=False)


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
    """Banco que só existe na planilha. Com um tipo a mais ou a menos, ele vira conta do app."""
    with gravar(con):
        nomes, chave = _nomes(con, usuario), normalizar(banco)
        if chave not in nomes:
            raise Recusa("Este banco não está no histórico.", 404)
        banco = nomes[chave]
        antes = dados_dos_bancos(con, usuario).get(banco, _vazio(banco))
        quem = regras.identificar(d, antes)
        _nome_livre(con, usuario, quem, banco)
        novo = quem | regras.dados_de_agencia(d, antes)
        if d.get("mudancas") is not None:
            novo["mudancas"] = [m for m in regras._mudancas(d["mudancas"], _inicio(con, usuario, banco)).split(",") if m]
        _gravar_dados(con, usuario, banco, antes | novo)
        regras.gravar_marcas(con, usuario, d.get("marcas"))
        regras.gravar_imagem(con, usuario, quem["instituicao"], d.get("imagem"))
        if d.get("novos") or d.get("tirar"):
            partes = _partes_com_saldo(con, usuario, banco) or ["corrente"]
            _mudar_tipos(con, usuario, [_entrar(con, usuario, banco, p) for p in partes][0]["grupo"], banco, d)


# ---------- o histórico nas contas ----------

def _religar(con, usuario: int) -> None:
    """O nome do banco pode voltar escrito de outro jeito: a conta acompanha. A que se soltou quando o histórico foi apagado volta para o banco dela."""
    nomes = _nomes(con, usuario)
    for c in con.execute("SELECT id, banco_antes, parte FROM contas WHERE usuario_id = ? AND banco IS NULL AND banco_antes IS NOT NULL ORDER BY arquivada_em IS NOT NULL, id", (usuario,)).fetchall():
        banco = nomes.get(normalizar(c["banco_antes"]))
        if banco and not con.execute("SELECT 1 FROM contas WHERE (usuario_id, banco, parte) = (?,?,?)", (usuario, banco, c["parte"])).fetchone():
            con.execute("UPDATE contas SET banco = ?, banco_antes = NULL WHERE usuario_id = ? AND id = ?", (banco, usuario, c["id"]))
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


def _ultimo_saldo(con, usuario: int, banco: str, parte: str) -> tuple[str, int] | None:
    """A última abertura desta parte, e o mês dela. Num mês digitado pela metade, vale a anterior. Quem saiu da planilha não volta."""
    mes = _ultimo_mes(con, usuario)
    da_planilha = con.execute("SELECT max(mes) FROM saldos_mensais WHERE usuario_id = ? AND origem = 'planilha' AND mes <= ?", (usuario, mes)).fetchone()[0]
    linha = con.execute("SELECT mes, saldo FROM saldos_mensais WHERE (usuario_id, banco, parte) = (?,?,?) AND origem <> 'estimado' AND mes BETWEEN ? AND ? ORDER BY mes DESC LIMIT 1",
                        (usuario, banco, parte, da_planilha or "", mes)).fetchone()
    return linha and tuple(linha)


def _partes_com_saldo(con, usuario: int, banco: str) -> list[str]:
    """O que o banco tem na última abertura informada."""
    return [p for p in PARTES if (s := _ultimo_saldo(con, usuario, banco, p)) and s[1]]


def _ligar_parte(con, usuario: int, id_: int, banco: str, parte: str) -> None:
    """Daqui em diante, a abertura desta conta vem do histórico. Conta arquivada solta o banco para a nova."""
    con.execute("UPDATE contas SET banco = NULL WHERE usuario_id = ? AND banco = ? AND parte = ? AND arquivada_em IS NOT NULL", (usuario, banco, parte))
    con.execute("UPDATE contas SET banco = ?, parte = ?, banco_antes = NULL WHERE usuario_id = ? AND id = ?", (banco, parte, usuario, id_))


def _entrar(con, usuario: int, banco: str, parte: str, dia_a_dia: bool = False) -> dict:
    """A conta do app para uma parte do banco da planilha. Nasce na última abertura, com a ficha que o banco já tinha."""
    nomes, chave = _nomes(con, usuario), normalizar(banco)
    if chave not in nomes:
        raise Recusa("Este banco não está no histórico.", 404)
    banco = nomes[chave]
    juntas = [c for c in regras.listar_contas(con, usuario) if c["banco"] == banco]
    if pronta := next((c for c in juntas if c["parte"] == parte), None):
        return pronta
    mes = _ultimo_mes(con, usuario)
    if not mes:
        raise Recusa("O histórico ainda não tem uma abertura que já chegou.")
    mes, saldo = _ultimo_saldo(con, usuario, banco, parte) or (mes, 0)
    dito = juntas[0] | dict(nome=juntas[0]["titulo"]) if juntas else dados_dos_bancos(con, usuario).get(banco, _vazio(banco))
    nova = regras.criar_conta(con, usuario, dito | dict(tipo=parte, dia_a_dia=dia_a_dia, saldo_inicial=saldo, data_inicial=f"{mes}-01"),
                              juntas[0]["grupo"] if juntas else None)
    _ligar_parte(con, usuario, nova["id"], banco, parte)
    con.execute("DELETE FROM dados_do_banco WHERE usuario_id = ? AND chave = ?", (usuario, chave))
    return regras._conta_por_id(con, usuario, nova["id"])


def partes_livres(con, usuario: int) -> list[dict]:
    """Para onde dá para transferir: as partes sem conta no app, dos bancos que não estão parados."""
    return [{k: v for k, v in p.items() if k != "ativa"} for p in _partes_sem_conta(con, usuario) if p["ativa"]]


def _partes_sem_conta(con, usuario: int) -> list[dict]:
    """As partes dos bancos da planilha que ainda não são conta do app, também dos bancos parados: o dinheiro deles conta no total. `tem`: já há saldo nela."""
    mes, hoje = _ultimo_mes(con, usuario), datas.hoje().isoformat()
    contas, ditos, livres = regras.listar_contas(con, usuario), dados_dos_bancos(con, usuario), []
    arquivadas = {(c["banco"], c["parte"]) for c in regras.listar_contas(con, usuario, arquivadas=True) if c["arquivada"]}
    for banco in sorted(_nomes(con, usuario).values()) if mes else []:
        juntas = [c for c in contas if c["banco"] == banco]
        ficha = juntas[0] | dict(nome=juntas[0]["titulo"]) if juntas else ditos.get(banco, _vazio(banco))
        com = _partes_com_saldo(con, usuario, banco)
        if not (juntas or com):
            continue
        tipos = {c["tipo"] for c in regras.do_grupo(con, usuario, juntas[0]["grupo"])} if juntas else set()
        for parte in PARTES:
            if parte in tipos or any(c["parte"] == parte for c in juntas) or (banco, parte) in arquivadas:
                continue
            saldo = _ultimo_saldo(con, usuario, banco, parte)
            livres.append({k: ficha[k] for k in ("nome", "titular", "instituicao", "apelido", "numero")} | dict(
                banco=banco, parte=parte, saldo=saldo[1] if saldo else 0, tem=parte in com, grupo=juntas[0]["grupo"] if juntas else None, ativa=regras.ativa_em(ficha["mudancas"], hoje)))
    return livres


def resumo(con, usuario: int, mes: str) -> dict:
    """O resumo com todos os bancos, também os da planilha que ainda não são conta do app: uma transferência entre contas não muda o total."""
    r, livres = regras.resumo(con, usuario, mes), _partes_sem_conta(con, usuario)
    fora = sum(p["saldo"] for p in livres)
    aplicado = sum(p["saldo"] for p in livres if p["parte"] == "investimento")
    repetido = aplicado if r["investimentos"] is not None else 0  # pode ser o mesmo dinheiro que veio de uma conexão
    aportes = sum(abs(l["valor"]) for l in regras.listar_lancamentos(con, usuario, mes, situacao="realizado", limite=10**6)["itens"] if l["movimento"] == "aporte")
    return r | dict(saldo_total=r["saldo_total"] + fora, patrimonio=r["patrimonio"] + fora - repetido, repetido=r["repetido"] + repetido, aportes=aportes,
                    aplicado=aplicado + sum(c["saldo"] for c in regras.listar_contas(con, usuario) if c["tipo"] == "investimento"))


def _ponta(con, usuario: int, p: dict, data: str) -> int:
    """A conta do app, uma parte de um banco da planilha ou um tipo que a conta ainda não tinha, que nasce vazio."""
    id_ = p.get("conta_id") or _entrar(con, usuario, p["banco"], p["parte"])["id"]
    regras._conta_ativa(con, usuario, id_)
    c = regras._conta_por_id(con, usuario, id_)
    if not p.get("tipo") or p["tipo"] == c["tipo"]:
        return c["id"]
    grupo = regras.do_grupo(con, usuario, c["grupo"])
    if pronta := next((x for x in grupo if x["tipo"] == p["tipo"]), None):
        return pronta["id"]
    banco = next((x["banco"] for x in grupo if x["banco"]), None)
    if banco in _nomes(con, usuario).values() and p["tipo"] in PARTES:  # a planilha pode já ter saldo neste tipo
        return _entrar(con, usuario, banco, p["tipo"])["id"]
    return regras.criar_conta(con, usuario, c | dict(nome=c["titulo"], tipo=p["tipo"], dia_a_dia=False, saldo_inicial=0,
                                                     data_inicial=min(regras._data(data), datas.hoje().isoformat())), c["grupo"])["id"]


def _pedido(con, usuario: int, d: dict) -> dict:
    """A transferência tem dois lados. Para a conta de um terceiro só existe a saída, que é um gasto com o nome de quem recebeu."""
    comum = dict(conta_id=_ponta(con, usuario, d["de"], d["data"]), destino_id=None, categoria_id=None) | {k: d[k] for k in ("valor", "data", "descricao")}
    if d.get("terceiro") is not None:
        return comum | dict(tipo="gasto", terceiro=d["terceiro"], categoria_id=d.get("categoria_id"))
    return comum | dict(tipo="transferencia", destino_id=_ponta(con, usuario, d["para"], d["data"]))


def transferir(con, usuario: int, d: dict) -> dict:
    with gravar(con):
        if ja := regras._ja_gravado(con, usuario, d["pedido"]):
            return regras._lancamento_por_id(con, usuario, ja)
        return regras.criar_lancamento(con, usuario, _pedido(con, usuario, d) | dict(previsto=False, pedido=d["pedido"]))


def editar_transferencia(con, usuario: int, id_: int, d: dict) -> dict:
    """Trocar entre conta própria e de terceiro muda o tipo do lançamento: sai o antigo e entra um novo."""
    with gravar(con):
        antes = regras._pontas(con, usuario, id_)[0]
        if antes["tipo"] != "transferencia" and not antes["terceiro"]:
            raise Recusa("Este lançamento não é uma transferência.")
        novo = _pedido(con, usuario, d)
        if novo["tipo"] == antes["tipo"]:
            return regras.editar_lancamento(con, usuario, id_, novo)
        regras.excluir_lancamento(con, usuario, id_)
        return regras.criar_lancamento(con, usuario, novo | dict(previsto=antes["situacao"] == "previsto", agendado=bool(antes["agendado"]), vencimento=antes["vencimento"] or "", pedido=None, lancado_em=antes["lancado_em"]))


def _onde_entra(con, usuario: int, d: dict, tipo: str) -> dict:
    """A receita pode dizer o tipo da conta, também um que ela ainda não tinha ou um banco da planilha."""
    if not d.get("entra"):
        return d
    if tipo != "receita":
        raise Recusa("Só a receita escolhe o tipo da conta em que entra.")
    return d | dict(conta_id=_ponta(con, usuario, d["entra"], d["data"]))


def receber(con, usuario: int, d: dict) -> dict:
    with gravar(con):
        if ja := regras._ja_gravado(con, usuario, d["pedido"]):
            return regras._lancamento_por_id(con, usuario, ja)
        return _em_hoje(con, usuario, d, regras.criar_lancamento(con, usuario, _onde_entra(con, usuario, d, d["tipo"])))


def corrigir(con, usuario: int, id_: int, d: dict) -> dict:
    with gravar(con):
        tipo = regras._pontas(con, usuario, id_)[0]["tipo"] if d.get("entra") else ""
        return _em_hoje(con, usuario, d, regras.editar_lancamento(con, usuario, id_, _onde_entra(con, usuario, d, tipo)))


def _em_hoje(con, usuario: int, d: dict, l: dict) -> dict:
    if d.get("entra") and l["situacao"] == "realizado":
        regras._continua_em_hoje(con, usuario, l["conta_id"])
    return l


def opcoes(con, usuario: int) -> dict:
    """Bancos com conta corrente no último mês informado, e as contas do app que podem ser o mesmo banco."""
    mes = _ultimo_mes(con, usuario)
    ativas = regras.listar_contas(con, usuario)
    ligadas = {c["banco"]: c for c in ativas if c["banco"] and c["parte"] == "corrente"}
    livres = [c for c in ativas if c["tipo"] == "corrente" and not c["banco"]]
    mesmo_nome = {normalizar(c["titulo"]): c["id"] for c in livres}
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
            elif e["usar"] and e["conta_id"] is None:
                _entrar(con, usuario, b["banco"], "corrente", True)
            elif e["usar"]:
                if e["conta_id"] not in livres:
                    raise Recusa("Cada banco precisa de uma conta corrente só dele.")
                livres.discard(e["conta_id"])
                _juntar(con, usuario, e["conta_id"], b["banco"], ditos.get(b["banco"], _vazio(b["banco"])))
                con.execute("UPDATE contas SET dia_a_dia = 1 WHERE usuario_id = ? AND id = ?", (usuario, e["conta_id"]))


def _juntar(con, usuario: int, id_: int, banco: str, dito: dict, parte: str = "corrente") -> None:
    """A conta que já existia fica com o nome dela e recebe o que o banco da planilha já tinha: titular, situação e os outros tipos."""
    c = regras._conta_por_id(con, usuario, id_)
    irmas = [x for x in regras.listar_contas(con, usuario) if x["banco"] == banco and x["grupo"] != c["grupo"]]
    dito = irmas[0] if irmas else dito
    tem = {x["tipo"] for x in regras.do_grupo(con, usuario, c["grupo"])}
    if dobro := next((x for x in irmas if x["tipo"] in tem), None):
        raise Recusa(f"A conta {c['titulo']} já tem {regras.TIPOS[dobro['tipo']]}. Escolha Criar conta nova.", 409)
    _ligar_parte(con, usuario, id_, banco, parte)
    con.execute("""UPDATE contas SET titular = coalesce(titular, ?), mudancas = CASE mudancas WHEN '' THEN ? ELSE mudancas END,
        continua = CASE continua WHEN '' THEN ? ELSE continua END WHERE usuario_id = ? AND grupo = ?""",
                (dito["titular"], ",".join(dito["mudancas"]), dito["continua"], usuario, c["grupo"]))
    for x in irmas:
        con.execute("""UPDATE contas SET (grupo, nome, titular, mudancas, continua, agencia, numero, instituicao, apelido, sem_dados) =
            (SELECT grupo, nome, titular, mudancas, continua, agencia, numero, instituicao, apelido, sem_dados FROM contas WHERE id = ?) WHERE usuario_id = ? AND id = ?""", (id_, usuario, x["id"]))
    con.execute("DELETE FROM dados_do_banco WHERE usuario_id = ? AND chave = ?", (usuario, normalizar(banco)))


def _mesmo_banco(c: dict, p: dict) -> bool:
    """O banco e, quando a planilha diz, o titular. "Itaú | Ana" é a conta do Itaú que é da Ana."""
    escrito, _, dono = (x.strip() for x in p["banco"].partition("|"))
    dono = normalizar(p["titular"] or dono)
    if normalizar(c["titulo"]) == normalizar(p["banco"]):
        return True
    da_conta = normalizar(c["titular"] or c["titulo"].partition("|")[2].strip())
    if da_conta and dono and da_conta != dono:
        return False
    if c["instituicao"] and c["instituicao"] in (p["instituicao"], bancos.achar(escrito)):
        return True
    curto, nome = normalizar(escrito), normalizar(bancos.nome(c["instituicao"]) if c["instituicao"] else c["titulo"])
    return len(curto) > 2 and f"{nome} ".startswith(f"{curto} ")


def repetidas(con, usuario: int) -> dict:
    """Partes do histórico sem conta e contas sem histórico: podem ser o mesmo dinheiro, contado duas vezes. Só sugere quando há uma candidata só."""
    partes = [p for p in _partes_sem_conta(con, usuario) if p["tem"] and p["saldo"]]
    contas = [c for c in regras.listar_contas(con, usuario) if not c["banco"] and c["tipo"] in PARTES]
    mes, separadas = _ultimo_mes(con, usuario), {tuple(x) for x in con.execute("SELECT chave, parte FROM partes_separadas WHERE usuario_id = ?", (usuario,))}
    sugestoes = {}
    for p in partes:
        if (normalizar(p["banco"]), p["parte"]) in separadas:
            continue
        do_tipo = [c for c in contas if c["tipo"] == p["parte"]]
        iguais = [c for c in do_tipo if _mesmo_banco(c, p)] or [c for c in do_tipo if p["saldo"] in (c["saldo"], c["saldo_inicial"])]
        if len(iguais) == 1:
            sugestoes[p["banco"], p["parte"]] = iguais[0]["id"]
    vezes = Counter(sugestoes.values())
    return dict(mes=mes, partes=[{k: p[k] for k in ("banco", "parte", "saldo")} | dict(sugestao=s if vezes[s := sugestoes.get((p["banco"], p["parte"]))] == 1 else None) for p in partes],
                contas=[{k: c[k] for k in ("id", "nome", "tipo", "saldo", "data_inicial")} | dict(movimento=_movimento(con, usuario, c["id"], f"{mes}-01")) for c in contas] if partes else [])


def juntar_repetidas(con, usuario: int, pares: list[dict]) -> None:
    """Cada parte é uma conta do app, que passa a partir da abertura, ou não é nenhuma delas. Nada é apagado."""
    with gravar(con):
        agora, ditos = repetidas(con, usuario), dados_dos_bancos(con, usuario)
        partes, livres = {(p["banco"], p["parte"]) for p in agora["partes"]}, {c["id"]: c["tipo"] for c in agora["contas"]}
        for e in pares:
            banco, parte, id_ = e["banco"], e["parte"], e["conta_id"]
            if (banco, parte) not in partes:
                raise Recusa("As contas mudaram. Abra esta tela de novo.", 409)
            partes.discard((banco, parte))
            if id_ is None:
                con.execute("INSERT INTO partes_separadas VALUES (?,?,?) ON CONFLICT DO NOTHING", (usuario, normalizar(banco), parte))
                continue
            if livres.pop(id_, None) != parte:
                raise Recusa("Escolha uma conta do mesmo tipo para cada linha, sem repetir.")
            _juntar(con, usuario, id_, banco, ditos.get(banco, _vazio(banco)), parte)
        # o outro tipo da mesma conta acompanha, quando está zerado: assim a próxima abertura também chega nele
        for banco in {e["banco"] for e in pares if e["conta_id"] is not None}:
            contas = regras.listar_contas(con, usuario)
            grupo = next(c["grupo"] for c in contas if c["banco"] == banco)
            for c in contas:
                if c["grupo"] == grupo and not c["banco"] and c["tipo"] in PARTES and not c["saldo"] and c["tipo"] not in {x["parte"] for x in contas if x["banco"] == banco}:
                    _ligar_parte(con, usuario, c["id"], banco, c["tipo"])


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
    return dict(conta=c["nome"], conta_id=c["id"], esperado=esperado, abertura=c["abertura"]["saldo"], diferenca=diferenca) if diferenca else None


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
    # conta que já existia e não está no histórico: o que ela tinha no dia 1º. Sem isso, pareceria dinheiro novo
    fora = sum(c["saldo_inicial"] + _movimento(con, usuario, c["id"], "", f"{mes}-01") for c in regras.listar_contas(con, usuario) if not c["abertura"] and c["data_inicial"] < f"{mes}-01")
    meses = con.execute("SELECT mes, sum(saldo) FROM saldos_mensais WHERE usuario_id = ? GROUP BY mes ORDER BY mes DESC LIMIT 13", (usuario,)).fetchall()
    return dict(mes=mes, **partes, desde=desde, faltam=faltam, fora=fora, meses=[list(m) for m in reversed(meses)])


def para_hoje(con, usuario: int) -> dict:
    """O que Hoje mostra do histórico: de onde vem o saldo, o que não bate e o patrimônio."""
    contas, mes = regras.listar_contas(con, usuario), datas.hoje().isoformat()[:7]
    ligadas, do_dia = [c for c in contas if c["abertura"]], [c for c in contas if c["dia_a_dia"]]
    dia = None
    if any(c["abertura"] for c in do_dia):
        somas = dict.fromkeys(("receita", "gasto", "outros"), 0)
        for tipo, valor in con.execute("""SELECT CASE WHEN l.reembolso = 1 THEN 'gasto' ELSE l.tipo END, sum(l.valor) FROM lancamentos l JOIN contas c ON c.usuario_id = l.usuario_id AND c.id = l.conta_id
                WHERE l.usuario_id = ? AND c.dia_a_dia = 1 AND c.arquivada_em IS NULL AND l.situacao = 'realizado' AND l.excluido_em IS NULL
                AND l.data >= ? GROUP BY 1""", (usuario, f"{mes}-01")):
            somas[tipo if tipo in somas else "outros"] += valor
        dia = dict(mes=mes, partida=sum(c["saldo"] for c in do_dia) - sum(somas.values()), entradas=somas["receita"], gastos=-somas["gasto"], outros=somas["outros"],
                   faltam=sum(1 for c in do_dia if c["abertura"] and c["abertura"]["mes"] < mes))
    ha_ligada = any(c["banco"] and c["parte"] == "corrente" and c["dia_a_dia"] for c in contas)
    return dict(dia=dia, diferencas=[d for c in ligadas if c["parte"] == "corrente" and c["abertura"]["mes"] == mes and (d := _diferenca(con, usuario, c))],
                patrimonio=_patrimonio(con, usuario), repetidas=sum(1 for p in repetidas(con, usuario)["partes"] if p["sugestao"]), a_escolher=0 if ha_ligada else sum(1 for b in opcoes(con, usuario)["bancos"] if b["saldo"]))
