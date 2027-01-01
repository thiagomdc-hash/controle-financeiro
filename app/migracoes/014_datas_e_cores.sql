-- data: quando o dinheiro se mexeu ou, no previsto, quando deve se mexer. É a que conta no saldo e no mês.
-- vencimento: a data combinada. Num previsto é igual à data, e fica guardada quando ele é pago
-- lancado_em: o dia em que a pessoa digitou. Vazio no que foi lançado antes desta versão
ALTER TABLE lancamentos ADD COLUMN vencimento TEXT;
ALTER TABLE lancamentos ADD COLUMN lancado_em TEXT;
ALTER TABLE compras ADD COLUMN lancado_em TEXT;
UPDATE lancamentos SET vencimento = data WHERE situacao = 'previsto';

-- As sete cores antigas viram cores da lista nova. Daqui em diante a pessoa escolhe qualquer uma
UPDATE categorias SET cor = CASE cor WHEN '#2f7480' THEN '#60a2d8' WHEN '#73753a' THEN '#488c58' WHEN '#a3557a' THEN '#e392b1' WHEN '#6a63a0' THEN '#9077bc'
  WHEN '#7a5577' THEN '#e49478' WHEN '#7d5f48' THEN '#d4af5c' WHEN '#4a4a46' THEN '#8f8f89' ELSE cor END;
