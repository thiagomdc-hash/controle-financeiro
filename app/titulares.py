"""Titulares: quem são as pessoas e de quem é cada conta. O nome da conta acompanha o titular."""
from . import historico, regras
from .banco import gravar as tudo_ou_nada, normalizar
from .regras import Recusa


def _trocar(con, usuario: int, d: dict) -> str:
    """Troca o titular de uma conta do app ou de um banco que só existe na planilha. Devolve o nome que ela passa a ter."""
    novo = {k: d[k] for k in ("instituicao", "apelido") if d.get(k) is not None} | dict(titular=d["titular"])
    id_ = d.get("conta_id")
    if id_ is None:
        banco = historico._nomes(con, usuario).get(normalizar(d.get("banco") or ""))
        if not banco:
            raise Recusa("Este banco não está no histórico.", 404)
        id_ = next((c["id"] for c in regras.listar_contas(con, usuario) if c["banco"] == banco), None)
        if id_ is None:
            antes = historico.dados_dos_bancos(con, usuario).get(banco, historico._vazio(banco))
            quem = regras.identificar(novo | dict(nome=antes["nome"]), antes)
            historico._gravar_dados(con, usuario, banco, antes | quem)
            return quem["nome"]
    regras._conta_ativa(con, usuario, id_)
    c = regras._conta_por_id(con, usuario, id_)
    quem = regras.identificar(novo | dict(nome=c["titulo"], tipo=c["tipo"]), c)
    con.execute("UPDATE contas SET nome = ?, titular = ?, instituicao = ?, apelido = ? WHERE usuario_id = ? AND coalesce(grupo, id) = ?",
                (quem["nome"], quem["titular"], quem["instituicao"], quem["apelido"], usuario, c["grupo"]))
    return quem["nome"]


def _conferir(con, usuario: int, trocadas: dict[str, str]) -> None:
    """Só no fim: assim duas pessoas podem trocar de conta de uma vez."""
    contas = regras.listar_contas(con, usuario)
    ligados, ditos = {c["banco"] for c in contas}, historico.dados_dos_bancos(con, usuario)
    nomes = [n for n in {c["grupo"]: c["titulo"] for c in contas}.values()] + [ditos[b]["nome"] if b in ditos else b for b in historico._nomes(con, usuario).values() if b not in ligados]
    iguais = [normalizar(n) for n in nomes]
    for nome, titular in trocadas.items():
        if iguais.count(normalizar(nome)) > 1:
            conta = nome.removesuffix(f", {titular}") if titular else nome
            raise Recusa(f"{f'{titular} ficaria com duas contas iguais' if titular else 'Duas contas sem titular ficariam iguais'}: {conta}. Dê um apelido a uma delas antes.", 409)


def gravar(con, usuario: int, d: dict) -> None:
    """`contas`: de quem passa a ser cada uma. `marcas`: pessoas que entram ou mudam de marcador. `esquecer`: as que saem da lista."""
    with tudo_ou_nada(con):
        _conferir(con, usuario, {_trocar(con, usuario, c): regras._titular(c["titular"]) for c in d["contas"]})
        for quem in d["esquecer"]:
            con.execute("DELETE FROM marcas_do_titular WHERE usuario_id = ? AND titular = ?", (usuario, regras._titular(quem)))
        regras.gravar_marcas(con, usuario, d["marcas"], cadastrar=True)
