-- O valor da fatura que a pessoa informou. As compras ficam dentro dele, e o que sobra é "Cartão sem detalhe"
CREATE TABLE faturas_informadas (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  cartao_id INTEGER NOT NULL,
  fatura TEXT NOT NULL,
  valor INTEGER NOT NULL CHECK (valor > 0),
  PRIMARY KEY (cartao_id, fatura),
  FOREIGN KEY (usuario_id, cartao_id) REFERENCES cartoes(usuario_id, id)
) STRICT;

-- O gasto no cartão passa a contar no mês em que a fatura vence, e sai de app/cartoes.py. Aqui fica só o que passou pela conta
DROP VIEW contabil;
CREATE VIEW contabil AS
  SELECT usuario_id, CASE WHEN reembolso = 1 THEN 'gasto' ELSE tipo END AS tipo, categoria_id, valor, data
    FROM lancamentos WHERE tipo IN ('gasto','receita') AND situacao = 'realizado' AND excluido_em IS NULL;
