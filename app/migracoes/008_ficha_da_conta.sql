-- Ficha da conta: titular e as datas em que ela mudou de situação, separadas por vírgula.
-- Toda conta começa ativa: a primeira data é quando parou, a segunda quando voltou, e assim por diante.
-- continua: último mês com saldo quando a pessoa disse que a conta sem saldo continua ativa. Titular NULL: nunca informado
ALTER TABLE contas ADD COLUMN titular TEXT;
ALTER TABLE contas ADD COLUMN mudancas TEXT NOT NULL DEFAULT '';
ALTER TABLE contas ADD COLUMN continua TEXT NOT NULL DEFAULT '';
ALTER TABLE dados_do_banco ADD COLUMN titular TEXT;
ALTER TABLE dados_do_banco ADD COLUMN mudancas TEXT NOT NULL DEFAULT '';
ALTER TABLE dados_do_banco ADD COLUMN continua TEXT NOT NULL DEFAULT '';
