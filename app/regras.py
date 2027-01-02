"""Regras do dinheiro. Toda função recebe o usuário e só enxerga o que é dele."""
import re
import sqlite3
import uuid
from datetime import date, timedelta

from . import bancos, datas
from .banco import gravar, normalizar

VALOR_MAXIMO = 99_999_999_999  # R$ 999.999.999,99
DIAS_PARA_RESTAURAR = 30
CORES = ("#60a2d8", "#d4af5c", "#9077bc", "#e49478", "#488c58", "#e392b1", "#38b3b3", "#aa6d36", "#cf9bdb", "#a5b465", "#5672b2", "#ba6866", "#8f8f89")  # as prontas; a pessoa também monta a dela
CATEGORIAS_INICIAIS = (
    ("Mercado", "#488c58", "gasto"), ("Alimentação", "#e392b1", "gasto"), ("Moradia", "#60a2d8", "gasto"),
    ("Transporte", "#9077bc", "gasto"), ("Saúde", "#e49478", "gasto"), ("Lazer", "#d4af5c", "gasto"),
    ("Outros", "#8f8f89", "gasto"), ("Salário", "#60a2d8", "receita"), ("Trabalho extra", "#488c58", "receita"), ("Juros e dividendos", "#9077bc", "receita"),
    ("Aluguel", "#d4af5c", "receita"), ("Venda", "#e392b1", "receita"), ("Presente ou ajuda", "#e49478", "receita"), ("Outras receitas", "#8f8f89", "receita"),
)


class Recusa(Exception):
    """Pedido que não pode ser atendido. A mensagem vai para a tela."""

    def __init__(self, mensagem: str, status: int = 422):
        super().__init__(mensagem)
        self.status = status


def _centavos(valor, minimo=-VALOR_MAXIMO) -> int:
    if type(valor) is not int or not minimo <= valor <= VALOR_MAXIMO:
        raise Recusa("Digite um valor maior que zero e menor que R$ 1 bilhão." if minimo > 0 else "Esse valor é grande demais.")
    return valor


def reais(centavos: int) -> str:
    texto = f"{abs(centavos) / 100:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"{'-' if centavos < 0 else ''}R$ {texto}"


def _data(texto: str) -> str:
    try:
        d = date.fromisoformat(texto)
    except (TypeError, ValueError):
        raise Recusa("Escolha uma data válida.")
    if not 2000 <= d.year <= 2100:
        raise Recusa("Escolha uma data entre 2000 e 2100.")
    return d.isoformat()


def _nome(texto: str) -> str:
    nome = " ".join(texto.split())
    if not 1 <= len(nome) <= 60:
        raise Recusa("Dê um nome de até 60 letras.")
    return nome


def _buscar(con, tabela: str, usuario: int, id_, nome: str) -> sqlite3.Row:
    linha = con.execute(f"SELECT * FROM {tabela} WHERE usuario_id=? AND id=?", (usuario, id_)).fetchone()
    if not linha:
        raise Recusa(f"{nome} não encontrada.", 404)
    return linha


# ---------- contas ----------

TIPOS = {"corrente": "Conta corrente", "poupanca": "Poupança", "investimento": "Investimento", "carteira": "Dinheiro em espécie"}
DO_DIA = ("corrente", "carteira")


def nome_sql(c: str, sempre: str = "0") -> str:
    """O nome da conta e, quando pode haver dúvida, qual dos tipos dela é. `sempre`: condição em que o tipo aparece de todo jeito."""
    tipos = " ".join(f"WHEN '{t}' THEN ': {n}'" for t, n in TIPOS.items() if t != "carteira")
    return f"""{c}.nome || CASE WHEN {sempre} OR ({c}.banco IS NOT NULL AND {c}.tipo='investimento') OR EXISTS (SELECT 1 FROM contas g WHERE g.usuario_id={c}.usuario_id AND g.grupo={c}.grupo AND g.id<>{c}.id
        AND (g.arquivada_em IS NULL OR {c}.arquivada_em IS NOT NULL)) THEN CASE {c}.tipo {tipos} ELSE '' END ELSE '' END"""


def _contas(con, usuario, filtro="", *valores) -> list[dict]:
    """Conta ligada a um banco do histórico parte da última abertura do mês que já chegou. As outras, do saldo inicial."""
    return [_conta_publica(c) for c in con.execute(f"""
        SELECT c.*, {nome_sql("c")} AS nome_completo, (SELECT count(*) FROM lancamentos u JOIN contas uc ON uc.id=u.conta_id WHERE uc.usuario_id=c.usuario_id AND uc.grupo=c.grupo AND u.excluido_em IS NULL) AS usos, a.saldo AS abertura_saldo, coalesce(a.saldo, c.saldo_inicial) + coalesce((SELECT sum(l.valor) FROM lancamentos l
            WHERE l.usuario_id=c.usuario_id AND l.conta_id=c.id AND l.situacao='realizado' AND l.excluido_em IS NULL
            AND l.data >= coalesce(c.abertura_mes || '-01', '')), 0) AS saldo
        FROM (SELECT *, (SELECT max(mes) FROM saldos_mensais s WHERE s.usuario_id=contas.usuario_id AND s.banco=contas.banco AND s.parte=contas.parte
                AND s.origem<>'estimado' AND s.mes<=? AND s.mes || '-01'>=contas.data_inicial) AS abertura_mes FROM contas) c
        LEFT JOIN saldos_mensais a ON a.usuario_id=c.usuario_id AND a.banco=c.banco AND a.parte=c.parte AND a.mes=c.abertura_mes
        WHERE c.usuario_id=? {filtro} ORDER BY c.dia_a_dia DESC, c.id""", (datas.hoje().isoformat()[:7], usuario, *valores))]


def _conta_ativa(con, usuario, id_) -> sqlite3.Row:
    c = _buscar(con, "contas", usuario, id_, "Conta")
    if c["arquivada_em"]:
        raise Recusa(f"A conta {c['nome']} está arquivada. Reative a conta e tente de novo.")
    return c


def _conta_por_id(con, usuario, id_) -> dict:
    return _contas(con, usuario, "AND c.id=?", id_)[0]


def ficha(c) -> dict:
    """Titular e situação, iguais na conta do app e no banco que só existe no histórico."""
    return dict(titular=c["titular"], mudancas=[m for m in c["mudancas"].split(",") if m], continua=c["continua"],
                instituicao=c["instituicao"], apelido=c["apelido"], sem_dados=bool(c["sem_dados"]))


