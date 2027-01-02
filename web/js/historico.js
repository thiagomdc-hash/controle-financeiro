// Contas e histórico de saldos numa página só: os meses no alto, e quanto havia em cada conta na abertura do mês, no começo do dia 1º.
import { bancoDe, carregarBancos, contaEmTexto, contaNaTela, logo, marcasDe, marcasDoApp, quemE, nomeSemDono, seloDaConta } from "./banco.js";
import { abaixoDoNome, ativaEm, cadastro, janelaFicha } from "./cadastro.js";
import { carregar, contasAtivas, ehDono, estado, podeMudar } from "./estado.js";
import { campo, janela, janelaDetalhes, janelaIncluirConta } from "./janelas.js";
import { titulares as listaDeTitulares } from "./titulares.js";
import { contas as soContas, faixa, foraDoHistorico, vazio } from "./telas.js";
import { curva } from "./curva.js";
import { emOrdem, janelaTransferir, tiposDoApp } from "./tipos.js";
import { $, api, avisar, brl, h, icone, maiuscula, nomeDoMes, partes, plural, somarMes, valoresEscondidos } from "./util.js";

const PARTES = { corrente: "Conta corrente", investimento: "Investimentos" };
const ABAS = { ...PARTES, tudo: "Patrimônio" };
const DUAS = Object.keys(PARTES);
const MESES = Array.from({ length: 12 }, (_, i) => maiuscula(nomeDoMes(`2027-${String(i + 1).padStart(2, "0")}`)));
const LINHAS = 50; // por página da tabela

let dados = null, dono = null, lido = 0, pedindo = false, erro = "";
let passo = "ver", parte = "tudo", banco = "", vista = null, aberto = null, pagina = 0; // vista: o primeiro e o último mês do período, e sem ela são os últimos 12; aberto: um mês, como "2027-01"
let arquivo = null, resumo = null, previdencia = true, gravando = false;
let mes = null, rascunhos = {}, extras = [], outro = "", errados = new Set();

const pequena = matchMedia("(max-width: 799px)");
const aqui = () => ["#contas", "#historico"].includes(location.hash);
const redesenhar = () => { if (aqui()) dispatchEvent(new Event("redesenhar")); };
pequena.addEventListener("change", redesenhar);
const focar = (foco) => $(`[data-foco="${CSS.escape(foco)}"]`)?.focus({ preventScroll: true });
const receber = (d) => { dados = d; lido = Date.now(); };
const ir = (qual) => { passo = qual; erro = ""; redesenhar(); scrollTo(0, 0); };

async function pedir(acao) {
  erro = "";
  try { await acao(); return true; } catch (e) {
    erro = e.message;
    if (e.status === 401 || e.status === 412) await carregar();
    return false;
  }
}
async function buscar() {
  pedindo = true;
  const r = await pedir(async () => receber(await api("GET", "historico")));
  if (!r) lido = Date.now();
  pedindo = false;
  redesenhar();
}

// ---------- contas com os saldos ----------

const mesAno = (m) => `${m.slice(5)}/${m.slice(0, 4)}`;
const nomeCurto = (m) => MESES[+m.slice(5) - 1];
/** A conta do app ligada a este banco, se houver. Cada parte, corrente ou investimento, é uma. */
const contaDe = (b, p) => contasAtivas().find((c) => c.banco === b && c.parte === (p ?? "corrente")) ?? (p ? undefined : contasAtivas().find((c) => c.banco === b));
/** Titular, agência e situação: da conta do app ou, sem ela, do próprio banco. */
const fichaDe = (b) => contaDe(b) ?? dados.bancos[b] ?? { nome: b, agencia: "", numero: "", titular: null, mudancas: [], continua: "" };
/** Na abertura daquele mês, a conta ainda estava ativa? */
const ativaNo = (b, m) => ativaEm(fichaDe(b).mudancas, `${m}-01`);
/** O nome que a pessoa deu. Na planilha, o banco continua com o dele. */
/** Nas telas, a conta aparece com banco, marcador e número. O `apelido` segue no leitor de tela e nas buscas. */
const fichaNaTela = (b) => contaDe(b) ?? { ...fichaDe(b), banco: b };
const naTela = (b) => contaNaTela(fichaNaTela(b)), emTexto = (b) => contaEmTexto(fichaNaTela(b));
const apelido = (b) => contaDe(b)?.titulo ?? dados.bancos[b]?.nome ?? b;
const tituloDe = (m) => `${nomeCurto(m)} de ${m.slice(0, 4)}`;
const porExtenso = (m) => `${nomeDoMes(m)} de ${m.slice(0, 4)}`;
const todosOsBancos = () => [...new Set(DUAS.flatMap((p) => Object.keys(dados.partes[p])))];
const registro = (b, p, m) => {
  const i = dados.meses.indexOf(m), l = dados.partes[p][b], saldo = l?.saldos[i] ?? null;
  return { saldo, origem: saldo === null ? null : l.origens[i] };
};
const saldoDe = (b, p, m) => registro(b, p, m).saldo;
const partesDaAba = () => (parte === "tudo" ? DUAS : [parte]);
/** Soma só o que existe. Sem nenhum registro, devolve vazio, que não é zero. */
const somar = (lista) => lista.reduce((s, c) => (c === null ? s : (s ?? 0) + c), null);
const doBanco = (b, m) => somar(partesDaAba().map((p) => saldoDe(b, p, m)));
const temRegistro = (m) => todosOsBancos().some((b) => DUAS.some((p) => saldoDe(b, p, m) !== null));
const bancosDaAba = () => todosOsBancos().filter((b) => partesDaAba().some((p) => b in dados.partes[p]));
const escolhidos = () => (banco ? [banco] : bancosDaAba());
/** Mês com registro vale zero quando a parte escolhida não tem nada nele; com um banco escolhido, fica vazio. */
const saldoDoMes = (m) => somar(escolhidos().map((b) => doBanco(b, m))) ?? (!banco && temRegistro(m) ? 0 : null);
const estimado = (m) => todosOsBancos().some((b) => DUAS.some((p) => registro(b, p, m).origem === "estimado"));

