"""Investimentos conectados: escolha do que trazer, busca diária, conferência e o mesmo banco em dois serviços.

As regras estão em docs/plano-investimentos.md. Cada serviço (belvo.py, pluggy.py) só sabe se conectar e ler.
"""
import json
import re
import threading
import unicodedata
from contextlib import closing
from datetime import datetime, timedelta
from decimal import Decimal

from . import belvo, datas, investimentos_simulados, pluggy
from .banco import conectar, gravar
from .conexao import TIPOS, Desconectou, Falha, PrecisaEntrar, centavos, disponivel, log
from .config import Config
from .regras import Recusa

SERVICOS = {"belvo": belvo, "pluggy": pluggy}
HORA_DA_BUSCA, TENTAR_DE_NOVO = 6, timedelta(hours=1)
DIFERENCA = 0.05  # o mesmo investimento, lido em dias diferentes por cada serviço
SEM_NOME = {"meupluggy", "pluggypassport", "pluggy", "instituicao"}  # o serviço não disse qual é o banco
PALAVRAS_VAZIAS = set("banco bco bank s a sa ltda pessoa fisica pf investimento investimentos instituicao de pagamento".split())


# ---------- conectar ----------

def ligar(con, usuario: int, servico: str, cifrada: bytes, segredo_em: str | None = None) -> None:
    con.execute("""INSERT INTO conexoes (usuario_id, servico, autorizacao, segredo_em) VALUES (?,?,?,?) ON CONFLICT (usuario_id, servico)
        DO UPDATE SET autorizacao=excluded.autorizacao, segredo_em=excluded.segredo_em, tentativa=NULL, problema=NULL""", (usuario, servico, cifrada, segredo_em))


def desligar(con, usuario: int, servico: str) -> None:
    """Apaga a autorização, as escolhas e o que estava por conferir. O que foi gravado continua."""
    with gravar(con):
        for tabela in ("conexoes", "opcoes"):
            con.execute(f"DELETE FROM {tabela} WHERE usuario_id=? AND servico=?", (usuario, servico))
        con.execute("DELETE FROM investimentos WHERE usuario_id=? AND servico=? AND situacao<>'gravado'", (usuario, servico))


# ---------- o mesmo banco nos dois ----------

def _nucleo(nome: str) -> frozenset[str]:
    palavras = re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower())
    return frozenset(p for p in palavras if p not in PALAVRAS_VAZIAS) or frozenset(palavras)


def _repetidos(um: list[dict], outro: list[dict]) -> int:
    """Quantos investimentos parecem os mesmos: valor próximo e o mesmo vencimento ou nome. Zero se for pouco para desconfiar."""
    nome = lambda i: " ".join(i["nome"].lower().split())
    livres, iguais = [i for i in outro if i["valor"]], 0
    for a in (i for i in um if i["valor"]):
        b = next((b for b in livres if abs(a["valor"] - b["valor"]) <= DIFERENCA * max(a["valor"], b["valor"])
                  and (nome(a) == nome(b) or a["vencimento"] and a["vencimento"] == b["vencimento"])), None)
        if b:
            livres.remove(b)
            iguais += 1
    return iguais if iguais >= 2 or iguais * 2 >= min(len(um), len(outro)) else 0


def casar(nomes: dict[tuple[str, str], str], respostas: dict[tuple[str, str], str], itens: dict[tuple[str, str], list[dict]] = {}) -> list[tuple[str, str]]:
    """Pares (belvo, pluggy) que parecem o mesmo banco e ainda não foram respondidos.

    Os mesmos investimentos valem mais que o nome, e nome igual ganha de nome parecido."""
    b = {c: _nucleo(n) for (s, c), n in nomes.items() if s == "belvo"}
    p = {c: _nucleo(n) for (s, c), n in nomes.items() if s == "pluggy"}
    usados = {lado for par, fonte in respostas.items() if fonte != "nenhum" for lado in (("belvo", par[0]), ("pluggy", par[1])) if set(par) <= {*b, *p}}
    pares = []
    parecidos = {(i, j): _repetidos(itens.get(("belvo", i), []), itens.get(("pluggy", j), [])) for i in b for j in p if (i, j) not in respostas}
    for i, j in sorted((par for par, n in parecidos.items() if n), key=lambda par: (-parecidos[par], par)):
        if not {("belvo", i), ("pluggy", j)} & usados:
            usados |= {("belvo", i), ("pluggy", j)}
            pares.append((i, j))
    for igual in (lambda x, y: x == y, lambda x, y: x < y or y < x):
        novos = [(i, j) for i in b for j in p if (i, j) not in respostas and ("belvo", i) not in usados and ("pluggy", j) not in usados and igual(b[i], p[j])]
        usados |= {lado for i, j in novos for lado in (("belvo", i), ("pluggy", j))}
        pares += novos
    return sorted(pares)


