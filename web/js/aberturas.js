// Do histórico para as contas: a pessoa escolhe quais contas correntes entram em Hoje, partindo da abertura do mês.
import { contaPorId, textoPorId } from "./tipos.js";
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
  if (b.conta_id) return e.usar ? (b.dia_a_dia ? "Já está em Hoje." : "Volta para o saldo de Hoje.") : b.dia_a_dia ? "Sai do saldo de Hoje. A conta e os lançamentos continuam em Contas." : "Está em Contas.";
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
      h("span", {}, h("b", {}, b.banco), b.conta && b.conta !== b.banco && h("small", {}, "No app: ", contaPorId(b.conta_id, b.conta))), h("span", { class: "valor" }, brl(b.saldo))),
    !b.conta_id && e.usar && dados.contas.length > 0 && h("label", { class: "field" }, "No app",
      h("select", { "data-foco": `conta-${i}`, "aria-label": `${b.banco} no app`, disabled: gravando, onchange: (ev) => { e.conta = Number(ev.target.value) || ""; redesenhar(); } },
        h("option", { value: "" }, "Criar conta nova"), dados.contas.map((c) => h("option", { value: c.id, selected: c.id === e.conta, disabled: ocupadas.has(c.id) }, `Juntar com ${textoPorId(c.id, c.nome)}`)))),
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

// ---------- contas que podem estar em dobro ----------

const TIPO = { corrente: "Conta corrente", investimento: "Investimento" };
let duplas = null, pares = {}, lendo = false, salvando = false, falha = "", verOutras = false;
const deNovo = () => { if (location.hash === "#repetidas") dispatchEvent(new Event("redesenhar")); };
addEventListener("hashchange", () => { if (location.hash === "#repetidas") { duplas = null; falha = ""; } });
const chaveDe = (x) => `${x.banco}|${x.parte}`;

async function lerDuplas() {
  lendo = true;
  try {
    duplas = { dono: estado.usuario.id, ...await api("GET", "historico/repetidas") };
    pares = Object.fromEntries(duplas.partes.map((x) => [chaveDe(x), x.sugestao ?? ""]));
    falha = "";
  } catch (e) {
    falha = e.message;
    if (e.status === 401 || e.status === 412) await carregar();
  }
  lendo = false;
  deNovo();
}
/** O saldo depois de juntar: a abertura com os lançamentos desde o dia 1º. Conta que começou depois continua com o dela. */
const ficaria = (x, c) => (c.data_inicial > `${duplas.mes}-01` ? c.saldo : x.saldo + c.movimento);
/** Só vai o que o app perguntou e o que a pessoa escolheu. */
const respostas = () => duplas.partes.filter((x) => x.sugestao || pares[chaveDe(x)]).map((x) => ({ banco: x.banco, parte: x.parte, conta_id: pares[chaveDe(x)] || null }));

async function salvarDuplas() {
  salvando = true; falha = ""; deNovo();
  try {
    await api("PUT", "historico/repetidas", { pares: respostas() });
    duplas = null; salvando = false;
    await carregar();
    location.hash = "#hoje";
    avisar("Contas conferidas");
  } catch (e) {
    salvando = false; falha = e.message;
    deNovo();
  }
}
function umaDupla(x) {
  const k = chaveDe(x), lista = duplas.contas.filter((c) => c.tipo === x.parte), c = lista.find((y) => y.id === pares[k]), ocupadas = new Set(Object.entries(pares).filter(([n]) => n !== k).map(([, id]) => id));
  return h("li", {}, h("div", { class: "quem-d" }, h("span", {}, h("b", {}, x.banco), h("small", {}, TIPO[x.parte])), h("span", { class: "valor" }, brl(x.saldo))),
    h("label", { class: "field" }, "No app, é", h("select", { "data-foco": `dupla-${k}`, "aria-label": `${x.banco}, ${TIPO[x.parte]}`, disabled: salvando, onchange: (e) => { pares[k] = Number(e.target.value) || ""; deNovo(); } },
      h("option", { value: "", selected: !c }, "É outra conta"), lista.map((y) => h("option", { value: y.id, selected: y === c, disabled: ocupadas.has(y.id) }, textoPorId(y.id, y.nome))))),
    h("p", { class: "apoio" }, c ? `No app, ${brl(c.saldo)}. Na abertura, ${brl(x.saldo)}. Fica ${brl(ficaria(x, c))}.` : "Continua somando como uma conta separada."));
}

export function repetidas() {
  const topo = faixa("Contas repetidas", null, h("div", { class: "options" }, h("a", { class: "link", href: "#contas", "data-foco": "volta" }, "Voltar")));
  const so = (texto) => [topo, h("div", { class: "largo" }, vazio(texto))];
  if (estado.semRede) return so("Sem conexão. Esta tela precisa de internet.");
  if (duplas?.dono !== estado.usuario.id) { duplas = null; if (!lendo && !falha) lerDuplas(); return so(falha || "Abrindo."); }
  const com = duplas.partes.filter((x) => duplas.contas.some((c) => c.tipo === x.parte)), perguntas = com.filter((x) => x.sugestao), outras = com.filter((x) => !x.sugestao);
  if (!com.length) return so("Nenhuma conta repetida.");
  const sobra = com.reduce((s, x) => { const c = duplas.contas.find((y) => y.id === pares[chaveDe(x)]); return c ? s + c.saldo + x.saldo - ficaria(x, c) : s; }, 0), r = estado.resumo;
  return [topo, h("div", { class: "largo" },
    h("p", { class: "apoio nota" }, "Estas contas do histórico também podem estar entre as contas do app. Se for a mesma, escolha qual é: as duas viram uma só, e os lançamentos continuam guardados."),
    h("ul", { class: "traz duplas" }, perguntas.map(umaDupla)),
    outras.length > 0 && h("details", { class: "dobra", open: verOutras, ontoggle: (e) => { verOutras = e.target.open; } }, h("summary", { "data-foco": "outras-duplas" }, `Outras contas do histórico (${outras.length})`), h("ul", { class: "traz duplas" }, outras.map(umaDupla))),
    r.investimentos === null && h("dl", { class: "stats" }, h("div", {}, h("dt", {}, "Patrimônio agora"), h("dd", {}, brl(r.patrimonio))), h("div", {}, h("dt", {}, "Contado em dobro"), h("dd", {}, brl(-sobra))), h("div", { class: "fim" }, h("dt", {}, "Patrimônio depois"), h("dd", {}, brl(r.patrimonio - sobra)))),
    falha && h("p", { class: "erro", role: "alert" }, falha),
    h("button", { class: "btn primary", "data-foco": "salvar-duplas", disabled: salvando || !respostas().length, onclick: salvarDuplas }, salvando ? "Salvando" : "Salvar"))];
}
