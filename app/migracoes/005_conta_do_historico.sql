-- Banco do histórico de saldos que dá a abertura do mês desta conta. Vazio: a conta parte só do saldo inicial
ALTER TABLE contas ADD COLUMN banco TEXT;
CREATE UNIQUE INDEX um_banco_por_conta ON contas (usuario_id, banco) WHERE banco IS NOT NULL;
