"""Regras do dinheiro. Toda função recebe o usuário e só enxerga o que é dele."""
import re
import sqlite3
import uuid
from datetime import date, timedelta

from . import datas
from .banco import gravar, normalizar

VALOR_MAXIMO = 99_999_999_999  # R$ 999.999.999,99
DIAS_PARA_RESTAURAR = 30
CORES = ("#7a5577", "#2f7480", "#73753a", "#a3557a", "#6a63a0", "#7d5f48", "#4a4a46")
CATEGORIAS_INICIAIS = (
    ("Mercado", "#73753a", "gasto"), ("Alimentação", "#a3557a", "gasto"), ("Moradia", "#2f7480", "gasto"),
    ("Transporte", "#6a63a0", "gasto"), ("Saúde", "#7a5577", "gasto"), ("Lazer", "#7d5f48", "gasto"),
    ("Outros", "#4a4a46", "gasto"), ("Salário", "#2f7480", "receita"), ("Outras receitas", "#4a4a46", "receita"),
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

def _contas(con, usuario, filtro="", *valores) -> list[dict]:
    """Conta ligada a um banco do histórico parte da última abertura do mês que já chegou. As outras, do saldo inicial."""
    return [_conta_publica(c) for c in con.execute(f"""
        SELECT c.*, a.saldo AS abertura_saldo, coalesce(a.saldo, c.saldo_inicial) + coalesce((SELECT sum(l.valor) FROM lancamentos l
            WHERE l.usuario_id=c.usuario_id AND l.conta_id=c.id AND l.situacao='realizado' AND l.excluido_em IS NULL
            AND l.data >= coalesce(c.abertura_mes || '-01', '')), 0) AS saldo
        FROM (SELECT *, (SELECT max(mes) FROM saldos_mensais s WHERE s.usuario_id=contas.usuario_id AND s.banco=contas.banco AND s.parte='corrente'
                AND s.origem<>'estimado' AND s.mes<=? AND s.mes || '-01'>=contas.data_inicial) AS abertura_mes FROM contas) c
        LEFT JOIN saldos_mensais a ON a.usuario_id=c.usuario_id AND a.banco=c.banco AND a.parte='corrente' AND a.mes=c.abertura_mes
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
    return dict(titular=c["titular"], mudancas=[m for m in c["mudancas"].split(",") if m], continua=c["continua"])


def ativa_em(mudancas: list[str], dia: str) -> bool:
    """A conta começa ativa, e cada data troca a situação."""
    return sum(m <= dia for m in mudancas) % 2 == 0


def _titular(texto: str) -> str:
    texto = " ".join(texto.split())
    if len(texto) > 60:
        raise Recusa("Escreva o titular com até 60 letras.")
    return texto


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
    return {k: c[k] for k in ("id", "nome", "tipo", "saldo_inicial", "data_inicial", "saldo", "agencia", "numero")} | ficha(c) | {
        "dia_a_dia": bool(c["dia_a_dia"]), "arquivada": bool(c["arquivada_em"]),
        "ja_conectada": None if c["ja_conectada"] is None else bool(c["ja_conectada"]), "banco": c["banco"],
        "abertura": c["abertura_mes"] and dict(mes=c["abertura_mes"], saldo=c["abertura_saldo"])}


def listar_contas(con, usuario, arquivadas=False) -> list[dict]:
    return _contas(con, usuario, "" if arquivadas else "AND c.arquivada_em IS NULL")


def _validar_conta(con, usuario, d, id_=None) -> tuple:
    nome = _nome(d["nome"])
    if con.execute("SELECT 1 FROM contas WHERE usuario_id=? AND arquivada_em IS NULL AND id IS NOT ? AND normalizar(nome)=?",
                   (usuario, id_, normalizar(nome))).fetchone():
        raise Recusa("Já existe uma conta com esse nome.", 409)
    inicio = _data(d["data_inicial"])
    if inicio > datas.hoje().isoformat():
        raise Recusa("A data do saldo inicial não pode ser no futuro.")
    return nome, d["tipo"], int(d["dia_a_dia"]), _centavos(d["saldo_inicial"]), inicio


def numero_no_banco(texto: str) -> str:
    texto = " ".join(texto.split())
    if not re.fullmatch(r"(?=.*[0-9])[0-9xXpP./ -]{1,20}|", texto):
        raise Recusa("Use só números, ponto, traço e o dígito X na agência e na conta, com até 20 caracteres.")
    return texto


def _dados_do_banco(con, usuario, id_, d) -> None:
    """Agência e número são opcionais. Campo que não veio fica como estava; carteira não tem nenhum dos dois."""
    for campo in ("agencia", "numero"):
        texto = "" if d["tipo"] == "carteira" else d.get(campo)
        if texto is None:
            continue
        con.execute(f"UPDATE contas SET {campo}=? WHERE usuario_id=? AND id=?", (numero_no_banco(texto), usuario, id_))


def criar_conta(con, usuario, d) -> dict:
    with gravar(con):
        id_ = con.execute("INSERT INTO contas (nome,tipo,dia_a_dia,saldo_inicial,data_inicial,usuario_id) VALUES (?,?,?,?,?,?)",
                          (*_validar_conta(con, usuario, d), usuario)).lastrowid
        _dados_do_banco(con, usuario, id_, d)
    return _conta_por_id(con, usuario, id_)


def editar_conta(con, usuario, id_, d) -> dict:
    with gravar(con):
        _conta_ativa(con, usuario, id_)
        campos = _validar_conta(con, usuario, d, id_)
        if con.execute("SELECT 1 FROM lancamentos WHERE usuario_id=? AND conta_id=? AND data<?", (usuario, id_, campos[-1])).fetchone():
            raise Recusa("Há lançamentos antes dessa data. Escolha uma data anterior a eles.")
        con.execute("UPDATE contas SET nome=?,tipo=?,dia_a_dia=?,saldo_inicial=?,data_inicial=? WHERE usuario_id=? AND id=?",
                    (*campos, usuario, id_))
        _dados_do_banco(con, usuario, id_, d)
        con.execute("UPDATE contas SET ja_conectada=NULL WHERE usuario_id=? AND id=? AND tipo<>'investimento'", (usuario, id_))
    return _conta_por_id(con, usuario, id_)


def marcar_conectada(con, usuario, id_, ja_conectada: bool) -> dict:
    """A pessoa diz se o dinheiro desta conta já aparece nos investimentos conectados."""
    with gravar(con):
        if _conta_ativa(con, usuario, id_)["tipo"] != "investimento":
            raise Recusa("Só contas do tipo Investimento podem estar nos investimentos conectados.")
        con.execute("UPDATE contas SET ja_conectada=? WHERE usuario_id=? AND id=?", (ja_conectada, usuario, id_))
    return _conta_por_id(con, usuario, id_)


def arquivar_conta(con, usuario, id_, arquivar: bool) -> dict:
    with gravar(con):
        c = _buscar(con, "contas", usuario, id_, "Conta")
        if arquivar:
            if _conta_por_id(con, usuario, id_)["saldo"]:
                raise Recusa("Para arquivar, o saldo precisa ser zero. Transfira ou ajuste o saldo antes.")
            if con.execute("SELECT 1 FROM lancamentos WHERE usuario_id=? AND conta_id=? AND situacao='previsto' AND excluido_em IS NULL",
                           (usuario, id_)).fetchone():
                raise Recusa("Esta conta tem lançamentos previstos. Confirme ou exclua antes de arquivar.")
        else:
            _validar_conta(con, usuario, dict(c), id_)
        con.execute("UPDATE contas SET arquivada_em=? WHERE usuario_id=? AND id=?",
                    (datas.hoje().isoformat() if arquivar else None, usuario, id_))
    return _conta_por_id(con, usuario, id_)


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
    return [{k: c[k] for k in ("id", "nome", "cor", "tipo")} | {"arquivada": bool(c["arquivada_em"])} for c in con.execute(
        "SELECT * FROM categorias WHERE usuario_id=? ORDER BY tipo, id", (usuario,))]


def _validar_categoria(con, usuario, nome, cor, tipo, id_=None) -> str:
    nome = _nome(nome)
    if cor not in CORES:
        raise Recusa("Escolha uma das cores da lista.")
    if con.execute("SELECT 1 FROM categorias WHERE usuario_id=? AND tipo=? AND arquivada_em IS NULL AND id IS NOT ? AND normalizar(nome)=?",
                   (usuario, tipo, id_, normalizar(nome))).fetchone():
        raise Recusa("Já existe uma categoria com esse nome.", 409)
    return nome


def _categoria_por_id(con, usuario, id_) -> dict:
    return next(c for c in listar_categorias(con, usuario) if c["id"] == id_)


def criar_categoria(con, usuario, d) -> dict:
    with gravar(con):
        nome = _validar_categoria(con, usuario, d["nome"], d["cor"], d["tipo"])
        id_ = con.execute("INSERT INTO categorias (usuario_id,nome,cor,tipo) VALUES (?,?,?,?)", (usuario, nome, d["cor"], d["tipo"])).lastrowid
    return _categoria_por_id(con, usuario, id_)


def editar_categoria(con, usuario, id_, d) -> dict:
    with gravar(con):
        c = _buscar(con, "categorias", usuario, id_, "Categoria")
        nome = _validar_categoria(con, usuario, d["nome"], d["cor"], c["tipo"], id_)
        con.execute("UPDATE categorias SET nome=?, cor=? WHERE usuario_id=? AND id=?", (nome, d["cor"], usuario, id_))
    return _categoria_por_id(con, usuario, id_)


def arquivar_categoria(con, usuario, id_, arquivar: bool) -> dict:
    with gravar(con):
        c = _buscar(con, "categorias", usuario, id_, "Categoria")
        if not arquivar:
            _validar_categoria(con, usuario, c["nome"], c["cor"], c["tipo"], id_)
        con.execute("UPDATE categorias SET arquivada_em=? WHERE usuario_id=? AND id=?",
                    (datas.hoje().isoformat() if arquivar else None, usuario, id_))
    return _categoria_por_id(con, usuario, id_)


# ---------- lançamentos ----------

def _inserir(con, usuario, conta, tipo, valor, data, situacao, descricao, categoria=None, transferencia=None, pedido=None) -> int:
    return con.execute(
        "INSERT INTO lancamentos (usuario_id,conta_id,tipo,valor,data,situacao,descricao,categoria_id,transferencia_id,pedido) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (usuario, conta, tipo, valor, data, situacao, descricao, categoria, transferencia, pedido)).lastrowid


def _ja_gravado(con, usuario, pedido) -> int | None:
    linha = pedido and con.execute("SELECT id FROM lancamentos WHERE usuario_id=? AND pedido=?", (usuario, pedido)).fetchone()
    return linha["id"] if linha else None


def _validar_lancamento(con, usuario, tipo, d, categoria_atual=None) -> tuple[int, str, str]:
    valor, data = _centavos(d["valor"], 1), _data(d["data"])
    contas = [_conta_ativa(con, usuario, d["conta_id"])]
    if tipo == "transferencia":
        contas.append(_conta_ativa(con, usuario, d["destino_id"]))
        if contas[0]["id"] == contas[1]["id"]:
            raise Recusa("Escolha duas contas diferentes.")
        if d["categoria_id"] is not None:
            raise Recusa("Transferência não tem categoria.")
    elif d["categoria_id"] is not None:
        cat = _buscar(con, "categorias", usuario, d["categoria_id"], "Categoria")
        if cat["tipo"] != tipo:
            raise Recusa("Essa categoria não serve para este tipo de lançamento.")
        if cat["arquivada_em"] and cat["id"] != categoria_atual:
            raise Recusa(f"A categoria {cat['nome']} está arquivada. Escolha outra.")
    for c in contas:
        if data < c["data_inicial"]:
            raise Recusa(f"A conta {c['nome']} começa em {datas.br(c['data_inicial'])}. O que veio antes já está no saldo inicial.")
    descricao = " ".join(d["descricao"].split())
    if len(descricao) > 80:
        raise Recusa("Use até 80 letras na descrição.")
    return valor, data, descricao


def criar_lancamento(con, usuario, d) -> dict:
    tipo = d["tipo"]
    if tipo not in ("gasto", "receita", "transferencia"):
        raise Recusa("Tipo de lançamento inválido.")
    with gravar(con):
        id_ = _ja_gravado(con, usuario, d["pedido"])
        if id_ is None:
            valor, data, descricao = _validar_lancamento(con, usuario, tipo, d)
            situacao = "previsto" if d["previsto"] or data > datas.hoje().isoformat() else "realizado"
            comum = (data, situacao, descricao)
            if tipo == "transferencia":
                codigo = uuid.uuid4().hex
                id_ = _inserir(con, usuario, d["conta_id"], tipo, -valor, *comum, transferencia=codigo, pedido=d["pedido"])
                _inserir(con, usuario, d["destino_id"], tipo, valor, *comum, transferencia=codigo)
            else:
                id_ = _inserir(con, usuario, d["conta_id"], tipo, valor if tipo == "receita" else -valor, *comum,
                               categoria=d["categoria_id"], pedido=d["pedido"])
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
            raise Recusa("Ajuste não pode ser editado. Exclua e ajuste o saldo de novo.")
        valor, data, descricao = _validar_lancamento(con, usuario, tipo, d, pontas[0]["categoria_id"])
        situacao = "previsto" if data > datas.hoje().isoformat() else pontas[0]["situacao"]
        _mudar(con, usuario, pontas, "data=?, situacao=?, descricao=?, categoria_id=?", data, situacao, descricao, d["categoria_id"])
        _mudar(con, usuario, pontas[:1], "conta_id=?, valor=?", d["conta_id"], valor if tipo == "receita" else -valor)
        if tipo == "transferencia":
            _mudar(con, usuario, pontas[1:], "conta_id=?, valor=?", d["destino_id"], valor)
    return _lancamento_por_id(con, usuario, id_)


def confirmar_lancamento(con, usuario, id_) -> dict:
    """Previsto que aconteceu. Se foi antes da data prevista, vale a data de hoje."""
    with gravar(con):
        pontas = _pontas(con, usuario, id_)
        _mudar(con, usuario, pontas, "situacao='realizado', data=min(data, ?)", datas.hoje().isoformat())
    return _lancamento_por_id(con, usuario, id_)


def voltar_a_previsto(con, usuario, id_, data: str) -> dict:
    """Desfaz a confirmação, com a data que estava prevista."""
    data = _data(data)
    with gravar(con):
        pontas = _pontas(con, usuario, id_)
        if pontas[0]["tipo"] == "ajuste":
            raise Recusa("Ajuste de saldo não pode ficar previsto.")
        for ponta in pontas:
            if data < _conta_ativa(con, usuario, ponta["conta_id"])["data_inicial"]:
                raise Recusa("Essa data é anterior ao início da conta.")
        _mudar(con, usuario, pontas, "situacao='previsto', data=?", data)
    return _lancamento_por_id(con, usuario, id_)


def excluir_lancamento(con, usuario, id_) -> None:
    with gravar(con):
        _mudar(con, usuario, _pontas(con, usuario, id_), "excluido_em=?", datas.hoje().isoformat())


def restaurar_lancamento(con, usuario, id_) -> dict:
    with gravar(con):
        _mudar(con, usuario, _pontas(con, usuario, id_, excluido=True), "excluido_em=NULL")
    return _lancamento_por_id(con, usuario, id_)


def limpar_excluidos(con) -> None:
    limite = (datas.hoje() - timedelta(days=DIAS_PARA_RESTAURAR)).isoformat()
    con.execute("DELETE FROM lancamentos WHERE excluido_em < ?", (limite,))


_CONSULTA = """SELECT l.id, l.tipo, l.valor, l.data, l.situacao, l.descricao, l.conta_id, c.nome AS conta,
  l.categoria_id, k.nome AS categoria, k.cor AS cor, o.conta_id AS outra_conta_id, oc.nome AS outra_conta
  FROM lancamentos l JOIN contas c ON c.id=l.conta_id
  LEFT JOIN categorias k ON k.id=l.categoria_id
  LEFT JOIN lancamentos o ON o.transferencia_id=l.transferencia_id AND o.id<>l.id
  LEFT JOIN contas oc ON oc.id=o.conta_id
  WHERE l.usuario_id=? """


def _lancamento_por_id(con, usuario, id_) -> dict:
    return dict(con.execute(_CONSULTA + "AND l.id=?", (usuario, id_)).fetchone())


def listar_lancamentos(con, usuario, mes=None, conta=None, categoria=None, busca="", situacao=None, limite=100, pular=0) -> dict:
    sql, valores = _CONSULTA + "AND l.excluido_em IS NULL ", [usuario]
    if mes:
        try:
            inicio, fim = datas.limites_do_mes(mes)
        except ValueError:
            raise Recusa("Escolha um mês válido.")
        sql += "AND l.data BETWEEN ? AND ? "
        valores += [inicio.isoformat(), fim.isoformat()]
    if conta:
        sql += "AND l.conta_id=? "
        valores.append(conta)
    else:  # sem filtro de conta, a transferência aparece uma vez, pela saída
        sql += "AND NOT (l.tipo='transferencia' AND l.valor>0) "
    if categoria:
        sql += "AND l.categoria_id=? "
        valores.append(categoria)
    if situacao:
        sql += "AND l.situacao=? "
        valores.append(situacao)
    if normalizar(busca):
        sql += "AND instr(normalizar(l.descricao), ?) > 0 "
        valores.append(normalizar(busca))
    ordem = "l.data, l.id" if situacao == "previsto" else "l.data DESC, l.id DESC"
    linhas = con.execute(sql + f"ORDER BY {ordem} LIMIT ? OFFSET ?", (*valores, limite + 1, pular)).fetchall()
    return {"itens": [dict(l) for l in linhas[:limite]], "tem_mais": len(linhas) > limite}


def resumo(con, usuario, mes: str) -> dict:
    inicio, fim = datas.limites_do_mes(mes)
    mes_ = con.execute("""SELECT coalesce(sum(CASE WHEN tipo='receita' THEN valor END),0) AS entradas,
        coalesce(-sum(CASE WHEN tipo='gasto' THEN valor END),0) AS gastos FROM lancamentos
        WHERE usuario_id=? AND situacao='realizado' AND excluido_em IS NULL AND data BETWEEN ? AND ?""",
                       (usuario, inicio.isoformat(), fim.isoformat())).fetchone()
    contas = listar_contas(con, usuario)
    total = sum(c["saldo"] for c in contas)
    # Vazio quando não há investimento conectado. Só há risco de contar em dobro quando veio algo
    investimentos = con.execute("SELECT sum(total) FROM investimentos WHERE usuario_id=? AND situacao='gravado'", (usuario,)).fetchone()[0]
    repetido = 0 if investimentos is None else sum(c["saldo"] for c in contas if c["tipo"] == "investimento" and c["ja_conectada"] is not False)
    return dict(mes_) | {"saldo_total": total, "saldo_dia_a_dia": sum(c["saldo"] for c in contas if c["dia_a_dia"]),
                         "investimentos": investimentos, "repetido": repetido, "patrimonio": total + (investimentos or 0) - repetido}


def sugerir_categoria(con, usuario, tipo, descricao) -> int | None:
    linha = con.execute("""SELECT l.categoria_id FROM lancamentos l JOIN categorias k ON k.id=l.categoria_id
        WHERE l.usuario_id=? AND l.tipo=? AND l.excluido_em IS NULL AND k.arquivada_em IS NULL AND l.descricao<>''
        AND normalizar(l.descricao)=? ORDER BY l.data DESC, l.id DESC LIMIT 1""", (usuario, tipo, normalizar(descricao))).fetchone()
    return linha["categoria_id"] if linha else None
