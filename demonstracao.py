"""Abre o app neste computador com dados fictícios, numa pasta temporária. Uso: python demonstracao.py"""
import os
import tempfile
from datetime import timedelta
from pathlib import Path

import uvicorn

from app import banco, datas, historico, login, regras
from app.config import Config
from app.main import criar_app

PORTA = int(os.environ.get("PORT", 8000))


def preencher(config: Config) -> None:
    con = banco.conectar(config.banco)
    login.abrir_sessao(con, config, "simulado-teste@exemplo.com", "teste@exemplo.com", "Teste")
    u, hoje = 1, datas.hoje()
    conta = lambda nome, tipo, dia, saldo: regras.criar_conta(con, u, dict(
        nome=nome, tipo=tipo, dia_a_dia=dia, saldo_inicial=saldo, data_inicial=(hoje - timedelta(days=60)).isoformat()))["id"]
    banco_azul, carteira, poupanca = conta("Banco Azul", "corrente", True, 184217), conta("Carteira", "carteira", True, 22000), conta("Poupança", "poupanca", False, 1240000)
    cat = {c["nome"]: c["id"] for c in regras.listar_categorias(con, u)}
    for dias, tipo, valor, texto, categoria, onde, destino in (
        (-40, "receita", 620000, "Salário", "Salário", banco_azul, None), (-38, "gasto", 185000, "Aluguel", "Moradia", banco_azul, None),
        (-33, "gasto", 41235, "Mercado", "Mercado", banco_azul, None), (-20, "gasto", 8990, "Farmácia", "Saúde", banco_azul, None),
        (-10, "receita", 620000, "Salário", "Salário", banco_azul, None), (-8, "gasto", 185000, "Aluguel", "Moradia", banco_azul, None),
        (-6, "transferencia", 50000, "", None, banco_azul, poupanca), (-4, "gasto", 38790, "Mercado", "Mercado", banco_azul, None),
        (-2, "gasto", 6400, "Cinema", "Lazer", banco_azul, None), (-1, "gasto", 2890, "Uber", "Transporte", banco_azul, None),
        (0, "gasto", 3250, "Padaria", "Alimentação", carteira, None), (1, "gasto", 18743, "Energia", "Moradia", banco_azul, None),
        (5, "receita", 85000, "Trabalho extra", "Outras receitas", banco_azul, None),
    ):
        regras.criar_lancamento(con, u, dict(tipo=tipo, valor=valor, data=(hoje + timedelta(days=dias)).isoformat(), descricao=texto, conta_id=onde,
                                             destino_id=destino, categoria_id=cat.get(categoria), pedido=None, previsto=False))
    # 30 meses de histórico, com um mês faltando para mostrar a estimativa
    meses = [f"{n // 12}-{n % 12 + 1:02}" for n in range(hoje.year * 12 + hoje.month - 31, hoje.year * 12 + hoje.month - 1)]
    saldos = {}
    for i, mes in enumerate(meses):
        if i != 20:
            saldos["Banco Azul", "corrente", mes] = 250000 + (i * 37 % 11) * 21000
            saldos["Banco Azul", "investimento", mes] = 1800000 + i * 65000
            saldos["Banco Verde", "investimento", mes] = 900000 + i * 31000 - (i % 5) * 42000
            if i > 9:
                saldos["Banco Lilás", "corrente", mes] = 80000 + (i * 13 % 7) * 9000
    historico.importar(con, u, saldos)
    con.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
        config = Config.do_ambiente(dict(APP_URL=f"http://localhost:{PORTA}", EMAILS_PERMITIDOS="teste@exemplo.com", LOGIN_SIMULADO="1", DADOS=str(Path(pasta))))
        app = criar_app(config)
        preencher(config)
        print(f"Abra http://localhost:{PORTA} (dados fictícios; tudo some ao fechar)")
        uvicorn.run(app, host="localhost", port=PORTA, log_level="warning")
