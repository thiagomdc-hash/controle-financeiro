// O painel de Hoje: indicadores, gastos por categoria e compromissos. No celular, o CSS mostra os mesmos dados em lista.
import { brl, ddmm, h, maiuscula, nomeDoMes, partes, valoresEscondidos } from "./util.js";

const umaCasa = (x) => x.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const sinal = (x) => (x > 0 ? "+" : "");

/** Quanto mudou. Gastar mais é ruim, entrar mais é bom. Sem base para porcentagem, diz a diferença em reais. */
function variou(agora, antes, { gasto, emReais } = {}) {
  const d = agora - antes;
  const texto = antes > 0 && !emReais ? `${sinal(d)}${umaCasa(d / antes * 100)}%` : gasto ? (agora > 0 ? "Novo" : "") : `${valoresEscondidos() ? "" : sinal(d)}${brl(d)}`;
  return h("span", { class: `var${d === 0 ? "" : (d < 0) === Boolean(gasto) ? " bom" : " ruim"}` }, texto);
}

function dinheiro(c, comSinal) {
  if (valoresEscondidos()) return brl(c);
  const [reais, cent] = partes(c);
  return [`${c < 0 ? "-" : comSinal && c > 0 ? "+" : ""}R$\u00a0${reais}`, h("small", {}, `,${cent}`)];
}
const kpi = (nome, valor, apoio, { ruim, href } = {}) => h(href ? "a" : "div", { class: "kpi", href, "data-foco": href && `kpi-${nome}` }, h("span", {}, nome), h("b", { class: ruim && "bad" }, valor), h("p", {}, apoio));
const contra = (mes) => h("span", { class: "contra" }, ` contra ${nomeDoMes(mes)}`);

/** `grande` é o saldo no tamanho de sempre. No computador, o CSS põe no tamanho dos outros. */
export function indicadores(p, patrimonio, grande) {
  const a = p.antes, t = p.patrimonio, parte = p.entradas > 0 && p.gastos > 0 && `${Math.round(p.gastos / p.entradas * 100)}% do que entrou`;
  return [h("div", { class: `kpis${a || t ? "" : " sem"}` },
    h("div", { class: "kpi principal-k" }, h("span", {}, "Saldo do dia a dia"), grande, h("p", {}, `Previsto em ${ddmm(p.fim)}: ${brl(p.previsto)}`)),
    kpi("Resultado do mês", dinheiro(p.resultado, true), a ? [variou(p.resultado, a.resultado, { emReais: p.resultado <= 0 }), contra(a.mes)] : h("span", { class: "contra" }, `Entraram ${brl(p.entradas)}`), { ruim: p.resultado < 0 }),
    kpi("Gastos do mês", dinheiro(p.gastos), a ? [variou(p.gastos, a.gastos, { gasto: true }), contra(a.mes)] : h("span", { class: "contra" }, parte || "Até hoje")),
    kpi("Patrimônio", dinheiro(patrimonio), t ? [variou(t.depois, t.antes), h("span", { class: "contra" }, ` em ${nomeDoMes(t.mes)}`)] : h("span", { class: "contra" }, "Ver investimentos"), { ruim: patrimonio < 0, href: "#rendimento" })),
  h("p", { class: "apoio nota-v" }, a ? `Variação contra ${nomeDoMes(a.mes)}, até o dia ${a.dia}.` : "A comparação aparece quando o mês anterior estiver lançado desde o começo.",
    t && ` A do patrimônio é de uma abertura à outra, em ${nomeDoMes(t.mes)}.`)];
}

const cor = (p, n) => `p${p.categorias[n].nome === "Outras" && n === p.categorias.length - 1 ? 6 : n + 1}`;

