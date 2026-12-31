"""Belvo: entrar no site deles, renovar a autorização e ler os investimentos.

As regras estão em docs/plano-investimentos.md. Nada de valor, nome de produto ou autorização vai para o registro do servidor.
"""
import base64
import hashlib
import json
import secrets
from datetime import datetime
from urllib.parse import urlencode

import httpx

from . import conexao, datas
from .conexao import TIPOS, Desconectou, Falha, PrecisaEntrar, centavos, cifrar, decifrar, decimal, dia, em_ordem, limpo, log, preco, quantia
from .config import Config

ENTRADA, SERVICO = "https://auth.panorama.belvo.com/oauth2", "https://panorama-mcp.belvo.com/mcp"
PAGINA, MAXIMO_DE_PAGINAS = 20, 500
ESPERA = 600  # segundos: o banco pode levar vários minutos para responder ao Belvo
_pedidos: dict[tuple, object] = {}  # dia do último pedido de posição nova, por banco


def ficha(config: Config) -> dict:
    """O Belvo lê este endereço para saber quem está pedindo acesso."""
    return dict(client_id=config.url + "/entrar/belvo/cliente.json", client_name=config.nome, client_uri=config.url, redirect_uris=[config.url + "/entrar/belvo/retorno"],
                grant_types=["authorization_code", "refresh_token"], response_types=["code"], token_endpoint_auth_method="none")


def comecar(config: Config, usuario: int) -> tuple[str, str]:
    """Endereço do Belvo e o que guardar no navegador até a volta."""
    estado, verificador = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    f = ficha(config)
    endereco = ENTRADA + "/authorize?" + urlencode(dict(response_type="code", client_id=f["client_id"], redirect_uri=f["redirect_uris"][0], scope="openid offline_access",
                                                        state=estado, code_challenge=desafio, code_challenge_method="S256", resource=SERVICO))
    return endereco, f"{estado}.{verificador}.{usuario}"


def _pedir_token(**dados) -> dict:
    with conexao.http() as c:
        r = c.post(ENTRADA + "/token", data=dados | {"resource": SERVICO})
    corpo = r.json() if "json" in r.headers.get("content-type", "") else {}
    if r.status_code == 400 and corpo.get("error") == "invalid_grant":
        raise PrecisaEntrar
    if r.status_code != 200 or not corpo.get("access_token"):
        raise Falha(f"autorização respondeu {r.status_code}")
    return corpo


def terminar(config: Config, usuario: int, guardado: str, estado: str, codigo: str) -> bytes | None:
    """Volta do Belvo. Devolve a autorização cifrada, ou nada se a conexão não foi feita."""
    partes = guardado.split(".")
    if len(partes) != 3 or not codigo or not secrets.compare_digest(partes[0].encode(), estado.encode()) or partes[2] != str(usuario):
        return None
    f = ficha(config)
    try:
        t = _pedir_token(grant_type="authorization_code", code=codigo, code_verifier=partes[1], client_id=f["client_id"], redirect_uri=f["redirect_uris"][0])
    except (PrecisaEntrar, Falha, httpx.HTTPError, ValueError) as e:
        log.warning("Belvo: a conexão não foi concluída (%s)", type(e).__name__)
        return None
    if not t.get("refresh_token"):
        log.warning("Belvo: a conexão veio sem autorização de renovar")
        return None
    return cifrar(config, t["refresh_token"])


def _renovar(con, config: Config, usuario: int, cifrada: bytes) -> tuple[bytes, str]:
    """Cada autorização de renovar vale uma vez: a nova é gravada antes de qualquer outra coisa."""
    atual = decifrar(config, cifrada)
    t = _pedir_token(grant_type="refresh_token", refresh_token=atual, client_id=ficha(config)["client_id"])
    nova = cifrar(config, t.get("refresh_token", atual))
    if not con.execute("UPDATE conexoes SET autorizacao=? WHERE usuario_id=? AND servico='belvo' AND autorizacao=?", (nova, usuario, cifrada)).rowcount:
        raise Desconectou
    return nova, t["access_token"]


class _Servico:
    def __init__(self, http: httpx.Client, acesso: str):
        self.http, self.numero = http, 0
        self.cabecalhos = {"Authorization": "Bearer " + acesso, "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
        self._enviar("initialize", dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="finup", version="1")))
        self._enviar("notifications/initialized", aviso=True)

    def _enviar(self, metodo: str, params: dict | None = None, aviso=False, espera=60):
        self.numero += 1
        corpo = {"jsonrpc": "2.0", "method": metodo} | ({"params": params} if params else {}) | ({} if aviso else {"id": self.numero})
        r = self.http.post(SERVICO, json=corpo, headers=self.cabecalhos, timeout=espera)
        if r.status_code not in (200, 202):
            raise Falha(f"consulta respondeu {r.status_code}")
        if sessao := r.headers.get("mcp-session-id"):
            self.cabecalhos["Mcp-Session-Id"] = sessao
        if aviso:
            return None
        partes = [l[5:] for l in r.text.split("\n") if l.startswith("data:")] if "event-stream" in r.headers.get("content-type", "") else [r.text]
        for m in map(json.loads, filter(str.strip, partes)):
            if m.get("id") == self.numero:
                if "result" not in m:
                    raise Falha("consulta recusada")
                return m["result"]
        raise Falha("consulta sem resposta")

    def listar(self, consulta: str) -> list[dict]:
        """Todas as páginas ou nada."""
        itens, cursor, tamanho, vistos = [], None, PAGINA, set()
        for _ in range(MAXIMO_DE_PAGINAS):
            r = self._enviar("tools/call", dict(name=consulta, arguments={"page_size": tamanho} | ({"cursor": cursor} if cursor else {})))
            texto = "".join(c.get("text", "") for c in r.get("content") or [])
            if r.get("isError"):
                if "too large" in texto and tamanho > 1:
                    tamanho //= 2
                    continue
                raise Falha("consulta com erro")
            d = r.get("structuredContent") or json.loads(texto)
            itens += d["items"]
            cursor = d.get("next_cursor")
            if not cursor:
                return itens
            if cursor in vistos:
                break
            vistos.add(cursor)
        raise Falha("a lista não terminou")


    def atualizar(self, banco: str) -> str:
        """Pede ao banco a posição de hoje. A janela curta gasta menos do limite mensal."""
        r = self._enviar("tools/call", dict(name="refresh_connection", arguments=dict(connection_id=banco, window="short")), espera=ESPERA)
        d = r.get("structuredContent") or {} if not r.get("isError") else {}
        texto = "".join(c.get("text", "") for c in r.get("content") or [])
        return str(d.get("status") or (json.loads(texto).get("status") if texto.startswith("{") else None) or "sem resposta")[:20]


