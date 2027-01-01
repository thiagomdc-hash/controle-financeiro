-- Agência e número da conta no banco, para a pessoa consultar. Opcionais: vazio quer dizer que não foi informado
ALTER TABLE contas ADD COLUMN agencia TEXT NOT NULL DEFAULT '';
ALTER TABLE contas ADD COLUMN numero TEXT NOT NULL DEFAULT '';
