// A mesma conta de datas do servidor, feita na tela antes de gravar. Casos iguais aos de test_cartoes.py.
import assert from "node:assert/strict";
import { test } from "node:test";
import { cobrancas, parcelar, vencimento } from "../web/js/fatura.js";

for (const [vence, melhor, data, certo] of [
  [10, 3, "2027-01-02", "2027-01-10"], [10, 3, "2027-01-03", "2027-02-10"], [5, 28, "2027-01-27", "2027-02-05"], [5, 28, "2027-01-28", "2027-03-05"],
  [31, 20, "2027-02-10", "2027-02-28"], [31, 20, "2028-02-10", "2028-02-29"], [10, 31, "2027-02-27", "2027-03-10"], [10, 31, "2027-02-28", "2027-04-10"],
  [5, 28, "2026-12-29", "2027-02-05"], [10, 10, "2027-01-09", "2027-02-10"],
]) test(`vence ${vence}, melhor dia ${melhor}, compra em ${data}`, () => assert.equal(vencimento({ vence, melhor }, data), certo));

test("parcelas somam o valor, com os centavos na primeira", () => {
  const ps = parcelar({ vence: 31, melhor: 20 }, 10000, 3, "2026-12-10");
  assert.deepEqual(ps.map((p) => [p.valor, p.vence]), [[3334, "2026-12-31"], [3333, "2027-01-31"], [3333, "2027-02-28"]]);
});

test("cobranças da assinatura: o dia 31 vira o último dia, e o fim corta", () => {
  assert.deepEqual(cobrancas("2027-01-31", "mes", "", 3), ["2027-01-31", "2027-02-28", "2027-03-31"]);
  assert.deepEqual(cobrancas("2027-01-31", "mes", "2027-02", 3), ["2027-01-31", "2027-02-28"]);
  assert.deepEqual(cobrancas("2028-02-29", "ano", "", 2), ["2028-02-29", "2029-02-28"]);
});
