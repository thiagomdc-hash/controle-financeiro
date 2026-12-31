"""Rotas e proteções."""
import asyncio
import hashlib
import html
import json
import logging
import threading
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StrictInt

from . import backup, datas, exportar, indicadores, login, regras
from .banco import conectar, migrar
from .config import Config

WEB = Path(__file__).parent.parent / "web"
log = logging.getLogger("uvicorn.error")
CSP = "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"

Id = Annotated[int, Field(ge=1, lt=2**63)]
Codigo = Annotated[str, Field(min_length=8, max_length=64)]


class DadosLancamento(BaseModel):
    valor: StrictInt
    data: str
    descricao: str = Field("", max_length=300)
    conta_id: Id
    destino_id: Id | None = None
    categoria_id: Id | None = None


class NovoLancamento(DadosLancamento):
    tipo: Literal["gasto", "receita", "transferencia"]
    pedido: Codigo
    previsto: StrictBool = False


class SoData(BaseModel):
    data: str


class DadosConta(BaseModel):
    nome: str = Field(max_length=300)
    tipo: Literal["corrente", "carteira", "poupanca", "investimento"]
    dia_a_dia: StrictBool
    saldo_inicial: StrictInt
    data_inicial: str


class Ajuste(BaseModel):
    saldo_real: StrictInt
    pedido: Codigo


class DadosCategoria(BaseModel):
    nome: str = Field(max_length=300)
    cor: str


class NovaCategoria(DadosCategoria):
    tipo: Literal["gasto", "receita"]


def manutencao(config: Config) -> None:
    if backup.diaria(config.banco, config.copias):
        log.info("Cópia diária do banco criada")
    backup.limpar(config.copias)
    with closing(conectar(config.banco)) as con:
        regras.limpar_excluidos(con)
        login.limpar_vencidas(con)


