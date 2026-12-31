"""Pluggy: confere os códigos do acesso pessoal e lê os investimentos.

As regras estão em docs/plano-investimentos.md. Só leitura: a entrada (/auth), o banco (/items) e os investimentos.
"""
import json
import re
from collections import Counter
from datetime import date, timedelta
from urllib.parse import parse_qs

import httpx

from . import conexao, datas
from .conexao import Falha, PrecisaEntrar, centavos, cifrar, decifrar, decimal, em_ordem, limpo, vencimento
from .config import Config
from .regras import Recusa

API = "https://api.pluggy.ai"
VALIDADE, AVISAR = timedelta(days=180), timedelta(days=20)
MAXIMO_DE_PAGINAS = 500
CODIGO = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
GENERICOS = {"meupluggy", "pluggypassport", "pluggy"}  # investimentos.SEM_NOME tem os mesmos
SUBTIPOS = {s: tipo for tipo, lista in {
    "TREASURY_BOND": "TREASURY", "FIXED_INCOME_BANKING": "CDB LCI LCA LC LF", "FIXED_INCOME_CREDIT": "CRI CRA CORPORATE_DEBT DEBENTURES", "PREVIDENCIA": "RETIREMENT", "COE": "STRUCTURED_NOTE",
    "VARIABLE_INCOME": "STOCK ETF REAL_ESTATE_FUND BDR DERIVATIVES OPTION FI_INFRA FI_AGRO",
    "INVESTMENT_FUND": "INVESTMENT_FUND MULTIMARKET_FUND FIXED_INCOME_FUND STOCK_FUND ETF_FUND OFFSHORE_FUND FIP_FUND EXCHANGE_FUND"}.items() for s in lista.split()}
CLASSES = {"EQUITY": "VARIABLE_INCOME", "ETF": "VARIABLE_INCOME", "MUTUAL_FUND": "INVESTMENT_FUND", "SECURITY": "PREVIDENCIA", "COE": "COE"}
PELO_NOME = {"tesouro": "TREASURY_BOND", "cdb": "FIXED_INCOME_BANKING", "lci": "FIXED_INCOME_BANKING", "lca": "FIXED_INCOME_BANKING", "cri": "FIXED_INCOME_CREDIT", "cra": "FIXED_INCOME_CREDIT",
             "debenture": "FIXED_INCOME_CREDIT", "debênture": "FIXED_INCOME_CREDIT"}


class CodigosRecusados(PrecisaEntrar):
    def __init__(self, vencido: bool):
        self.vencido = vencido


# ---------- conversa com o Pluggy ----------

def _entrar(http: httpx.Client, client_id: str, segredo: str) -> dict:
    """A chave de acesso dura 2 horas e nunca é gravada."""
    r = http.post(API + "/auth", json=dict(clientId=client_id, clientSecret=segredo))
    corpo = r.json() if "json" in r.headers.get("content-type", "") else {}
    if r.status_code in (400, 401):
        raise CodigosRecusados(corpo.get("codeDescription") == "CLIENT_SECRET_EXPIRED")
    if r.status_code != 200 or not corpo.get("apiKey"):
        raise Falha(f"autorização respondeu {r.status_code}")
    return {"X-API-KEY": corpo["apiKey"]}


def _banco(http: httpx.Client, chave: dict, item: str) -> dict | None:
    r = http.get(f"{API}/items/{item}", headers=chave)
    if r.status_code in (400, 404):
        return None
    if r.status_code != 200:
        raise Falha(f"banco respondeu {r.status_code}")
    return r.json()


def _listar(http: httpx.Client, chave: dict, item: str) -> list[dict]:
    """Todas as páginas ou nada."""
    itens, pedido, vistos = [], dict(itemId=item), set()
    for _ in range(MAXIMO_DE_PAGINAS):
        r = http.get(API + "/v2/investments", params=pedido, headers=chave)
        if r.status_code != 200:
            raise Falha(f"investimentos respondeu {r.status_code}")
        d = r.json()
        itens += d["results"]
        if not d.get("next"):
            return itens
        depois = parse_qs(d["next"].lstrip("?")).get("after", [""])[0]
        if not depois or depois in vistos:
            break
        vistos.add(depois)
        pedido["after"] = depois
    raise Falha("a lista não terminou")


def ler(con, config: Config, usuario: int, cifrada: bytes) -> tuple[bytes, dict, dict]:
    """Autorização em uso, bancos e investimentos agrupados."""
    d = json.loads(decifrar(config, cifrada))
    bancos, itens = {}, []
    with conexao.http() as http:
        chave = _entrar(http, d["client_id"], d["segredo"])
        for item in d["itens"]:
            b = _banco(http, chave, item)
            if b is None:
                continue
            estado = _estado(b)
            meus = _listar(http, chave, item) if estado == "valida" else []
            bancos[item] = dict(nome=_nome(b, meus), estado=estado, quando=_quando(b))
            itens += [i | dict(itemId=item) for i in meus]
    return cifrada, bancos, separar(itens)


# ---------- colar os códigos ----------

def _guardado(config: Config, linha) -> dict:
    try:
        return json.loads(decifrar(config, linha["autorizacao"])) if linha and linha["autorizacao"] else {}
    except PrecisaEntrar:
        return {}