def ativa_em(mudancas: list[str], dia: str) -> bool:
    """A conta começa ativa, e cada data troca a situação."""
    return sum(m <= dia for m in mudancas) % 2 == 0


def _titular(texto: str) -> str:
    texto = " ".join(texto.split())
    if len(texto) > 60:
        raise Recusa("Escreva o titular com até 60 letras.")
    return texto


def identificar(d: dict, atual: dict | None = None) -> dict:
    """Banco, apelido e titular formam o nome da conta. Sem banco, vale o nome escrito. Campo que não veio fica como estava."""
    atual = atual or {}
    titular = atual.get("titular") if d.get("titular") is None else _titular(d["titular"])
    novo = d.get("instituicao") is not None
    instituicao, apelido = (d["instituicao"], d.get("apelido") or "") if novo else (atual.get("instituicao"), atual.get("apelido") or "")
    instituicao, apelido = instituicao and " ".join(instituicao.split()), " ".join(apelido.split())
    if len(apelido) > 60 or len(instituicao or "") > 60:
        raise Recusa("Escreva o banco e o apelido com até 60 letras cada um.")
    if d.get("tipo") == "carteira":
        instituicao = instituicao and ""
    if instituicao:
        instituicao = bancos.achar(instituicao)
        nome = ", ".join(p for p in (bancos.nome(instituicao), apelido, titular) if p)
        return dict(nome=nome, instituicao=instituicao, apelido=apelido, titular=titular)
    escrito = apelido if novo and apelido else d["nome"]
    if novo and not escrito.strip():
        raise Recusa("Escolha o banco ou dê um nome para a conta.")
    return dict(nome=_nome(escrito), instituicao=instituicao, apelido="", titular=titular)


def repetida(quem: dict) -> Recusa:
    if not quem["instituicao"]:
        return Recusa("Já existe uma conta com esse nome.", 409)
    if quem["titular"]:
        return Recusa(f"{quem['titular']} já tem uma conta neste banco. Dê um apelido para diferenciar.", 409)
    return Recusa("Já existe uma conta neste banco sem titular. Escolha o titular ou dê um apelido.", 409)


CORES_DA_MARCA = ("dourado", "verde", "azul", "terra", "lilas", "agua", "bege", "cinza")


def marcas(con, usuario: int) -> dict[str, dict]:
    """O marcador de cada titular: uma cor e até 2 letras."""
    return {m["titular"]: dict(cor=m["cor"], letras=m["letras"]) for m in con.execute("SELECT * FROM marcas_do_titular WHERE usuario_id = ? ORDER BY titular", (usuario,))}


def pessoas(con, usuario: int) -> list[str]:
    """Quem foi incluído em Titulares, mesmo sem conta."""
    return [q for q, in con.execute("SELECT titular FROM marcas_do_titular WHERE usuario_id = ? AND cadastrado = 1 ORDER BY titular", (usuario,))]


def gravar_marcas(con, usuario: int, novas: dict[str, dict] | None, cadastrar=False) -> None:
    for quem, m in (novas or {}).items():
        quem, letras = _titular(quem), m["letras"].strip().upper()
        if not quem or m["cor"] not in CORES_DA_MARCA or not 1 <= len(letras) <= 2:
            raise Recusa("Escolha uma cor da lista e até 2 letras para o marcador.")
        con.execute("""INSERT INTO marcas_do_titular (usuario_id, titular, cor, letras, cadastrado) VALUES (?,?,?,?,?)
            ON CONFLICT DO UPDATE SET cor = excluded.cor, letras = excluded.letras, cadastrado = max(cadastrado, excluded.cadastrado)""", (usuario, quem, m["cor"], letras, int(cadastrar)))


def imagens(con, usuario: int) -> dict[str, str]:
    """Ícones que a pessoa enviou, por banco."""
    return dict(con.execute("SELECT instituicao, imagem FROM imagens_dos_bancos WHERE usuario_id = ? ORDER BY instituicao", (usuario,)).fetchall())


def gravar_imagem(con, usuario: int, instituicao: str | None, imagem: str | None) -> None:
    if not imagem or not instituicao:
        return
    try:
        bancos.conferir_imagem(imagem)
    except ValueError:
        raise Recusa("Não deu para usar essa imagem. Escolha outra.")
    con.execute("INSERT OR REPLACE INTO imagens_dos_bancos (usuario_id, instituicao, imagem) VALUES (?,?,?)", (usuario, instituicao, imagem))


def _mudancas(lista: list[str], inicio: str) -> str:
    """Datas em que a conta parou ou voltou, em ordem, entre o começo dela e hoje."""
    if len(lista) > 40:
        raise Recusa("São mudanças demais para uma conta.")
    lista = [_data(m) for m in lista]
    if lista and lista[-1] > datas.hoje().isoformat():
        raise Recusa("A data não pode ser no futuro.")
    if lista and lista[0] <= inicio:
        raise Recusa(f"A data precisa ser depois de {datas.br(inicio)}, quando a conta começou.")
    if any(b <= a for a, b in zip(lista, lista[1:])):
        raise Recusa("Cada data precisa ser depois da anterior.")
    return ",".join(lista)


def _conta_publica(c) -> dict:
    return dict(nome=c["nome_completo"], titulo=c["nome"], grupo=c["grupo"] or c["id"], parte=c["parte"]) | {k: c[k] for k in ("id", "tipo", "saldo_inicial", "data_inicial", "saldo", "agencia", "numero")} | ficha(c) | {
        "dia_a_dia": bool(c["dia_a_dia"]), "arquivada": bool(c["arquivada_em"]),
        "usos": c["usos"], "ja_conectada": None if c["ja_conectada"] is None else bool(c["ja_conectada"]), "banco": c["banco"],
        "abertura": c["abertura_mes"] and dict(mes=c["abertura_mes"], saldo=c["abertura_saldo"])}


def listar_contas(con, usuario, arquivadas=False) -> list[dict]:
    return _contas(con, usuario, "" if arquivadas else "AND c.arquivada_em IS NULL")


def do_grupo(con, usuario, grupo, arquivadas=False) -> list[dict]:
    """Os tipos que a mesma conta tem no banco."""
    return [c for c in listar_contas(con, usuario, arquivadas) if c["grupo"] == grupo]


