CREATE TABLE usuarios (
  id INTEGER PRIMARY KEY,
  google_id TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL UNIQUE,
  nome TEXT NOT NULL
) STRICT;

-- Guarda só o resumo criptográfico do código da sessão
CREATE TABLE sessoes (
  resumo TEXT PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  expira_em INTEGER NOT NULL
) STRICT;

CREATE TABLE contas (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  nome TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('corrente','carteira','poupanca','investimento')),
  dia_a_dia INTEGER NOT NULL CHECK (dia_a_dia IN (0,1)),
  saldo_inicial INTEGER NOT NULL,
  data_inicial TEXT NOT NULL,
  arquivada_em TEXT,
  UNIQUE (usuario_id, id)
) STRICT;

CREATE TABLE categorias (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  nome TEXT NOT NULL,
  cor TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('gasto','receita')),
  arquivada_em TEXT,
  UNIQUE (usuario_id, id)
) STRICT;

-- valor: em centavos, negativo quando sai da conta
CREATE TABLE lancamentos (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  conta_id INTEGER NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('gasto','receita','transferencia','ajuste')),
  valor INTEGER NOT NULL CHECK (valor <> 0),
  data TEXT NOT NULL,
  situacao TEXT NOT NULL CHECK (situacao IN ('previsto','realizado')),
  descricao TEXT NOT NULL DEFAULT '',
  categoria_id INTEGER,
  transferencia_id TEXT,
  pedido TEXT,
  excluido_em TEXT,
  CHECK (tipo <> 'gasto' OR valor < 0),
  CHECK (tipo <> 'receita' OR valor > 0),
  CHECK ((tipo = 'transferencia') = (transferencia_id IS NOT NULL)),
  FOREIGN KEY (usuario_id, conta_id) REFERENCES contas(usuario_id, id),
  FOREIGN KEY (usuario_id, categoria_id) REFERENCES categorias(usuario_id, id)
) STRICT;

CREATE UNIQUE INDEX um_por_pedido ON lancamentos (usuario_id, pedido) WHERE pedido IS NOT NULL;
CREATE UNIQUE INDEX duas_pontas ON lancamentos (transferencia_id, (valor > 0)) WHERE transferencia_id IS NOT NULL;
CREATE INDEX por_data ON lancamentos (usuario_id, data);
CREATE INDEX por_conta ON lancamentos (usuario_id, conta_id);
