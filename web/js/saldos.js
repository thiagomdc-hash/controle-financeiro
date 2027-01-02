// Saldos e contas, no fim de Hoje: o patrimônio dividido, a evolução das aberturas e as contas do dia a dia.
import { bancoDe, carregarBancos, logo, nomeSemDono, seloDaConta } from "./banco.js";
import { abaixoDoNome } from "./cadastro.js";
import { contasAtivas, estado } from "./estado.js";
import { nomeDoTipo } from "./tipos.js";
import { brl, h, nomeDoMes, partes, plural, valoresEscondidos } from "./util.js";

let zeradas = false;
const redesenhar = () => dispatchEvent(new Event("redesenhar"));
const umaCasa = (x) => x.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const comSinal = (c) => (c > 0 && !valoresEscondidos() ? "+" : "") + brl(c);
const casas = (v, n) => v.toLocaleString("pt-BR", { maximumFractionDigits: n });
/** Valor curto para o gráfico: R$ 95 mil, R$ 2,09 mi. */
function curto(c) {
  const v = Math.abs(c) / 100;
  if (valoresEscondidos() || v < 1000) return brl(c);
  return `${c < 0 ? "-" : ""}R$\u00a0${v < 999500 ? `${casas(v / 1000, v < 10000 ? 1 : 0)} mil` : `${casas(v / 1e6, 2)} mi`}`;
}
function grande(c) {
  if (valoresEscondidos()) return brl(c);
  const [reais, cent] = partes(c);
  return [`${c < 0 ? "-" : ""}R$\u00a0${reais}`, h("small", {}, `,${cent}`)];
}

/** Quanto mudou desde o dia 1º. Só com a abertura deste mês completa; sem ela, não compara. */
function desdeAAbertura() {
  const p = estado.abertura.patrimonio;
  return p && !p.faltam && p.mes === estado.hoje.slice(0, 7) ? estado.resumo.saldo_total - p.corrente - p.investimento - p.fora : null;
}

function divisao() {
  const r = estado.resumo, aplicado = r.aplicado - r.repetido, outras = r.saldo_total - r.saldo_dia_a_dia - r.aplicado;
  const lista = [["Dia a dia", r.saldo_dia_a_dia, "var(--valor)"],
    ["Aplicado", aplicado, "var(--valor-2)", [r.aportes > 0 && `${brl(r.aportes)} de aportes em ${nomeDoMes(estado.hoje.slice(0, 7))}`, r.repetido !== 0 && `${brl(r.repetido)} fora da soma: já está nos conectados`].filter(Boolean).join(". ")],
    r.investimentos !== null && ["Conectados", r.investimentos, "var(--valor-3)"], outras !== 0 && ["Outras contas", outras, "var(--neutro)"]].filter(Boolean);
  const soma = lista.reduce((s, [, v]) => s + v, 0), cabe = soma > 0 && lista.every(([, v]) => v >= 0);
  return [cabe && h("div", { class: "faixa-s", "aria-hidden": "true" }, lista.filter(([, v]) => v > 0).map(([, v, c]) => h("i", { vars: { "--v": v, "--c": c } }))),
    h("dl", { class: "partes-s" }, lista.map(([nome, v, c, apoio]) => h("div", {}, h("dt", {}, h("i", { vars: { "--c": c } }), cabe ? `${nome}, ${Math.round(v / soma * 100)}%` : nome), h("dd", { class: v < 0 && "bad" }, brl(v)), apoio && h("dd", { class: "apoio-s" }, apoio))))];
}