def _validar_conta(con, usuario, d, atual=None, grupo=None) -> tuple[dict, tuple]:
    grupo = atual["grupo"] if atual else grupo
    quem = identificar(d, atual)
    if con.execute("SELECT 1 FROM contas WHERE usuario_id=? AND arquivada_em IS NULL AND coalesce(grupo,id) IS NOT ? AND normalizar(nome)=?",
                   (usuario, grupo, normalizar(quem["nome"]))).fetchone():
        raise repetida(quem)
    outros = {c["tipo"] for c in do_grupo(con, usuario, grupo) if not atual or c["id"] != atual["id"]}
    if d["tipo"] in outros:
        raise Recusa(f"Esta conta já tem {TIPOS[d['tipo']]}.", 409)
    if outros and "carteira" in outros | {d["tipo"]}:
        raise Recusa("Dinheiro em espécie não fica dentro de uma conta de banco.")
    inicio = _data(d["data_inicial"])
    if inicio > datas.hoje().isoformat():
        raise Recusa("A data do saldo inicial não pode ser no futuro.")
    return quem, (d["tipo"], int(d["dia_a_dia"]), _centavos(d["saldo_inicial"]), inicio)


def numero_no_banco(texto: str) -> str:
    texto = " ".join(texto.split())
    if not re.fullmatch(r"(?=.*[0-9])[0-9xXpP./ -]{1,20}|", texto):
        raise Recusa("Use só números, ponto, traço e o dígito X na agência e na conta, com até 20 caracteres.")
    return texto


def dados_de_agencia(d: dict, atual: dict, tipo: str = "") -> dict:
    """Agência e número são opcionais. Campo que não veio fica como estava; carteira e conta marcada como N/A não têm nenhum dos dois."""
    sem = atual["sem_dados"] if d.get("sem_dados") is None else d["sem_dados"]
    if tipo == "carteira" or sem:
        return dict(agencia="", numero="", sem_dados=bool(sem) and tipo != "carteira")
    return {k: atual[k] if d.get(k) is None else numero_no_banco(d[k]) for k in ("agencia", "numero")} | dict(sem_dados=False)


def gravar_cadastro(con, usuario, id_, quem: dict, d: dict, tipo: str) -> None:
    """Quem é a conta: nome, banco, apelido, titular, agência e número, com o marcador e o ícone enviados junto."""
    c = _conta_por_id(con, usuario, id_)
    novo = quem | dados_de_agencia(d, c, tipo)  # vale para todos os tipos da conta
    con.execute(f"UPDATE contas SET {', '.join(f'{k}=?' for k in novo)} WHERE usuario_id=? AND coalesce(grupo,id)=?", (*novo.values(), usuario, c["grupo"]))
    gravar_marcas(con, usuario, d.get("marcas"))
    gravar_imagem(con, usuario, quem["instituicao"], d.get("imagem"))


def criar_conta(con, usuario, d, grupo=None) -> dict:
    with gravar(con):
        quem, campos = _validar_conta(con, usuario, d, grupo=grupo)
        id_ = con.execute("INSERT INTO contas (nome,tipo,dia_a_dia,saldo_inicial,data_inicial,usuario_id,mudancas,continua) VALUES (?,?,?,?,?,?,?,?)",
                          (quem["nome"], *campos, usuario, ",".join(d.get("mudancas") or []), d.get("continua") or "")).lastrowid
        con.execute("UPDATE contas SET grupo=coalesce(?,id) WHERE usuario_id=? AND id=?", (grupo, usuario, id_))
        gravar_cadastro(con, usuario, id_, quem, d, d["tipo"])
    return _conta_por_id(con, usuario, id_)


def criar_cadastro(con, usuario, d) -> list[dict]:
    """Uma conta com todos os tipos marcados, cada um com o saldo dele."""
    tipos = [t["tipo"] for t in d["tipos"]]
    if not tipos:
        raise Recusa("Marque pelo menos um tipo.")
    grupo = None
    with gravar(con):
        for t in d["tipos"]:
            corpo = d | dict(tipo=t["tipo"], saldo_inicial=t["saldo"], dia_a_dia=t["tipo"] in DO_DIA)
            grupo = criar_conta(con, usuario, corpo, grupo)["grupo"]
    return do_grupo(con, usuario, grupo)


def _sem_cartao(con, usuario, id_) -> None:
    c = con.execute("SELECT nome FROM cartoes WHERE usuario_id=? AND conta_id=? AND arquivado_em IS NULL ORDER BY id", (usuario, id_)).fetchone()
    if c:
        raise Recusa(f"Esta conta paga o cartão {c['nome']}. Antes, escolha outra conta no cartão ou arquive o cartão.")


def editar_conta(con, usuario, id_, d) -> dict:
    with gravar(con):
        _conta_ativa(con, usuario, id_)
        if d["tipo"] == "investimento":
            _sem_cartao(con, usuario, id_)
        quem, campos = _validar_conta(con, usuario, d, _conta_por_id(con, usuario, id_))
        if con.execute("SELECT 1 FROM lancamentos WHERE usuario_id=? AND conta_id=? AND data<?", (usuario, id_, campos[-1])).fetchone():
            raise Recusa("Há lançamentos antes dessa data. Escolha uma data anterior a eles.")
        con.execute("UPDATE contas SET tipo=?,dia_a_dia=?,saldo_inicial=?,data_inicial=? WHERE usuario_id=? AND id=?",
                    (*campos, usuario, id_))
        gravar_cadastro(con, usuario, id_, quem, d, d["tipo"])
        con.execute("UPDATE contas SET ja_conectada=NULL WHERE usuario_id=? AND id=? AND tipo<>'investimento'", (usuario, id_))
    return _conta_por_id(con, usuario, id_)


def marcar_conectada(con, usuario, id_, ja_conectada: bool) -> dict:
    """A pessoa diz se o dinheiro desta conta já aparece nos investimentos conectados."""
    with gravar(con):
        if _conta_ativa(con, usuario, id_)["tipo"] != "investimento":
            raise Recusa("Só contas do tipo Investimento podem estar nos investimentos conectados.")
        con.execute("UPDATE contas SET ja_conectada=? WHERE usuario_id=? AND id=?", (ja_conectada, usuario, id_))
    return _conta_por_id(con, usuario, id_)


def _arquivar(con, usuario, c: dict) -> None:
    if c["saldo"]:
        raise Recusa(f"Para arquivar, o saldo precisa ser zero{'' if c['nome'] == c['titulo'] else ' em ' + TIPOS[c['tipo']]}. Transfira ou ajuste o saldo antes.")
    if con.execute("SELECT 1 FROM lancamentos WHERE usuario_id=? AND conta_id=? AND situacao='previsto' AND excluido_em IS NULL", (usuario, c["id"])).fetchone():
        raise Recusa("Esta conta tem lançamentos previstos. Confirme ou exclua antes de arquivar.")
    _sem_cartao(con, usuario, c["id"])
    con.execute("UPDATE contas SET arquivada_em=? WHERE usuario_id=? AND id=?", (datas.hoje().isoformat(), usuario, c["id"]))