/** De onde veio o mês, e se falta banco em mês digitado. */
function origem(m) {
  const tipos = new Set(escolhidos().flatMap((b) => partesDaAba().map((p) => registro(b, p, m).origem)));
  const nomes = [["planilha", "planilha"], ["manual", "digitado"], ["estimado", "estimado"]].filter(([t]) => tipos.has(t)).map(([, n]) => n);
  const faltam = tipos.has("manual") && !estimado(m) ? escolhidos().filter((b) => ativaNo(b, m) && partesDaAba().some((p) => saldoDe(b, p, somarMes(m, -1)) && saldoDe(b, p, m) === null)).length : 0;
  return { texto: (nomes.join() === "planilha" ? "Da planilha" : maiuscula(nomes.join(" e ") || "sem registro")) + (faltam ? `. ${faltam > 1 ? `Faltam ${faltam} bancos` : "Falta 1 banco"}` : ""), estimado: tipos.has("estimado"), faltam };
}
function mudanca(m) {
  const antes = somarMes(m, -1);
  return dados.meses.includes(antes) && saldoDoMes(antes) !== null && !origem(m).faltam ? saldoDoMes(m) - saldoDoMes(antes) : null;
}

/** O saldo de hoje na parte escolhida, ao lado da última abertura. Sem ela completa não compara: pareceria entrada.
 *  Conta que não está no histórico também entra, e a tela avisa. Com uma conta escolhida, vale só ela. */
function agoraNo(m) {
  if (m !== mesDeAgora() || origem(m).faltam) return null;
  const partes = partesDaAba(), base = Object.fromEntries(partes.map((p) => [p, somar(escolhidos().map((b) => saldoDe(b, p, m))) ?? 0]));
  const hoje = Object.fromEntries(partes.map((p) => [p, somar(escolhidos().map((b) => contaDe(b, p)?.saldo ?? saldoDe(b, p, m))) ?? 0]));
  const fora = banco ? 0 : contasAtivas().filter((c) => !c.banco && (parte === "tudo" || c.tipo === parte)).reduce((s, c) => s + c.saldo, 0);
  const abriu = partes.reduce((s, p) => s + base[p], 0), saldo = partes.reduce((s, p) => s + hoje[p], 0) + fora, mudou = saldo - abriu;
  if (!mudou) return null;
  // se saiu dinheiro, o pedaço tracejado sai da parte que diminuiu
  let falta = Math.max(0, -mudou);
  const cheio = Object.fromEntries(partes.map((p) => { const tira = Math.min(falta, Math.max(0, base[p] - hoje[p])); falta -= tira; return [p, base[p] - tira]; }));
  return { saldo, mudou, fora, cheio };
}

// ---------- peças ----------

/** Nas listas, parte sem registro aparece como 0,00. */
const num = (c) => brl(c ?? 0).replace("R$\u00a0", "");
const linha = (rotulo, valor, apoio) => h("div", {}, h("dt", {}, rotulo), h("dd", {}, valor, apoio && h("small", { class: "qd" }, apoio)));
const botao = (texto, foco, onclick, extra = {}) => h("button", { class: "btn", "data-foco": foco, onclick, ...extra }, texto);
const principal = (texto, foco, onclick, parado) => botao(texto, foco, onclick, { class: "btn primary", disabled: parado });
const alerta = () => erro && h("p", { class: "erro", role: "alert" }, erro);
const volta = (texto, qual) => h("div", { class: "options" }, h("button", { "data-foco": "volta", onclick: () => ir(qual) }, texto));
const atencao = (texto) => h("p", { class: "notice", vars: { "--c": "var(--partial)" } }, texto);
function grande(c) {
  const [reais, cent] = partes(c);
  return h("p", { class: `hero medio${c < 0 ? " bad" : ""}` }, h("small", { class: "cifra" }, `${c < 0 && !valoresEscondidos() ? "-" : ""}R$`), valoresEscondidos() ? "••••" : [reais, h("small", {}, `,${cent}`)]);
}
const escolha = (rotulo, lista, atual, prefixo, trocar) => h("div", { class: "anos", role: "group", "aria-label": rotulo }, lista.map(([v, nome]) =>
  h("button", { "data-foco": `${prefixo}-${v}`, "aria-pressed": String(v === atual), onclick: () => { trocar(v); redesenhar(); } }, nome)));

// ---------- a tela ----------

/** Quem entra em Contas encontra sempre a visão principal. O que estava sendo digitado continua guardado. */
export function abrirNoComeco() {
  if (!gravando) { passo = "ver"; erro = ""; }
  redesenhar();
}
addEventListener("hashchange", () => { if (aqui()) abrirNoComeco(); });
const verContas = () => h("a", { class: "link", href: "#contas", "data-foco": "ver-contas" }, "Ver contas");

/** Enquanto não há histórico, Contas é só a lista, com Titulares e Contas cadastradas. */
export const contas = () => (estado.abertura?.patrimonio || ["titulares", "cadastradas"].includes(passo) ? historico() : soContas(acoesDaLista));

export function historico() {
  if (dono !== estado.usuario.id) {
    dono = estado.usuario.id; dados = null; lido = 0; passo = "ver"; arquivo = resumo = aberto = mes = null; rascunhos = {}; extras = []; vista = null; banco = outro = erro = "";
  }
  const so = (texto) => [faixa("Contas"), h("div", { class: "largo" }, vazio(texto))];
  if (estado.semRede && !dados) return so("Sem conexão. Esta tela precisa de internet.");
  if (Date.now() - lido > 60000 && !pedindo && !gravando && passo === "ver" && !estado.semRede) buscar();
  if (!dados) return so(erro || "Abrindo.");
  if (!dados.meses.length && ["ver", "tabela"].includes(passo)) return podeMudar() ? enviar() : [faixa("Histórico de saldos", null, h("div", { class: "options" }, verContas())), h("div", { class: "largo" }, vazio("Nenhum saldo no histórico ainda."))];
  return { ver, meses, enviar, conferir, tabela, digitar, cadastradas, titulares: pessoasDaCasa }[passo]();
}

