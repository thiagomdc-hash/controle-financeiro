-- Nome, agência e número do banco do histórico que não é conta do app, como uma corretora só com investimentos.
-- A chave é o nome sem maiúsculas nem acentos, para valer também quando a planilha vier escrita de outro jeito
CREATE TABLE dados_do_banco (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  chave TEXT NOT NULL,
  nome TEXT NOT NULL,
  agencia TEXT NOT NULL,
  numero TEXT NOT NULL,
  PRIMARY KEY (usuario_id, chave)
) STRICT;