def _reativar(con, usuario, c: dict) -> None:
    _validar_conta(con, usuario, c | dict(nome=c["titulo"]), c)
    con.execute("UPDATE contas SET arquivada_em=NULL WHERE usuario_id=? AND id=?", (usuario, c["id"]))


def arquivar_conta(con, usuario, id_, arquivar: bool) -> dict:
    """A conta vai e volta inteira, com todos os tipos. Um tipo tirado antes só volta se a pessoa pedir."""
    with gravar(con):
        linha = _buscar(con, "contas", usuario, id_, "Conta")
        c = _conta_por_id(con, usuario, id_)
        ativas = do_grupo(con, usuario, c["grupo"])
        if arquivar:
            for x in ativas if not c["arquivada"] else []:
                _arquivar(con, usuario, x)
        elif c["arquivada"]:
            _reativar(con, usuario, c)
            juntas = con.execute("SELECT id FROM contas WHERE usuario_id=? AND grupo=? AND arquivada_em=? AND id<>? ORDER BY id DESC",
                                 (usuario, c["grupo"], linha["arquivada_em"], id_)).fetchall()
            for outra, in juntas if not ativas else []:
                x = _conta_por_id(con, usuario, outra)
                if x["tipo"] not in {y["tipo"] for y in do_grupo(con, usuario, c["grupo"])}:
                    _reativar(con, usuario, x)
    return _conta_por_id(con, usuario, id_)


def excluir_conta(con, usuario, id_) -> None:
    """Só sai a conta sem lançamentos, com todos os tipos. A lixeira dela sai junto. O histórico do banco continua guardado."""
    with gravar(con):
        _buscar(con, "contas", usuario, id_, "Conta")
        c = _conta_por_id(con, usuario, id_)
        if c["usos"]:
            raise Recusa(f"{c['titulo']} tem {c['usos']} {'lançamento' if c['usos'] == 1 else 'lançamentos'}. Exclua os lançamentos antes ou arquive a conta.", 409)
        do = "(SELECT id FROM contas WHERE usuario_id=? AND grupo=?)"
        dela = (usuario, usuario, c["grupo"])
        if cartao := con.execute(f"SELECT nome FROM cartoes WHERE usuario_id=? AND conta_id IN {do} ORDER BY id", dela).fetchone():
            raise Recusa(f"Esta conta paga o cartão {cartao['nome']}. Antes, escolha outra conta no cartão.", 409)
        con.execute(f"DELETE FROM lancamentos WHERE usuario_id=? AND (conta_id IN {do} OR transferencia_id IN (SELECT transferencia_id FROM lancamentos WHERE usuario_id=? AND conta_id IN {do}))",
                    (*dela, usuario, usuario, c["grupo"]))
        con.execute("DELETE FROM contas WHERE usuario_id=? AND grupo=?", (usuario, c["grupo"]))


def ajustar_saldo(con, usuario, id_, saldo_real: int, pedido: str | None) -> dict:
    _centavos(saldo_real)
    with gravar(con):
        _conta_ativa(con, usuario, id_)
        if not _ja_gravado(con, usuario, pedido):
            diferenca = saldo_real - _conta_por_id(con, usuario, id_)["saldo"]
            if not diferenca:
                raise Recusa("O saldo já é esse. Nada foi mudado.")
            _inserir(con, usuario, id_, "ajuste", diferenca, datas.hoje().isoformat(), "realizado", "Ajuste de saldo", pedido=pedido)
    return _conta_por_id(con, usuario, id_)


# ---------- categorias ----------

def criar_categorias_iniciais(con, usuario) -> None:
    con.executemany("INSERT INTO categorias (usuario_id,nome,cor,tipo) VALUES (?,?,?,?)", [(usuario, *c) for c in CATEGORIAS_INICIAIS])


def listar_categorias(con, usuario) -> list[dict]:
    """`usos`: quantos lançamentos e compras no cartão têm a categoria, também os previstos. Compra parcelada conta uma vez."""
    return [{k: c[k] for k in ("id", "nome", "cor", "tipo", "usos")} | {"arquivada": bool(c["arquivada_em"]), "rende": c["tipo"] == "receita" and bool(c["rende"])} for c in con.execute(f"""
        SELECT k.*, {RENDE} AS rende, coalesce(u.usos, 0) AS usos FROM categorias k LEFT JOIN (SELECT categoria_id, count(*) AS usos FROM
            (SELECT categoria_id FROM lancamentos WHERE usuario_id=? AND excluido_em IS NULL UNION ALL SELECT categoria_id FROM compras WHERE usuario_id=? AND excluido_em IS NULL
            UNION ALL SELECT categoria_id FROM assinaturas a WHERE usuario_id=? AND (fim IS NULL OR (fim > gerada_ate AND fim >= substr(inicio, 1, 7))) AND NOT EXISTS (SELECT 1 FROM compras x WHERE x.assinatura_id=a.id AND x.excluido_em IS NULL))
            GROUP BY categoria_id) u ON u.categoria_id=k.id
        WHERE k.usuario_id=? ORDER BY k.tipo, k.id""", (usuario, usuario, usuario, usuario))]


def _cor(cor: str) -> str:
    if not re.fullmatch("#[0-9a-f]{6}", cor.lower()):
        raise Recusa("Escolha uma cor da lista ou digite um código como #60a2d8.")
    return cor.lower()


def _validar_categoria(con, usuario, nome, tipo, id_=None) -> str:
    nome = _nome(nome)
    if con.execute("SELECT 1 FROM categorias WHERE usuario_id=? AND tipo=? AND arquivada_em IS NULL AND id IS NOT ? AND normalizar(nome)=?",
                   (usuario, tipo, id_, normalizar(nome))).fetchone():
        raise Recusa("Já existe uma categoria com esse nome.", 409)
    return nome


def _categoria_por_id(con, usuario, id_) -> dict:
    return next(c for c in listar_categorias(con, usuario) if c["id"] == id_)


def criar_categoria(con, usuario, d) -> dict:
    with gravar(con):
        nome = _validar_categoria(con, usuario, d["nome"], d["tipo"])
        id_ = con.execute("INSERT INTO categorias (usuario_id,nome,cor,tipo) VALUES (?,?,?,?)", (usuario, nome, _cor(d["cor"]), d["tipo"])).lastrowid
    return _categoria_por_id(con, usuario, id_)