// ---------- planilha ----------

async function lerPlanilha() {
  await pedir(async () => { resumo = await api("POST", `historico/conferir?previdencia=${previdencia}`, arquivo); passo = "conferir"; });
  redesenhar();
}

function enviar() {
  const entrada = h("input", { type: "file", id: "planilha", "data-foco": "planilha", accept: ".xlsx", onchange: async () => {
    if (!entrada.files[0]) return;
    arquivo = entrada.files[0]; previdencia = true;
    await lerPlanilha();
  } });
  return [
    faixa("Histórico de saldos", null, dados.meses.length ? volta("Cancelar", "ver") : h("div", { class: "options" }, verContas())),
    h("div", { class: "largo historico" },
      h("p", { class: "nota" }, "Traga os saldos antigos de uma planilha do Excel, com uma linha por banco em cada mês."),
      h("p", { class: "apoio nota" }, "Colunas necessárias: Data, Banco, Conta corrente e Investimentos. O saldo de cada linha é o da abertura do mês, no dia 1º."),
      dados.meses.length > 0 && h("p", { class: "apoio nota" }, "A planilha nova troca o que veio da anterior. O que você digitou no app continua."),
      h("div", { class: "acoes" }, entrada, h("label", { class: "btn primary", for: "planilha" }, "Escolher planilha"),
        !dados.meses.length && botao("Digitar sem planilha", "sem-planilha", () => abrirMes(estado.hoje.slice(0, 7)))),
      alerta()),
  ];
}

function conferir() {
  const r = resumo, avisos = r.avisos.slice(0, 10);
  return [
    faixa("Confira antes de gravar", null, volta("Trocar planilha", "enviar")),
    h("div", { class: "largo historico" },
      h("dl", { class: "stats" }, linha("Linhas lidas", r.lidas), linha("Saldos encontrados", r.saldos), linha("Bancos", r.bancos), linha("Período", `${mesAno(r.primeiro)} a ${mesAno(r.ultimo.mes)}`),
        DUAS.map((p) => linha(`${PARTES[p]} em ${mesAno(r.ultimo.mes)}`, brl(r.ultimo[p])))),
      r.previdencia.length > 0 && h("label", { class: "marcar" },
        h("input", { type: "checkbox", "data-foco": "previdencia", checked: previdencia, onchange: (e) => { previdencia = e.target.checked; lerPlanilha(); } }),
        h("span", {}, h("b", {}, `${r.previdencia.join(" e ")} é investimento`), h("small", {}, "Tira a previdência da conta corrente em todos os meses."))),
      r.faltam.length > 0 && atencao(`Meses sem registro: ${r.faltam.map(mesAno).join(", ")}. O app estima o saldo entre o mês anterior e o seguinte.`),
      avisos.length > 0 && atencao([avisos.map((a) => h("span", { class: "linha-aviso" }, a)), r.avisos.length > 10 && h("span", { class: "linha-aviso" }, `E mais ${r.avisos.length - 10}.`)]),
      alerta(),
      principal(`Gravar ${plural(r.saldos, "saldo", "saldos")}`, "gravar", gravarPlanilha, gravando)),
  ];
}

async function gravarPlanilha() {
  gravando = true; redesenhar();
  const certo = await pedir(async () => receber(await api("POST", `historico/importar?previdencia=${previdencia}`, arquivo)));
  gravando = false;
  if (certo) { arquivo = resumo = aberto = vista = null; banco = ""; passo = "ver"; await carregar(); avisar("Histórico gravado"); }
  redesenhar();
  if (certo) scrollTo(0, 0);
}

// ---------- saldo do mês ----------

// Para digitar, a estimativa conta como campo vazio
const guardado = (b, p, m) => { const r = registro(b, p, m); return r.origem === "estimado" ? null : r.saldo; };
const anterior = () => dados.meses.filter((m) => m < mes && !estimado(m) && temRegistro(m)).at(-1);
const escrito = (c) => `${c < 0 ? "-" : ""}${partes(c).join(",")}`;
/** Aceita 1234, 1.234 e 1.234,56. "1234.56" é recusado, para não virar 123.456. */
function lerValor(texto) {
  const s = texto.replace(/R\$|\s/g, "");
  if (!/^-?(\d{1,3}(\.\d{3}){0,3}|\d{1,11})(,\d{1,2})?$/.test(s)) return undefined;
  const [reais, cent = ""] = s.replace(/[-.]/g, "").split(",");
  return (Number(reais) * 100 + Number(cent.padEnd(2, "0"))) * (s[0] === "-" ? -1 : 1) || 0;
}
const chave = (b, p) => `${p} ${b}`;
const digitado = (b, p) => rascunhos[mes]?.[chave(b, p)] ?? (guardado(b, p, mes) === null ? "" : escrito(guardado(b, p, mes)));
const valor = (b, p) => (digitado(b, p).trim() ? lerValor(digitado(b, p)) : null);
function escrever(b, p, texto) { (rascunhos[mes] ??= {})[chave(b, p)] = texto; }

function bancosDoMes() {
  const a = anterior(), tem = (b, m) => m && DUAS.some((p) => guardado(b, p, m) !== null);
  const peso = (b) => (a ? somar(DUAS.map((p) => guardado(b, p, a))) ?? 0 : 0);
  const lista = todosOsBancos().filter((b) => tem(b, mes) || (tem(b, a) && ativaNo(b, mes))).sort((x, y) => peso(y) - peso(x) || x.localeCompare(y));
  return [...lista, ...extras.filter((b) => !lista.includes(b))];
}
const mudancas = () => bancosDoMes().flatMap((b) => DUAS.map((p) => ({ banco: b, parte: p, saldo: valor(b, p) }))).filter((x) => x.saldo !== guardado(x.banco, x.parte, mes));
const vazios = () => { const a = anterior(); return a ? bancosDoMes().flatMap((b) => DUAS.filter((p) => guardado(b, p, a) !== null && valor(b, p) === null).map((p) => [b, p])) : []; };

