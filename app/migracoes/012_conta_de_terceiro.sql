-- Dinheiro enviado para a conta de outra pessoa: é um gasto, só com a saída, e guarda o nome de quem recebeu. Vazio: gasto comum
ALTER TABLE lancamentos ADD COLUMN terceiro TEXT NOT NULL DEFAULT '';