def editar_categoria(con, usuario, id_, d) -> dict:
    with gravar(con):
        c = _buscar(con, "categorias", usuario, id_, "Categoria")
        nome = _validar_categoria(con, usuario, d["nome"], c["tipo"], id_)
        con.execute("UPDATE categorias SET nome=?, cor=? WHERE usuario_id=? AND id=?", (nome, _cor(d["cor"]), usuario, id_))
    return _categoria_por_id(con, usuario, id_)


def arquivar_categoria(con, usuario, id_, arquivar: bool) -> dict:
    with gravar(con):
        c = _buscar(con, "categorias", usuario, id_, "Categoria")
        if not arquivar:
            _validar_categoria(con, usuario, c["nome"], c["tipo"], id_)
        con.execute("UPDATE categorias SET arquivada_em=? WHERE usuario_id=? AND id=?",
                    (datas.hoje().isoformat() if arquivar else None, usuario, id_))
    return _categoria_por_id(con, usuario, id_)


def excluir_categoria(con, usuario, id_) -> None:
    """Só sai a categoria sem lançamentos. O que está na lixeira não segura: se voltar, volta sem categoria."""
    with gravar(con):
        _buscar(con, "categorias", usuario, id_, "Categoria")
        c = _categoria_por_id(con, usuario, id_)
        if c["usos"]:
            raise Recusa(f"{c['nome']} tem {c['usos']} {'lançamento' if c['usos'] == 1 else 'lançamentos'}. Arquive a categoria ou troque a categoria deles antes.", 409)
        for tabela in ("lancamentos", "compras", "assinaturas"):
            con.execute(f"UPDATE {tabela} SET categoria_id=NULL WHERE usuario_id=? AND categoria_id=?", (usuario, id_))
        con.execute("DELETE FROM categorias WHERE usuario_id=? AND id=?", (usuario, id_))


# ---------- lançamentos ----------

def _inserir(con, usuario, conta, tipo, valor, data, situacao, descricao, categoria=None, transferencia=None, pedido=None, vencimento=None, lancado_em=None, agendado=False) -> int:
    return con.execute(
        "INSERT INTO lancamentos (usuario_id,conta_id,tipo,valor,data,situacao,descricao,categoria_id,transferencia_id,pedido,vencimento,lancado_em,agendado,autor_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,autor())",
        (usuario, conta, tipo, valor, data, situacao, descricao, categoria, transferencia, pedido, data if situacao == "previsto" and not agendado else vencimento, lancado_em or datas.hoje().isoformat(), int(agendado))).lastrowid


def _dia_lancado(d) -> str:
    """Sem internet, o aparelho diz em que dia a pessoa digitou. Um dia que não serve vira hoje."""
    hoje = datas.hoje().isoformat()
    try:
        return min(_data(d.get("lancado_em") or hoje), hoje)
    except Recusa:
        return hoje


def _vencimento(d, atual=None) -> str | None:
    """Num lançamento já feito, o vencimento é opcional. None: o pedido não fala disso. Vazio: a pessoa tirou."""
    v = d.get("vencimento")
    return atual if v is None else _data(v) if v else None


def _pode_agendar(tipo: str, data: str, desde: str) -> None:
    if tipo == "receita":
        raise Recusa("Receita não é agendada. Deixe como A receber.")
    if data < desde:
        raise Recusa("O agendamento não pode ter data passada.")


def _ja_gravado(con, usuario, pedido) -> int | None:
    linha = pedido and con.execute("SELECT id FROM lancamentos WHERE usuario_id=? AND pedido=?", (usuario, pedido)).fetchone()
    return linha["id"] if linha else None


def _validar_categoria_do(con, usuario, tipo, id_, atual=None) -> None:
    if id_ is None:
        return
    cat = _buscar(con, "categorias", usuario, id_, "Categoria")
    if cat["tipo"] != tipo:
        raise Recusa("Essa categoria não serve para este tipo de lançamento.")
    if cat["arquivada_em"] and cat["id"] != atual:
        raise Recusa(f"A categoria {cat['nome']} está arquivada. Escolha outra.")


def _descricao(texto: str) -> str:
    texto = " ".join(texto.split())
    if len(texto) > 80:
        raise Recusa("Use até 80 letras na descrição.")
    return texto


def _depois_do_comeco(c, data: str) -> None:
    if data < c["data_inicial"]:
        raise Recusa(f"A conta {c['nome']} começa em {datas.br(c['data_inicial'])}. O que veio antes já está no saldo inicial.")


def _validar_lancamento(con, usuario, tipo, d, categoria_atual=None) -> tuple[int, str, str]:
    valor, data = _centavos(d["valor"], 1), _data(d["data"])
    if d.get("conta_id") is None:
        raise Recusa("Escolha a conta.")
    if d.get("reembolso") and tipo != "receita":
        raise Recusa("Só uma receita pode ser reembolso.")
    if d.get("reembolso") and d["categoria_id"] is None:
        raise Recusa("Escolha qual gasto foi devolvido.")
    contas = [_conta_ativa(con, usuario, d["conta_id"])]
    if tipo == "transferencia":
        contas.append(_conta_ativa(con, usuario, d["destino_id"]))
        if contas[0]["id"] == contas[1]["id"]:
            raise Recusa("Escolha duas contas diferentes.")
        if d["categoria_id"] is not None:
            raise Recusa("Transferência não tem categoria.")
    else:
        _validar_categoria_do(con, usuario, "gasto" if d.get("reembolso") else tipo, d["categoria_id"], categoria_atual)
    for c in contas:
        _depois_do_comeco(c, data)
    return valor, data, _descricao(d["descricao"])


def _continua_em_hoje(con, usuario, destino) -> None:
    """Dinheiro que vai para uma conta corrente segue no saldo do dia a dia. Quem ainda não escolheu o que entra em Hoje continua escolhendo."""
    con.execute("""UPDATE contas SET dia_a_dia=1 WHERE usuario_id=? AND id=? AND tipo='corrente'
        AND EXISTS (SELECT 1 FROM contas d WHERE d.usuario_id=contas.usuario_id AND d.dia_a_dia=1 AND d.arquivada_em IS NULL)""", (usuario, destino))


def _terceiro(d, tipo: str) -> str | None:
    """Quem recebeu, quando o dinheiro foi para a conta de outra pessoa. None: o pedido não fala disso."""
    if d.get("terceiro") is None:
        return None
    quem = " ".join(d["terceiro"].split())
    if tipo != "gasto":
        raise Recusa("Conta de terceiro vale só para dinheiro que sai.")
    if not 1 <= len(quem) <= 60:
        raise Recusa("Escreva para quem foi enviado, com até 60 letras.")
    return quem


