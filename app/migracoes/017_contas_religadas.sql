-- Apagar o histórico solta as contas. banco_antes guarda de qual banco cada uma era, para religar quando a planilha volta
ALTER TABLE contas ADD COLUMN banco_antes TEXT;
-- A pessoa disse que esta parte do banco não é nenhuma conta do app: não pergunta de novo
CREATE TABLE partes_separadas (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
  chave TEXT NOT NULL,
  parte TEXT NOT NULL CHECK (parte IN ('corrente','investimento')),
  PRIMARY KEY (usuario_id, chave, parte)
) STRICT;
