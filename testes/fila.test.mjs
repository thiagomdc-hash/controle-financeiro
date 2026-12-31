import assert from "node:assert/strict";
import test from "node:test";
import { enviarFila } from "../web/js/fila.js";
import { brl, centavos, diasNoMes, somarMes } from "../web/js/util.js";

function armazem(...itens) {
  const m = new Map(itens.map((i) => [i.pedido, i]));
  return { m, listar: async () => [...m.values()], guardar: async (i) => void m.set(i.pedido, i), remover: async (p) => void m.delete(p) };
}
const item = (pedido, usuario = 1, extra = {}) => ({ pedido, usuario, corpo: { pedido }, ...extra });
const erro = (status) => Object.assign(new Error("motivo"), { status });

test("envia em ordem e esvazia", async () => {
  const a = armazem(item("a"), item("b")), vistos = [];
  const r = await enviarFila(a, 1, async (c) => vistos.push(c.pedido));
  assert.deepEqual([vistos, r.enviados, a.m.size], [["a", "b"], 2, 0]);
});
test("não envia o que é de outra pessoa", async () => {
  const a = armazem(item("a", 2));
  const r = await enviarFila(a, 1, async () => assert.fail("não devia enviar"));
  assert.deepEqual([r.enviados, a.m.size], [0, 1]);
});
test("sem rede ou erro passageiro mantém tudo e para", async () => {
  for (const s of [undefined, 401, 412, 429, 500]) {
    const a = armazem(item("a"), item("b"));
    let vezes = 0;
    const r = await enviarFila(a, 1, async () => { vezes++; throw erro(s); });
    assert.deepEqual([vezes, a.m.size, r.recusados, a.m.get("a").erro, a.m.get("a").tentado], [1, 2, 0, undefined, true]);
  }
});
test("recusado guarda o motivo, não trava os outros e não é reenviado", async () => {
  const a = armazem(item("a"), item("b"));
  const enviar = async (c) => { if (c.pedido === "a") throw erro(422); };
  assert.deepEqual(await enviarFila(a, 1, enviar), { enviados: 1, recusados: 1, parou: null });
  assert.equal(a.m.get("a").erro, "motivo");
  assert.equal((await enviarFila(a, 1, async () => assert.fail())).enviados, 0);
});
test("dinheiro e meses", () => {
  assert.equal(brl(123456), "R$\u00a01.234,56");
  assert.equal(brl(-5), "-R$\u00a00,05");
  assert.equal(centavos("32,50"), 3250);
  assert.deepEqual([diasNoMes("2028-02"), diasNoMes("2027-12")], [29, 31]);
  assert.deepEqual([somarMes("2027-12", 1), somarMes("2027-01", -1)], ["2028-01", "2026-12"]);
});
