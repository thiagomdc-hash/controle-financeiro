-- Banco, apelido e N/A. O nome da conta passa a ser montado com banco, apelido e titular; sem banco, continua o que a pessoa escreveu.
-- instituicao: código da lista de bancos ou o nome digitado. NULL: nunca informado, e a tela sugere. Vazio: a pessoa deixou sem banco
-- sem_dados: a conta não tem agência nem número (N/A)
ALTER TABLE contas ADD COLUMN instituicao TEXT;
ALTER TABLE contas ADD COLUMN apelido TEXT NOT NULL DEFAULT '';
ALTER TABLE contas ADD COLUMN sem_dados INTEGER NOT NULL DEFAULT 0 CHECK (sem_dados IN (0,1));
ALTER TABLE dados_do_banco ADD COLUMN instituicao TEXT;
ALTER TABLE dados_do_banco ADD COLUMN apelido TEXT NOT NULL DEFAULT '';
ALTER TABLE dados_do_banco ADD COLUMN sem_dados INTEGER NOT NULL DEFAULT 0 CHECK (sem_dados IN (0,1));
-- Ícone que a pessoa enviou para um banco sem ícone na lista
CREATE TABLE imagens_dos_bancos (
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  instituicao TEXT NOT NULL,
  imagem TEXT NOT NULL,
  PRIMARY KEY (usuario_id, instituicao)
) STRICT;
