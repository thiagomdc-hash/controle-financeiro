// Em aberto, agendado e pago: os ícones, os nomes de cada tipo e a escolha com a data de cada situação.
import { comCalendario } from "./campos.js";
import { estado, mudar } from "./estado.js";
import { campo, diferenca, janela, janelaLancamento, pagamentoDeFatura } from "./janelas.js";
import { api, brl, ddmm, diasEntre, h, icone, nomeDoMes, plural } from "./util.js";

const dma = (iso) => `${ddmm(iso)}/${iso.slice(0, 4)}`;
const NOMES = {
  gasto: { aberto: "Em aberto", agendado: "Agendado", pago: "Pago" }, receita: { aberto: "A receber", pago: "Recebido" },
  transferencia: { aberto: "A fazer", agendado: "Agendada", pago: "Feita" }, ajuste: { agendado: "Agendada", pago: "Paga" }, fatura: { aberto: "Em aberto" },
};
const nomeDa = (tipo, s) => NOMES[tipo][s];
/** O dia da agenda: o vencimento ou, sem ele, o dia em que o dinheiro se mexeu. */
export const diaDe = (l) => l.vencimento ?? l.data;

/** cartao | pago | agendado | conferir (o dia agendado passou) | atrasado | aberto */
export function situacaoDe(l) {
  if (l.compra_id) return "cartao";
  if (l.situacao === "realizado") return "pago";
  if (l.agendado) return l.data < estado.hoje ? "conferir" : "agendado";
  return diaDe(l) < estado.hoje ? "atrasado" : "aberto";
}
/** Em qual dos três filtros entra. Compra no cartão não entra em nenhum: quem se paga é a fatura. */
export const grupoDe = (l) => ({ cartao: "", conferir: "agendado", atrasado: "aberto" })[situacaoDe(l)] ?? situacaoDe(l);
export const desenhoDa = (s) => h("span", { class: `marca-s s-${s}` }, icone(s));

/** `comDia`: fora da agenda, o vencimento também é escrito. */
export function dizSituacao(l, comDia) {
  const s = situacaoDe(l), dia = diaDe(l), o = l.tipo === "gasto" ? "o" : "a";
  const vence = (texto) => comDia && !["transferencia"].includes(l.tipo) && `, ${texto} em ${ddmm(dia)}`;
  if (s === "cartao") return `No cartão, vence em ${ddmm(l.vence)}`;
  if (s === "pago") return l.tipo === "ajuste" && !l.fatura ? "Ajuste de saldo" : `${nomeDa(l.tipo, "pago")} em ${ddmm(l.data)}`;
  const principal = s === "agendado" ? `Agendad${o} para ${ddmm(l.data)}` : s === "conferir" ? `Saiu em ${ddmm(l.data)}?` : s === "atrasado" ? `Atrasad${o} há ${plural(diasEntre(dia, estado.hoje), "dia", "dias")}` : nomeDa(l.tipo, "aberto");
  const resto = s === "agendado" ? l.vencimento && l.vencimento !== l.data && `, vence em ${ddmm(l.vencimento)}`
    : s === "conferir" ? " Confirme" : s === "atrasado" ? vence(l.tipo === "receita" ? "era para entrar" : "venceu") : l.tipo === "receita" || l.tipo === "transferencia" ? comDia && ` em ${ddmm(dia)}` : vence("vence");
  return [h("em", {}, principal), resto];
}

/** As situações do tipo, cada uma com a própria data. Serve para incluir, editar e mudar.
    Transferência e compra no cartão têm uma data só: `pintar(tipo, rótulo)`. */
