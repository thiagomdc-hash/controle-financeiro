// Em que fatura a compra entra. A mesma conta do servidor (app/cartoes.py), para mostrar antes de salvar.
import { diasNoMes, somarMes } from "./util.js";

const noDia = (mes, dia) => `${mes}-${String(Math.min(dia, diasNoMes(mes))).padStart(2, "0")}`;
/** A próxima vez que o dia chega, depois da data. Em mês mais curto, vale o último dia. */
export function proximo(dia, depoisDe) {
  const mes = depoisDe.slice(0, 7), neste = noDia(mes, dia);
  return neste > depoisDe ? neste : noDia(somarMes(mes, 1), dia);
}
/** Antes do melhor dia, a compra entra no próximo vencimento. No melhor dia ou depois, só no seguinte. */
export const vencimento = (c, data) => proximo(c.vence, proximo(c.melhor, data));
/** As datas das próximas `quantas` cobranças de uma assinatura. `fim`: o mês da última, se houver. */
export function cobrancas(inicio, repete, fim, quantas) {
  const meses = Array.from({ length: quantas }, (_, k) => somarMes(inicio.slice(0, 7), k * (repete === "ano" ? 12 : 1)));
  return meses.filter((m) => !fim || m <= fim).map((m) => noDia(m, Number(inicio.slice(8))));
}
/** Uma parcela em cada fatura. Os centavos que sobram vão na primeira. `ja`: o mês da fatura em que a compra já está. */
export function parcelar(c, valor, vezes, data, ja) {
  const cada = Math.floor(valor / vezes), primeiro = ja || vencimento(c, data).slice(0, 7);
  return Array.from({ length: vezes }, (_, k) => ({ numero: k + 1, valor: k ? cada : valor - cada * (vezes - 1), vence: noDia(somarMes(primeiro, k), c.vence) }));
}
