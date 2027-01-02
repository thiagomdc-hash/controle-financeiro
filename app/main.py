"""Rotas e proteções."""
import asyncio
import hashlib
import html
import json
import logging
import threading
from contextlib import asynccontextmanager, closing
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StrictInt, model_validator

from . import acessos, assinaturas, backup, bancos, belvo, cartoes, conexao, datas, digital, exportar, historico, indicadores, investimentos, investimentos_simulados, login, painel, pluggy, regras, rendimento, titulares
from .banco import conectar, migrar, quem_lanca
from .config import Config

WEB = Path(__file__).parent.parent / "web"
log = logging.getLogger("uvicorn.error")
CSP = "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"

PEDIDO_MAXIMO = 1_000_000  # a planilha tem o limite dela
COM_ARQUIVO = ("/api/historico/conferir", "/api/historico/importar")

Id = Annotated[int, Field(ge=1, lt=2**63)]
Codigo = Annotated[str, Field(min_length=8, max_length=64)]


class Ponta(BaseModel):
    """Uma conta do app, com outro tipo se for o caso, ou uma parte de um banco do histórico."""
    conta_id: Id | None = None
    tipo: Literal["corrente", "poupanca", "investimento"] | None = None
    banco: str | None = Field(None, min_length=1, max_length=historico.NOME_MAXIMO)
    parte: Literal["corrente", "investimento"] | None = None

    @model_validator(mode="after")
    def completa(self):
        if self.conta_id is None and not (self.banco and self.parte):
            raise ValueError("Escolha a conta.")
        return self


class DadosLancamento(BaseModel):
    valor: StrictInt
    data: str
    descricao: str = Field("", max_length=300)
    conta_id: Id | None = None
    destino_id: Id | None = None
    categoria_id: Id | None = None
    terceiro: str | None = Field(None, max_length=300)
    reembolso: StrictBool = False
    vencimento: str | None = None  # sem falar nele, fica como está. Vazio: a pessoa tirou
    previsto: StrictBool | None = None  # ao editar, sem falar nele, a situação fica como está
    agendado: StrictBool | None = None  # já programado no banco: a data é o dia do agendamento
    entra: Ponta | None = None  # receita: a conta e o tipo em que o dinheiro entra, no lugar de conta_id


class NovoLancamento(DadosLancamento):
    tipo: Literal["gasto", "receita", "transferencia"]
    pedido: Codigo
    previsto: StrictBool = False
    cartao_id: Id | None = None  # compra no cartão: não passa pela conta
    vezes: StrictInt = 1
    lancado_em: str | None = None  # o dia do aparelho, para o que foi lançado sem internet


class Acesso(BaseModel):
    pode: Literal["lanca", "ve"]


class Convite(Acesso):
    email: str = Field(max_length=254)


class DadosCompra(BaseModel):
    cartao_id: Id
    valor: StrictInt
    vezes: StrictInt = 1
    data: str
    descricao: str = Field("", max_length=300)
    categoria_id: Id | None = None


Base64 = Annotated[str, Field(min_length=1, max_length=8000)]


class Confirmacao(BaseModel):
    credencial: Annotated[str, Field(min_length=1, max_length=1400)]
    dados: Base64
    cliente: Base64
    assinatura: Base64


class NovaDigital(BaseModel):
    credencial: Annotated[str, Field(min_length=1, max_length=1400)]
    chave: Base64
    algoritmo: Literal[-7, -257]
    dados: Base64
    cliente: Base64


class EsperaDaDigital(BaseModel):
    espera: Literal[0, 2, 10]


class NovaAssinatura(BaseModel):
    cartao_id: Id
    valor: StrictInt
    data: str  # a primeira cobrança. O dia dela vale para as outras
    repete: Literal["mes", "ano"] = "mes"
    fim: str | None = None  # o último mês. Vazio: sem data para acabar
    descricao: str = Field("", max_length=300)
    categoria_id: Id | None = None
    pedido: Codigo


class DadosAssinatura(BaseModel):
    valor: StrictInt | None  # vazio: não mudou
    vale: Literal["uma", "todas"] = "todas"
    cobranca: str  # o mês a partir do qual o valor muda
    fim: str | None
    descricao: str = Field("", max_length=300)
    categoria_id: Id | None = None


class MesDaCobranca(BaseModel):
    cobranca: str


class FimDaAssinatura(BaseModel):
    fim: str | None


class DadosCartao(BaseModel):
    nome: str = Field(max_length=300)
    vence: StrictInt
    melhor: StrictInt
    conta_id: Id


class Pagamento(BaseModel):
    conta_id: Id
    data: str
    pedido: Codigo


class Reabrir(BaseModel):
    valor: StrictInt | None = None  # desfaz só a última marcação


class ValorDaFatura(BaseModel):
    valor: StrictInt | None  # vazio: volta a ser a soma das compras


class GastoDaFatura(BaseModel):
    lancamento_id: Id
    pagamento_id: Id | None = None  # só ao desfazer


class SoData(BaseModel):
    data: str


class Volta(SoData):
    vencimento: str | None = None
    agendado: StrictBool = False


class Situacao(SoData):
    situacao: Literal["aberto", "agendado", "pago"]
    vencimento: str | None = None  # sem falar nele, fica como está. Vazio: a pessoa tirou


class DiaDoPagamento(BaseModel):
    data: str | None = None  # sem dizer o dia, foi hoje


class Marca(BaseModel):
    cor: str = Field(max_length=20)
    letras: str = Field(max_length=10)