def criar_lancamento(con, usuario, d) -> dict:
    tipo = d["tipo"]
    if tipo not in ("gasto", "receita", "transferencia"):
        raise Recusa("Tipo de lançamento inválido.")
    with gravar(con):
        id_ = _ja_gravado(con, usuario, d["pedido"])
        if id_ is None and d["pedido"] and (compra := con.execute("SELECT id FROM compras WHERE usuario_id=? AND pedido=?", (usuario, d["pedido"])).fetchone()):
            from . import cartoes  # cartoes usa este arquivo
            return cartoes._ver_compra(con, usuario, compra["id"])  # já entrou como compra no cartão
        if id_ is None:
            valor, data, descricao = _validar_lancamento(con, usuario, tipo, d)
            agendado = bool(d.get("agendado"))
            situacao = "previsto" if agendado or d["previsto"] or data > datas.hoje().isoformat() else "realizado"
            comum = (data, situacao, descricao)
            dias = dict(vencimento=_vencimento(d), lancado_em=_dia_lancado(d), agendado=agendado)
            if agendado:  # o que esperou no aparelho pode subir depois do dia agendado
                _pode_agendar(tipo, data, dias["lancado_em"])
            if tipo == "transferencia":
                codigo = uuid.uuid4().hex
                id_ = _inserir(con, usuario, d["conta_id"], tipo, -valor, *comum, transferencia=codigo, pedido=d["pedido"], **dias)
                _inserir(con, usuario, d["destino_id"], tipo, valor, *comum, transferencia=codigo, **dias)
                if situacao == "realizado":
                    _continua_em_hoje(con, usuario, d["destino_id"])
            else:
                terceiro = _terceiro(d, tipo)
                id_ = _inserir(con, usuario, d["conta_id"], tipo, valor if tipo == "receita" else -valor, *comum,
                               categoria=d["categoria_id"], pedido=d["pedido"], **dias)
                con.execute("UPDATE lancamentos SET terceiro=?, reembolso=? WHERE usuario_id=? AND id=?", (terceiro or "", int(bool(d.get("reembolso"))), usuario, id_))
    return _lancamento_por_id(con, usuario, id_)


def _pontas(con, usuario, id_, excluido=False) -> list[sqlite3.Row]:
    """O lançamento ou as duas pontas da transferência; a saída vem primeiro."""
    l = _buscar(con, "lancamentos", usuario, id_, "Movimentação")  # feminino, por causa da mensagem
    if bool(l["excluido_em"]) != excluido:
        raise Recusa("Este lançamento já foi excluído." if l["excluido_em"] else "Este lançamento não está excluído.", 409)
    pontas = [l]
    if l["transferencia_id"]:
        pontas = con.execute("SELECT * FROM lancamentos WHERE usuario_id=? AND transferencia_id=? ORDER BY valor",
                             (usuario, l["transferencia_id"])).fetchall()
    for p in pontas:
        _conta_ativa(con, usuario, p["conta_id"])
    return pontas


def _mudar(con, usuario, pontas, sql, *valores) -> None:
    for p in pontas:
        con.execute(f"UPDATE lancamentos SET {sql} WHERE usuario_id=? AND id=?", (*valores, usuario, p["id"]))


def editar_lancamento(con, usuario, id_, d) -> dict:
    with gravar(con):
        pontas = _pontas(con, usuario, id_)
        tipo = pontas[0]["tipo"]
        if tipo == "ajuste":
            raise Recusa("O pagamento da fatura não pode ser editado. Exclua e pague de novo." if pontas[0]["fatura"] else "Ajuste não pode ser editado. Exclua e ajuste o saldo de novo.")
        valor, data, descricao = _validar_lancamento(con, usuario, tipo, d, pontas[0]["categoria_id"])
        antes, pedida = pontas[0]["situacao"], d.get("previsto")
        # Sem falar do agendamento, ele continua, a não ser que a pessoa diga que já pagou
        agendado = bool(pontas[0]["agendado"] and pedida is not False if d.get("agendado") is None else d["agendado"])
        if agendado and not (pontas[0]["agendado"] and data == pontas[0]["data"]):
            _pode_agendar(tipo, data, datas.hoje().isoformat())
        situacao = "previsto" if agendado or pedida or data > datas.hoje().isoformat() else antes if pedida is None else "realizado"
        vencimento = data if situacao == "previsto" and not agendado else _vencimento(d, pontas[0]["vencimento"])
        if terceiro := _terceiro(d, tipo):
            _mudar(con, usuario, pontas, "terceiro=?", terceiro)
        _mudar(con, usuario, pontas, "data=?, vencimento=?, situacao=?, agendado=?, descricao=?, categoria_id=?, reembolso=?", data, vencimento, situacao, int(agendado), descricao, d["categoria_id"], int(bool(d.get("reembolso"))))
        _mudar(con, usuario, pontas[:1], "conta_id=?, valor=?", d["conta_id"], valor if tipo == "receita" else -valor)
        if tipo == "transferencia":
            _mudar(con, usuario, pontas[1:], "conta_id=?, valor=?", d["destino_id"], valor)
            if situacao == "realizado":
                _continua_em_hoje(con, usuario, d["destino_id"])
    return _lancamento_por_id(con, usuario, id_)


def confirmar_lancamento(con, usuario, id_, data: str | None = None) -> dict:
    """Previsto que aconteceu. Conta no dia em que foi pago, e o vencimento fica guardado. Sem dizer o dia, foi hoje."""
    hoje = datas.hoje().isoformat()
    data = _data(data or hoje)
    if data > hoje:
        raise Recusa("O pagamento não pode ter data futura.")
    with gravar(con):
        pontas = _pontas(con, usuario, id_)
        if pontas[0]["tipo"] == "ajuste" and not pontas[0]["fatura"]:
            raise Recusa("Ajuste de saldo não muda de situação.")
        for p in pontas:
            _depois_do_comeco(_conta_ativa(con, usuario, p["conta_id"]), data)
        _mudar(con, usuario, pontas, "situacao='realizado', vencimento=CASE WHEN agendado=1 THEN vencimento ELSE coalesce(vencimento, data) END, agendado=0, data=?", data)
        if pontas[0]["tipo"] == "transferencia":
            _continua_em_hoje(con, usuario, pontas[1]["conta_id"])
    return _lancamento_por_id(con, usuario, id_)


