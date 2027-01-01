// O calendário no visual do app. Digitar a data continua valendo. No toque, fica o do aparelho.
import { diasNoMes, h, icone, nomeDoMes, somarMes } from "./util.js";

const dois = (n) => String(n).padStart(2, "0");

/** `input`: o campo de data, com `min` e `max` se houver limite. Devolve o que vai para a tela. */
export function comCalendario(input, hoje) {
  if (!matchMedia("(pointer: fine)").matches) return input;
  let mes;
  const cal = h("div", { class: "cal", popover: "auto", role: "dialog", "aria-label": "Calendário" });
  const botao = h("button", { type: "button", class: "abre-cal", "aria-label": "Abrir o calendário" }, icone("calendario"));
  const fora = (iso) => (input.min && iso < input.min) || (input.max && iso > input.max);
  const escolher = (iso) => {
    input.value = iso;
    for (const e of ["input", "change"]) input.dispatchEvent(new Event(e, { bubbles: true }));
    cal.hidePopover();
    input.focus();
  };
  function pintar() {
    const vazios = new Date(`${mes}-01T12:00:00Z`).getUTCDay();
    const seta = (desenho, rotulo, n) => h("button", { type: "button", "aria-label": rotulo, onclick: () => { mes = somarMes(mes, n); pintar(); cal.querySelector(`[aria-label="${rotulo}"]`).focus(); } }, icone(desenho));
    cal.replaceChildren(
      h("header", {}, seta("antes", "Mês anterior", -1), h("b", { "aria-live": "polite" }, `${nomeDoMes(mes)} de ${mes.slice(0, 4)}`), seta("depois", "Próximo mês", 1)),
      h("div", { class: "dias" }, [..."DSTQQSS"].map((d) => h("span", { "aria-hidden": "true" }, d)), Array.from({ length: vazios }, () => h("span")),
        Array.from({ length: diasNoMes(mes) }, (_, k) => {
          const iso = `${mes}-${dois(k + 1)}`;
          return h("button", { type: "button", "data-dia": iso, class: iso === hoje && "agora", disabled: fora(iso), "aria-pressed": String(iso === input.value), "aria-label": `${k + 1} de ${nomeDoMes(mes)}`, onclick: () => escolher(iso) }, k + 1);
        })),
      h("footer", {}, h("button", { type: "button", disabled: fora(hoje), onclick: () => escolher(hoje) }, "Hoje")));
  }
  const fechar = () => cal.hidePopover();
  botao.addEventListener("click", (e) => {
    e.preventDefault();
    if (cal.matches(":popover-open")) return fechar();
    mes = (input.value || hoje).slice(0, 7);
    pintar();
    cal.showPopover();
    const r = input.getBoundingClientRect(), altura = cal.offsetHeight;
    cal.style.left = `${Math.max(8, Math.min(r.right - cal.offsetWidth, innerWidth - cal.offsetWidth - 8))}px`;
    cal.style.top = `${r.bottom + 4 + altura < innerHeight ? r.bottom + 4 : Math.max(8, r.top - altura - 4)}px`;
    (cal.querySelector("[aria-pressed=true]") ?? cal.querySelector("[data-dia]:enabled"))?.focus({ preventScroll: true });
  });
  cal.addEventListener("toggle", (e) => {
    const aberto = e.newState === "open";
    botao.setAttribute("aria-expanded", String(aberto));
    (aberto ? addEventListener : removeEventListener)("scroll", fechar, true);
  });
  cal.addEventListener("keydown", (e) => {
    const passo = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key], dia = document.activeElement?.dataset.dia;
    if (!passo || !dia) return;
    e.preventDefault();
    const novo = new Date(Date.parse(`${dia}T12:00:00Z`) + passo * 864e5).toISOString().slice(0, 10);
    if (fora(novo)) return;
    if (novo.slice(0, 7) !== mes) { mes = novo.slice(0, 7); pintar(); }
    cal.querySelector(`[data-dia="${novo}"]`).focus();
  });
  return h("span", { class: "com-cal" }, input, botao, cal);
}