/** Cada categoria como parte do que entrou. Quando se gasta mais do que entra, o círculo fecha só com os gastos. */
function anel(p) {
  const volta = 2 * Math.PI * 44, todo = Math.max(p.entradas, p.gastos), d = h("div", { class: "anel" });
  let ja = 0;
  const arcos = p.categorias.map((c, n) => {
    const parte = c.valor / todo, arco = `<circle class="${cor(p, n)}" cx="50" cy="50" r="44" transform="rotate(${ja * 360 - 90} 50 50)" stroke-dasharray="${Math.max(0.5, parte * volta - 0.9)} ${volta}"/>`;
    ja += parte;
    return c.valor > 0 ? arco : "";
  });
  d.innerHTML = `<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="44"/>${arcos.join("")}</svg>`;
  d.append(h("span", {}, p.entradas > 0 ? ["Gasto", h("b", {}, `${Math.round(p.gastos / p.entradas * 100)}%`), "do que entrou"] : ["Sem entradas", h("br"), "no mês"]));
  return d;
}

function barra(p) {
  const parte = Math.round(p.gastos / p.entradas * 100), sobra = p.entradas - p.gastos;
  return [h("p", { class: "tira-l" }, p.entradas > 0 ? [h("span", {}, "Gasto: ", h("b", {}, `${parte}%`), " do que entrou"), h("span", {}, parte > 100 ? `Passou ${parte - 100}%` : `Sobra ${100 - parte}%`)] : h("span", {}, "Sem entradas no mês")),
    h("div", { class: "tira", "aria-hidden": "true" }, p.categorias.map((c, n) => c.valor > 0 && h("i", { class: cor(p, n), vars: { "--v": c.valor } })), sobra > 0 && h("i", { vars: { "--v": sobra } }))];
}

/** Cada célula é [conteúdo, classe]. A classe `largo-so` some no celular e em janelas médias. */
const quadro = (titulos, linhas) => h("table", { class: "quadro" }, h("thead", {}, h("tr", {}, titulos.map(([t, c]) => h("th", { scope: "col", class: c }, t)))),
  h("tbody", {}, linhas.map(([classe, ...cs]) => h("tr", { class: classe }, cs.map(([t, c]) => h("td", { class: c }, t))))));

export function gastosPorCategoria(p) {
  const a = p.antes, mes = maiuscula(nomeDoMes(p.fim.slice(0, 7))), some = a && "largo-so", parte = (v) => `${umaCasa(v / p.gastos * 100)}%`;
  if (!p.gastos) return h("p", { class: "vazio" }, `Nenhum gasto em ${nomeDoMes(p.fim.slice(0, 7))} ainda.`);
  const linha = (classe, nome, v, antes) => [classe, [nome], [brl(v)], [parte(v), some], ...(a ? [[brl(antes), some], [variou(v, antes, { gasto: true })]] : [])];
  return [barra(p), h("div", { class: "anel-e" }, anel(p), quadro([["Categoria"], [mes], ["Parte", some], ...(a ? [[maiuscula(nomeDoMes(a.mes)), some], ["Variação"]] : [])],
    [...p.categorias.map((c, n) => linha(null, [h("i", { class: `cor ${cor(p, n)}` }), c.nome], c.valor, c.antes)), linha("fim", "Total", p.gastos, a?.gastos)]))];
}

/** `nomeDo`, `valorDe` e `confirmar` vêm de quem sabe desenhar um lançamento. */
export function compromissos(p, hoje, { nomeDo, valorDe, confirmar }) {
  if (!p.compromissos.length) return h("p", { class: "vazio" }, "Nada previsto. Um lançamento com data futura aparece aqui.");
  return [quadro([["Data"], ["Valor"], ["Saldo após"]], p.compromissos.map((l) => [l.data < hoje ? "atrasado" : null,
    [[h("span", { class: "quando" }, ddmm(l.data)), " ", nomeDo(l), l.data < hoje && h("small", { class: "bad" }, "Atrasado"), confirmar(l)]], [valorDe(l), l.tipo === "receita" && "bom"], [brl(l.saldo_apos), "fraco"]])),
  p.tem_mais && h("p", { class: "apoio" }, "Há mais previstos em Lançamentos.")];
}
