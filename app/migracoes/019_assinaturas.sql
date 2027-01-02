-- O que se repete no cartão. Cada cobrança é uma compra comum, criada pelo app até as próximas faturas
CREATE TABLE assinaturas (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  cartao_id INTEGER NOT NULL,
  valor INTEGER NOT NULL CHECK (valor > 0),
  descricao TEXT NOT NULL DEFAULT '',
  categoria_id INTEGER,
  inicio TEXT NOT NULL,
  repete TEXT NOT NULL CHECK (repete IN ('mes','ano')),
  fim TEXT,
  gerada_ate TEXT NOT NULL DEFAULT '',
  pedido TEXT,
  lancado_em TEXT NOT NULL,
  autor_id INTEGER REFERENCES usuarios(id),
  FOREIGN KEY (usuario_id, cartao_id) REFERENCES cartoes(usuario_id, id),
  FOREIGN KEY (usuario_id, categoria_id) REFERENCES categorias(usuario_id, id)
) STRICT;
CREATE UNIQUE INDEX uma_assinatura_por_pedido ON assinaturas (usuario_id, pedido) WHERE pedido IS NOT NULL;
CREATE INDEX assinaturas_do_cartao ON assinaturas (usuario_id, cartao_id);

-- De qual assinatura e de que mês é a cobrança. Uma só por mês, também entre as excluídas
ALTER TABLE compras ADD COLUMN assinatura_id INTEGER REFERENCES assinaturas(id);
ALTER TABLE compras ADD COLUMN cobranca TEXT;
CREATE UNIQUE INDEX uma_cobranca_por_mes ON compras (assinatura_id, cobranca) WHERE assinatura_id IS NOT NULL;