def criar_app(config: Config) -> FastAPI:
    migrar(config.banco, config.copias)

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
        saindo = threading.Event()
        tarefas = [asyncio.create_task(repetir())]
        if config.indicadores:
            tarefas.append(asyncio.create_task(buscar_indicadores()))
        yield
        saindo.set()
        for t in tarefas:
            t.cancel()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=vida)
    prefixo = "__Host-" if config.seguro else ""
    SESSAO, IDA = prefixo + "sessao", prefixo + "entrar"
    biscoito = dict(httponly=True, secure=config.seguro, samesite="lax", path="/")

    def erro(mensagem: str, status: int) -> JSONResponse:
        return JSONResponse({"erro": mensagem}, status)

    app.middleware("http")(_exigir_login(config, SESSAO, erro))

    @app.middleware("http")  # registrada por último: roda antes das outras
    async def proteger(request: Request, seguir):
        if request.method not in ("GET", "HEAD") and request.headers.get("origin") != config.url:
            r = erro("Pedido recusado: veio de outro endereço.", 403)
        else:
            r = await seguir(request)
        r.headers["Content-Security-Policy"] = CSP
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        if config.seguro:
            r.headers["Strict-Transport-Security"] = "max-age=31536000"
        r.headers["Cache-Control"] = "no-store" if request.url.path.startswith(("/api", "/entrar")) else "no-cache"
        return r

    @app.exception_handler(regras.Recusa)
    async def recusa(_, e):
        return erro(str(e), e.status)

    @app.exception_handler(RequestValidationError)
    async def invalido(_, e):
        return erro("Confira os dados preenchidos e tente de novo.", 422)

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
        if request.headers.get("x-usuario", str(u["id"])) != str(u["id"]):
            raise regras.Recusa("Outra pessoa entrou neste aparelho. Atualize a página.", 412)
        return u

    Usuario = Annotated[dict, Depends(autenticar)]

    # ---------- entrada ----------

    @app.get("/saude")
    def saude(con: Con):
        con.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone()
        return {"ok": True}

    def abrir(con, *identidade) -> Response:
        try:
            codigo = login.abrir_sessao(con, config, *identidade)
        except login.LoginRecusado as e:
            return RedirectResponse(f"/?erro={e}", 303)
        r = RedirectResponse("/", 303)
        r.set_cookie(SESSAO, codigo, max_age=login.DURACAO, **biscoito)
        return r

    @app.get("/entrar")
    def entrar(con: Con, email: str = ""):
        if config.simulado:
            email = email or min(config.emails)
            return abrir(con, "simulado-" + email, email, email.split("@")[0].title())
        endereco, guardar = login.comecar(config)
        r = RedirectResponse(endereco, 303)
        r.set_cookie(IDA, guardar, max_age=600, **biscoito)
        return r

    @app.get("/entrar/retorno")
    def retorno(request: Request, con: Con, code: str = "", state: str = ""):
        try:
            d = login.terminar(config, request.cookies.get(IDA, ""), state, code)
            r = abrir(con, d["sub"], d.get("email", ""), d.get("name", ""))
        except login.LoginRecusado as e:
            r = RedirectResponse(f"/?erro={e}", 303)
        r.delete_cookie(IDA, **biscoito)
        return r

    @app.post("/api/sair")
    def sair(request: Request, con: Con, u: Usuario):
        login.fechar_sessao(con, request.cookies[SESSAO])
        r = JSONResponse({"ok": True})
        r.delete_cookie(SESSAO, **biscoito)
        return r

    # ---------- dados ----------

    @app.get("/api/inicio")
    def inicio(con: Con, u: Usuario):
        hoje = datas.hoje().isoformat()
        copia = backup.ultima(config.copias)
        return dict(usuario=u, hoje=hoje, contas=regras.listar_contas(con, u["id"], arquivadas=True),
                    categorias=regras.listar_categorias(con, u["id"]), cores=regras.CORES, resumo=regras.resumo(con, u["id"], hoje[:7]),
                    previstos=regras.listar_lancamentos(con, u["id"], situacao="previsto", limite=6),
                    ultimos=regras.listar_lancamentos(con, u["id"], situacao="realizado", limite=6)["itens"],
                    ultima_copia=copia.stem.removeprefix("diaria-") if copia else None)

    @app.get("/api/lancamentos")
    def listar(con: Con, u: Usuario, mes: str = "", conta: Id | None = None, categoria: Id | None = None, busca: str = "", pular: Annotated[int, Field(ge=0, lt=2**31)] = 0):
        return regras.listar_lancamentos(con, u["id"], mes, conta, categoria, busca[:80], pular=pular)

    @app.get("/api/sugestao")
    def sugestao(con: Con, u: Usuario, tipo: Literal["gasto", "receita"], descricao: str):
        return {"categoria_id": regras.sugerir_categoria(con, u["id"], tipo, descricao[:80])}

    @app.post("/api/lancamentos")
    def criar(con: Con, u: Usuario, d: NovoLancamento):
        return regras.criar_lancamento(con, u["id"], d.model_dump())

    @app.put("/api/lancamentos/{id}")
    def editar(con: Con, u: Usuario, id: Id, d: DadosLancamento):
        return regras.editar_lancamento(con, u["id"], id, d.model_dump())

    @app.delete("/api/lancamentos/{id}")
    def excluir(con: Con, u: Usuario, id: Id):
        regras.excluir_lancamento(con, u["id"], id)
        return {"ok": True}

    @app.post("/api/lancamentos/{id}/restaurar")
    def restaurar(con: Con, u: Usuario, id: Id):
        return regras.restaurar_lancamento(con, u["id"], id)

    @app.post("/api/lancamentos/{id}/confirmar")
    def confirmar(con: Con, u: Usuario, id: Id):
        return regras.confirmar_lancamento(con, u["id"], id)

    @app.post("/api/lancamentos/{id}/previsto")
    def previsto(con: Con, u: Usuario, id: Id, d: SoData):
        return regras.voltar_a_previsto(con, u["id"], id, d.data)

    @app.post("/api/contas")
    def criar_conta(con: Con, u: Usuario, d: DadosConta):
        return regras.criar_conta(con, u["id"], d.model_dump())

    @app.put("/api/contas/{id}")
    def editar_conta(con: Con, u: Usuario, id: Id, d: DadosConta):
        return regras.editar_conta(con, u["id"], id, d.model_dump())

    @app.post("/api/contas/{id}/ajuste")
    def ajuste(con: Con, u: Usuario, id: Id, d: Ajuste):
        return regras.ajustar_saldo(con, u["id"], id, d.saldo_real, d.pedido)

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

    @app.post("/api/categorias/{id}/arquivar")
    def arquivar_categoria(con: Con, u: Usuario, id: Id):
        return regras.arquivar_categoria(con, u["id"], id, True)

    @app.post("/api/categorias/{id}/reativar")
    def reativar_categoria(con: Con, u: Usuario, id: Id):
        return regras.arquivar_categoria(con, u["id"], id, False)

    @app.get("/api/indicadores")
    def ver_indicadores(u: Usuario):
        return indicadores.ler(config.pasta)

    @app.get("/api/exportar")
    def baixar(con: Con, u: Usuario):
        return Response(exportar.gerar_zip(con, u["id"]), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="financas-{datas.hoje()}.zip"'})

    # ---------- telas ----------

    arquivos = sorted(p for p in WEB.rglob("*") if p.is_file() and p.name != "sw.js")
    resumo = hashlib.sha256(config.nome.encode())
    for p in arquivos + [WEB / "sw.js"]:
        resumo.update(p.read_bytes())
    lista = ["/" if p.name == "index.html" else "/" + p.relative_to(WEB).as_posix() for p in arquivos] + ["/manifest.webmanifest"]
    trabalhador = (WEB / "sw.js").read_text(encoding="utf-8").replace("__VERSAO__", resumo.hexdigest()[:12]).replace("__ARQUIVOS__", json.dumps(lista))

    pagina = (WEB / "index.html").read_text(encoding="utf-8").replace("__NOME__", html.escape(config.nome))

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
    """Sem login, a API responde 401 antes de olhar o resto do pedido."""
    async def exigir(request: Request, seguir):
        if request.url.path.startswith("/api/"):
            def verificar():
                with closing(conectar(config.banco)) as con:
                    return login.quem_e(con, config, request.cookies.get(sessao))
            if not await asyncio.to_thread(verificar):
                return erro("Entre de novo para continuar.", 401)
        return await seguir(request)
    return exigir


def app() -> FastAPI:
    """Para o uvicorn: uvicorn app.main:app --factory"""
    return criar_app(Config.do_ambiente())