def voltar_a_previsto(con, usuario, id_, data: str, vencimento: str | None = None, agendado: bool = False) -> dict:
    """Desfaz a mudança, com as datas que estavam antes. Um agendamento volta mesmo que o dia dele já tenha passado."""
    data = _data(data)
    vence = (_data(vencimento) if vencimento else None) if agendado else data
    with gravar(con):
        pontas = _pontas(con, usuario, id_)
        if pontas[0]["tipo"] == "ajuste" and not pontas[0]["fatura"]:
            raise Recusa("Ajuste de saldo não pode ficar previsto.")
        if agendado and pontas[0]["tipo"] == "receita":
            _pode_agendar("receita", data, data)
        for ponta in pontas:
            if data < _conta_ativa(con, usuario, ponta["conta_id"])["data_inicial"]:
                raise Recusa("Essa data é anterior ao início da conta.")
        _mudar(con, usuario, pontas, "situacao='previsto', data=?, vencimento=?, agendado=?", data, vence, int(agendado))
    return _lancamento_por_id(con, usuario, id_)


def mudar_situacao(con, usuario, id_, situacao: str, data: str, vencimento: str | None = None) -> dict:
    """Em aberto, agendado ou pago. `data` é o dia da situação. `vencimento`: None deixa como está, vazio tira."""
    if situacao not in ("aberto", "agendado", "pago"):
        raise Recusa("Escolha a situação.")
    with gravar(con):
        ponta = _pontas(con, usuario, id_)[0]
        if ponta["tipo"] == "ajuste" and (situacao == "aberto" or not ponta["fatura"]):
            raise Recusa("Para deixar a fatura em aberto, exclua o pagamento." if ponta["fatura"] else "Ajuste de saldo não muda de situação.")
        vence = _vencimento(dict(vencimento=vencimento), ponta["vencimento"])
        if situacao == "pago":
            confirmar_lancamento(con, usuario, id_, data)
            if vencimento is not None:
                _mudar(con, usuario, _pontas(con, usuario, id_), "vencimento=?", vence)
            return _lancamento_por_id(con, usuario, id_)
        data = _data(data)
        if situacao == "agendado" and not (ponta["agendado"] and data == ponta["data"]):
            _pode_agendar(ponta["tipo"], data, datas.hoje().isoformat())
        return voltar_a_previsto(con, usuario, id_, data, vence, situacao == "agendado")


def excluir_lancamento(con, usuario, id_) -> None:
    with gravar(con):
        _mudar(con, usuario, _pontas(con, usuario, id_), "excluido_em=?", datas.hoje().isoformat())


def restaurar_lancamento(con, usuario, id_) -> dict:
    with gravar(con):
        pontas = _pontas(con, usuario, id_, excluido=True)
        if pontas[0]["fatura"]:
            from . import cartoes  # cartoes usa este arquivo
            f = next((f for f in cartoes._faturas(con, usuario, cartoes._cartao(con, usuario, pontas[0]["cartao_id"], ativo=False)) if f["mes"] == pontas[0]["fatura"]), None)
            if not f or f["resto"] < -pontas[0]["valor"]:  # voltar pagaria mais do que a fatura tem em aberto
                raise Recusa("Esta fatura já foi paga de novo." if f and f["pago"] > 0 else "A fatura mudou e tem menos em aberto que este pagamento. Pague de novo pelo valor certo.", 409)
        _mudar(con, usuario, pontas, "excluido_em=NULL")
    return _lancamento_por_id(con, usuario, id_)


def limpar_excluidos(con) -> None:
    limite = (datas.hoje() - timedelta(days=DIAS_PARA_RESTAURAR)).isoformat()
    for tabela in ("lancamentos", "compras"):
        con.execute(f"DELETE FROM {tabela} WHERE excluido_em < ?", (limite,))


DE_TRANSFERENCIA = "l.tipo='transferencia'"
# Receita que nasceu do próprio investimento. Qualquer outra que entra nele é dinheiro novo, um aporte. Sem categoria, continua como rendimento
RENDE = "(" + " OR ".join(f"normalizar(k.nome) LIKE '%{p}%'" for p in ("juro", "dividend", "provento", "rendiment")) + ")"
# A finalidade da transferência sai dos tipos das duas contas: a pessoa não escolhe, e ela nunca contradiz o que aconteceu
_DE, _PARA = "(CASE WHEN l.valor<0 THEN c.tipo ELSE oc.tipo END)", "(CASE WHEN l.valor<0 THEN oc.tipo ELSE c.tipo END)"
_CONSULTA = f"""SELECT l.id, l.tipo, l.valor, l.data, l.situacao, l.descricao, l.terceiro, l.conta_id, {nome_sql("c", DE_TRANSFERENCIA)} AS conta,
  l.categoria_id, k.nome AS categoria, k.cor AS cor, o.conta_id AS outra_conta_id, {nome_sql("oc", DE_TRANSFERENCIA)} AS outra_conta,
  CASE WHEN l.tipo='receita' AND c.tipo='investimento' AND k.id IS NOT NULL AND NOT {RENDE} THEN 'aporte' WHEN l.tipo<>'transferencia' THEN NULL WHEN {_DE}={_PARA} THEN 'entre' WHEN {_PARA}='investimento' THEN 'aporte' WHEN {_DE}='investimento' THEN 'resgate'
    WHEN {_PARA}='poupanca' THEN 'guardado' WHEN {_DE}='poupanca' THEN 'reserva' ELSE 'entre' END AS movimento,
  l.reembolso, l.cartao_id, ct.nome AS cartao, l.fatura, NULL AS compra_id, NULL AS parcela, NULL AS vezes, NULL AS vence, NULL AS data_da_compra, NULL AS valor_da_compra, l.vencimento, l.lancado_em, l.agendado,
  (SELECT nome FROM usuarios WHERE id=coalesce(l.autor_id, l.usuario_id)) AS autor, NULL AS assinatura_id, NULL AS cobranca
  FROM lancamentos l JOIN contas c ON c.id=l.conta_id
  LEFT JOIN categorias k ON k.id=l.categoria_id
  LEFT JOIN cartoes ct ON ct.id=l.cartao_id
  LEFT JOIN lancamentos o ON o.transferencia_id=l.transferencia_id AND o.id<>l.id
  LEFT JOIN contas oc ON oc.id=o.conta_id
  WHERE l.usuario_id=? """
