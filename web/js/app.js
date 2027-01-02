// Ponto de partida: cabeçalho, troca de tela e avisos do navegador.
import { aoDestrancar, aoRecarregar, aoSair, aoVoltar, darSinal, trancar } from "./digital.js";
import { aoMudar, carregar, estado, meusPendentes, podeMudar, sincronizar } from "./estado.js";
import { devolverFoco, janelaLancamento } from "./janelas.js";
import { investimentos } from "./investimentos.js";
import { doHistorico, repetidas } from "./aberturas.js";
import { abrirNoComeco, contas, historico } from "./historico.js";
import { cartoes } from "./cartoes.js";
import { indicadores } from "./indicadores.js";
import { rendimento } from "./rendimento.js";
import * as telas from "./telas.js";
import { $, avisar, diasNoMes, esconderValores, h, hojeAqui, icone, nomeDoMes, plural, valoresEscondidos, versao } from "./util.js";

const MENU = [["hoje", "Hoje"], ["lancamentos", "Lançamentos"], ["contas", "Contas"], ["planos", "Planos"], ["relatorios", "Relatórios"], ["indicadores", "Indicadores"]];
const TITULOS = Object.fromEntries([...MENU, ["ajustes", "Ajustes"], ["investimentos", "Investimentos"], ["historico", "Contas"], ["do-historico", "Contas"], ["repetidas", "Contas"], ["rendimento", "Contas"], ["cartoes", "Lançamentos"]]);
const TELAS = { ...telas, contas, historico, "do-historico": doHistorico, repetidas, rendimento, indicadores, investimentos, cartoes };
const NOME = document.title;
const atual = () => (Object.hasOwn(TITULOS, location.hash.slice(1)) ? location.hash.slice(1) : "hoje");

/** Traz os dados e, se houver, a versão nova do app. Recarregar sozinho não basta: as telas ficam guardadas no aparelho. */
let atualizando = false;
async function atualizar() {
  atualizando = true;
  desenhar();
  await acordar();
  if (!estado.semRede) {
    try {
      const r = await navigator.serviceWorker?.getRegistration();
      await r?.update();
      const nova = r?.installing || r?.waiting;
      if (nova) await new Promise((pronto) => {
        nova.addEventListener("statechange", () => ["activated", "redundant"].includes(nova.state) && pronto());
        setTimeout(pronto, 10000);
      });
    } catch { /* sem a versão nova, os dados novos já valem */ }
    try { sessionStorage.setItem("atualizou", "1"); } catch { /* só não aparece o aviso */ }
    location.reload();
    return;
  }
  atualizando = false;
  desenhar();
  avisar("Sem conexão. Tente de novo quando a internet voltar.");
}

function cabecalho(qual) {
  return h("header", { class: "top" },
    h("img", { class: "marca", src: "/icones/marca.svg", alt: "", width: 40, height: 40 }),
    h("h1", { tabindex: "-1" }, TITULOS[qual]),
    h("nav", { class: "nav", "aria-label": "Telas" }, MENU.map(([id, nome]) => h("a", { href: `#${id}`, onclick: id === "contas" && abrirNoComeco, "data-foco": `menu-${id}`, "aria-current": (qual === id || (["historico", "do-historico", "repetidas", "rendimento"].includes(qual) && id === "contas") || (qual === "cartoes" && id === "lancamentos")) && "page" }, icone(id), nome))),
    h("button", { class: "icon", "data-foco": "atualizar", "aria-label": "Atualizar a página", "aria-busy": String(atualizando), disabled: atualizando, onclick: atualizar }, icone("atualizar")),
    h("button", { class: "icon", "data-foco": "olho", "aria-label": "Esconder os valores", "aria-pressed": String(valoresEscondidos()),
      onclick: () => { esconderValores(!valoresEscondidos()); desenhar(); } }, icone(valoresEscondidos() ? "olhoFechado" : "olho")),
    h("a", { class: "icon", href: "#ajustes", "data-foco": "ajustes", "aria-label": "Ajustes", "aria-current": ["ajustes", "investimentos"].includes(qual) && "page" }, icone("ajustes")),
    !(["investimentos", "historico", "do-historico", "repetidas", "rendimento"].includes(qual) || (qual === "contas" && estado.abertura?.patrimonio)) && h("button", { class: "btn primary", "data-foco": "novo", "aria-label": "Incluir lançamento", onclick: () => janelaLancamento() },
      h("span", { class: "texto" }, "+ Lançamento"), h("span", { class: "plus" }, "+")));
}

