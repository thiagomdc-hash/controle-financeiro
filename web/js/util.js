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

// As formas vêm do símbolo do FinUP. c1, c2 e c3 são as partes que ganham as cores dele na tela aberta (ver o CSS)
const DESENHOS = {
  hoje: '<circle class="c2" cx="12" cy="12" r="5.6"/><path d="M12 9v3.2l2 1.2M12 1.8v2.2M12 20v2.2M1.8 12H4M20 12h2.2M4.8 4.8l1.5 1.5M17.7 17.7l1.5 1.5M19.2 4.8l-1.5 1.5M6.3 17.7l-1.5 1.5"/>',
  lancamentos: '<path class="c1" d="M3.5 3.5h4v4h-4z"/><path class="c2" d="M3.5 10h4v4h-4z"/><path class="c3" d="M3.5 16.5h4v4h-4z"/><path d="M11.5 5.5h9M11.5 12h9M11.5 18.5h6"/>',
  contas: '<path class="c1" d="M4 11h4v9.5H4z"/><path class="c2" d="M10 11h4v9.5h-4z"/><path class="c3" d="M16 11h4v9.5h-4z"/><path d="M3 8.6 12 3l9 5.6zM3 20.5h18"/>',
  planos: '<path class="c2" d="M6.5 4h12l-3 4 3 4h-12z"/><path d="M6.5 4v16.5M3 20.5h8"/>',
  relatorios: '<path class="c1" d="M4 20.5V15h4v5.5"/><path class="c2" d="M10 20.5V11h4v9.5"/><path class="c3" d="M16 20.5V5h4v15.5"/><path d="M3 20.5h18"/>',
  indicadores: '<path class="c3" stroke="none" d="M3 17l5.5-5.5 3.5 3.5 7.5-7.5v13H3z"/><path d="M3 17l5.5-5.5 3.5 3.5 8.5-8.5M15.5 6.5h5v5M3 20.5h18"/>',
  ajustes: '<path d="M3.5 7.5h9.4M18.1 7.5h2.4M3.5 16.5h2.4M11.1 16.5h9.4"/><circle class="c2" cx="15.5" cy="7.5" r="2.6"/><circle class="c3" cx="8.5" cy="16.5" r="2.6"/>',
  olho: '<path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  olhoFechado: '<path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12z"/><circle class="c2 sempre" cx="12" cy="12" r="3"/><path d="M4 20 20 4"/>',
  atualizar: '<path d="M19 7.1A8.6 8.6 0 0 0 4 15.2M19.3 3.6 19 7.1l-3.5-.3M5 16.9A8.6 8.6 0 0 0 20 8.8M4.7 20.4l.3-3.5 3.5.3"/>',
  calendario: '<path d="M4 6h16v14H4zM4 10.5h16M8 3v5M16 3v5"/>',
  // situação do lançamento
  aberto: '<circle cx="12" cy="12" r="9"/>',
  atrasado: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.4v.1"/>',
  agendado: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.3l3.4 2"/>',
  conferir: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.6a2.5 2.5 0 1 1 3.5 2.3c-.8.4-1.1.9-1.1 1.7M12 16.6v.1"/>',
  pago: '<circle class="cheio" cx="12" cy="12" r="9"/><path class="v-ok" d="m8 12.3 2.8 2.8L16 9.6"/>',
  digital: '<path d="M12 10a2 2 0 0 0-2 2c0 1.02-.1 2.51-.26 4M14 13.12c0 2.38 0 6.38-1 8.88M17.29 21.02c.12-.6.43-2.3.5-3.02M2 12a10 10 0 0 1 18-6M2 16h.01M21.8 16c.2-2 .131-5.354 0-6M5 19.5C5.5 18 6 15 6 12a6 6 0 0 1 .34-2M8.65 22c.21-.66.45-1.32.57-2M9 6.8a6 6 0 0 1 9 5.2v2"/>',
  cartao: '<path d="M3 6h18v12H3zM3 10.2h18M6 14.5h4"/>',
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
export class SemRede extends Error { name = "SemRede"; }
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
  if (r.status === 423) dispatchEvent(new Event("trancar")); // passou do tempo fora do app: pede a digital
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
