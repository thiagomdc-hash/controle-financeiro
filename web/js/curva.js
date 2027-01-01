// A curva do tempo: o histórico inteiro numa linha, e duas pontas que escolhem o período.
import { h } from "./util.js";

const ALTO = 64, FOLGA = 8, MENOR = 2; // em px; o menor período são 3 meses

/** `totais` e `correntes` têm um valor por mês, ou vazio. `arrastando` é chamada a cada mudança; `pronto`, ao soltar. */
export function curva({ totais, correntes, trecho, andar, nome, arrastando, pronto }) {
  const n = totais.length, existem = totais.filter((v) => v !== null), menor = Math.min(0, ...existem), maior = Math.max(menor + 1, ...existem);
  const x = (i) => ((i + 0.5) / n) * 100, y = (v) => FOLGA + ((maior - v) / (maior - menor)) * (ALTO - 2 * FOLGA), zero = y(0);
  let de = trecho;

  // mês sem registro interrompe a linha: vazio não é zero
  const pedacos = (valores, a, b) => {
    const lista = [[]];
    for (let i = a; i <= b; i++) { if (totais[i] === null) lista.push([]); else lista.at(-1).push([x(i), y(valores[i])]); }
    return lista.filter((l) => l.length);
  };
  const linha = (a, b) => pedacos(totais, a, b).map((l) => `M${l[0]}L${l.join("L")}`).join("");
  const area = (valores) => (valores ? pedacos(valores, ...de).map((l) => `M${l[0][0]},${zero}L${l.join("L")}L${l.at(-1)[0]},${zero}Z`).join("") : "");

  const t = document.createElement("template");
  t.innerHTML = `<svg viewBox="0 0 100 ${ALTO}" preserveAspectRatio="none" aria-hidden="true"><path class="sob"/><path class="sob escuro"/><path class="traco passado"/><path class="traco escolhido"/></svg>`;
  const el = h("div", { class: "curva" }, t.content.firstChild), [total, corrente, passado, escolhido] = el.querySelectorAll("path");
  passado.setAttribute("d", linha(0, n - 1));

  const puxada = (qual, [a, b], d) => (qual === "a" ? [Math.min(Math.max(0, a + d), b - MENOR), b] : qual === "b" ? [a, Math.max(Math.min(n - 1, b + d), a + MENOR)] : andar([a, b], d));
  /** As peças ficam no lugar durante o arrasto: trocá-las soltaria o dedo. */
  function pega(peca, qual) {
    let inicio = null;
    peca.addEventListener("pointerdown", (ev) => { if (ev.button) return; inicio = { x: ev.clientX, de }; peca.setPointerCapture(ev.pointerId); });
    peca.addEventListener("pointermove", (ev) => {
      if (!inicio) return;
      const novo = puxada(qual, inicio.de, Math.round(((ev.clientX - inicio.x) / el.clientWidth) * n));
      if (novo[0] !== de[0] || novo[1] !== de[1]) { de = novo; desenhar(); arrastando(de); }
    });
    peca.addEventListener("lostpointercapture", () => { const mudou = inicio && inicio.de !== de; inicio = null; if (mudou) pronto(de); });
    return peca;
  }
  const meio = pega(h("div", { class: "janela-t" }), "meio");
  const pontas = [["a", "Começo"], ["b", "Fim"]].map(([qual, rotulo]) => pega(h("div", { class: `ponta ${qual}`, role: "slider", tabindex: "0", "data-foco": `ponta-${qual}`, "aria-label": rotulo, "aria-valuemin": 0, "aria-valuemax": n - 1,
    onkeydown: (ev) => { const d = { ArrowLeft: -1, ArrowRight: 1 }[ev.key]; if (d) { ev.preventDefault(); pronto(puxada(qual, de, d)); } } }), qual));

  function desenhar() {
    const [a, b] = de, altura = (i) => y(totais[i] ?? 0);
    escolhido.setAttribute("d", linha(a, b));
    total.setAttribute("d", area(totais)); corrente.setAttribute("d", area(correntes));
    meio.style.setProperty("left", `${x(a)}%`); meio.style.setProperty("width", `${x(b) - x(a)}%`);
    pontas.forEach((p, k) => { const i = de[k]; p.style.setProperty("left", `${x(i)}%`); p.style.setProperty("--y", `${altura(i)}px`); p.setAttribute("aria-valuenow", i); p.setAttribute("aria-valuetext", nome(i)); });
  }
  el.append(meio, ...pontas);
  // tocar fora do período leva ele até ali
  el.addEventListener("click", (ev) => {
    if (ev.target.closest(".ponta, .janela-t")) return;
    const c = el.getBoundingClientRect(), i = Math.floor(((ev.clientX - c.left) / c.width) * n);
    pronto(andar(de, i - Math.round((de[0] + de[1]) / 2)));
  });
  desenhar();
  return el;
}