function linhaDoMes() {
  const mes = estado.hoje.slice(0, 7), dia = Number(estado.hoje.slice(8)), total = diasNoMes(mes), faltam = total - dia;
  return [
    h("p", { class: "progress-text" }, h("span", {}, dia === 1 ? "O mês começa hoje" : plural(dia - 1, "dia passou", "dias passaram")),
      h("span", {}, h("strong", {}, faltam ? `${faltam === 1 ? "Falta" : "Faltam"} ${plural(faltam, "dia", "dias")}` : "Último dia"), faltam > 0 && `até ${total} de ${nomeDoMes(mes)}`)),
    h("div", { class: "progress", vars: { "--p": Math.max(3, ((dia - 0.5) / total) * 100) } }, [7, 14, 21, 28].filter((d) => d < total).map((d) => {
      const s = h("s", {}); s.style.left = `${(d / total) * 100}%`; return s;
    }), h("i"), h("b")),
  ];
}

const ERROS = { "nao-permitido": "Este e-mail não tem acesso ao app. Entre com outro ou peça para incluir este.", "tente-de-novo": "O login não foi concluído. Tente de novo." };
function entrada() {
  const erro = ERROS[new URLSearchParams(location.search).get("erro")], n = estado.pendentes.length;
  if (estado.situacao === "sem-nada") return h("main", { class: "entrada" }, h("img", { src: "/icones/simbolo.svg", alt: "", width: 96, height: 96 }), h("h1", {}, NOME), h("p", {}, "Sem conexão. Na primeira vez, é preciso ter internet para entrar."), h("button", { class: "btn primary", onclick: carregar }, "Tentar de novo"));
  return h("main", { class: "entrada" }, h("img", { src: "/icones/simbolo.svg", alt: "", width: 96, height: 96 }), h("h1", {}, NOME), h("p", {}, "Entre com sua conta Google"),
    erro && h("p", { class: "erro", role: "alert" }, erro),
    n > 0 && h("p", {}, `${plural(n, "lançamento guardado", "lançamentos guardados")} neste aparelho. O envio acontece quando quem lançou entrar.`),
    h("a", { class: "btn google", href: "/entrar" }, h("img", { src: "/icones/google.svg", alt: "", width: 20, height: 20 }), "Fazer login com o Google"), versao());
}

// O topo fica parado ao rolar. A faixa de cada tela para logo abaixo dele, por isso a altura precisa ser medida.
const medidor = new ResizeObserver(([e]) => document.documentElement.style.setProperty("--topo", `${e.target.offsetHeight}px`));

let desenhada = null;
function desenhar() {
  const app = $("#app"), foco = document.activeElement?.dataset?.foco, qual = atual();
  if (estado.situacao === "abrindo") return;
  if (estado.situacao !== "pronto") { $("dialog[open]")?.close(); app.replaceChildren(entrada()); return; }
  if (location.search) history.replaceState(null, "", "/" + location.hash);
  document.title = `${TITULOS[qual]} - ${NOME}`;
  document.documentElement.classList.toggle("so-ver", !podeMudar());
  const topo = h("div", { class: "topo" }, cabecalho(qual), linhaDoMes());
  app.replaceChildren(topo, h("main", { class: "panel" }, TELAS[qual]()), h("div", { class: "fade" }));
  medidor.disconnect(); medidor.observe(topo);
  if (desenhada && desenhada !== qual) { scrollTo(0, 0); $("h1").focus({ preventScroll: true }); }
  else if (foco) $(`[data-foco="${CSS.escape(foco)}"]`)?.focus({ preventScroll: true });
  desenhada = qual;
  devolverFoco();
}

aoMudar(desenhar);
addEventListener("hashchange", desenhar);
addEventListener("redesenhar", desenhar);
const acordar = async () => { await carregar(); await sincronizar(); };
addEventListener("online", acordar);
addEventListener("offline", () => { estado.semRede = true; desenhar(); });
aoDestrancar(acordar);
addEventListener("trancar", trancar);
addEventListener("pagehide", aoRecarregar); // vem antes do aviso de que a tela sumiu
document.addEventListener("visibilitychange", () => { if (document.hidden) return aoSair(); aoVoltar(); acordar(); });
setInterval(() => {
  if (!document.hidden) darSinal();
  if (!document.hidden && (estado.semRede || meusPendentes().some((p) => !p.erro) || (estado.usuario && estado.hoje !== hojeAqui()))) acordar();
}, 30000);

await acordar();
try { if (sessionStorage.getItem("atualizou")) { sessionStorage.removeItem("atualizou"); avisar("Atualizado"); } } catch { /* sem armazenamento */ }
navigator.storage?.persist?.();
if ("serviceWorker" in navigator) {
  const tinha = Boolean(navigator.serviceWorker.controller);
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (tinha && !atualizando) avisar("Há uma versão nova. Toque em atualizar, no topo."); });
  navigator.serviceWorker.register("/sw.js").catch(() => { /* sem isso o app funciona, só não abre sem rede */ });
}
