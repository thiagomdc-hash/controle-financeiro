-- Marcador de cada titular: uma cor da lista e até 2 letras, iguais em todas as contas da pessoa
CREATE TABLE marcas_do_titular (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  titular TEXT NOT NULL,
  cor TEXT NOT NULL,
  letras TEXT NOT NULL,
  PRIMARY KEY (usuario_id, titular)
) STRICT;
