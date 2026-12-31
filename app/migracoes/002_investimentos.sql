-- autorizacao: cifrada com INVESTIMENTOS_CHAVE, que não fica no banco. No Pluggy, leva os códigos que a pessoa colou
-- segredo_em: dia em que o código secreto do Pluggy foi colado; ele vale 180 dias
CREATE TABLE conexoes (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  servico TEXT NOT NULL CHECK (servico IN ('belvo','pluggy')),
  autorizacao BLOB,
  segredo_em TEXT,
  tentativa TEXT,
  buscado TEXT,
  problema TEXT CHECK (problema IN ('falha','instituicao','entrar')),
  PRIMARY KEY (usuario_id, servico)
) STRICT;

-- O que dá para escolher. Do que não foi escolhido não se guarda valor. conexao: código do banco no serviço
CREATE TABLE opcoes (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  servico TEXT NOT NULL CHECK (servico IN ('belvo','pluggy')),
  conexao TEXT NOT NULL,
  instituicao TEXT NOT NULL,
  tipo TEXT NOT NULL,
  escolhida INTEGER NOT NULL DEFAULT 0 CHECK (escolhida IN (0,1)),
  PRIMARY KEY (usuario_id, servico, conexao, tipo)
) STRICT;

-- total em centavos. 'conferir' espera a pessoa; 'gravado' vale; 'anterior' serve para desfazer
CREATE TABLE investimentos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  servico TEXT NOT NULL CHECK (servico IN ('belvo','pluggy')),
  conexao TEXT NOT NULL,
  instituicao TEXT NOT NULL,
  tipo TEXT NOT NULL,
  situacao TEXT NOT NULL CHECK (situacao IN ('conferir','gravado','anterior')),
  quando TEXT NOT NULL,
  total INTEGER NOT NULL,
  itens TEXT NOT NULL,
  UNIQUE (usuario_id, servico, conexao, tipo, situacao)
) STRICT;

-- Resposta da pessoa sobre um banco que está nos dois serviços: de onde trazer, ou 'nenhum' se são bancos diferentes
CREATE TABLE mesmo_banco (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  belvo TEXT NOT NULL,
  pluggy TEXT NOT NULL,
  fonte TEXT NOT NULL CHECK (fonte IN ('belvo','pluggy','nenhum')),
  PRIMARY KEY (usuario_id, belvo, pluggy)
) STRICT;

-- Conta de investimento mantida à mão: 1 já aparece nos investimentos conectados, 0 não aparece, vazio ainda não respondido
ALTER TABLE contas ADD COLUMN ja_conectada INTEGER CHECK (ja_conectada IN (0,1));
