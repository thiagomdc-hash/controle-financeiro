// Do histórico para as contas: a pessoa escolhe quais contas correntes entram em Hoje, partindo da abertura do mês.
import { carregar, estado } from "./estado.js";
import { faixa, vazio } from "./telas.js";
import { api, avisar, brl, ddmm, h, nomeDoMes, plural } from "./util.js";

let dados = null, escolhas = {}, pedindo = false, gravando = false, erro = "";
const redesenhar = () => { if (location.hash === "#do-historico") dispatchEvent(new Event("redesenhar")); };
// Cada visita começa do que está gravado
addEventListener("hashchange", () => { if (location.hash === "#do-historico") { dados = null; erro = ""; } });

async function buscar() {
  pedindo = true;
  try {
    dados = { dono: estado.usuario.id, ...await api("GET", "historico/contas") };
    const primeira = !dados.bancos.some((b) => b.conta_id);
    escolhas = Object.fromEntries(dados.bancos.map((b) => [b.banco, { usar: b.conta_id ? b.dia_a_dia : primeira && b.saldo !== 0, conta: b.sugestao ?? "" }]));
    erro = "";
  } catch (e) {
    erro = e.message;
    if (e.status === 401 || e.status === 412) await carregar();
  }
  pedindo = false;
  redesenhar();
}

const mudou = (b) => (b.conta_id ? escolhas[b.banco].usar !== b.dia_a_dia : escolhas[b.banco].usar);

async function gravar() {
  gravando = true; erro = ""; redesenhar();
  try {
    await api("PUT", "historico/contas", { bancos: dados.bancos.filter(mudou).map((b) => ({ banco: b.banco, usar: escolhas[b.banco].usar, conta_id: escolhas[b.banco].conta || null })) });
    dados = null; gravando = false;
    await carregar();
    location.hash = "#hoje";
    avisar("Saldo de Hoje atualizado");
  } catch (e) {
    gravando = false; erro = e.message;
    redesenhar();
  }
}

/** O que acontece com o saldo, antes de gravar. */
function efeito(b) {
  const e = escolhas[b.banco], conta = dados.contas.find((c) => c.id === e.conta), dia1 = `01/${dados.mes.slice(5)}/${dados.mes.slice(0, 4)}`;
  if (b.conta_id) return e.usar ? (b.dia_a_dia ? "Já está em Hoje." : "Volta para o saldo de Hoje.") : b.dia_a_dia ? "Sai do saldo de Hoje. A conta e os lançamentos continuam em Contas, em Guardado." : "Está em Contas, em Guardado.";
  if (!e.usar) return "Fica só no histórico.";
  if (!conta) return `Conta nova, começando em ${dia1} com ${brl(b.saldo)}.`;
  if (conta.data_inicial > `${dados.mes}-01`) return `Esta conta começou em ${ddmm(conta.data_inicial)}, depois da abertura. O saldo continua ${brl(conta.saldo)} até a próxima abertura.`;
  return `Saldo agora: ${brl(conta.saldo)}. Fica: ${brl(b.saldo + conta.movimento)}, a abertura com os lançamentos de ${nomeDoMes(dados.mes)} em diante. Os antigos continuam guardados.`;
}

function um(b, i) {
  const e = escolhas[b.banco], ocupadas = new Set(Object.entries(escolhas).filter(([n, x]) => n !== b.banco && x.usar).map(([, x]) => x.conta));
  const texto = efeito(b);
  return h("li", {},
    h("label", { class: "marcar" }, h("input", { type: "checkbox", "data-foco": `banco-${i}`, checked: e.usar, disabled: gravando, onchange: (ev) => { e.usar = ev.target.checked; redesenhar(); } }),
      h("span", {}, h("b", {}, b.banco), b.conta && b.conta !== b.banco && h("small", {}, `No app: ${b.conta}`)), h("span", { class: "valor" }, brl(b.saldo))),
    !b.conta_id && e.usar && dados.contas.length > 0 && h("label", { class: "field" }, "No app",
      h("select", { "data-foco": `conta-${i}`, "aria-label": `${b.banco} no app`, disabled: gravando, onchange: (ev) => { e.conta = Number(ev.target.value) || ""; redesenhar(); } },
        h("option", { value: "" }, "Criar conta nova"), dados.contas.map((c) => h("option", { value: c.id, selected: c.id === e.conta, disabled: ocupadas.has(c.id) }, `Juntar com ${c.nome}`)))),
    h("p", { class: "apoio" }, texto));
}

export function doHistorico() {
  const topo = (resto) => faixa("Do histórico para as contas", null, h("div", { class: "options" }, h("a", { class: "link", href: "#contas", "data-foco": "volta" }, "Voltar")), resto);
  const so = (texto) => [topo(), h("div", { class: "largo" }, vazio(texto))];
  if (estado.semRede) return so("Sem conexão. Esta tela precisa de internet.");
  if (dados?.dono !== estado.usuario.id) { dados = null; if (!pedindo && !erro) buscar(); return so(erro || "Abrindo."); }
  if (!dados.bancos.length) return [topo(), h("div", { class: "largo" }, vazio("O histórico ainda não tem conta corrente. Envie a planilha ou digite os saldos."), h("a", { class: "btn primary", href: "#historico", "data-foco": "ir-historico" }, "Abrir o histórico"))];
  const n = dados.bancos.filter((b) => escolhas[b.banco].usar).length, soma = dados.bancos.filter((b) => escolhas[b.banco].usar).reduce((s, b) => s + b.saldo, 0);
  return [topo(), h("div", { class: "largo" },
    h("p", { class: "apoio nota" }, `Marque as contas correntes que você usa no dia a dia. O saldo de cada uma parte da abertura de ${nomeDoMes(dados.mes)} de ${dados.mes.slice(0, 4)}, e os lançamentos entram na soma. Investimentos ficam de fora.`),
    h("ul", { class: "traz" }, dados.bancos.map(um)),
    h("dl", { class: "stats" }, h("div", {}, h("dt", {}, `${plural(n, "conta marcada", "contas marcadas")}, na abertura`), h("dd", { class: soma < 0 && "bad" }, brl(soma)))),
    erro && h("p", { class: "erro", role: "alert" }, erro),
    h("button", { class: "btn primary", "data-foco": "usar", disabled: gravando || !dados.bancos.some(mudou), onclick: gravar }, gravando ? "Gravando" : "Usar em Hoje"))];
}
