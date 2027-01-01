-- Cartão de crédito. vence: dia do vencimento; melhor: melhor dia de compra. conta_id: a conta que costuma pagar a fatura
CREATE TABLE cartoes (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  nome TEXT NOT NULL,
  vence INTEGER NOT NULL CHECK (vence BETWEEN 1 AND 31),
  melhor INTEGER NOT NULL CHECK (melhor BETWEEN 1 AND 31),
  conta_id INTEGER NOT NULL,
  arquivado_em TEXT,
  UNIQUE (usuario_id, id),
  FOREIGN KEY (usuario_id, conta_id) REFERENCES contas(usuario_id, id)
) STRICT;

-- valor: o total da compra, em centavos e positivo
CREATE TABLE compras (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  cartao_id INTEGER NOT NULL,
  valor INTEGER NOT NULL CHECK (valor > 0),
  vezes INTEGER NOT NULL CHECK (vezes BETWEEN 1 AND 24),
  data TEXT NOT NULL,
  descricao TEXT NOT NULL DEFAULT '',
  categoria_id INTEGER,
  pedido TEXT,
  excluido_em TEXT,
  FOREIGN KEY (usuario_id, cartao_id) REFERENCES cartoes(usuario_id, id),
  FOREIGN KEY (usuario_id, categoria_id) REFERENCES categorias(usuario_id, id)
) STRICT;
CREATE UNIQUE INDEX uma_compra_por_pedido ON compras (usuario_id, pedido) WHERE pedido IS NOT NULL;
CREATE INDEX compras_do_cartao ON compras (usuario_id, cartao_id);

-- data: quando a parcela conta como gasto. fatura: o mês em que ela vence; o dia vem do cartão
CREATE TABLE parcelas (
  compra_id INTEGER NOT NULL REFERENCES compras(id) ON DELETE CASCADE,
  numero INTEGER NOT NULL,
  valor INTEGER NOT NULL CHECK (valor > 0),
  data TEXT NOT NULL,
  fatura TEXT NOT NULL,
  PRIMARY KEY (compra_id, numero)
) STRICT;

-- Fatura que já estava paga antes de a pessoa usar o app: não mexe no saldo de nenhuma conta
CREATE TABLE faturas_quitadas (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  cartao_id INTEGER NOT NULL,
  fatura TEXT NOT NULL,
  valor INTEGER NOT NULL,
  PRIMARY KEY (cartao_id, fatura),
  FOREIGN KEY (usuario_id, cartao_id) REFERENCES cartoes(usuario_id, id)
) STRICT;

-- O pagamento da fatura é um ajuste com cartao_id e fatura: baixa o saldo da conta e não conta como gasto de novo
ALTER TABLE lancamentos ADD COLUMN cartao_id INTEGER REFERENCES cartoes(id);
ALTER TABLE lancamentos ADD COLUMN fatura TEXT;
-- Reembolso: dinheiro que entra e devolve um gasto. É uma receita com categoria de gasto
ALTER TABLE lancamentos ADD COLUMN reembolso INTEGER NOT NULL DEFAULT 0 CHECK (reembolso IN (0,1));

-- O que conta como receita e gasto, com o sinal de sempre: o que passou pela conta e as parcelas do cartão.
-- As parcelas dos meses seguintes também estão aqui: quem consulta limita pela data de hoje
CREATE VIEW contabil AS
  SELECT usuario_id, CASE WHEN reembolso = 1 THEN 'gasto' ELSE tipo END AS tipo, categoria_id, valor, data, 0 AS no_cartao
    FROM lancamentos WHERE tipo IN ('gasto','receita') AND situacao = 'realizado' AND excluido_em IS NULL
  UNION ALL
  SELECT c.usuario_id, 'gasto', c.categoria_id, -p.valor, p.data, 1 FROM parcelas p JOIN compras c ON c.id = p.compra_id WHERE c.excluido_em IS NULL;

-- De onde vem a receita: quem já usava o app ganha as opções que ainda não tem. As arquivadas não voltam
INSERT INTO categorias (usuario_id, nome, cor, tipo)
  SELECT u.id, o.nome, o.cor, 'receita' FROM usuarios u CROSS JOIN (
    SELECT 1 AS ordem, 'Salário' AS nome, '#2f7480' AS cor UNION ALL SELECT 2, 'Trabalho extra', '#73753a' UNION ALL SELECT 3, 'Juros e dividendos', '#6a63a0'
    UNION ALL SELECT 4, 'Aluguel', '#7d5f48' UNION ALL SELECT 5, 'Venda', '#a3557a' UNION ALL SELECT 6, 'Presente ou ajuda', '#7a5577' UNION ALL SELECT 7, 'Outras receitas', '#4a4a46') o
  WHERE NOT EXISTS (SELECT 1 FROM categorias c WHERE c.usuario_id = u.id AND c.tipo = 'receita' AND normalizar(c.nome) = normalizar(o.nome))
  ORDER BY u.id, o.ordem;

-- Pessoa incluída em Titulares: fica na lista mesmo sem conta
ALTER TABLE marcas_do_titular ADD COLUMN cadastrado INTEGER NOT NULL DEFAULT 0 CHECK (cadastrado IN (0,1));
