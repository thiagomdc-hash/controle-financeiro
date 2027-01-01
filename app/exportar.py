"""Tudo o que é da pessoa, em planilhas CSV que abrem direto no Excel."""
import csv
import io
import zipfile

from . import bancos as lista_de_bancos, cartoes, datas, historico, investimentos, regras
from .datas import br
from .dinheiro import numero


FINALIDADES = dict(aporte="Aporte", resgate="Resgate", guardado="Dinheiro guardado", reserva="Uso da reserva", entre="Entre suas contas")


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
    con.execute("BEGIN")  # as planilhas saem do mesmo instante
    try:
        contas = regras.listar_contas(con, usuario, arquivadas=True)
        categorias = regras.listar_categorias(con, usuario)
        lancamentos = con.execute(regras._CONSULTA + "AND l.excluido_em IS NULL ORDER BY l.data, l.id", (usuario,)).fetchall()
        parcelas = con.execute(regras.PARCELAS + "AND x.excluido_em IS NULL ORDER BY x.data, x.id, p.numero", (datas.hoje().isoformat(), usuario)).fetchall()
        meus_cartoes = cartoes.listar(con, usuario)
        conectados = investimentos.gravados(con, usuario)
        mensais, bancos = historico.listar(con, usuario), historico.dados_dos_bancos(con, usuario)
    finally:
        con.execute("COMMIT")
    sim = lambda v: "sim" if v else "não"
    t = texto_seguro
    ficha = lambda c: (t(c["titular"] or ""), ", ".join(br(m) for m in c["mudancas"]))
    cadastro = lambda c: (t(lista_de_bancos.nome(c["instituicao"] or "")), t(c["apelido"]), sim(c["sem_dados"]))
    arquivos = {
        "contas.csv": _csv(["Nome", "Tipo", "Dia a dia", "Saldo inicial", "Data inicial", "Saldo", "Arquivada", "Agência", "Número", "Titular", "Inativa e reativada em", "Instituição", "Apelido", "Sem agência nem conta", "Conta no banco"], (
            [t(c["nome"]), c["tipo"], sim(c["dia_a_dia"]), numero(c["saldo_inicial"]), br(c["data_inicial"]), numero(c["saldo"]), sim(c["arquivada"]), t(c["agencia"]), t(c["numero"]), *ficha(c), *cadastro(c), t(c["titulo"])] for c in contas)),
        "categorias.csv": _csv(["Nome", "Tipo", "Arquivada", "Cor"], ([t(c["nome"]), c["tipo"], sim(c["arquivada"]), c["cor"]] for c in categorias)),
        "lancamentos.csv": _csv(["Data", "Descrição", "Tipo", "Situação", "Valor", "Conta", "Outra conta", "Categoria", "Finalidade", "Conta de terceiro", "Cartão", "Parcela", "Vence em", "Lançado em"], (
            [br(l["data"]), t(l["descricao"]), "reembolso" if l["reembolso"] else "pagamento de fatura" if l["fatura"] and not l["compra_id"] else l["tipo"], "agendado" if l["agendado"] else l["situacao"], numero(l["valor"]), t(l["conta"]), t(l["outra_conta"]),
             t(l["categoria"]), FINALIDADES.get(l["movimento"], ""), t(l["terceiro"]), t(l["cartao"]), f"{l['parcela']} de {l['vezes']}" if l["compra_id"] else "", br(v) if (v := l["vence"] or l["vencimento"]) else "", br(l["lancado_em"]) if l["lancado_em"] else ""] for l in (*lancamentos, *parcelas))),
        "cartoes.csv": _csv(["Nome", "Dia do vencimento", "Melhor dia de compra", "Conta que paga", "Arquivado"], (
            [t(c["nome"]), c["vence"], c["melhor"], t(next(x["nome"] for x in contas if x["id"] == c["conta_id"])), sim(c["arquivado"])] for c in meus_cartoes)),
        "faturas.csv": _csv(["Cartão", "Mês", "Vence em", "Valor informado", "Compras lançadas", "Total", "Pago"], (
            [t(c["nome"]), f"{f['mes'][5:]}/{f['mes'][:4]}", br(f["vence"]), numero(f["informada"]) if f["informada"] else "", numero(f["detalhado"]), numero(f["total"]), numero(f["pago"] - f["agendado"])] for c in meus_cartoes for f in c["faturas"])),
        "investimentos.csv": _csv(["Instituição", "Tipo", "Nome", "Valor bruto", "Vencimento", "Atualizado em", "Origem"], (
            [t(g["instituicao"]), g["nome"], t(i["nome"]), "" if i["valor"] is None else numero(i["valor"]), i["vencimento"] and br(i["vencimento"]), br(g["quando"][:10]), g["servico"].capitalize()]
            for g in conectados for i in g["itens"])),
        "saldos-mensais.csv": _csv(["Mês", "Banco", "Parte", "Saldo", "Origem"], (
            [f"{s['mes'][5:]}/{s['mes'][:4]}", t(s["banco"]), historico.PARTES[s["parte"]], numero(s["saldo"]), s["origem"]] for s in mensais)),
        "bancos.csv": _csv(["Banco", "Nome", "Agência", "Número", "Titular", "Inativa e reativada em", "Instituição", "Apelido", "Sem agência nem conta"], ([t(b), t(d["nome"]), t(d["agencia"]), t(d["numero"]), *ficha(d), *cadastro(d)] for b, d in bancos.items())),
    }
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, conteudo in arquivos.items():
            z.writestr(nome, conteudo)
    return saida.getvalue()
