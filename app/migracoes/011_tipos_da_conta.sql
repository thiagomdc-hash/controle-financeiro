-- Um banco com conta corrente, poupança e investimento: cada tipo continua sendo uma linha em contas, e o grupo diz que são a mesma conta.
-- parte: qual saldo do histórico dá a abertura, quando a conta está ligada a um banco da planilha
ALTER TABLE contas ADD COLUMN grupo INTEGER;
ALTER TABLE contas ADD COLUMN parte TEXT NOT NULL DEFAULT 'corrente' CHECK (parte IN ('corrente','investimento'));
UPDATE contas SET grupo = id;
DROP INDEX um_banco_por_conta;
CREATE UNIQUE INDEX uma_parte_por_conta ON contas (usuario_id, banco, parte) WHERE banco IS NOT NULL;
