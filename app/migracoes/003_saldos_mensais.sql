-- Saldo de cada banco no fim de cada mês, em centavos. Sem linha quer dizer sem registro, que não é o mesmo que zero
-- origem: 'planilha' veio do arquivo da pessoa; 'manual' foi digitado; 'estimado' o app calculou entre dois meses e refaz a cada mudança
CREATE TABLE saldos_mensais (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  banco TEXT NOT NULL,
  parte TEXT NOT NULL CHECK (parte IN ('corrente','investimento')),
  mes TEXT NOT NULL,
  saldo INTEGER NOT NULL,
  origem TEXT NOT NULL CHECK (origem IN ('planilha','manual','estimado')),
  PRIMARY KEY (usuario_id, banco, parte, mes)
) STRICT;