export function campoSituacao({ tipo: comeca = "gasto", s = "pago", pago, agendado, vencimento, desde }, aoMudar = () => {}) {
  const hoje = estado.hoje, data = (valor, min = "2000-01-01") => h("input", { type: "date", value: valor ?? "", min, max: "2100-12-31" });
  const campos = { pago: data(pago ?? hoje), agendado: data(agendado ?? (vencimento >= hoje ? vencimento : hoje), desde ?? hoje), vence: data(vencimento) };
  const nomes = { pago: h("span"), agendado: h("span"), vence: h("span") }, blocos = Object.fromEntries(Object.entries(campos).map(([k, el]) => [k, campo(nomes[k], comCalendario(el, hoje))]));
  const botoes = h("div", { class: "options", role: "group", "aria-label": "Situação" }, ["aberto", "agendado", "pago"].map((v) => h("button", { type: "button", "data-v": v, onclick: () => { s = v; eu.pintar(tipo, unica); aoMudar(); } }))), el = h("div", {}, botoes, h("div", { class: "pair dias-l" }, blocos.pago, blocos.agendado, blocos.vence));
  let tipo = comeca, unica = "";
  const qual = () => (unica ? "pago" : tipo === "receita" && s === "agendado" ? "aberto" : s), dia = () => campos[qual() === "aberto" ? "vence" : qual()].value;
  const pode = () => !unica && ["gasto", "receita"].includes(tipo); // vencimento separado do dia do pagamento
  const eu = {
    el, campos, qual, dia, vence: () => campos.vence.value, temVence: pode,
    pintar(t = tipo, rotulo = "") {
      tipo = t; unica = rotulo;
      const agora = qual(), a = tipo === "gasto" ? "o" : "a";
      botoes.hidden = Boolean(unica);
      for (const b of botoes.children) {
        b.hidden = !nomeDa(tipo, b.dataset.v); b.textContent = nomeDa(tipo, b.dataset.v) ?? "";
        b.setAttribute("aria-pressed", String(b.dataset.v === agora));
      }
      nomes.pago.textContent = unica || `${nomeDa(tipo, "pago")} em`;
      nomes.agendado.textContent = `Agendad${a} para`;
      nomes.vence.textContent = tipo === "transferencia" ? "Prevista para" : agora === "aberto" ? "Vence em" : "Vence em (opcional)";
      blocos.pago.hidden = agora !== "pago"; blocos.agendado.hidden = agora !== "agendado"; blocos.vence.hidden = agora !== "aberto" && !pode();
    },
    /** O que impede de salvar. */
    conferir() {
      const hoje = estado.hoje, agora = qual(), d = dia(), falhar = (texto) => { campos[agora === "aberto" ? "vence" : agora].focus(); throw new Error(texto); };
      if (!d) falhar(agora === "aberto" ? "Escolha o vencimento." : agora === "agendado" ? "Escolha o dia do agendamento." : "Escolha a data.");
      if (unica) return;
      if (agora === "pago" && d > hoje) falhar(`O ${tipo === "receita" ? "recebimento" : "pagamento"} não pode ter data futura. Escolha ${tipo === "receita" ? "A receber" : nomeDa(tipo, "agendado")}.`);
      if (agora === "agendado" && d < hoje && d !== agendado) falhar("O agendamento não pode ter data passada.");
    },
    /** O que dizer de quem ainda não pagou. */
    explicar() {
      const hoje = estado.hoje, agora = qual(), d = dia(), v = campos.vence.value;
      if (agora === "agendado") return [h("b", {}, `${nomeDa(tipo, "agendado")} no banco para ${dma(d)}`), h("span", { class: "linha-aviso" }, pode() && v && d > v ? `Atenção: fica ${diferenca(v, d)}.` : "O saldo ainda não muda. Passado o dia, o app pergunta se o pagamento saiu.")];
      return [h("b", {}, d < hoje ? `Atrasad${tipo === "gasto" ? "o" : "a"} há ${plural(diasEntre(d, hoje), "dia", "dias")}` : `Fica ${tipo === "receita" ? "a receber" : tipo === "transferencia" ? "prevista" : "em aberto"} para ${dma(d)}`),
        h("span", { class: "linha-aviso" }, `O saldo só muda quando você marcar como ${nomeDa(tipo, "pago").toLowerCase()}.`)];
    },
  };
  for (const c of Object.values(campos)) for (const e of ["input", "change"]) c.addEventListener(e, aoMudar);
  eu.pintar();
  return eu;
}

/** Tocar num lançamento que ainda não aconteceu: o que mudou nele? */
export function janelaSituacao(l, nome) {
  const era = situacaoDe(l), conta = ["gasto", "receita"].includes(l.tipo), nota = h("div", { class: "entra", role: "status" });
  const c = campoSituacao({ tipo: l.tipo, s: era === "conferir" ? "pago" : grupoDe(l), pago: era === "conferir" ? l.data : estado.hoje, agendado: l.agendado ? l.data : undefined, vencimento: diaDe(l), desde: l.agendado && l.data < estado.hoje ? l.data : undefined }, ver);
  if (l.agendado && !l.vencimento) c.campos.vence.value = "";
  function ver() {
    const d = c.dia(), mes = d && nomeDoMes(d.slice(0, 7)), dif = conta && diferenca(c.vence(), d);
    nota.replaceChildren(...[!d ? [] : c.qual() !== "pago" ? c.explicar()
      : conta ? [h("b", {}, l.reembolso ? `Diminui os gastos de ${mes}` : `Conta ${l.tipo === "receita" ? "nas receitas" : "nos gastos"} de ${mes}`), dif ? `${nomeDa(l.tipo, "pago")} ${dif}.` : c.vence() && "No dia do vencimento."]
      : [h("b", {}, "O saldo muda quando você salvar")]].flat().filter(Boolean));
  }
  ver();
  const d = janela({
    titulo: `Situação: ${nome}`,
    campos: [h("p", { class: "apoio nota" }, `${brl(Math.abs(l.valor))}, ${conta || l.tipo === "ajuste" ? "vence em" : "prevista para"} ${dma(diaDe(l))}.`), c.el, nota,
      h("button", { type: "button", class: "link", onclick: () => { d.close(); (l.tipo === "ajuste" ? pagamentoDeFatura : (x) => janelaLancamento({ l: x }))(l); } }, l.tipo === "ajuste" ? "Ver ou excluir o pagamento" : "Editar lançamento")],
    async salvar() {
      c.conferir();
      const s = c.qual(), dia = c.dia();
      await api("POST", `lancamentos/${l.id}/situacao`, { situacao: s, data: dia, ...(s !== "aberto" && c.temVence() && { vencimento: c.vence() }) });
      return mudar(() => {}, `${nome}: ${nomeDa(l.tipo, s).toLowerCase()}${s === "aberto" ? "" : s === "agendado" ? ` para ${ddmm(dia)}` : dia === estado.hoje ? "" : ` em ${ddmm(dia)}`}`,
        () => api("POST", `lancamentos/${l.id}/previsto`, { data: l.data, vencimento: l.vencimento, agendado: Boolean(l.agendado) }));
    },
  });
}
