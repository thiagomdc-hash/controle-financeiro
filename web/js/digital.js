// Digital para entrar: ligar em Ajustes e a tela que tranca o app. Quem tranca de verdade é o servidor. Regras em docs/plano-digital.md.
import { carregar, estado, mudar } from "./estado.js";
import { campo } from "./janelas.js";
import { $, api, avisar, ddmm, h, icone } from "./util.js";

const TEMPOS = [[0, "Sempre que eu abrir"], [2, "Depois de 2 minutos fora"], [10, "Depois de 10 minutos fora"]];
const NAO_CONFIRMOU = "A digital não foi confirmada.";
const noCelular = () => Boolean(window.PublicKeyCredential) && matchMedia("(pointer: coarse)").matches;
const paraTexto = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const paraBytes = (t) => Uint8Array.from(atob(t.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
/** A pessoa cancelou, o dedo era outro ou o aparelho desistiu: para quem usa, é a mesma coisa. */
const noAparelho = (pedido) => pedido.catch(() => { throw new Error(NAO_CONFIRMOU); });

/** Abre a janela do celular e manda a resposta ao servidor. Se a digital foi desligada por outro aparelho, não há o que pedir. */
async function confirmar() {
  const { desafio, credencial } = await api("POST", "digital/desafio");
  if (!credencial) return;
  const { rawId, response: r } = await noAparelho(navigator.credentials.get({ publicKey: {
    challenge: paraBytes(desafio), allowCredentials: [{ type: "public-key", id: paraBytes(credencial), transports: ["internal"] }], userVerification: "required", timeout: 60000 } }));
  await api("POST", "digital/abrir", { credencial: paraTexto(rawId), dados: paraTexto(r.authenticatorData), cliente: paraTexto(r.clientDataJSON), assinatura: paraTexto(r.signature) });
}

async function ligar() {
  if (!await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable()) throw new Error("Ative antes a digital, o rosto ou a senha de bloqueio nas configurações do celular.");
  const { desafio, codigo, nome, email } = await api("POST", "digital/desafio"), texto = new TextEncoder();
  const { rawId, response: r } = await noAparelho(navigator.credentials.create({ publicKey: {
    challenge: paraBytes(desafio), rp: { name: "FinUP" }, user: { id: texto.encode(`finup-${codigo}`), name: email, displayName: nome }, pubKeyCredParams: [-7, -257].map((alg) => ({ type: "public-key", alg })),
    authenticatorSelection: { authenticatorAttachment: "platform", userVerification: "required", residentKey: "discouraged" }, attestation: "none", timeout: 60000 } }));
  await api("POST", "digital", { credencial: paraTexto(rawId), chave: paraTexto(r.getPublicKey()), algoritmo: r.getPublicKeyAlgorithm(), dados: paraTexto(r.getAuthenticatorData()), cliente: paraTexto(r.clientDataJSON) });
}

// ---------- a tela trancada ----------

let tranca = null, pedindo = false, aoAbrir = () => {};
export const aoDestrancar = (f) => { aoAbrir = f; };

/** Cobre tudo, inclusive uma janela aberta. O que a pessoa digitava continua lá quando ela volta. */
export function trancar() {
  if (tranca) return void tentar();
  $("#aviso").hidden = true;
  tranca = h("dialog", { class: "tranca", "aria-label": "Confirme que é você", oncancel: (e) => e.preventDefault() });
  tranca.addEventListener("close", () => tranca?.showModal()); // o navegador fecha no segundo Esc
  document.body.append(tranca);
  mostrar();
  tranca.showModal();
  tentar();
}
function destrancar() {
  const t = tranca;
  tranca = null;
  if (t?.contains($("#aviso"))) document.body.append($("#aviso"));
  t?.remove();
}
function mostrar(erro, { semRede, ajuda } = {}) {
  const textos = semRede ? [h("p", {}, "Sem conexão. Você pode incluir lançamentos: eles sobem quando a internet voltar. Os saldos só aparecem com internet, depois da digital."),
    // recomeça sem os saldos que estavam na memória
    h("button", { class: "btn primary", onclick: () => location.reload() }, "Incluir lançamento"), h("button", { class: "link", onclick: tentar }, "Tentar de novo")]
    : [h("p", {}, "Confirme que é você para abrir."), erro && h("p", { class: "erro", role: "alert" }, erro), h("button", { class: "btn primary", onclick: tentar }, icone("digital"), "Usar a digital"),
      ajuda ? h("p", {}, "Entre com o seu Google em outro aparelho e desligue a digital deste celular: fica em Ajustes, no computador ou no outro celular.")
        : h("button", { class: "link", onclick: () => mostrar("", { ajuda: true }) }, "Não consigo usar a digital")];
  tranca.replaceChildren(h("div", { class: "entrada" }, h("img", { src: "/icones/simbolo.svg", alt: "", width: 96, height: 96 }), h("h2", {}, "FinUP"), textos.filter(Boolean)));
}
async function tentar() {
  if (pedindo || !tranca || document.hidden) return;
  pedindo = true;
  try {
    await confirmar();
    destrancar();
  } catch (e) {
    if (e.status === 401) destrancar(); // a entrada com o Google venceu
    else if (tranca) mostrar(e.message, { semRede: e.name === "SemRede" || !navigator.onLine });
  }
  pedindo = false;
  if (!tranca) await aoAbrir();
}

// ---------- sair e voltar ----------

let saiuEm = 0, recarregando = false;
/** Atualizar o app não é sair dele. Trancado ou em segundo plano, não vale: recarregar não pode pular a digital. */
export function aoRecarregar() {
  if (!estado.digital?.ligada || tranca || document.hidden) return;
  try { sessionStorage.setItem("recarregou", Date.now()); recarregando = true; } catch { /* sem armazenamento, pede a digital */ }
}
/** Esconde a tela, para os valores não ficarem na lista de apps abertos, e avisa o servidor. */
export function aoSair() {
  if (!estado.digital?.ligada) return;
  saiuEm = Date.now();
  document.documentElement.classList.add("fora-do-app");
  if (recarregando && !estado.digital.espera) return; // se era para fechar, a próxima abertura tranca sozinha
  fetch("/api/digital/saiu", { method: "POST", keepalive: true }).catch(() => {});
}
export function aoVoltar() {
  if (tranca || (estado.digital?.ligada && saiuEm && Date.now() - saiuEm >= estado.digital.espera * 60000)) trancar();
  saiuEm = 0;
  recarregando = false;
  document.documentElement.classList.remove("fora-do-app");
}
/** Com o app aberto e parado, o tempo de espera não corre. */
export const darSinal = () => estado.digital?.ligada && !tranca && !estado.semRede && api("GET", "digital").catch(() => {});

// ---------- em Ajustes ----------

const fazer = (acao, texto) => async (e) => {
  const b = e.currentTarget;
  b.disabled = true;
  try { await acao(); await carregar(); avisar(texto); } catch (x) { avisar(x.message); b.disabled = false; }
};
export function digitalEmAjustes() {
  const d = estado.digital, aqui = noCelular();
  if (!d || (!aqui && !d.aparelhos.length)) return null;
  const quando = h("select", { "data-foco": "espera", onchange: () => mudar(() => api("PUT", "digital", { espera: Number(quando.value) }), "Mudança salva") }, TEMPOS.map(([v, t]) => h("option", { value: v }, t)));
  quando.value = d.espera ?? 2;
  return [h("header", {}, h("h3", {}, "Digital para entrar")),
    h("p", { class: "apoio" }, d.ligada ? "O FinUP pede a digital ou o rosto ao abrir neste celular." : aqui ? "Peça a digital ou o rosto para abrir o FinUP neste celular. A digital não sai do aparelho." : "Ligada no celular. Se ela parar de funcionar lá, desligue por aqui."),
    d.aparelhos.map((a) => { const nome = a.este ? "Este celular" : aqui ? "Outro celular" : "Celular"; return h("div", { class: "este" }, icone("digital"), h("span", {}, h("b", {}, nome), h("small", {}, `Ligada em ${ddmm(a.desde)}/${a.desde.slice(0, 4)}`)),
      h("button", { class: "link", "aria-label": `Desligar: ${nome.toLowerCase()}`, "data-foco": `digital-${a.id}`, onclick: fazer(async () => { if (a.este) await confirmar(); await api("DELETE", `digital/${a.id}`); }, `Digital desligada ${a.este ? "neste" : "no outro"} celular`) }, "Desligar")); }),
    d.ligada ? campo("Pedir de novo", quando) : aqui && h("button", { class: "link", "data-foco": "ligar-digital", onclick: fazer(ligar, "Digital ligada neste celular") }, "Ligar neste celular")];
}