# As mesmas colunas, para as parcelas do cartão. Recebe o dia de hoje e o usuário
PARCELAS = """SELECT x.id, 'gasto' AS tipo, -p.valor AS valor, p.data, CASE WHEN p.data<=? THEN 'realizado' ELSE 'previsto' END AS situacao, x.descricao, '' AS terceiro, NULL AS conta_id, NULL AS conta,
  x.categoria_id, k.nome AS categoria, k.cor AS cor, NULL AS outra_conta_id, NULL AS outra_conta, NULL AS movimento,
  0 AS reembolso, x.cartao_id, ct.nome AS cartao, p.fatura, x.id AS compra_id, p.numero AS parcela, x.vezes, min(p.fatura || '-' || printf('%02d', ct.vence), date(p.fatura || '-01', '+1 month', '-1 day')) AS vence,
  x.data AS data_da_compra, x.valor AS valor_da_compra, NULL AS vencimento, x.lancado_em, 0 AS agendado,
  (SELECT nome FROM usuarios WHERE id=coalesce(x.autor_id, x.usuario_id)) AS autor, x.assinatura_id, x.cobranca
  FROM parcelas p JOIN compras x ON x.id=p.compra_id JOIN cartoes ct ON ct.id=x.cartao_id LEFT JOIN categorias k ON k.id=x.categoria_id
  WHERE x.usuario_id=? """


def _lancamento_por_id(con, usuario, id_) -> dict:
    return dict(con.execute(_CONSULTA + "AND l.id=?", (usuario, id_)).fetchone())


def listar_lancamentos(con, usuario, mes=None, conta=None, categoria=None, busca="", situacao=None, limite=100, pular=0, cartoes=False, cartao=None, ordem="data") -> dict:
    """`conta`: uma ou várias. `cartoes`: junta as parcelas do cartão. Quem soma saldo de conta não pede, porque elas não passam pela conta."""
    sql, valores = _CONSULTA + "AND l.excluido_em IS NULL ", [usuario]
    nas, das = PARCELAS + "AND x.excluido_em IS NULL ", [datas.hoje().isoformat(), usuario]
    if mes:
        try:
            limites = [d.isoformat() for d in datas.limites_do_mes(mes)]
        except ValueError:
            raise Recusa("Escolha um mês válido.")
        sql, nas = sql + "AND l.data BETWEEN ? AND ? ", nas + "AND p.data BETWEEN ? AND ? "
        valores, das = valores + limites, das + limites
    if conta:
        varias = conta if isinstance(conta, list) else [conta]
        sql += f"AND l.conta_id IN ({','.join('?' * len(varias))}) "
        valores.extend(varias)
    else:  # sem filtro de conta, a transferência aparece uma vez, pela saída
        sql += "AND NOT (l.tipo='transferencia' AND l.valor>0) "
    if cartao:
        sql, nas = sql + "AND l.cartao_id=? ", nas + "AND x.cartao_id=? "
        valores.append(cartao), das.append(cartao)
    if categoria:
        sql, nas = sql + "AND l.categoria_id=? ", nas + "AND x.categoria_id=? "
        valores.append(categoria), das.append(categoria)
    if situacao:
        sql, nas = sql + "AND l.situacao=? ", f"SELECT * FROM ({nas}) WHERE situacao=? "
        valores.append(situacao), das.append(situacao)
    if normalizar(busca):
        sql += "AND instr(normalizar(l.descricao || ' ' || l.terceiro), ?) > 0 "
        nas = f"SELECT * FROM ({nas}) WHERE instr(normalizar(descricao), ?) > 0 "
        valores.append(normalizar(busca)), das.append(normalizar(busca))
    if cartoes and not conta:
        sql, valores = f"{sql} UNION ALL {nas}", valores + das
    como = "data, id, compra_id" if situacao == "previsto" else "lancado_em DESC, id DESC, compra_id" if ordem == "lancado" else "data DESC, id DESC, compra_id"
    linhas = con.execute(f"SELECT * FROM ({sql}) ORDER BY {como} LIMIT ? OFFSET ?", (*valores, limite + 1, pular)).fetchall()
    return {"itens": [dict(l) for l in linhas[:limite]], "tem_mais": len(linhas) > limite}


def do_mes(con, usuario, mes: str) -> dict:
    """Receitas e gastos do mês, até hoje. O reembolso diminui os gastos, e o cartão conta no mês em que a fatura vence, depois de paga."""
    from . import cartoes  # cartoes usa este arquivo
    inicio, fim = datas.limites_do_mes(mes)
    no_cartao = sum(g["pago"] for g in cartoes.gastos(con, usuario, inicio.isoformat(), fim.isoformat()))
    r = dict(con.execute("""SELECT coalesce(sum(CASE WHEN tipo='receita' THEN valor END),0) AS entradas,
        coalesce(-sum(CASE WHEN tipo='gasto' THEN valor END),0) AS gastos
        FROM contabil WHERE usuario_id=? AND data BETWEEN ? AND ?""", (usuario, inicio.isoformat(), min(fim, datas.hoje()).isoformat())).fetchone())
    return r | dict(gastos=r["gastos"] + no_cartao, no_cartao=no_cartao)


def resumo(con, usuario, mes: str) -> dict:
    contas = listar_contas(con, usuario)
    total = sum(c["saldo"] for c in contas)
    # Vazio quando não há investimento conectado. Só há risco de contar em dobro quando veio algo
    investimentos = con.execute("SELECT sum(total) FROM investimentos WHERE usuario_id=? AND situacao='gravado'", (usuario,)).fetchone()[0]
    repetido = 0 if investimentos is None else sum(c["saldo"] for c in contas if c["tipo"] == "investimento" and c["ja_conectada"] is not False)
    return do_mes(con, usuario, mes) | {"saldo_total": total, "saldo_dia_a_dia": sum(c["saldo"] for c in contas if c["dia_a_dia"]),
                         "investimentos": investimentos, "repetido": repetido, "patrimonio": total + (investimentos or 0) - repetido}


def sugerir_categoria(con, usuario, tipo, descricao) -> int | None:
    linha = con.execute("""SELECT l.categoria_id FROM (SELECT usuario_id, categoria_id, descricao, tipo, data, excluido_em, id FROM lancamentos
          UNION ALL SELECT usuario_id, categoria_id, descricao, 'gasto', data, excluido_em, id FROM compras) l JOIN categorias k ON k.id=l.categoria_id
        WHERE l.usuario_id=? AND l.tipo=? AND k.tipo=l.tipo AND l.excluido_em IS NULL AND k.arquivada_em IS NULL AND l.descricao<>''
        AND normalizar(l.descricao)=? ORDER BY l.data DESC, l.id DESC LIMIT 1""", (usuario, tipo, normalizar(descricao))).fetchone()
    return linha["categoria_id"] if linha else None