function abrirMes(m) { mes = m; extras = []; outro = ""; errados.clear(); ir("digitar"); }

function mesesParaDigitar() {
  if (dados.meses.length) return [somarMes(dados.meses.at(-1), 1), ...dados.meses.toReversed()];
  return Array.from({ length: 12 }, (_, i) => somarMes(estado.hoje.slice(0, 7), -i));
}

function resumoDoMes() {
  const soma = (p) => bancosDoMes().reduce((s, b) => s + ((valor(b, p) === null && registro(b, p, mes).origem === "estimado" ? saldoDe(b, p, mes) : valor(b, p)) || 0), 0);
  const [c, i] = DUAS.map(soma), v = estimado(mes) ? [] : vazios(), n = mudancas().length, a = anterior();
  return [
    h("dl", { class: "stats" }, linha("Conta corrente", brl(c)), linha("Investimentos", brl(i)), linha("Patrimônio", brl(c + i))),
    estimado(mes) && atencao("Os campos vazios continuam com o valor estimado."),
    v.length > 0 && atencao(`Sem preencher: ${[...new Set(v.map(([b]) => emTexto(b)))].join(", ")}. Um campo vazio fica sem registro e não entra na soma.`),
    alerta(),
    h("div", { class: "acoes" }, principal(n ? `Gravar ${plural(n, "saldo", "saldos")}` : "Nada para gravar", "gravar-mes", gravarMes, !n || gravando),
      v.length > 0 && botao("Repetir o saldo anterior nos vazios", "repetir", () => { for (const [b, p] of v) escrever(b, p, escrito(guardado(b, p, a))); redesenhar(); focar("gravar-mes"); })),
  ];
}

function digitar() {
  const a = anterior(), resultado = h("div", { class: "resultado" }, resumoDoMes());
  const caixa = (b, p) => {
    const k = chave(b, p), antes = a ? guardado(b, p, a) : null, agora = registro(b, p, mes);
    const el = h("input", { type: valoresEscondidos() ? "password" : "text", inputmode: "decimal", autocomplete: "off", maxlength: 20, "data-foco": `saldo ${k}`, "aria-label": `${apelido(b)}, ${PARTES[p]}`, "aria-invalid": String(errados.has(k)), value: digitado(b, p),
      oninput: () => { escrever(b, p, el.value); errados.delete(k); el.setAttribute("aria-invalid", "false"); erro = ""; resultado.replaceChildren(...h("div", {}, resumoDoMes()).childNodes); } });
    return h("label", { class: "field" }, PARTES[p], el, agora.origem === "estimado" && h("small", {}, `Estimado: ${brl(agora.saldo)}`), antes !== null && h("small", {}, `Em ${mesAno(a)}: ${brl(antes)}`));
  };
  const novo = dados.meses.length && mes > dados.meses.at(-1);
  const situacao = (m) => (m > (dados.meses.at(-1) ?? "9") ? " (novo)" : !dados.meses.length ? "" : estimado(m) ? " (estimado)" : temRegistro(m) ? "" : " (sem registro)");
  const nomeNovo = h("input", { maxlength: 60, autocomplete: "off", "data-foco": "outro", value: outro, oninput: () => { outro = nomeNovo.value; }, onkeydown: (e) => { if (e.key === "Enter") adicionar(); } });
  return [
    faixa("Saldo do mês", novo ? "Mês novo" : null, volta("Voltar", "ver")),
    h("div", { class: "largo historico" },
      h("label", { class: "field curto" }, "Abertura do mês", h("select", { "data-foco": "mes", onchange: (e) => abrirMes(e.target.value) },
        mesesParaDigitar().map((m) => h("option", { value: m, selected: m === mes }, `${maiuscula(porExtenso(m))}${situacao(m)}`)))),
      h("p", { class: "apoio" }, "É o saldo no começo do dia 1º, igual ao do fim do mês anterior."),
      bancosDoMes().length ? h("ul", { class: "digitar" }, bancosDoMes().map((b) => h("li", {}, h("b", {}, naTela(b)), h("div", { class: "par" }, DUAS.map((p) => caixa(b, p))))))
        : h("p", { class: "apoio nota" }, "Adicione o primeiro banco para digitar o saldo dele."),
      h("div", { class: "acoes embaixo" }, h("div", { class: "curto" }, campo("Outro banco", nomeNovo)), botao("Adicionar", "adicionar", adicionar)),
      resultado),
  ];
}

function adicionar() {
  const nome = outro.trim().replace(/\s+/g, " "), igual = [...bancosDoMes(), ...todosOsBancos()].find((b) => [b, apelido(b)].some((n) => n.localeCompare(nome, "pt-BR", { sensitivity: "base" }) === 0));
  if (!nome) { focar("outro"); return; }
  const b = igual ?? nome;
  if (!bancosDoMes().includes(b)) extras.push(b);
  outro = "";
  redesenhar();
  focar(`saldo ${chave(b, "corrente")}`);
}

async function gravarMes() {
  errados = new Set(bancosDoMes().flatMap((b) => DUAS.filter((p) => valor(b, p) === undefined).map((p) => chave(b, p))));
  if (errados.size) { erro = "Confira os campos marcados. Escreva o valor como 1.234,56."; redesenhar(); focar(`saldo ${[...errados][0]}`); return; }
  const qual = mes;
  gravando = true; redesenhar();
  const certo = await pedir(async () => receber(await api("PUT", `historico/abertura/${qual}`, { saldos: mudancas() })));
  gravando = false;
  if (certo) {
    delete rascunhos[qual];
    passo = "ver"; banco = ""; vista = dados.meses.slice(-12).includes(qual) ? null : [`${qual.slice(0, 4)}-01`, `${qual.slice(0, 4)}-12`]; aberto = qual;
    avisar(`${maiuscula(porExtenso(qual))}: saldos gravados`);
    await carregar(); // Hoje e Contas partem da abertura
  }
  redesenhar();
  if (certo) scrollTo(0, 0);
}