class Cadastro(BaseModel):
    """Quem é a conta. Campo que não veio fica como estava."""
    titular: str | None = Field(None, max_length=200)
    instituicao: str | None = Field(None, max_length=200)
    apelido: str | None = Field(None, max_length=200)
    sem_dados: StrictBool | None = None
    imagem: str | None = Field(None, max_length=150_000)
    marcas: dict[str, Marca] | None = Field(None, max_length=50)


class DonoDaConta(BaseModel):
    """De quem passa a ser uma conta do app ou um banco da planilha. Titular vazio: de ninguém."""
    conta_id: Id | None = None
    banco: str | None = Field(None, max_length=historico.NOME_MAXIMO)
    titular: str = Field(max_length=200)
    instituicao: str | None = Field(None, max_length=200)
    apelido: str | None = Field(None, max_length=200)


class Titulares(BaseModel):
    contas: list[DonoDaConta] = Field([], max_length=200)
    marcas: dict[str, Marca] = Field({}, max_length=50)
    esquecer: list[str] = Field([], max_length=50)


class Tipo(BaseModel):
    tipo: Literal["corrente", "carteira", "poupanca", "investimento"]
    saldo: StrictInt


class NovoCadastro(Cadastro):
    """Conta nova, com um saldo para cada tipo marcado."""
    nome: str = Field("", max_length=300)
    agencia: str | None = Field(None, max_length=100)
    numero: str | None = Field(None, max_length=100)
    data_inicial: str
    tipos: list[Tipo] = Field(max_length=4)


class MudancaDeTipos(BaseModel):
    novos: list[Tipo] | None = Field(None, max_length=3)
    tirar: list[Literal["corrente", "poupanca", "investimento"]] | None = Field(None, max_length=3)
    data_inicial: str | None = None


class DadosTransferencia(BaseModel):
    """Vai para uma conta da pessoa ou para a de um terceiro, nunca as duas coisas."""
    de: Ponta
    para: Ponta | None = None
    terceiro: str | None = Field(None, max_length=300)
    categoria_id: Id | None = None
    valor: StrictInt
    data: str
    descricao: str = Field("", max_length=300)

    @model_validator(mode="after")
    def um_destino(self):
        if (self.para is None) == (self.terceiro is None):
            raise ValueError("Escolha para onde vai o dinheiro.")
        return self


class Transferencia(DadosTransferencia):
    pedido: Codigo


class DadosConta(Cadastro):
    nome: str = Field(max_length=300)
    tipo: Literal["corrente", "carteira", "poupanca", "investimento"]
    dia_a_dia: StrictBool
    saldo_inicial: StrictInt
    data_inicial: str
    agencia: str | None = Field(None, max_length=100)
    numero: str | None = Field(None, max_length=100)


class Ajuste(BaseModel):
    saldo_real: StrictInt
    pedido: Codigo


class DadosCategoria(BaseModel):
    nome: str = Field(max_length=300)
    cor: str


Servico = Literal["belvo", "pluggy"]
CodigoDoBanco = Annotated[str, Field(min_length=1, max_length=100)]


class Opcao(BaseModel):
    servico: Servico
    conexao: CodigoDoBanco
    tipo: str = Field(max_length=40)
    escolhida: StrictBool


class MesmoBanco(BaseModel):
    belvo: CodigoDoBanco
    pluggy: CodigoDoBanco
    fonte: Literal["belvo", "pluggy", "nenhum"]


class CodigosDoPluggy(BaseModel):
    client_id: str = Field(max_length=200)
    segredo: str = Field(max_length=300)
    itens: list[Annotated[str, Field(max_length=100)]] = Field(max_length=30)


class JaConectada(BaseModel):
    ja_conectada: StrictBool


class Investimentos(BaseModel):
    ids: list[Id] = Field(min_length=1, max_length=200)


class SaldoDoMes(BaseModel):
    banco: str = Field(min_length=1, max_length=historico.NOME_MAXIMO)
    parte: Literal["corrente", "investimento"]
    saldo: Annotated[StrictInt, Field(gt=-historico.VALOR_MAXIMO, lt=historico.VALOR_MAXIMO)] | None


class SaldoDoInvestimento(BaseModel):
    """Conta do app ou banco da planilha, um dos dois."""
    conta_id: Id | None = None
    banco: str | None = Field(None, min_length=1, max_length=historico.NOME_MAXIMO)
    saldo: Annotated[StrictInt, Field(gt=-historico.VALOR_MAXIMO, lt=historico.VALOR_MAXIMO)]

    @model_validator(mode="after")
    def um_lugar(self):
        if (self.conta_id is None) == (self.banco is None):
            raise ValueError("Escolha a conta.")
        return self


class SaldosDosInvestimentos(BaseModel):
    saldos: list[SaldoDoInvestimento] = Field(min_length=1, max_length=200)


class BancoDoHistorico(BaseModel):
    banco: str = Field(min_length=1, max_length=historico.NOME_MAXIMO)
    usar: bool
    conta_id: Id | None


class BancosDoHistorico(BaseModel):
    bancos: list[BancoDoHistorico] = Field(min_length=1, max_length=200)


class ParteEConta(BaseModel):
    banco: str = Field(min_length=1, max_length=historico.NOME_MAXIMO)
    parte: Literal["corrente", "investimento"]
    conta_id: Id | None


class PartesEContas(BaseModel):
    pares: list[ParteEConta] = Field(min_length=1, max_length=400)


class DadosDoBanco(Cadastro, MudancaDeTipos):
    banco: str = Field(min_length=1, max_length=historico.NOME_MAXIMO)
    nome: str = Field(max_length=200)
    agencia: str = Field(max_length=60)
    numero: str = Field(max_length=60)
    mudancas: list[str] | None = Field(None, max_length=100)


