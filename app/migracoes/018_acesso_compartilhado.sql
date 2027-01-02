-- Quem entra com o próprio Google e usa a base de outra pessoa. Um e-mail usa uma base só
CREATE TABLE acessos (
  id INTEGER PRIMARY KEY,
  base_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  email TEXT NOT NULL UNIQUE,
  pode TEXT NOT NULL CHECK (pode IN ('lanca','ve')),
  desde TEXT NOT NULL
) STRICT;
CREATE INDEX acessos_da_base ON acessos (base_id);
-- Quem lançou. Vazio: a dona da base
ALTER TABLE lancamentos ADD COLUMN autor_id INTEGER REFERENCES usuarios(id);
ALTER TABLE compras ADD COLUMN autor_id INTEGER REFERENCES usuarios(id);
