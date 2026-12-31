"""Tudo o que é da pessoa, em planilhas CSV que abrem direto no Excel."""
import csv
import io
import zipfile

from . import regras
from .datas import br
from .dinheiro import numero


def texto_seguro(texto: str | None) -> str:
    """Impede que o Excel leia um texto como fórmula."""
    texto = texto or ""
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


def _csv(cabecalho: list[str], linhas) -> bytes:
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    w.writerow(cabecalho)
    w.writerows(linhas)
    return saida.getvalue().encode("utf-8-sig")


def gerar_zip(con, usuario: int) -> bytes:
    con.execute("BEGIN")  # as três planilhas saem do mesmo instante
    try:
        contas = regras.listar_contas(con, usuario, arquivadas=True)
        categorias = regras.listar_categorias(con, usuario)
        lancamentos = con.execute(regras._CONSULTA + "AND l.excluido_em IS NULL ORDER BY l.data, l.id", (usuario,)).fetchall()
    finally:
        con.execute("COMMIT")
    sim = lambda v: "sim" if v else "não"
    t = texto_seguro
    arquivos = {
        "contas.csv": _csv(["Nome", "Tipo", "Dia a dia", "Saldo inicial", "Data inicial", "Saldo", "Arquivada"], (
            [t(c["nome"]), c["tipo"], sim(c["dia_a_dia"]), numero(c["saldo_inicial"]), br(c["data_inicial"]), numero(c["saldo"]), sim(c["arquivada"])] for c in contas)),
        "categorias.csv": _csv(["Nome", "Tipo", "Arquivada"], ([t(c["nome"]), c["tipo"], sim(c["arquivada"])] for c in categorias)),
        "lancamentos.csv": _csv(["Data", "Descrição", "Tipo", "Situação", "Valor", "Conta", "Outra conta", "Categoria"], (
            [br(l["data"]), t(l["descricao"]), l["tipo"], l["situacao"], numero(l["valor"]), t(l["conta"]), t(l["outra_conta"]), t(l["categoria"])] for l in lancamentos)),
    }
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, conteudo in arquivos.items():
            z.writestr(nome, conteudo)
    return saida.getvalue()