class Ficha(Cadastro, MudancaDeTipos):
    nome: str = Field(max_length=200)
    titular: str = Field(max_length=200)
    agencia: str = Field(max_length=60)
    numero: str = Field(max_length=60)
    mudancas: list[str] = Field(max_length=100)


class SoBanco(BaseModel):
    banco: str = Field(min_length=1, max_length=historico.NOME_MAXIMO)


class SaldosDoMes(BaseModel):
    saldos: list[SaldoDoMes] = Field(min_length=1, max_length=400)


class NovaCategoria(DadosCategoria):
    tipo: Literal["gasto", "receita"]


def manutencao(config: Config) -> None:
    if backup.diaria(config.banco, config.copias):
        log.info("Cópia diária do banco criada")
    backup.limpar(config.copias)
    with closing(conectar(config.banco)) as con:
        regras.limpar_excluidos(con)
        login.limpar_vencidas(con)
        assinaturas.completar(con)


def criar_app(config: Config) -> FastAPI:
    migrar(config.banco, config.copias)
    bancos.carregar(config.pasta)

    @asynccontextmanager
    async def vida(_):
        async def repetir():
            while True:
                try:
                    await asyncio.to_thread(manutencao, config)
                except Exception:
                    log.exception("A cópia diária falhou")
                await asyncio.sleep(600)

        async def buscar_indicadores():
            while True:
                try:
                    await asyncio.to_thread(indicadores.atualizar, config.pasta, parar=saindo.is_set)
                except Exception:
                    log.exception("A busca dos indicadores falhou")
                await asyncio.sleep(60)  # cada fonte tem o próprio intervalo; aqui só se confere o que venceu

        async def buscar_bancos():
            while True:
                try:
                    await asyncio.to_thread(bancos.atualizar, config.pasta)
                except Exception as e:
                    log.warning("A lista de bancos não se atualizou (%s). Vale a que já existe.", type(e).__name__)
                await asyncio.sleep(3600)

        async def buscar_investimentos():
            while True:
                try:
                    await asyncio.to_thread(investimentos.diaria, config, parar=saindo.is_set)
                except Exception as e:
                    log.error("A busca diária dos investimentos falhou (%s)", type(e).__name__)
                await asyncio.sleep(300)
        saindo = threading.Event()
        tarefas = [asyncio.create_task(repetir())]
        if config.indicadores:
            tarefas.append(asyncio.create_task(buscar_indicadores()))
            tarefas.append(asyncio.create_task(buscar_bancos()))
        if conexao.disponivel(config):
            tarefas.append(asyncio.create_task(buscar_investimentos()))
        yield
        saindo.set()
        for t in tarefas:
            t.cancel()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=vida)
    prefixo = "__Host-" if config.seguro else ""
    SESSAO, APARELHO, IDA, IDA_BELVO = prefixo + "sessao", prefixo + "aparelho", prefixo + "entrar", prefixo + "belvo"
    biscoito = dict(httponly=True, secure=config.seguro, samesite="lax", path="/")

    def erro(mensagem: str, status: int) -> JSONResponse:
        return JSONResponse({"erro": mensagem}, status)

    app.middleware("http")(_exigir_login(config, SESSAO, erro))

    @app.middleware("http")  # registrada por último: roda antes das outras
    async def proteger(request: Request, seguir):
        if request.method not in ("GET", "HEAD") and request.headers.get("origin") != config.url:
            r = erro("Pedido recusado: veio de outro endereço.", 403)
        elif "transfer-encoding" in request.headers:  # sem dizer o tamanho, não dá para limitar antes de ler
            r = erro("Pedido recusado: faltou o tamanho.", 411)
        elif request.url.path not in COM_ARQUIVO and int(request.headers.get("content-length") or 0) > PEDIDO_MAXIMO:
            r = erro("São dados demais de uma vez.", 413)
        else:
            r = await seguir(request)
        r.headers["Content-Security-Policy"] = CSP
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        if config.seguro:
            r.headers["Strict-Transport-Security"] = "max-age=31536000"
        r.headers["Cache-Control"] = "no-store" if request.url.path.startswith(("/api", "/entrar")) else "max-age=86400" if request.url.path.startswith("/bancos/") and r.status_code == 200 else "no-cache"
        return r

    @app.exception_handler(regras.Recusa)
    async def recusa(_, e):
        return erro(str(e), e.status)

    @app.exception_handler(RequestValidationError)
    async def invalido(_, e):
        return erro("Confira os dados preenchidos e tente de novo.", 422)

    @app.exception_handler(UnicodeEncodeError)
    async def letra_invalida(_, e):
        return erro("Há uma letra que o app não consegue guardar. Apague e escreva de novo.", 422)

    def banco():
        con = conectar(config.banco)
        try:
            yield con
        finally:
            con.close()

    Con = Annotated[object, Depends(banco)]

    def autenticar(request: Request, con: Con) -> dict:
        u = login.quem_e(con, config, request.cookies.get(SESSAO))
        if not u:
            raise regras.Recusa("Entre de novo para continuar.", 401)
        if request.headers.get("x-usuario", str(acessos.codigo(u))) != str(acessos.codigo(u)):
            raise regras.Recusa("Outra pessoa entrou neste aparelho. Atualize a página.", 412)
        quem_lanca(con, u["eu"])
        return u

    Usuario = Annotated[dict, Depends(autenticar)]

    # ---------- entrada ----------

    @app.get("/saude")
    def saude(con: Con):
        con.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone()
        return {"ok": True}

    def abrir(request, con, *identidade) -> Response:
        try:
            codigo = login.abrir_sessao(con, config, *identidade)
        except login.LoginRecusado as e:
            return RedirectResponse(f"/?erro={e}", 303)
        digital.reconhecer(con, codigo, request.cookies.get(APARELHO))
        r = RedirectResponse("/", 303)
        r.set_cookie(SESSAO, codigo, max_age=login.DURACAO, **biscoito)
        return r

    @app.get("/entrar")
    def entrar(request: Request, con: Con, email: str = ""):
        if config.simulado:
            email = email or min(config.emails)
            return abrir(request, con, "simulado-" + email, email, email.split("@")[0].title())
        endereco, guardar = login.comecar(config)
        r = RedirectResponse(endereco, 303)
        r.set_cookie(IDA, guardar, max_age=600, **biscoito)
        return r

    @app.get("/entrar/retorno")
    def retorno(request: Request, con: Con, code: str = "", state: str = ""):
        try:
            d = login.terminar(config, request.cookies.get(IDA, ""), state, code)
            r = abrir(request, con, d["sub"], d.get("email", ""), d.get("name", ""))
        except login.LoginRecusado as e:
            r = RedirectResponse(f"/?erro={e}", 303)
        r.delete_cookie(IDA, **biscoito)
        return r

    @app.get("/entrar/belvo/cliente.json")
    def ficha_do_belvo():
        return belvo.ficha(config)

    @app.get("/entrar/belvo")
    def entrar_no_belvo(request: Request, con: Con):
        u = login.quem_e(con, config, request.cookies.get(SESSAO))
        if not u or u["papel"] != "dono" or digital.trancada(con, request.cookies[SESSAO]):
            return RedirectResponse("/", 303)
        if not conexao.disponivel(config):
            return RedirectResponse("/#investimentos", 303)
        if config.simulado:
            investimentos.ligar(con, u["id"], "belvo", conexao.cifrar(config, "simulado"))
            investimentos.iniciar(config, u["id"], "belvo")
            return RedirectResponse("/#investimentos", 303)
        endereco, guardar = belvo.comecar(config, u["id"])
        r = RedirectResponse(endereco, 303)
        r.set_cookie(IDA_BELVO, guardar, max_age=900, **biscoito)
        return r

    @app.get("/entrar/belvo/retorno")
    def retorno_do_belvo(request: Request, con: Con, code: str = "", state: str = ""):
        u = login.quem_e(con, config, request.cookies.get(SESSAO))
        if u and u["papel"] != "dono":
            return RedirectResponse("/", 303)
        cifrada = belvo.terminar(config, u["id"], request.cookies.get(IDA_BELVO, ""), state, code) if u and conexao.disponivel(config) else None
        if cifrada:
            investimentos.ligar(con, u["id"], "belvo", cifrada)
            investimentos.iniciar(config, u["id"], "belvo")
        r = RedirectResponse("/#investimentos" if cifrada else "/?belvo=nao-concluido#investimentos", 303)
        r.delete_cookie(IDA_BELVO, **biscoito)
        return r

    @app.post("/api/sair")
    def sair(request: Request, con: Con, u: Usuario):
        login.fechar_sessao(con, request.cookies[SESSAO])
        r = JSONResponse({"ok": True})
        r.delete_cookie(SESSAO, **biscoito)
        return r

    # ---------- digital ----------

    @app.post("/api/digital/desafio")
    def desafio_da_digital(request: Request, con: Con, u: Usuario):
        return digital.novo_desafio(con, request.cookies[SESSAO]) | dict(codigo=str(u["eu"]), nome=u["nome"], email=u["email"])

    @app.post("/api/digital/abrir")
    def abrir_com_a_digital(request: Request, con: Con, u: Usuario, d: Confirmacao):
        digital.abrir(con, config.url, request.cookies[SESSAO], d.model_dump())
        return {"ok": True}

    @app.post("/api/digital/saiu")
    def saiu_do_app(request: Request, con: Con, u: Usuario):
        digital.saiu(con, request.cookies[SESSAO])
        return {"ok": True}

    @app.post("/api/digital")
    def ligar_digital(request: Request, con: Con, u: Usuario, d: NovaDigital):
        aparelho = digital.ligar(con, config.url, u["eu"], request.cookies[SESSAO], d.model_dump())
        r = JSONResponse({"ok": True})
        r.set_cookie(APARELHO, aparelho, max_age=400 * 24 * 3600, **biscoito)
        return r

    @app.get("/api/digital")
    def sinal_de_vida(u: Usuario):
        """Com o app aberto e parado, a tela chama isto para o tempo de espera não correr."""
        return {"ok": True}

    @app.put("/api/digital")
    def mudar_espera(request: Request, con: Con, u: Usuario, d: EsperaDaDigital):
        digital.mudar_espera(con, request.cookies[SESSAO], d.espera)
        return {"ok": True}

    @app.delete("/api/digital/{id}")
    def desligar_digital(request: Request, con: Con, u: Usuario, id: Id):
        digital.desligar(con, u["eu"], request.cookies[SESSAO], id)
        return {"ok": True}

    # ---------- dados ----------

    @app.get("/api/inicio")
    def inicio(request: Request, con: Con, u: Usuario):
        hoje = datas.hoje().isoformat()
        copia = backup.ultima(config.copias)
        return dict(usuario=acessos.na_tela(con, u), digital=digital.na_tela(con, u["eu"], request.cookies[SESSAO]), hoje=hoje, contas=regras.listar_contas(con, u["id"], arquivadas=True),
                    categorias=regras.listar_categorias(con, u["id"]), cores=regras.CORES, resumo=historico.resumo(con, u["id"], hoje[:7]),
                    ultimos=regras.listar_lancamentos(con, u["id"], situacao="realizado", limite=6, cartoes=True)["itens"], cartoes=cartoes.listar(con, u["id"]), assinaturas=assinaturas.listar(con, u["id"]), faturas_como_gasto=cartoes.faturas_como_gasto(con, u["id"]),
                    investimentos=investimentos.gravados(con, u["id"]), abertura=historico.para_hoje(con, u["id"]), painel=painel.ver(con, u["id"]), imagens=regras.imagens(con, u["id"]), partes_livres=historico.partes_livres(con, u["id"]),
                    marcas=regras.marcas(con, u["id"]), pessoas=regras.pessoas(con, u["id"]), donos=[dict(banco=b, nome=d["nome"], titular=d["titular"]) for b, d in historico.dados_dos_bancos(con, u["id"]).items()],
                    ultima_copia=copia.stem.removeprefix("diaria-") if copia else None)

    @app.get("/api/lancamentos")
    def listar(con: Con, u: Usuario, mes: str = "", conta: Annotated[list[Id] | None, Query(max_length=200)] = None, categoria: Id | None = None, busca: str = "", pular: Annotated[int, Field(ge=0, lt=2**31)] = 0, cartao: Id | None = None,
               ordem: Literal["data", "lancado", "agenda"] = "data"):
        r = painel.agenda(con, u["id"], mes, conta, categoria, busca[:80], cartao) if mes and ordem == "agenda" else regras.listar_lancamentos(con, u["id"], mes, conta, categoria, busca[:80], pular=pular, cartoes=True, cartao=cartao, ordem=ordem)
        return r | dict(do_mes=regras.do_mes(con, u["id"], mes) if mes else None)

    @app.get("/api/sugestao")
    def sugestao(con: Con, u: Usuario, tipo: Literal["gasto", "receita"], descricao: str):
        return {"categoria_id": regras.sugerir_categoria(con, u["id"], tipo, descricao[:80])}

    @app.post("/api/lancamentos")
    def criar(con: Con, u: Usuario, d: NovoLancamento):
        if d.cartao_id is not None:
            if d.tipo != "gasto":
                raise regras.Recusa("No cartão, só dá para lançar gasto.")
            return cartoes.comprar(con, u["id"], d.model_dump())
        return historico.receber(con, u["id"], d.model_dump())

    @app.put("/api/lancamentos/{id}")
    def editar(con: Con, u: Usuario, id: Id, d: DadosLancamento):
        return historico.corrigir(con, u["id"], id, d.model_dump())

    @app.delete("/api/lancamentos/{id}")
    def excluir(con: Con, u: Usuario, id: Id):
        regras.excluir_lancamento(con, u["id"], id)
        return {"ok": True}

    @app.post("/api/lancamentos/{id}/restaurar")
    def restaurar(con: Con, u: Usuario, id: Id):
        return regras.restaurar_lancamento(con, u["id"], id)

    @app.post("/api/lancamentos/{id}/confirmar")
    def confirmar(con: Con, u: Usuario, id: Id, d: DiaDoPagamento | None = None):
        return regras.confirmar_lancamento(con, u["id"], id, d and d.data)

    @app.post("/api/lancamentos/{id}/previsto")
    def previsto(con: Con, u: Usuario, id: Id, d: Volta):
        return regras.voltar_a_previsto(con, u["id"], id, d.data, d.vencimento, d.agendado)

    @app.post("/api/lancamentos/{id}/situacao")
    def situacao(con: Con, u: Usuario, id: Id, d: Situacao):
        return regras.mudar_situacao(con, u["id"], id, d.situacao, d.data, d.vencimento)

    @app.put("/api/compras/{id}")
    def editar_compra(con: Con, u: Usuario, id: Id, d: DadosCompra):
        return cartoes.editar_compra(con, u["id"], id, d.model_dump())

    @app.delete("/api/compras/{id}")
    def excluir_compra(con: Con, u: Usuario, id: Id):
        cartoes.excluir_compra(con, u["id"], id)
        return {"ok": True}

    @app.post("/api/compras/{id}/restaurar")
    def restaurar_compra(con: Con, u: Usuario, id: Id):
        return cartoes.restaurar_compra(con, u["id"], id)

    @app.post("/api/assinaturas")
    def criar_assinatura(con: Con, u: Usuario, d: NovaAssinatura):
        return assinaturas.criar(con, u["id"], d.model_dump())

    @app.put("/api/assinaturas/{id}")
    def editar_assinatura(con: Con, u: Usuario, id: Id, d: DadosAssinatura):
        return assinaturas.editar(con, u["id"], id, d.model_dump())

    @app.delete("/api/assinaturas/{id}")
    def excluir_assinatura(con: Con, u: Usuario, id: Id):
        assinaturas.excluir(con, u["id"], id)
        return {"ok": True}

    @app.post("/api/assinaturas/{id}/encerrar")
    def encerrar_assinatura(con: Con, u: Usuario, id: Id, d: MesDaCobranca):
        return assinaturas.encerrar(con, u["id"], id, d.cobranca)

    @app.post("/api/assinaturas/{id}/reabrir")
    def reabrir_assinatura(con: Con, u: Usuario, id: Id, d: FimDaAssinatura):
        return assinaturas.reabrir(con, u["id"], id, d.fim)

    @app.post("/api/cartoes")
    def criar_cartao(con: Con, u: Usuario, d: DadosCartao):
        return cartoes.criar(con, u["id"], d.model_dump())

    @app.put("/api/cartoes/{id}")
    def editar_cartao(con: Con, u: Usuario, id: Id, d: DadosCartao):
        return cartoes.editar(con, u["id"], id, d.model_dump())

    @app.post("/api/cartoes/{id}/arquivar")
    def arquivar_cartao(con: Con, u: Usuario, id: Id):
        return cartoes.arquivar(con, u["id"], id, True)

    @app.post("/api/cartoes/{id}/reativar")
    def reativar_cartao(con: Con, u: Usuario, id: Id):
        return cartoes.arquivar(con, u["id"], id, False)

    @app.get("/api/cartoes/{id}/faturas/{mes}")
    def ver_fatura(con: Con, u: Usuario, id: Id, mes: str):
        return cartoes.itens(con, u["id"], id, mes)

    @app.post("/api/cartoes/{id}/faturas/{mes}/pagar")
    def pagar_fatura(con: Con, u: Usuario, id: Id, mes: str, d: Pagamento):
        return cartoes.pagar(con, u["id"], id, mes, d.model_dump())

    @app.put("/api/cartoes/{id}/faturas/{mes}")
    def informar_fatura(con: Con, u: Usuario, id: Id, mes: str, d: ValorDaFatura):
        return cartoes.informar(con, u["id"], id, mes, d.valor)

    @app.post("/api/cartoes/{id}/faturas/{mes}/do-gasto")
    def usar_gasto(con: Con, u: Usuario, id: Id, mes: str, d: GastoDaFatura):
        return cartoes.usar_gasto(con, u["id"], id, mes, d.lancamento_id)

    @app.post("/api/cartoes/{id}/faturas/{mes}/desfazer-gasto")
    def desfazer_gasto(con: Con, u: Usuario, id: Id, mes: str, d: GastoDaFatura):
        cartoes.desfazer_gasto(con, u["id"], id, mes, d.lancamento_id, d.pagamento_id)
        return {"ok": True}

    @app.post("/api/cartoes/{id}/faturas/{mes}/quitar")
    def quitar_fatura(con: Con, u: Usuario, id: Id, mes: str):
        return cartoes.quitar(con, u["id"], id, mes)

    @app.post("/api/cartoes/{id}/faturas/{mes}/reabrir")
    def reabrir_fatura(con: Con, u: Usuario, id: Id, mes: str, d: Reabrir | None = None):
        return cartoes.reabrir(con, u["id"], id, mes, d and d.valor)

    @app.put("/api/titulares")
    def gravar_titulares(con: Con, u: Usuario, d: Titulares):
        titulares.gravar(con, u["id"], d.model_dump())
        return historico.ver(con, u["id"])

    @app.post("/api/contas")
    def criar_conta(con: Con, u: Usuario, d: DadosConta):
        return regras.criar_conta(con, u["id"], d.model_dump())

    @app.post("/api/cadastros")
    def incluir_cadastro(con: Con, u: Usuario, d: NovoCadastro):
        return historico.incluir(con, u["id"], d.model_dump())

    @app.post("/api/transferencias")
    def transferir(con: Con, u: Usuario, d: Transferencia):
        return historico.transferir(con, u["id"], d.model_dump())

    @app.put("/api/transferencias/{id}")
    def editar_transferencia(con: Con, u: Usuario, id: Id, d: DadosTransferencia):
        return historico.editar_transferencia(con, u["id"], id, d.model_dump())

    @app.put("/api/contas/{id}")
    def editar_conta(con: Con, u: Usuario, id: Id, d: DadosConta):
        return regras.editar_conta(con, u["id"], id, d.model_dump())

    @app.get("/api/bancos")
    def listar_bancos(u: Usuario):
        return bancos.listar()

    @app.get("/bancos/{id}.png")
    def icone_do_banco(id: str):  # são ícones públicos, sem nada da pessoa
        imagem = bancos.icone(id)
        return Response(imagem, media_type="image/png") if imagem else erro("Ícone não encontrado.", 404)

    @app.put("/api/contas/{id}/ficha")
    def editar_ficha(con: Con, u: Usuario, id: Id, d: Ficha):
        return historico.editar_ficha(con, u["id"], id, d.model_dump())

    @app.post("/api/contas/{id}/ajuste")
    def ajuste(con: Con, u: Usuario, id: Id, d: Ajuste):
        return regras.ajustar_saldo(con, u["id"], id, d.saldo_real, d.pedido)

    @app.post("/api/contas/{id}/conectada")
    def conta_ja_conectada(con: Con, u: Usuario, id: Id, d: JaConectada):
        return regras.marcar_conectada(con, u["id"], id, d.ja_conectada)

    @app.delete("/api/contas/{id}")
    def excluir_conta(con: Con, u: Usuario, id: Id):
        regras.excluir_conta(con, u["id"], id)
        return {"ok": True}

    @app.post("/api/contas/{id}/arquivar")
    def arquivar_conta(con: Con, u: Usuario, id: Id):
        return regras.arquivar_conta(con, u["id"], id, True)

    @app.post("/api/contas/{id}/reativar")
    def reativar_conta(con: Con, u: Usuario, id: Id):
        return regras.arquivar_conta(con, u["id"], id, False)

    @app.post("/api/categorias")
    def criar_categoria(con: Con, u: Usuario, d: NovaCategoria):
        return regras.criar_categoria(con, u["id"], d.model_dump())

    @app.put("/api/categorias/{id}")
    def editar_categoria(con: Con, u: Usuario, id: Id, d: DadosCategoria):
        return regras.editar_categoria(con, u["id"], id, d.model_dump())

    @app.delete("/api/categorias/{id}")
    def excluir_categoria(con: Con, u: Usuario, id: Id):
        regras.excluir_categoria(con, u["id"], id)
        return {"ok": True}

    @app.post("/api/categorias/{id}/arquivar")
    def arquivar_categoria(con: Con, u: Usuario, id: Id):
        return regras.arquivar_categoria(con, u["id"], id, True)

    @app.post("/api/categorias/{id}/reativar")
    def reativar_categoria(con: Con, u: Usuario, id: Id):
        return regras.arquivar_categoria(con, u["id"], id, False)

    @app.get("/api/indicadores")
    def ver_indicadores(u: Usuario):
        return indicadores.ler(config.pasta)

    async def receber_planilha(request: Request) -> bytes:
        conteudo = bytearray()
        async for parte in request.stream():
            conteudo += parte
            if len(conteudo) > historico.ARQUIVO_MAXIMO:
                raise regras.Recusa("O arquivo é grande demais. O limite é 5 MB.", 413)
        return bytes(conteudo)

    Planilha = Annotated[bytes, Depends(receber_planilha)]

    @app.get("/api/rendimento/{mes}")
    def ver_rendimento(con: Con, u: Usuario, mes: str):
        return rendimento.ver(con, u["id"], mes)

    @app.put("/api/rendimento/{mes}")
    def informar_saldos(con: Con, u: Usuario, mes: str, d: SaldosDosInvestimentos):
        return rendimento.informar(con, u["id"], mes, [s.model_dump() for s in d.saldos])

    @app.get("/api/historico")
    def ver_historico(con: Con, u: Usuario):
        return historico.ver(con, u["id"])

    @app.post("/api/historico/conferir")
    def conferir_planilha(u: Usuario, conteudo: Planilha, previdencia: bool = True):
        return historico.ler_planilha(conteudo, previdencia)[1]

    @app.post("/api/historico/importar")
    def importar_planilha(con: Con, u: Usuario, conteudo: Planilha, previdencia: bool = True):
        historico.importar(con, u["id"], historico.ler_planilha(conteudo, previdencia)[0])
        return historico.ver(con, u["id"])

    @app.put("/api/historico/abertura/{mes}")  # tela antiga, que falava em fim do mês, não grava aqui
    def gravar_saldos_do_mes(con: Con, u: Usuario, mes: str, d: SaldosDoMes):
        historico.gravar_mes(con, u["id"], mes, [(s.banco, s.parte, s.saldo) for s in d.saldos])
        return historico.ver(con, u["id"])

    @app.put("/api/historico/banco")
    def editar_banco_do_historico(con: Con, u: Usuario, d: DadosDoBanco):
        historico.editar_banco(con, u["id"], d.banco, d.model_dump())
        return historico.ver(con, u["id"])

    @app.post("/api/historico/continua")
    def banco_continua_ativo(con: Con, u: Usuario, d: SoBanco):
        historico.continua_ativa(con, u["id"], d.banco)
        return historico.ver(con, u["id"])

    @app.get("/api/historico/contas")
    def ver_bancos_do_historico(con: Con, u: Usuario):
        return historico.opcoes(con, u["id"])

    @app.put("/api/historico/contas")
    def usar_bancos_do_historico(con: Con, u: Usuario, d: BancosDoHistorico):
        historico.ligar(con, u["id"], [b.model_dump() for b in d.bancos])

    @app.get("/api/historico/repetidas")
    def ver_contas_repetidas(con: Con, u: Usuario):
        return historico.repetidas(con, u["id"])

    @app.put("/api/historico/repetidas")
    def juntar_contas_repetidas(con: Con, u: Usuario, d: PartesEContas):
        historico.juntar_repetidas(con, u["id"], [p.model_dump() for p in d.pares])

    @app.delete("/api/historico")
    def apagar_historico(con: Con, u: Usuario):
        historico.apagar(con, u["id"])
        return historico.ver(con, u["id"])

    @app.get("/api/investimentos")
    def ver_investimentos(con: Con, u: Usuario):
        return investimentos.ver(con, config, u["id"])

    @app.put("/api/investimentos/opcoes")
    def escolher_investimento(con: Con, u: Usuario, d: Opcao):
        investimentos.escolher(con, u["id"], d.servico, d.conexao, d.tipo, d.escolhida)
        return investimentos.ver(con, config, u["id"])

    @app.put("/api/investimentos/mesmo-banco")
    def responder_mesmo_banco(con: Con, u: Usuario, d: MesmoBanco):
        investimentos.mesmo_banco(con, u["id"], d.belvo, d.pluggy, d.fonte)
        if d.fonte != "nenhum":
            investimentos.iniciar(config, u["id"], d.fonte)
        return investimentos.ver(con, config, u["id"])

    @app.post("/api/investimentos/buscar")
    def buscar_investimentos_agora(con: Con, u: Usuario):
        ligados = [s for s, c in investimentos.ver(con, config, u["id"])["conexoes"].items() if c["situacao"] == "conectado"]
        if not ligados:
            raise regras.Recusa("Conecte o Belvo ou o Pluggy antes de buscar.", 409)
        investimentos.iniciar(config, u["id"], *ligados)
        return investimentos.ver(con, config, u["id"])

    @app.post("/api/investimentos/gravar")
    def gravar_investimentos(con: Con, u: Usuario, d: Investimentos):
        investimentos.confirmar(con, u["id"], d.ids)
        return investimentos.ver(con, config, u["id"])

    @app.post("/api/investimentos/desfazer")
    def desfazer_investimentos(con: Con, u: Usuario, d: Investimentos):
        investimentos.desfazer(con, u["id"], d.ids)
        return investimentos.ver(con, config, u["id"])

    @app.delete("/api/investimentos/{id}")
    def excluir_investimento(con: Con, u: Usuario, id: Id):
        investimentos.excluir(con, u["id"], id)
        return {"ok": True}

    @app.post("/api/conexoes/pluggy")
    def conectar_pluggy(con: Con, u: Usuario, d: CodigosDoPluggy):
        if not conexao.disponivel(config):
            raise regras.Recusa("A conexão de investimentos ainda não foi ativada no servidor.", 409)
        if config.simulado:  # nada do que foi digitado é usado nem guardado
            cifrada, desde = conexao.cifrar(config, json.dumps(investimentos_simulados.CODIGOS)), datas.hoje().isoformat()
        else:
            cifrada, desde = pluggy.conferir(con, config, u["id"], d.client_id, d.segredo, d.itens)
        investimentos.ligar(con, u["id"], "pluggy", cifrada, desde)
        investimentos.iniciar(config, u["id"], "pluggy")
        return investimentos.ver(con, config, u["id"])

    @app.delete("/api/conexoes/{servico}")
    def desligar_conexao(con: Con, u: Usuario, servico: Servico):
        investimentos.desligar(con, u["id"], servico)
        return investimentos.ver(con, config, u["id"])

    @app.get("/api/acessos")
    def quem_usa(con: Con, u: Usuario):
        return acessos.listar(con, u["id"])

    @app.post("/api/acessos")
    def convidar(con: Con, u: Usuario, d: Convite):
        return acessos.convidar(con, u, d.email, d.pode)

    @app.put("/api/acessos/{id}")
    def mudar_acesso(con: Con, u: Usuario, id: Id, d: Acesso):
        return acessos.mudar(con, u["id"], id, d.pode)

    @app.delete("/api/acessos/{id}")
    def tirar_acesso(con: Con, u: Usuario, id: Id):
        return acessos.tirar(con, u["id"], id)

    @app.get("/api/exportar")
    def baixar(con: Con, u: Usuario):
        return Response(exportar.gerar_zip(con, u["id"]), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="financas-{datas.hoje()}.zip"'})

    # ---------- telas ----------

    arquivos = sorted(p for p in WEB.rglob("*") if p.is_file() and p.name != "sw.js")
    resumo = hashlib.sha256(config.nome.encode())
    # A versão muda com qualquer arquivo do app, até os que só rodam no servidor. A data é a do arquivo mais novo.
    fontes = arquivos + [WEB / "sw.js"] + sorted(p for p in Path(__file__).parent.rglob("*") if p.suffix in (".py", ".sql", ".zip"))
    for p in fontes:
        resumo.update(p.read_bytes())
    codigo = resumo.hexdigest()[:12]
    data = datetime.fromtimestamp(max(p.stat().st_mtime for p in fontes), datas.BRASILIA)
    versao = f"{codigo[:7]}, de {data:%d/%m/%Y} às {data:%H:%M}"
    lista = ["/" if p.name == "index.html" else "/" + p.relative_to(WEB).as_posix() for p in arquivos] + ["/manifest.webmanifest"]
    trabalhador = (WEB / "sw.js").read_text(encoding="utf-8").replace("__VERSAO__", codigo).replace("__ARQUIVOS__", json.dumps(lista))

    pagina = (WEB / "index.html").read_text(encoding="utf-8").replace("__NOME__", html.escape(config.nome)).replace("__VERSAO__", versao)

    @app.get("/")
    def inicial():
        return HTMLResponse(pagina)

    @app.get("/sw.js")
    def sw():
        return Response(trabalhador, media_type="text/javascript")

    @app.get("/manifest.webmanifest")
    def manifesto():
        icones = [dict(src=f"/icones/{t}.png", sizes=f"{t}x{t}", type="image/png", purpose="any") for t in (192, 512)]
        icones.append(dict(src="/icones/512.png", sizes="512x512", type="image/png", purpose="maskable"))
        return JSONResponse(dict(name=config.nome, short_name=config.nome[:12], lang="pt-BR", start_url="/", scope="/", display="standalone",
                                 background_color="#F5F2EB", theme_color="#ffffff", icons=icones), media_type="application/manifest+json")

    app.mount("/", StaticFiles(directory=WEB))
    return app


def _exigir_login(config: Config, sessao: str, erro):
    """Sem login, a API responde 401, e sem permissão, 403, antes de olhar o resto do pedido."""
    async def exigir(request: Request, seguir):
        if request.url.path.startswith("/api/"):
            def verificar():
                with closing(conectar(config.banco)) as con:
                    u = login.quem_e(con, config, request.cookies.get(sessao))
                    return u, bool(u) and request.url.path not in digital.LIVRES and digital.trancada(con, request.cookies[sessao], "abrindo" in request.query_params)
            u, trancada = await asyncio.to_thread(verificar)
            if not u:
                return erro("Entre de novo para continuar.", 401)
            if trancada:
                return erro("Confirme a digital para continuar.", 423)
            if motivo := acessos.pode(u, request.method, request.url.path):
                return erro(motivo, 403)
        return await seguir(request)
    return exigir


def app() -> FastAPI:
    """Para o uvicorn: uvicorn app.main:app --factory"""
    return criar_app(Config.do_ambiente())
