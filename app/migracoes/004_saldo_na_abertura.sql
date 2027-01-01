-- O saldo mensal passa a ser o da abertura do mês, no começo do dia 1º. O fim de dezembro é a abertura de janeiro:
-- o que já estava gravado anda um mês, e valor e origem não mudam
CREATE TEMP TABLE andando AS SELECT usuario_id, banco, parte, strftime('%Y-%m', mes || '-01', '+1 month') AS mes, saldo, origem FROM saldos_mensais;
DELETE FROM saldos_mensais;
INSERT INTO saldos_mensais SELECT usuario_id, banco, parte, mes, saldo, origem FROM andando;
DROP TABLE andando;