/** As aberturas dos últimos meses e, no fim, o saldo de agora. O mês que ainda espera saldo de algum banco fica fora, para não parecer queda. */
function evolucao() {
  const p = estado.abertura.patrimonio;
  if (!p) return null;
  const mudou = desdeAAbertura(), pontos = p.meses.slice(0, p.faltam ? -1 : undefined).map(([m, v]) => [nomeDoMes(m), v, m.slice(0, 4)]);
  if (mudou !== null) pontos.push(["agora", p.corrente + p.investimento + mudou, ""]);
  const link = h("a", { class: "link", href: "#historico", "data-foco": "ver-historico" }, `Ver desde ${p.desde.slice(0, 4)}`), cabeca = h("header", {}, h("h4", {}, "Evolução do patrimônio"), link);
  const notas = [p.faltam > 0 && `Falta a abertura de ${nomeDoMes(p.mes)} em ${plural(p.faltam, "banco", "bancos")}.`, (p.fora !== 0 || estado.resumo.investimentos !== null) && "Só com as contas do histórico."].filter(Boolean).join(" ");
  const nota = notas && h("p", { class: "apoio-s" }, notas);
  if (pontos.length < 3) return h("div", { class: "evo-s" }, cabeca, nota);
  const valores = pontos.map(([, v]) => v), menor = Math.min(...valores), vao = Math.max(...valores) - menor, n = pontos.length - 1;
  const x = (i) => (i / n * 100).toFixed(2), y = (v) => (vao ? 88 - (v - menor) / vao * 80 : 48).toFixed(2), linha = pontos.map(([, v], i) => `${x(i)},${y(v)}`).join(" ");
  const primeiro = pontos[0], ultimo = pontos[n], meio = pontos[Math.round(n / 2)], d = ultimo[1] - primeiro[1];
  const desenho = h("div", { class: "area-s" });
  desenho.innerHTML = `<svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img"><polygon points="0,100 ${linha} 100,100"/><polyline points="${linha}"/>${pontos.map(([m, v, a], i) => `<rect x="${(i - .5) / n * 100}" width="${100 / n}" height="100"><title>${m}${a && ` de ${a}`}: ${brl(v)}</title></rect>`).join("")}</svg>`;
  desenho.firstChild.setAttribute("aria-label", `Patrimônio de ${primeiro[0]} até ${ultimo[0]}: de ${curto(primeiro[1])} para ${curto(ultimo[1])}`.replaceAll("\u00a0", " "));
  return h("div", { class: "evo-s" }, cabeca, primeiro[1] > 0 && h("p", { class: "apoio-s" }, h("b", { class: d > 0 ? "sobe" : d < 0 && "cai" }, `${d > 0 ? "+" : ""}${umaCasa(d / primeiro[1] * 100)}%`), ` desde ${primeiro[0]}${primeiro[2] === estado.hoje.slice(0, 4) ? "" : ` de ${primeiro[2]}`}`),
    desenho, h("p", { class: "eixo-s" }, [primeiro, n > 3 && meio, ultimo].filter(Boolean).map(([m, v]) => h("span", {}, `${m === "agora" ? m : m.slice(0, 3)}: ${curto(v)}`))), nota);
}

function noMes(c) {
  const mes = estado.hoje.slice(0, 7);
  if (!c.abertura) return c.data_inicial.slice(0, 7) === mes ? `Incluída em ${nomeDoMes(mes)}` : "";
  const d = c.saldo - c.abertura.saldo, quando = c.abertura.mes === mes ? "no mês" : `desde ${nomeDoMes(c.abertura.mes)}`;
  return d ? `${comSinal(d)} ${quando}` : `Sem mudança ${quando}`;
}
function contas() {
  const todas = contasAtivas().filter((c) => c.dia_a_dia).sort((a, b) => b.saldo - a.saldo), parada = (c) => !c.saldo && !c.abertura?.saldo;
  const vivas = todas.filter((c) => !parada(c)), zero = vivas.length ? todas.filter(parada) : [], maior = Math.max(0, ...todas.map((c) => c.saldo));
  const linha = (c) => h("li", { class: "conta-s" }, logo(bancoDe(c), c.nome, estado.imagens), h("span", { class: "nome-s" }, h("b", {}, nomeSemDono(c)), h("small", {}, c.tipo !== "carteira" && h("span", {}, abaixoDoNome({ ...c, nome: c.titulo })), c.tipo !== "corrente" && h("span", {}, nomeDoTipo(c.tipo)))), h("span", { class: "dono-m" }, seloDaConta(c)),
    h("span", { class: "valor-s" }, h("b", { class: c.saldo < 0 && "bad" }, brl(c.saldo)), h("small", {}, noMes(c))), c.saldo > 0 && h("div", { class: "barra-s", "aria-hidden": "true" }, h("i", { vars: { "--v": c.saldo / maior * 100 } })));
  return h("section", {}, h("header", {}, h("h3", {}, "Contas do dia a dia"), h("span", { class: "apoio-s" }, brl(estado.resumo.saldo_dia_a_dia))),
    todas.length ? h("ul", {}, [...(vivas.length ? vivas : todas), ...(zeradas ? zero : [])].map(linha)) : h("p", { class: "vazio" }, "Nenhuma conta do dia a dia ainda."),
    zero.length > 0 && h("button", { class: "zeradas-s", "data-foco": "zeradas", "aria-expanded": String(zeradas), onclick: () => { zeradas = !zeradas; redesenhar(); } },
      zeradas ? "Esconder as contas zeradas" : `Mostrar ${plural(zero.length, "conta zerada", "contas zeradas")}`, !zeradas && h("span", { "aria-hidden": "true" }, zero.slice(0, 6).map((c) => logo(bancoDe(c), c.nome, estado.imagens, "mini")))));
}

export function saldosEContas(verInvestimentos) {
  carregarBancos(redesenhar);
  const total = estado.resumo.patrimonio, mudou = desdeAAbertura();
  return h("div", { class: "saldos" }, h("section", {}, h("header", {}, h("h3", {}, "Patrimônio agora"), verInvestimentos), h("p", { class: `total-s${total < 0 ? " bad" : ""}` }, grande(total)),
    mudou !== null && h("p", { class: "apoio-s" }, mudou ? [h("b", { class: mudou > 0 ? "sobe" : "cai" }, comSinal(mudou)), " desde"] : "Sem mudança desde", ` a abertura de ${nomeDoMes(estado.abertura.patrimonio.mes)}`),
    divisao(), evolucao()), contas());
}