def conferir(con, config: Config, usuario: int, client_id: str, segredo: str, itens: list[str]) -> tuple[bytes, str]:
    """Testa os códigos antes de guardar. Devolve a autorização cifrada e o dia em que o segredo foi colado."""
    client_id, segredo, itens = client_id.strip(), segredo.strip(), list(dict.fromkeys(i.strip().lower() for i in itens if i.strip()))
    linha = con.execute("SELECT * FROM conexoes WHERE usuario_id=? AND servico='pluggy'", (usuario,)).fetchone()
    antes = _guardado(config, linha)
    if not client_id or not itens:
        raise Recusa("Preencha o Client ID e o código de pelo menos um banco.")
    if not segredo:
        if antes.get("client_id") != client_id or linha["problema"] == "entrar":
            raise Recusa("Cole o Client Secret.")
        segredo = antes["segredo"]
    if ruim := next((n for n, i in enumerate(itens, 1) if not CODIGO.fullmatch(i)), None):
        raise Recusa(f"O {ruim}º código de banco não parece um itemId. Copie de novo no Pluggy.")
    try:
        with conexao.http() as http:
            chave = _entrar(http, client_id, segredo)
            faltam = [n for n, i in enumerate(itens, 1) if _banco(http, chave, i) is None]
    except CodigosRecusados as e:
        raise Recusa("O Client Secret venceu. Crie outro no Pluggy e cole aqui." if e.vencido else "O Pluggy não aceitou o Client ID ou o Client Secret. Copie os dois de novo.")
    except (Falha, httpx.HTTPError, ValueError):
        raise Recusa("O Pluggy não respondeu como esperado. Tente de novo daqui a pouco.", 502)
    if faltam:
        raise Recusa(f"O Pluggy não encontrou o {faltam[0]}º banco da lista. Confira o código e se ele aparece como disponível na API.")
    desde = linha["segredo_em"] if antes.get("segredo") == segredo else datas.hoje().isoformat()
    return cifrar(config, json.dumps(dict(client_id=client_id, segredo=segredo, itens=itens))), desde


def detalhes(config: Config, linha) -> dict:
    """Para a pessoa rever os códigos. O segredo nunca volta para a tela."""
    d = _guardado(config, linha)
    ate = date.fromisoformat(linha["segredo_em"]) + VALIDADE if linha and linha["segredo_em"] else None
    return dict(client_id=d.get("client_id", ""), itens=d.get("itens", []), trocar_ate=ate and ate.isoformat(), vencendo=bool(ate and datas.hoje() >= ate - AVISAR))


# ---------- leitura dos investimentos ----------

def _investimentos(b: dict) -> dict:
    return (b.get("statusDetail") or {}).get("investments") or {}


def _estado(b: dict) -> str:
    if b.get("status") in ("UPDATING", "MERGING"):
        return "ocupada"
    return "valida" if b.get("status") == "UPDATED" and _investimentos(b).get("isUpdated") is not False else "vencida"


def _quando(b: dict) -> str | None:
    return _investimentos(b).get("lastUpdatedAt") or b.get("lastUpdatedAt") or b.get("updatedAt")


def _nome(b: dict, itens: list[dict]) -> str:
    """O acesso pessoal pode vir com o nome do próprio Pluggy. Nesse caso vale o banco que guarda os investimentos."""
    nome = limpo((b.get("connector") or {}).get("name"), tamanho=80)
    if nome and re.sub(r"\W", "", nome).lower() not in GENERICOS:
        return nome
    donos = Counter(n for i in itens if (n := limpo((i.get("institution") or {}).get("name"), tamanho=80)))
    return donos.most_common(1)[0][0] if donos else nome or "Instituição"


def _tipo(i: dict) -> str:
    primeira = (limpo(i.get("name")).lower().split() or [""])[0]
    return SUBTIPOS.get(i.get("subtype")) or CLASSES.get(i.get("type")) or (PELO_NOME.get(primeira) if i.get("type") == "FIXED_INCOME" else None) or "OUTROS"


def _valor(i: dict) -> int | None:
    """Em centavos: bruto, líquido ou quantidade vezes cota, nessa ordem. Bruto zerado com líquido informado vale o líquido."""
    bruto, liquido, quantidade, cota = (decimal(i.get(c)) for c in ("amount", "balance", "quantity", "value"))
    opcoes = (bruto or None, liquido, bruto, quantidade * cota if quantidade is not None and cota is not None else None)
    return centavos(next((v for v in opcoes if v is not None), None))


def separar(itens: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """Agrupa por banco e tipo, sem repetidos, sem posições encerradas e só em reais."""
    grupos = {}
    for i in {i["id"]: i for i in itens}.values():
        valor = _valor(i)
        if i.get("status") == "TOTAL_WITHDRAWAL" or i.get("currencyCode") not in (None, "BRL") or (valor == 0 and not decimal(i.get("quantity"))):
            continue
        grupos.setdefault((i["itemId"], _tipo(i)), []).append(dict(nome=limpo(i.get("name"), i.get("code"), "Sem nome"), valor=valor, vencimento=vencimento(i.get("dueDate"))))
    return em_ordem(grupos)
