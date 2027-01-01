-- agendado: a pessoa já programou o pagamento no banco. Só existe num previsto, e a data dele é o dia em que o dinheiro deve sair.
-- O vencimento fica à parte e pode estar vazio. O saldo só muda quando a pessoa confirma que saiu
ALTER TABLE lancamentos ADD COLUMN agendado INTEGER NOT NULL DEFAULT 0 CHECK (agendado IN (0, 1));
UPDATE lancamentos SET agendado = 1 WHERE situacao = 'previsto' AND fatura IS NOT NULL;