// ---------- tabela ----------

function tabela() {
  const nomes = { planilha: "Planilha", manual: "Digitado", estimado: "Estimado" };
  const tudo = dados.meses.toReversed().flatMap((m) => todosOsBancos().sort((a, b) => a.localeCompare(b)).flatMap((b) => DUAS.map((p) => [m, b, p, registro(b, p, m)]))).filter((l) => l[3].saldo !== null);
  const de = pagina * LINHAS;
  return [
    faixa("Tabela de saldos", plural(tudo.length, "linha", "linhas"), volta("Voltar", "ver")),
    h("div", { class: "largo historico" },
      h("div", { class: "rolavel", tabindex: "0", role: "region", "aria-label": "Tabela de saldos" }, h("table", {}, h("thead", {}, h("tr", {}, ["Mês", "Banco", "Parte", "Saldo", "Origem"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, tudo.slice(de, de + LINHAS).map(([m, b, p, r]) => h("tr", {}, h("td", {}, mesAno(m)), h("td", {}, naTela(b)), h("td", {}, PARTES[p]), h("td", {}, num(r.saldo)), h("td", {}, nomes[r.origem])))))),
      h("div", { class: "acoes" }, botao("Anteriores", "anteriores", () => { pagina--; redesenhar(); }, { disabled: !pagina }), botao("Próximas", "proximas", () => { pagina++; redesenhar(); }, { disabled: de + LINHAS >= tudo.length }),
        h("span", { class: "apoio" }, `${de + 1} a ${Math.min(de + LINHAS, tudo.length)}`))),
  ];
}

// ---------- ver ----------

const acaoDoMes = (m) => (origem(m).estimado
  ? [h("p", { class: "apoio" }, "O saldo estimado fica entre o do mês anterior e o do seguinte, banco por banco."), botao("Informar o valor real", "corrigir", () => abrirMes(m))]
  : botao("Corrigir este mês", "corrigir", () => abrirMes(m)));

function janelaApagar() {
  janela({ titulo: "Apagar o histórico", campos: h("p", { class: "nota" }, "Todos os saldos mensais saem do app, inclusive os que você digitou. Não dá para desfazer. As contas ficam com o saldo de agora. O nome e os dados delas continuam guardados, e os lançamentos não mudam."),
    excluir: { rotulo: "Apagar", acao: async () => { receber(await api("DELETE", "historico")); rascunhos = {}; aberto = vista = null; banco = ""; redesenhar(); await carregar(); avisar("Histórico apagado"); } } });
}

const MUITOS = 24; // acima disso, o gráfico mostra uma coluna por ano
const fim = () => dados.meses.length - 1;
const ultimos = (n) => [Math.max(0, fim() - n + 1), fim()];
const igual = (x, y) => x[0] === y[0] && x[1] === y[1];
/** O período à vista, como posições em dados.meses. */
function trecho() {
  if (!vista) return ultimos(12);
  const a = dados.meses.findIndex((m) => m >= vista[0]), b = dados.meses.findLastIndex((m) => m <= vista[1]);
  return a >= 0 && b >= a ? [a, b] : ultimos(12);
}
const verTrecho = (x) => { vista = igual(x, ultimos(12)) ? null : x.map((i) => dados.meses[i]); };
const daParte = (p, m) => somar(escolhidos().map((b) => saldoDe(b, p, m))) ?? 0;

/** Abas, a curva do tempo e os meses do período. Servem para a página e para o mês a mês. */
function periodo(aoArrastar) {
  if (banco && !bancosDaAba().includes(banco)) banco = "";
  const [a, b] = trecho(), noPeriodo = dados.meses.slice(a, b + 1);
  return { noPeriodo, com: noPeriodo.filter((m) => saldoDoMes(m) !== null),
    abas: escolha("O que mostrar", Object.entries(ABAS), parte, "parte", (v) => { parte = v; }),
    tempo: dados.meses.length > 12 && tempo(aoArrastar) };
}

/** O histórico inteiro numa linha que segue o saldo, com o período pintado embaixo dela. */
function tempo(aoArrastar) {
  const agora = trecho(), tamanho = agora[1] - agora[0] + 1, curto = (m, ano = m.slice(0, 4)) => `${nomeDoMes(m).slice(0, 3)} ${ano}`;
  const texto = ([a, b]) => `${curto(dados.meses[a])} a ${curto(dados.meses[b])}`, rotulo = h("b", { "aria-live": "polite" }, texto(agora));
  const seta = (nome, desenho, passo, pode) => h("button", { class: "icon", "aria-label": nome, "data-foco": `tempo-${desenho}`, disabled: !pode, onclick: () => { verTrecho(andar(agora, passo)); redesenhar(); } }, icone(desenho));
  const andar = ([a, b], d) => { const k = Math.min(Math.max(d, -a), fim() - b); return [a + k, b + k]; };
  const atalhos = [["12", "12 meses", 12], ["24", "24 meses", 24], ["60", "5 anos", 60]].filter(([,, n]) => n < dados.meses.length).map(([v, nome, n]) => [v, nome, ultimos(n)]);
  atalhos.push(["tudo", "Tudo", [0, fim()]]);
  return h("div", { class: "tempo" },
    h("div", { class: "fio" }, seta("Período anterior", "antes", -tamanho, agora[0] > 0),
      curva({ totais: dados.meses.map(saldoDoMes), correntes: parte === "investimento" ? null : dados.meses.map((m) => daParte("corrente", m)), trecho: agora, andar, nome: (i) => porExtenso(dados.meses[i]),
        arrastando: (x) => { verTrecho(x); rotulo.textContent = texto(x); aoArrastar?.(); }, pronto: (x) => { verTrecho(x); redesenhar(); } }),
      seta("Período seguinte", "depois", tamanho, agora[1] < fim())),
    h("p", {}, h("span", {}, curto(dados.meses[0], dados.meses[0].slice(2, 4))), rotulo, h("span", {}, curto(dados.meses.at(-1), dados.meses.at(-1).slice(2, 4)))),
    escolha("Período", atalhos, atalhos.find(([,, x]) => igual(x, agora))?.[0], "periodo", (v) => verTrecho(atalhos.find(([k]) => k === v)[2])));
}

/** O que cada coluna mostra: um mês ou, em período longo, o último mês com saldo de cada ano. */
function lugaresDo({ noPeriodo, com }) {
  if (noPeriodo.length <= MUITOS) return noPeriodo.map((x) => [nomeCurto(x).slice(0, noPeriodo.length > 12 ? 1 : 3), tituloDe(x), com.includes(x) && x]);
  return [...new Set(noPeriodo.map((x) => x.slice(0, 4)))].map((a) => {
    const x = com.filter((c) => c.startsWith(a)).at(-1);
    return [a.slice(2), x ? `${a}, ${nomeDoMes(x)}` : a, x];
  });
}
/** O mês aberto, se ele tem coluna; senão, o último que tem. */
const mesAberto = (lugares, { noPeriodo }) => { const x = lugares.map((l) => l[2]).filter(Boolean); return x.includes(aberto) ? aberto : x.at(-1) ?? noPeriodo.at(-1); };

function alto(p) {
  const lugares = lugaresDo(p);
  return p.com.length ? colunas(mesAberto(lugares, p), lugares) : [h("p", { class: "apoio nota" }, "Sem saldo neste período."), todas()];
}

function ver() {
  const grafico = h("div", {}), p = periodo(() => grafico.replaceChildren(...h("div", {}, alto(periodo())).childNodes)); // arrastando, só o gráfico acompanha; o resto muda ao soltar
  const { com, abas } = p, m = mesAberto(lugaresDo(p), p), novo = somarMes(dados.meses.at(-1), 1);
  grafico.append(...h("div", {}, alto(p)).childNodes);
  const resto = [com.length > 0 && numeros(com), principal(`Informar saldo de ${nomeDoMes(novo)}`, "informar", () => abrirMes(novo)),
    h("div", { class: "acoes" }, botao("Ver a tabela", "tabela", () => { pagina = 0; ir("tabela"); }), botao("Enviar outra planilha", "outra-planilha", () => ir("enviar")), ehDono() && botao("Apagar o histórico", "apagar", janelaApagar))];
  return [
    faixa("Contas", maiuscula(porExtenso(m)), h("div", { class: "options" },
      !pequena.matches && h("button", { "data-foco": "meses", onclick: () => { banco = ""; ir("meses"); } }, "Mês a mês"),
      h("button", { "data-foco": "rendimento", onclick: () => { location.hash = "rendimento"; } }, "Rendimento"),
      h("button", { "data-foco": "cadastradas", onclick: () => ir("cadastradas") }, "Contas cadastradas"))),
    h("div", { class: "cols lado historico" },
      h("section", {}, abas, grafico, p.tempo, !pequena.matches && resto),
      h("section", {}, contasDoMes(m), foraDoHistorico(acoesDaLista), pequena.matches && resto)),
  ];
}

/** Cada mês numa linha, com conta corrente, investimentos e total. No celular as colunas não cabem. */
function meses() {
  if (pequena.matches) { passo = "ver"; return ver(); }
  const { noPeriodo, abas, tempo: curvaDoTempo } = periodo();
  return [faixa("Mês a mês", null, volta("Voltar", "ver")), h("div", { class: "largo historico" }, abas, curvaDoTempo,
    parte === "tudo" && h("div", { class: "lc titulos nota", "aria-hidden": "true" }, ["Em R$", "Conta corrente", "Investimentos", "Total"].map((t, i) => h("span", { class: i && "n" }, t))),
    h("ul", { class: "linhas" }, noPeriodo.toReversed().map(umMes)))];
}

function numeros(com) {
  const v = com.map(saldoDoMes), maior = com[v.indexOf(Math.max(...v))], menor = com[v.indexOf(Math.min(...v))];
  return h("dl", { class: "stats nota" }, linha("Média na abertura do mês", brl(Math.round(v.reduce((a, b) => a + b, 0) / v.length))),
    linha("Maior saldo", brl(saldoDoMes(maior)), porExtenso(maior)), linha("Menor saldo", brl(saldoDoMes(menor)), porExtenso(menor)));
}

// ---------- os meses no alto ----------

const todas = () => banco && h("button", { class: "link", "data-foco": "todas", onclick: () => { banco = ""; redesenhar(); } }, "Ver todas as contas");

function colunas(m, lugares) {
  const agora = Object.fromEntries(lugares.filter((l) => l[2]).map((l) => [l[2], agoraNo(l[2])])), teto = Math.max(1, ...lugares.map((l) => l[2] && Math.max(saldoDoMes(l[2]), agora[l[2]]?.saldo ?? 0) || 0)), porAno = trecho()[1] - trecho()[0] >= MUITOS, pula = Math.ceil(lugares.length / 12);
  const altura = (c) => ({ "--h": Math.max(0, c) / teto }), mudou = mudanca(m), { texto } = origem(m), ja = agora[m], algum = Object.values(agora).find(Boolean);
  return [
    h("div", { class: "mes-aberto" }, grande(saldoDoMes(m)),
      h("p", { class: "apoio" }, banco && [naTela(banco), ". "], `Abertura de ${porExtenso(m)}${texto === "Da planilha" ? "" : `. ${texto}`}`),
      mudou !== null && h("p", { class: "apoio" }, mudou ? `${mudou > 0 ? "▲" : "▼"} ${num(Math.abs(mudou))} desde o mês anterior` : "Sem mudança desde o mês anterior"),
      ja && h("p", { class: "agora-m" }, h("b", {}, `Agora: ${brl(ja.saldo)}`), h("span", {}, `${ja.mudou > 0 ? "▲" : "▼"} ${num(Math.abs(ja.mudou))} desde a abertura`)),
      ja && ja.fora !== 0 && h("p", { class: "apoio" }, `Inclui ${brl(ja.fora)} de contas que não estão no histórico.`), todas()),
    h("div", { class: `pes${lugares.length > 12 ? " muitas" : ""}`, role: "group", "aria-label": porAno ? "Último saldo de cada ano" : "Saldo na abertura de cada mês" }, lugares.map(([letra, nome, x], i) => [(lugares.length - 1 - i) % pula ? "\u00a0" : letra, nome, x]).map(([letra, nome, x]) => x
      ? h("button", { class: origem(x).estimado && "vago", "data-foco": `mes-${x}`, "aria-pressed": String(x === m), "aria-label": `${nome}: ${brl(saldoDoMes(x))}${origem(x).estimado ? ", estimado" : ""}${agora[x] ? `, agora ${brl(agora[x].saldo)}` : ""}`, onclick: () => { aberto = x; redesenhar(); } },
        agora[x] && h("i", { class: `dif ${agora[x].mudou > 0 ? "sobe" : "desce"}`, vars: altura(Math.abs(agora[x].mudou)) }),
        partesDaAba().toReversed().map((p) => [p, agora[x]?.cheio[p] ?? daParte(p, x)]).map(([p, v]) => v > 0 && h("i", { class: p, vars: altura(v) })), h("small", {}, letra))
      : h("span", {}, h("small", {}, letra)))),
    algum && h("p", { class: "chave-m" }, h("i", {}), algum.mudou > 0 ? "Entrou desde a abertura" : "Saiu desde a abertura"),
    parte === "tudo" && h("div", { class: "par divisao" }, DUAS.map((p) => h("div", {}, h("span", {}, h("i", { class: p }), PARTES[p]), h("b", {}, num(daParte(p, m)))))),
  ];
}

// ---------- as contas do mês escolhido ----------

function contasDoMes(m) {
  carregarBancos(redesenhar);
  const duas = parte === "tudo", lista = bancosDaAba().filter((b) => doBanco(b, m)).sort((a, b) => doBanco(b, m) - doBanco(a, m));
  // conta do app sem saldo em nenhuma das partes: fica à mão para editar
  const semSaldo = [...new Set(contasAtivas().map((c) => c.banco))].filter((b) => b && ativaNo(b, m) && !DUAS.some((p) => saldoDe(b, p, m)));
  const deHoje = m === dados.meses.filter((x) => x <= estado.hoje.slice(0, 7)).at(-1);
  const celulas = (valores, classe = "") => [duas && valores.map((v) => h("span", { class: "n pc" }, num(v))), h("span", { class: `n tot ${classe}` }, num(somar(valores)))];
  const uma = (b) => {
    const c = contaDe(b), ficha = { ...fichaNaTela(b), nome: apelido(b), semBanco: c?.tipo === "carteira" }, valores = partesDaAba().map((p) => saldoDe(b, p, m));
    const deAgora = somar(partesDaAba().map((p) => contaDe(b, p)?.saldo ?? saldoDe(b, p, m))) ?? 0, agora = deHoje && c && deAgora !== (somar(valores) ?? 0);
    return h("div", { class: `mc${duas ? "" : " um"}` }, logo(bancoDe(ficha), ficha.nome, dados.imagens),
      h("button", { class: "quem", "data-foco": `so-${encodeURIComponent(b)}`, "aria-label": apelido(b), "aria-pressed": String(banco === b), onclick: () => { banco = banco === b ? "" : b; redesenhar(); } }, h("b", {}, nomeSemDono(fichaNaTela(b))),
        h("small", {}, h("span", {}, abaixoDoNome(ficha)), duas && partesDaAba().filter((p) => saldoDe(b, p, m)).map((p) => h("span", { class: "cel" }, `${PARTES[p]} ${num(saldoDe(b, p, m))}`)),
          agora && h("span", {}, `Agora: ${brl(deAgora)}`), !ativaNo(b, m) && h("span", {}, "Inativa"))),
      h("span", { class: "dono-m" }, seloDaConta(fichaNaTela(b))), celulas(valores), h("button", { class: "link", "data-foco": `editar-${encodeURIComponent(b)}`, "aria-label": `Editar: ${apelido(b)}`, onclick: () => janelaFicha(itemDe(b), acoesDaFicha()) }, "Editar"));
  };
  return [
    h("header", {}, h("h3", {}, `Contas em ${porExtenso(m)}`)),
    duas && h("div", { class: "mct titulos pc", "aria-hidden": "true" }, ["", "Conta", "Titular", "Conta corrente", "Investimentos", "Total", ""].map((t, i) => h("span", { class: i > 2 && "n" }, t))),
    lista.length ? [lista.map(uma), h("div", { class: `mct soma${duas ? "" : " um"}` }, h("span", { class: "ate-dono" }, "Total"), celulas(partesDaAba().map((p) => somar(lista.map((b) => saldoDe(b, p, m))) ?? 0)), h("span"))]
      : vazio(temRegistro(m) ? "Nenhuma conta com saldo neste mês." : "Mês sem registro."),
    acaoDoMes(m),
    semSaldo.length > 0 && [h("header", {}, h("h3", {}, "Sem saldo neste mês")), semSaldo.map(uma)],
  ];
}

// ---------- contas cadastradas ----------

/** O último mês que já chegou: é dele o saldo das partes que ainda não são conta do app. */
const mesDeAgora = () => dados.meses.filter((x) => x <= estado.hoje.slice(0, 7)).at(-1);
const daConta = (c, x) => ({ ...c, nome: c.titulo, conta: c, semBanco: c.tipo === "carteira", tem: tiposDoApp(c), ...x });
function itemDe(b) {
  const com = dados.meses.filter((m) => DUAS.some((p) => saldoDe(b, p, m))), c = contaDe(b), m = mesDeAgora();
  const tem = emOrdem([...(c ? tiposDoApp(c) : []), ...DUAS.filter((p) => !contaDe(b, p) && m && saldoDe(b, p, m)).map((p) => ({ tipo: p, saldo: saldoDe(b, p, m), banco: b, parte: p }))]);
  const x = { banco: b, inicio: `${com[0] ?? dados.meses[0]}-01`, ultimo: com.at(-1), mesesSemSaldo: dados.meses.length - 1 - dados.meses.indexOf(com.at(-1)),
    tem, saldo: somar(tem.map((t) => t.saldo)) };
  if (c && c.data_inicial < x.inicio) x.inicio = c.data_inicial;
  return c ? daConta(c, x) : { ...fichaDe(b), ...x };
}
function todasAsContas() {
  const bancos = todosOsBancos(), vistos = new Set(contasAtivas().filter((c) => bancos.includes(c.banco)).map((c) => c.grupo));
  const outras = contasAtivas().filter((c) => !vistos.has(c.grupo) && vistos.add(c.grupo));
  return [...bancos.map(itemDe), ...outras.map((c) => { const tem = tiposDoApp(c);
    return daConta(c, { banco: null, tem, saldo: somar(tem.map((t) => t.saldo)), inicio: tem.map((t) => t.conta.data_inicial).sort()[0] }); })];
}
/** `titulares`: quem tem conta. `pessoas`: também quem foi incluído em Titulares e ainda não tem. */
function acoesDaFicha(itens = todasAsContas()) {
  const titulares = [...new Set(itens.map(quemE).filter(Boolean))].sort((a, b) => a.localeCompare(b)), pessoas = [...new Set([...titulares, ...dados.pessoas])], marcas = marcasDe(pessoas, { ...marcasDoApp(), ...dados.marcas });
  return { titulares, pessoas, marcas, imagens: dados.imagens, sugeridas: Object.fromEntries(pessoas.filter((t) => !dados.marcas[t]).map((t) => [t, marcas[t]])),
    voltar: () => ir("ver"), verPessoas: () => ir("titulares"), incluir: () => janelaIncluirConta(acoesDaFicha()), transferir: (i, tipo) => janelaTransferir(i, receber, tipo), detalhes: (c) => janelaDetalhes(c, receber), receber };
}
/** As listas que mostram uma conta do app por vez abrem a mesma ficha. Sem histórico, os marcadores ainda não foram lidos. */
const comDados = (fazer) => async (c) => {
  try { if (!dados || dono !== estado.usuario.id) { receber(await api("GET", "historico")); dono = estado.usuario.id; } } catch (e) { return avisar(e.message); }
  const itens = todasAsContas(), i = c && itens.find((x) => x.tem.some((t) => t.conta?.id === c.id));
  fazer(acoesDaFicha(itens), i, c);
};
const acoesDaLista = { verPessoas: comDados(() => ir("titulares")), incluir: comDados((a) => a.incluir()), editar: comDados((a, i) => janelaFicha(i, a)), transferir: comDados((a, i, c) => a.transferir(i, c.tipo)) };
function pessoasDaCasa() {
  const itens = todasAsContas();
  return listaDeTitulares(itens, { ...acoesDaFicha(itens), verContas: () => ir("cadastradas") });
}
function cadastradas() {
  const itens = todasAsContas();
  return cadastro(itens, acoesDaFicha(itens));
}

// ---------- mês a mês, em linhas ----------

function umMes(m) {
  const titulo = tituloDe(m), saldo = saldoDoMes(m);
  if (saldo === null) {
    return h("li", {}, h("div", { class: "linha" }, h("b", {}, titulo), h("small", {}, temRegistro(m) ? "Sem registro deste banco" : "Mês sem registro")),
      !temRegistro(m) && h("button", { class: "link", "data-foco": `preencher-${m}`, "aria-label": `Preencher ${porExtenso(m)}`, onclick: () => abrirMes(m) }, "Preencher"));
  }
  const abre = { "data-foco": `linha-${m}`, "aria-expanded": String(m === aberto), onclick: () => { aberto = m === aberto ? null : m; redesenhar(); } };
  const lista = banco ? [] : bancosDaAba().filter((b) => doBanco(b, m)).sort((a, b) => doBanco(b, m) - doBanco(a, m)), mudou = mudanca(m), mais = (c) => (c > 0 && !valoresEscondidos() ? "+" : "") + num(c);
  if (parte !== "tudo") {
    return h("li", { class: "abre" }, h("button", { class: "linha", ...abre }, h("b", {}, titulo), h("span", { class: "valor" }, brl(saldo)), h("small", {}, origem(m).texto)),
      m === aberto && h("div", { class: "compras" }, h("dl", { class: "stats" }, lista.map((b) => linha(naTela(b), brl(doBanco(b, m)))), mudou !== null && linha("Desde o mês anterior", mais(mudou))), acaoDoMes(m)));
  }
  const total = (x) => DUAS.map((p) => somar(escolhidos().map((b) => saldoDe(b, p, x))) ?? 0);
  const celulas = (c, escreve = num) => [...c, somar(c)].map((x) => h("span", { class: "n" }, escreve(x)));
  const t = total(m);
  return h("li", { class: "abre" },
    h("button", { class: "lc fecho", "aria-label": `${titulo}, ${origem(m).texto}. Conta corrente ${brl(t[0])}, investimentos ${brl(t[1])}, total ${brl(saldo)}`, ...abre }, h("span", {}, h("b", {}, titulo), h("small", {}, origem(m).texto)), celulas(t)),
    m === aberto && h("div", { class: "abertos" }, lista.map((b) => h("div", { class: "lc" }, h("span", {}, naTela(b)), celulas(DUAS.map((p) => saldoDe(b, p, m) || null)))),
      mudou !== null && h("div", { class: "lc muda" }, h("span", {}, "Desde o mês anterior"), celulas(t.map((c, i) => c - total(somarMes(m, -1))[i]), mais)), acaoDoMes(m)));
}
