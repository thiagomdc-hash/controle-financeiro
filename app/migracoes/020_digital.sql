-- A digital que abre o app em cada celular. Aqui fica só a chave pública: a digital não sai do aparelho
CREATE TABLE digitais (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  credencial TEXT NOT NULL UNIQUE,
  chave TEXT NOT NULL,
  algoritmo INTEGER NOT NULL,
  contador INTEGER NOT NULL,
  espera INTEGER NOT NULL DEFAULT 2,
  aparelho TEXT NOT NULL UNIQUE,
  desde TEXT NOT NULL
) STRICT;
CREATE INDEX digitais_da_pessoa ON digitais (usuario_id);
ALTER TABLE sessoes ADD COLUMN digital_id INTEGER REFERENCES digitais(id) ON DELETE SET NULL;
ALTER TABLE sessoes ADD COLUMN visto_em INTEGER;
ALTER TABLE sessoes ADD COLUMN saiu_em INTEGER;
ALTER TABLE sessoes ADD COLUMN confirmada_em INTEGER;
ALTER TABLE sessoes ADD COLUMN desafio TEXT;
ALTER TABLE sessoes ADD COLUMN desafio_ate INTEGER;
