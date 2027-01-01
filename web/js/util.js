// Peças usadas por todas as telas.
export const $ = (s, onde = document) => onde.querySelector(s);

/** Cria um elemento. Texto entra sempre como texto, nunca como HTML. */
export function h(tag, props = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "vars") for (const [n, x] of Object.entries(v)) el.style.setProperty(n, x);
    else if (k === "value") el.value = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...filhos.flat(Infinity).filter((f) => f !== null && f !== undefined && f !== false && f !== ""));
  return el;
}

const DESENHOS = {
  hoje: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  lancamentos: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
  contas: '<path d="M3 7h18v12H3zM3 11h18M7 15h3"/>',
  planos: '<path d="M5 21V4M5 5h13l-3 4 3 4H5"/>',
  relatorios: '<path d="M5 20v-6M12 20V4M19 20v-9"/>',
  indicadores: '<path d="m3 17 6-6 4 4 8-9M15 6h6v6"/>',
  ajustes: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  olho: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  olhoFechado: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/><path d="M4 20 20 4"/>',
  atualizar: '<path d="M20 12a8 8 0 1 1-2.6-5.9M20 3.5V8h-4.5"/>',
  antes: '<path d="m15 5-7 7 7 7"/>',
  depois: '<path d="m9 5 7 7-7 7"/>',
};
export function icone(nome) {
  const t = document.createElement("template");
  t.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${DESENHOS[nome]}</svg>`;
  return t.content.firstChild;
}

// ---------- dinheiro: sempre centavos inteiros ----------
let escondido = false;
try { escondido = localStorage.getItem("esconder") === "1"; } catch { /* sem armazenamento */ }
export const valoresEscondidos = () => escondido;
export function esconderValores(v) {
  escondido = v;
  try { localStorage.setItem("esconder", v ? "1" : "0"); } catch { /* vale só até fechar */ }
}
export function partes(c) {
  const a = Math.abs(c);
  return [Math.floor(a / 100).toString().replace(/\B(?=(\d{3})+$)/g, "."), String(a % 100).padStart(2, "0")];
}
export const brl = (c) => (escondido ? "R$\u00a0••••" : `${c < 0 ? "-" : ""}R$\u00a0${partes(c).join(",")}`);
/** O que a pessoa digita vira centavos: 3250 é 32,50. */
export const centavos = (texto) => Number(texto.replace(/\D/g, "").slice(0, 11));

// ---------- datas ----------
export const hojeAqui = () => new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date());
const utc = (iso) => new Date(iso + "T12:00:00Z");
const formato = (iso, o) => new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC", ...o }).format(utc(iso));
export const maiuscula = (t) => t[0].toUpperCase() + t.slice(1);
export const diaLongo = (iso) => maiuscula(formato(iso, { weekday: "long" }).replace("-feira", "") + ", " + formato(iso, { day: "numeric", month: "long" }));
export const ddmm = (iso) => `${iso.slice(8)}/${iso.slice(5, 7)}`;
/** Instante vindo do servidor, no horário de Brasília: "hoje às 18:00" ou "30/12 às 18:00". */
export function diaEHora(instante) {
  const d = new Date(instante), dia = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(d);
  return `${dia === hojeAqui() ? "hoje" : ddmm(dia)} às ${new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo", hour: "2-digit", minute: "2-digit" }).format(d)}`;
}
export const nomeDoMes = (mes) => formato(mes + "-01", { month: "long" });
export const diasNoMes = (mes) => new Date(Date.UTC(+mes.slice(0, 4), +mes.slice(5), 0)).getUTCDate();
export const diasEntre = (a, b) => Math.round((utc(b) - utc(a)) / 864e5);
export function somarMes(mes, n) {
  return new Date(Date.UTC(+mes.slice(0, 4), +mes.slice(5) - 1 + n, 1)).toISOString().slice(0, 7);
}
export const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

// ---------- servidor ----------
export class SemRede extends Error {}
export class ErroApi extends Error {
  constructor(mensagem, status) { super(mensagem); this.status = status; }
}
let usuarioAtual = null;
export const definirUsuario = (id) => { usuarioAtual = id; };

export async function api(metodo, caminho, corpo) {
  let r;
  const arquivo = corpo instanceof Blob; // planilha: vai como está, e com mais tempo para subir
  try {
    r = await fetch("/api/" + caminho, {
      method: metodo, signal: AbortSignal.timeout(arquivo ? 60000 : 10000), cache: "no-store",
      headers: { ...(corpo && { "Content-Type": arquivo ? "application/octet-stream" : "application/json" }), ...(usuarioAtual && { "X-Usuario": usuarioAtual }) },
      body: arquivo ? corpo : corpo && JSON.stringify(corpo),
    });
    if ([502, 503, 504].includes(r.status)) throw new Error();
    if (r.ok) return await r.json();
  } catch {
    throw new SemRede("Sem conexão. Tente de novo quando a internet voltar.");
  }
  const dados = await r.json().catch(() => ({}));
  throw new ErroApi(dados.erro || "Algo deu errado no servidor. Tente de novo em instantes.", r.status);
}

// ---------- aviso passageiro ----------
let relogio;
export function avisar(texto, desfazer) {
  const a = $("#aviso"), b = $("button", a);
  $("span", a).textContent = texto;
  b.hidden = !desfazer;
  b.onclick = () => { a.hidden = true; desfazer(); };
  // Janela aberta fica por cima de tudo; o aviso entra nela para continuar visível
  ($("dialog[open]") || document.body).append(a);
  a.hidden = false;
  clearTimeout(relogio);
  relogio = setTimeout(() => { a.hidden = true; }, desfazer ? 6000 : 2600);
}

/** Versão das telas abertas neste aparelho, que pode ser mais antiga que a do servidor. */
export const versao = () => h("p", { class: "apoio versao" }, `Versão ${$('meta[name="versao"]').content}`);