def _itens(con, usuario: int) -> dict[tuple[str, str], list[dict]]:
    """O que está gravado ou por conferir em cada banco, sem contar duas vezes o que mudou de valor."""
    tipos = {(l["servico"], l["conexao"], l["tipo"]): json.loads(l["itens"]) for l in
             con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND situacao IN ('conferir','gravado') ORDER BY situacao DESC", (usuario,))}
    bancos = {}
    for (servico, conexao, _), lista in tipos.items():
        bancos.setdefault((servico, conexao), []).extend(lista)
    return bancos


def _pares(con, usuario: int) -> dict[tuple[str, str], str | None]:
    """Só vale enquanto os dois lados têm algo no app. Fonte vazia: falta a pessoa dizer."""
    nomes = {(l["servico"], l["conexao"]): l["instituicao"] for l in con.execute("""SELECT servico, conexao, instituicao FROM opcoes WHERE usuario_id=:u
        UNION SELECT servico, conexao, instituicao FROM investimentos WHERE usuario_id=:u AND situacao='gravado'""", {"u": usuario})}
    respostas = {(l["belvo"], l["pluggy"]): l["fonte"] for l in con.execute("SELECT * FROM mesmo_banco WHERE usuario_id=?", (usuario,))
                 if ("belvo", l["belvo"]) in nomes and ("pluggy", l["pluggy"]) in nomes}
    return respostas | dict.fromkeys(casar(nomes, respostas, _itens(con, usuario)))


def _impedida(pares: dict, servico: str, conexao: str) -> bool:
    return any(par[servico == "pluggy"] == conexao and fonte not in (servico, "nenhum") for par, fonte in pares.items())


def mesmo_banco(con, usuario: int, id_belvo: str, id_pluggy: str, fonte: str) -> None:
    """Diz se são o mesmo banco e de onde trazer. O outro lado sai do app na mesma hora, e as escolhas passam para o que ficou."""
    lados = {"belvo": id_belvo, "pluggy": id_pluggy}
    with gravar(con):
        for s, c in lados.items():
            if not con.execute("""SELECT 1 FROM opcoes WHERE usuario_id=:u AND servico=:s AND conexao=:c UNION ALL
                    SELECT 1 FROM investimentos WHERE usuario_id=:u AND servico=:s AND conexao=:c AND situacao='gravado'""", dict(u=usuario, s=s, c=c)).fetchone():
                raise Recusa("Esse banco não está mais na lista. Atualize a página.", 404)
        con.execute("INSERT INTO mesmo_banco (usuario_id,belvo,pluggy,fonte) VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET fonte=excluded.fonte", (usuario, id_belvo, id_pluggy, fonte))
        if fonte == "nenhum":
            return
        sai = "belvo" if fonte == "pluggy" else "pluggy"
        if not _impedida(_pares(con, usuario), fonte, lados[fonte]):
            con.execute("""UPDATE opcoes SET escolhida=1 WHERE usuario_id=:u AND servico=:fica AND conexao=:cf AND tipo IN
                (SELECT tipo FROM opcoes WHERE usuario_id=:u AND servico=:sai AND conexao=:cs AND escolhida=1
                 UNION SELECT tipo FROM investimentos WHERE usuario_id=:u AND servico=:sai AND conexao=:cs AND situacao='gravado')""",
                        dict(u=usuario, fica=fonte, cf=lados[fonte], sai=sai, cs=lados[sai]))
        con.execute("UPDATE opcoes SET escolhida=0 WHERE usuario_id=? AND servico=? AND conexao=?", (usuario, sai, lados[sai]))
        con.execute("DELETE FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=?", (usuario, sai, lados[sai]))


# ---------- busca ----------

_correndo: set[tuple] = set()
_trava = threading.Lock()


def buscando(config: Config, usuario: int, servico: str) -> bool:
    return (config.banco, usuario, servico) in _correndo


def _reservar(config: Config, usuario: int, servico: str) -> bool:
    with _trava:
        if buscando(config, usuario, servico):
            return False
        _correndo.add((config.banco, usuario, servico))
        return True


def _buscar_e_soltar(config: Config, usuario: int, servico: str) -> None:
    try:
        _buscar(config, usuario, servico)
    finally:
        with _trava:
            _correndo.discard((config.banco, usuario, servico))


def rodar(config: Config, usuario: int, *servicos: str) -> None:
    """Busca agora e espera terminar. Uma por vez para cada pessoa e serviço."""
    for s in servicos or SERVICOS:
        if _reservar(config, usuario, s):
            _buscar_e_soltar(config, usuario, s)


def iniciar(config: Config, usuario: int, *servicos: str) -> None:
    """Busca sem prender a tela."""
    for s in servicos or SERVICOS:
        if _reservar(config, usuario, s):
            threading.Thread(target=_buscar_e_soltar, args=(config, usuario, s), daemon=True).start()


def _buscar(config: Config, usuario: int, servico: str) -> None:
    onde = "WHERE usuario_id=? AND servico=? AND autorizacao=?"
    with closing(conectar(config.banco)) as con:
        linha = con.execute("SELECT autorizacao, problema FROM conexoes WHERE usuario_id=? AND servico=?", (usuario, servico)).fetchone()
        if not linha or not linha["autorizacao"] or linha["problema"] == "entrar":
            return
        cifrada = linha["autorizacao"]
        con.execute(f"UPDATE conexoes SET tentativa=? {onde}", (datas._agora().isoformat(), usuario, servico, cifrada))
        try:
            if config.simulado:
                bancos, grupos = investimentos_simulados.dados(servico)
            else:
                cifrada, bancos, grupos = SERVICOS[servico].ler(con, config, usuario, cifrada)
            _preparar(con, usuario, servico, cifrada, bancos, grupos)
        except PrecisaEntrar:
            # do Pluggy, os códigos continuam guardados: só o segredo precisa ser colado de novo
            con.execute(f"UPDATE conexoes SET problema='entrar', autorizacao=CASE servico WHEN 'belvo' THEN NULL ELSE autorizacao END {onde}", (usuario, servico, cifrada))
            log.warning("%s: uma pessoa precisa entrar de novo", servico)
        except Desconectou:
            pass
        except Exception as e:
            con.execute("UPDATE conexoes SET problema='falha' WHERE usuario_id=? AND servico=? AND autorizacao IS NOT NULL AND problema IS NOT 'entrar'", (usuario, servico))
            log.warning("%s: a busca falhou (%s)", servico, f"{type(e).__name__}: {e}" if isinstance(e, Falha) else type(e).__name__)


def _herdar(con, usuario: int, servico: str, bancos: dict, grupos: dict) -> None:
    """Banco conectado de novo ganha outro código. Com nome igual e sem dúvida, as escolhas e os valores passam para o código novo.

    Quando o serviço não diz o nome do banco, só os mesmos investimentos provam que é ele."""
    antes = _itens(con, usuario)
    chegou = lambda c: [i for (conexao, _), lista in grupos.items() if conexao == c for i in lista]
    conhecidos = {l["conexao"]: _nucleo(l["instituicao"]) for l in con.execute("""SELECT conexao, instituicao FROM opcoes WHERE usuario_id=:u AND servico=:s
        UNION SELECT conexao, instituicao FROM investimentos WHERE usuario_id=:u AND servico=:s""", dict(u=usuario, s=servico))}
    sumiram = {c: n for c, n in conhecidos.items() if c not in bancos}
    novos = {c: _nucleo(b["nome"]) for c, b in bancos.items() if c not in conhecidos}
    for velho, nome in sumiram.items():
        sem_nome = bool(nome & SEM_NOME)
        iguais = [c for c, n in novos.items() if n == nome and (not sem_nome or _repetidos(antes.get((servico, velho), []), chegou(c)))]
        if len(iguais) == 1 and (sem_nome or list(sumiram.values()).count(nome) == 1):
            del novos[iguais[0]]
            for tabela in ("opcoes", "investimentos"):
                con.execute(f"UPDATE {tabela} SET conexao=? WHERE usuario_id=? AND servico=? AND conexao=?", (iguais[0], usuario, servico, velho))
            con.execute(f"UPDATE mesmo_banco SET {servico}=? WHERE usuario_id=? AND {servico}=?", (iguais[0], usuario, velho))


def _dinheiro(itens: list[dict]) -> list[tuple]:
    """O que pede conferência. Cotação, quantidade e compras só acompanham."""
    return [(i["nome"], i["valor"], i["vencimento"]) for i in itens]


def _manter_compras(itens: list[dict], *antes: list[dict]) -> None:
    """Quando as compras não vieram, valem as da última busca. Nome repetido não diz de qual é."""
    unico = lambda lista, nome: iguais[0] if len(iguais := [i for i in lista if i["nome"] == nome]) == 1 else None
    for i in itens:
        if "compras" in i.get("detalhe", {}) and i["detalhe"]["compras"] is None and unico(itens, i["nome"]):
            i["detalhe"]["compras"] = next((c for lista in antes if (velho := unico(lista, i["nome"])) and (c := velho.get("detalhe", {}).get("compras")) is not None), None)


def _preparar(con, usuario: int, servico: str, cifrada: bytes, bancos: dict, grupos: dict) -> None:
    """Guarda o que mudou, só do que foi escolhido, à espera de conferência."""
    agora = datas._agora().isoformat()
    estado = lambda conexao: bancos.get(conexao, {}).get("estado")

    with gravar(con):
        if not con.execute("SELECT 1 FROM conexoes WHERE usuario_id=? AND servico=? AND autorizacao=?", (usuario, servico, cifrada)).fetchone():
            raise Desconectou
        _herdar(con, usuario, servico, bancos, grupos)
        for conexao, tipo in grupos:
            con.execute("INSERT INTO opcoes (usuario_id,servico,conexao,instituicao,tipo) VALUES (?,?,?,?,?) ON CONFLICT DO UPDATE SET instituicao=excluded.instituicao",
                        (usuario, servico, conexao, bancos.get(conexao, {}).get("nome", "Instituição"), tipo))
        problema, ocupada = None, False
        for o in con.execute("SELECT * FROM opcoes WHERE usuario_id=? AND servico=?", (usuario, servico)).fetchall():
            chave = (usuario, servico, o["conexao"], o["tipo"])
            itens = grupos.get(chave[2:], [])
            if not o["escolhida"]:
                if not itens and estado(o["conexao"]) in ("valida", None):
                    con.execute("DELETE FROM opcoes WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=?", chave)
                continue
            if estado(o["conexao"]) == "ocupada":
                ocupada = True
                continue
            if estado(o["conexao"]) != "valida":
                problema = "instituicao"
                continue
            quando = bancos[o["conexao"]]["quando"] or agora
            atual = {l["situacao"]: l for l in con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=?", chave)}
            guardados = {s: json.loads(l["itens"]) for s, l in atual.items()}
            _manter_compras(itens, guardados.get("conferir", []), guardados.get("gravado", []))
            novo = (sum(i["valor"] or 0 for i in itens), json.dumps(itens, ensure_ascii=False))
            igual = lambda s: s in atual and _dinheiro(guardados[s]) == _dinheiro(itens)
            detalhar = lambda s: con.execute("UPDATE investimentos SET quando=?, itens=? WHERE id=?", (quando, novo[1], atual[s]["id"]))
            if igual("conferir") and not igual("gravado"):
                detalhar("conferir")
                continue
            con.execute("DELETE FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=? AND situacao='conferir'", chave)
            if igual("gravado"):
                detalhar("gravado")
            elif itens or "gravado" in atual:
                con.execute("INSERT INTO investimentos (usuario_id,servico,conexao,tipo,instituicao,situacao,quando,total,itens) VALUES (?,?,?,?,?,'conferir',?,?,?)",
                            (*chave, bancos[o["conexao"]]["nome"], quando, *novo))
        # com um banco ainda atualizando, o dia não conta como buscado: tenta de novo em uma hora
        con.execute("UPDATE conexoes SET buscado=CASE WHEN ? THEN buscado ELSE ? END, problema=? WHERE usuario_id=? AND servico=?", (ocupada, agora, problema, usuario, servico))


def diaria(config: Config, parar=lambda: False) -> None:
    """Uma busca por dia para quem escolheu algo. Se falhar, tenta de novo depois de uma hora."""
    agora = datas._agora()
    if not disponivel(config) or agora.astimezone(datas.BRASILIA).hour < HORA_DA_BUSCA:
        return
    with closing(conectar(config.banco)) as con:
        linhas = con.execute("""SELECT c.usuario_id, c.servico, c.tentativa, c.buscado, u.email FROM conexoes c JOIN usuarios u ON u.id=c.usuario_id WHERE autorizacao IS NOT NULL AND problema IS NOT 'entrar'
            AND EXISTS (SELECT 1 FROM opcoes o WHERE o.usuario_id=c.usuario_id AND o.servico=c.servico AND o.escolhida=1)""").fetchall()
    for l in linhas:
        if parar():
            return
        if l["email"] not in config.emails:  # quem saiu da lista não entra mais no app, e a busca para junto
            continue
        hoje = l["buscado"] and datetime.fromisoformat(l["buscado"]).astimezone(datas.BRASILIA).date() == agora.astimezone(datas.BRASILIA).date()
        if not hoje and not (l["tentativa"] and agora - datetime.fromisoformat(l["tentativa"]) < TENTAR_DE_NOVO):
            rodar(config, l["usuario_id"], l["servico"])


# ---------- o que a tela usa ----------

def resumir_compras(compras: list[dict], quantidade: str | None) -> dict:
    """Quanto as compras e vendas somam e o preço médio, em centavos. Sem o histórico completo, não há preço médio."""
    tem, custo, completo = Decimal(0), Decimal(0), True
    for c in compras:
        q = Decimal(c["quantidade"])
        if not c["venda"]:
            tem, custo = tem + q, custo + c["total"]
        elif q > tem:  # vendeu o que não consta: falta o começo
            tem, completo = tem - q, False
        else:
            tem, custo = tem - q, custo - custo * q / tem
    completo = completo and tem > 0 and quantidade is not None and tem == Decimal(quantidade)
    return dict(soma=f"{tem.normalize():f}", medio=centavos(custo / tem / 100) if completo else None)


def _detalhado(item: dict) -> dict:
    d = item.get("detalhe")
    return item if not d or "compras" not in d else item | {"detalhe": d | resumir_compras(d["compras"] or [], d["quantidade"])}


def _publico(l) -> dict:
    itens = json.loads(l["itens"])
    return dict(id=l["id"], servico=l["servico"], conexao=l["conexao"], instituicao=l["instituicao"], tipo=l["tipo"], nome=TIPOS[l["tipo"]], quando=l["quando"], total=l["total"], itens=[_detalhado(i) for i in itens],
                posicao=min((i["posicao"] for i in itens if i.get("posicao")), default=None))


def gravados(con, usuario: int) -> list[dict]:
    return [_publico(l) for l in con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND situacao='gravado' ORDER BY instituicao, servico, tipo", (usuario,))]


def _conexao(con, config: Config, usuario: int, servico: str) -> dict:
    c = con.execute("SELECT * FROM conexoes WHERE usuario_id=? AND servico=?", (usuario, servico)).fetchone()
    situacao = "desligado" if not disponivel(config) else "conectar" if not c else "entrar" if c["problema"] == "entrar" or not c["autorizacao"] else "conectado"
    d = dict(situacao=situacao, buscando=buscando(config, usuario, servico), buscado=c and c["buscado"], problema=c and c["problema"] if situacao == "conectado" else None)
    return d | (pluggy.detalhes(config, c) if servico == "pluggy" else {})


def ver(con, config: Config, usuario: int) -> dict:
    antes = {(l["servico"], l["conexao"], l["tipo"]): l["total"] for l in con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND situacao='gravado'", (usuario,))}
    bancos = {(l["servico"], l["conexao"]): l["instituicao"] for l in con.execute("""SELECT servico, conexao, instituicao FROM opcoes WHERE usuario_id=:u
        UNION SELECT servico, conexao, instituicao FROM investimentos WHERE usuario_id=:u AND situacao='gravado'""", {"u": usuario})}
    return dict(
        simulado=config.simulado, conexoes={s: _conexao(con, config, usuario, s) for s in SERVICOS},
        bancos=[dict(servico=s, conexao=c, nome=n) for (s, c), n in sorted(bancos.items(), key=lambda b: (b[1], b[0]))],
        pares=[dict(belvo=b, pluggy=p, fonte=fonte) for (b, p), fonte in _pares(con, usuario).items() if fonte != "nenhum"],
        opcoes=[dict(servico=o["servico"], conexao=o["conexao"], instituicao=o["instituicao"], tipo=o["tipo"], nome=TIPOS[o["tipo"]], escolhida=bool(o["escolhida"]))
                for o in con.execute("SELECT * FROM opcoes WHERE usuario_id=? ORDER BY instituicao, servico, conexao, tipo", (usuario,))],
        conferir=[_publico(l) | {"antes": antes.get((l["servico"], l["conexao"], l["tipo"]))}
                  for l in con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND situacao='conferir' ORDER BY instituicao, servico, tipo", (usuario,))])


def escolher(con, usuario: int, servico: str, conexao: str, tipo: str, escolhida: bool) -> None:
    chave = (usuario, servico, conexao, tipo)
    with gravar(con):
        if escolhida and _impedida(_pares(con, usuario), servico, conexao):
            raise Recusa("Este banco está nos dois serviços. Diga antes de onde trazer.", 409)
        if not con.execute("UPDATE opcoes SET escolhida=? WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=?", (escolhida, *chave)).rowcount:
            raise Recusa("Esse investimento não está mais na lista. Atualize a página.", 404)
        if not escolhida:
            con.execute("DELETE FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=?", chave)


def excluir(con, usuario: int, id_: int) -> None:
    """Tira do app e deixa de trazer."""
    with gravar(con):
        l = con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND id=? AND situacao='gravado'", (usuario, id_)).fetchone()
        if not l:
            raise Recusa("Investimento não encontrado.", 404)
        chave = (usuario, l["servico"], l["conexao"], l["tipo"])
        con.execute("DELETE FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=?", chave)
        con.execute("UPDATE opcoes SET escolhida=0 WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=?", chave)


def _da_pessoa(con, usuario: int, ids: list[int], situacao: str) -> list:
    linhas = [con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND id=? AND situacao=?", (usuario, i, situacao)).fetchone() for i in dict.fromkeys(ids)]
    if None in linhas:
        raise Recusa("Os valores mudaram desde que a tela abriu. Confira de novo.", 409)
    return linhas


def _mudar(con, linha, para: str) -> None:
    con.execute("DELETE FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=? AND situacao=?", (linha["usuario_id"], linha["servico"], linha["conexao"], linha["tipo"], para))
    con.execute("UPDATE investimentos SET situacao=? WHERE id=?", (para, linha["id"]))


def _vizinho(con, l, situacao: str):
    return con.execute("SELECT * FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=? AND situacao=?", (l["usuario_id"], l["servico"], l["conexao"], l["tipo"], situacao)).fetchone()


def confirmar(con, usuario: int, ids: list[int]) -> None:
    with gravar(con):
        linhas, pares = _da_pessoa(con, usuario, ids, "conferir"), _pares(con, usuario)
        if any(_impedida(pares, l["servico"], l["conexao"]) for l in linhas):
            raise Recusa("Um banco parece estar nos dois serviços. Diga antes de onde trazer.", 409)
        for l in linhas:
            con.execute("DELETE FROM investimentos WHERE usuario_id=? AND servico=? AND conexao=? AND tipo=? AND situacao='anterior'", (usuario, l["servico"], l["conexao"], l["tipo"]))
            if velho := _vizinho(con, l, "gravado"):
                _mudar(con, velho, "anterior")
            _mudar(con, l, "gravado")


def desfazer(con, usuario: int, ids: list[int]) -> None:
    with gravar(con):
        for l in _da_pessoa(con, usuario, ids, "gravado"):
            if _vizinho(con, l, "conferir"):  # uma busca mais nova já chegou: vale ela
                con.execute("DELETE FROM investimentos WHERE id=?", (l["id"],))
            else:
                _mudar(con, l, "conferir")
            if velho := _vizinho(con, l, "anterior"):
                _mudar(con, velho, "gravado")
