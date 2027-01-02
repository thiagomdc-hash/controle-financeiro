// O mês em Lançamentos: um dia por linha, com o filtro por situação.
import { desenhoDa, dizSituacao, grupoDe, situacaoDe } from "./situacao.js";
import { brl, h, nomeDoMes, plural } from "./util.js";

const GRUPOS = [["", "Todas"], ["aberto", "Em aberto"], ["agendado", "Agendado"], ["pago", "Pago"]];
const semana = (d) => ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"][new Date(`${d}T12:00:00Z`).getUTCDay()];
/** O que se paga pela conta: gastos e faturas. Receita, transferência e compra no cartão aparecem na lista, fora da soma. */
const sePaga = (l) => !l.compra_id && (["gasto", "fatura"].includes(l.tipo) || Boolean(l.fatura));

/** Quanto do mês está em cada situação. Tocar em uma mostra só ela. */
export function situacoesDoMes(itens, grupo, aoFiltrar) {
  const de = (k) => itens.filter((l) => !k || grupoDe(l) === k), soma = (k) => de(k).reduce((a, l) => a - (sePaga(l) ? l.valor : 0), 0), tudo = soma("");
  return h("div", { class: "filtra" },
    h("div", { class: "falta" }, h("span", {}, "Falta pagar"), h("b", {}, brl(tudo - soma("pago"))), h("small", {}, `de ${brl(tudo)} no mês`)),
    h("div", { class: "grupos", role: "group", "aria-label": "Filtrar por situação" }, GRUPOS.map(([k, t]) => h("button", { "data-foco": `g-${k || "todas"}`, "aria-pressed": String(grupo === k), onclick: () => aoFiltrar(k) },
      h("span", {}, k && desenhoDa(k), t), h("b", {}, brl(soma(k))), h("small", {}, plural(de(k).length, "lançamento", "lançamentos"))))),
    tudo > 0 && h("div", { class: "prop", "aria-hidden": "true" }, ["pago", "agendado", "aberto"].map((k) => soma(k) > 0 && h("i", { class: `${k}${grupo && grupo !== k ? " apagado" : ""}`, vars: { "--v": soma(k) / tudo } }))),
    itens.some((l) => !sePaga(l)) && h("p", { class: "apoio" }, "Valores só de gastos e faturas. O resto aparece na lista, fora da soma."));
}

/** `ver`: como a tela escreve um lançamento (nome, valor, categoria, conta) e o que abre ao tocar. */
export function agenda(itens, { hoje, mes, grupo, naConta, filtrado, ver }) {
  const l = itens.filter((x) => !grupo || grupoDe(x) === grupo), dias = [...new Set([...l.map((x) => x.dia), ...(mes === hoje.slice(0, 7) && !filtrado ? [hoje] : [])])].sort();
  const linha = (x) => {
    const s = situacaoDe(x), nome = ver.nome(x), falta = !["pago", "cartao"].includes(s);
    return h("li", { class: `it s-${s}` }, h("button", { "data-foco": `l${x.tipo === "fatura" ? `f${x.cartao_id}-${x.fatura}` : x.compra_id ? `c${x.id}-${x.parcela}` : x.id}`, onclick: () => ver.abrir(x), ...(falta && { "aria-label": ver.rotulo(x) }) }, desenhoDa(s),
      h("span", { class: "nome-a" }, h("b", {}, nome), h("small", { class: "sit-t" }, dizSituacao(x), ver.autor?.(x) && `, ${ver.autor(x)}`)), h("span", { class: "cat-a" }, ver.categoria(x)), h("span", { class: "de-a" }, ver.onde(x)),
      h("span", { class: `valor-a ${ver.tom(x)}` }, ver.valor(x)), h("span", { class: "apos-a" }, x.saldo_apos !== null && !naConta && brl(x.saldo_apos))));
  };
  return h("div", { class: "agenda" }, h("div", { class: "cab-a", "aria-hidden": "true" }, ["Dia", "Lançamento", "Categoria", "Conta ou cartão", "Valor", naConta ? "" : "Saldo após"].map((t) => h("span", {}, t))),
    dias.map((d) => {
      const nele = l.filter((x) => x.dia === d);
      return h("div", { class: `dia-a${d === hoje ? " hoje" : d < hoje ? " foi" : ""}` }, h("div", { class: "folha" }, h("b", {}, Number(d.slice(8))), h("small", {}, d === hoje ? "hoje" : d.slice(0, 7) === mes ? semana(d) : nomeDoMes(d.slice(0, 7)).slice(0, 3))),
        nele.length ? h("ul", {}, nele.map(linha)) : h("p", { class: "nada" }, grupo ? "Nada nesta situação vence hoje" : "Nada vence hoje"));
    }));
}