def _de_antes(c: dict) -> bool:
    try:
        return datetime.fromisoformat(c["last_synced_at"]).astimezone(datas.BRASILIA).date() < datas.hoje()
    except (KeyError, TypeError, ValueError):
        return True


def _atualizar(config: Config, acesso: str, escolhidos: set[str]) -> bool:
    """O Belvo guarda uma cópia e só busca no banco quando alguém pede. São 30 pedidos por mês: no máximo um por dia para cada banco escolhido.

    Sem resposta do banco, vale a cópia. Devolve se algum pedido foi feito."""
    pediu = False
    with conexao.http() as http:
        s = _Servico(http, acesso)
        for c in s.listar("list_connections"):
            chave = (config.banco, c["connection_id"])
            if c["connection_id"] not in escolhidos or c.get("status") != "valid" or not _de_antes(c) or _pedidos.get(chave) == datas.hoje():
                continue
            pediu, _pedidos[chave] = True, datas.hoje()
            try:
                como = s.atualizar(c["connection_id"])
            except (Falha, httpx.HTTPError, ValueError, AttributeError) as e:
                como = type(e).__name__
            if como != "completed":
                log.warning("belvo: a posição nova de um banco não veio inteira (%s)", como)
    return pediu


def _ler_tudo(acesso: str) -> tuple[list[dict], list[dict]]:
    with conexao.http() as http:
        s = _Servico(http, acesso)
        return s.listar("list_connections"), s.listar("open_finance_list_investments")


def ler(con, config: Config, usuario: int, cifrada: bytes) -> tuple[bytes, dict, dict]:
    """Autorização em uso, bancos e investimentos agrupados."""
    cifrada, acesso = _renovar(con, config, usuario, cifrada)
    escolhidos = {l["conexao"] for l in con.execute("SELECT conexao FROM opcoes WHERE usuario_id=? AND servico='belvo' AND escolhida=1", (usuario,))}
    if escolhidos and _atualizar(config, acesso, escolhidos):
        cifrada, acesso = _renovar(con, config, usuario, cifrada)  # a espera pode ter passado dos 10 minutos da chave
    conexoes, itens = _ler_tudo(acesso)
    return cifrada, bancos(conexoes), separar(itens)


def bancos(conexoes: list[dict]) -> dict[str, dict]:
    nome = lambda c: limpo((c.get("institution") or {}).get("display_name"), (c.get("institution") or {}).get("name"), "Instituição", tamanho=80)
    return {c["connection_id"]: dict(nome=nome(c), estado="valida" if c.get("status") == "valid" else "vencida", quando=c.get("last_synced_at")) for c in conexoes}


def _valor(saldo: dict) -> int | None:
    """Em centavos: bruto, líquido ou quantidade vezes preço, nessa ordem."""
    quantidade, preco = decimal(saldo.get("quantity")), decimal(saldo.get("closing_price"))
    opcoes = (decimal(saldo.get("gross_value")), decimal(saldo.get("net_value")), quantidade * preco if quantidade is not None and preco is not None else None)
    return centavos(next((v for v in opcoes if v is not None), None))


def separar(itens: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """Agrupa por conexão e tipo, sem repetidos, sem posições encerradas e só em reais."""
    grupos = {}
    for i in {i["investment_id"]: i for i in itens}.values():
        saldo = i.get("balance") or {}
        valor = _valor(saldo)
        if i.get("currency") not in (None, "BRL") or (valor == 0 and not decimal(saldo.get("quantity"))):
            continue
        tipo = i.get("type") if i.get("type") in TIPOS else "OUTROS"
        item = dict(nome=limpo(i.get("product_name"), i.get("isin_number"), "Sem nome"), valor=valor, vencimento=dia(i.get("due_date")))
        if posicao := dia(saldo.get("reference_date")):
            item["posicao"] = posicao
        if tipo == "VARIABLE_INCOME":  # o Belvo não oferece a lista de compras neste acesso
            item["detalhe"] = dict(quantidade=quantia(saldo.get("quantity")), cotacao=preco(saldo.get("closing_price"), saldo.get("gross_unit_price")),
                                   cotacao_em=dia(saldo.get("reference_date")), pago=preco(saldo.get("purchase_unit_price")))
        grupos.setdefault((i["connection_id"], tipo), []).append(item)
    return em_ordem(grupos)
