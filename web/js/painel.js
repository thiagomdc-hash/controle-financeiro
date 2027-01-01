// O painel de Hoje: indicadores, gastos por categoria e compromissos. No celular, o CSS mostra os mesmos dados em lista.
import { desenhoDa, dizSituacao, situacaoDe } from "./situacao.js";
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
const kpi = (nome, valor, apoio, { ruim, href, mais } = {}) => h(href ? "a" : "div", { class: "kpi", href, "data-foco": href && `kpi-${nome}` }, h("span", {}, nome, mais && h("span", { class: "so-c" }, mais)), h("b", { class: ruim && "bad" }, valor), h("p", {}, apoio, mais && h("span", { class: "no-fim" }, mais)));
const contra = (mes) => h("span", { class: "contra" }, ` contra ${nomeDoMes(mes)}`);

/** `grande` é o saldo no tamanho de sempre. No computador, o CSS põe no tamanho dos outros. */
export function indicadores(p, patrimonio, grande) {
  const a = p.antes, t = p.patrimonio, gastos = p.gastos + p.gastos_previstos, entradas = p.entradas + p.entradas_previstas, resultado = entradas - gastos; // o mês inteiro: o que já aconteceu e o previsto
  const falta = p.gastos_previstos !== 0 || p.entradas_previstas !== 0, parte = p.entradas > 0 && p.gastos > 0 && `${Math.round(p.gastos / p.entradas * 100)}% do que entrou`;
  return [h("div", { class: "kpis" },
    h("div", { class: "kpi principal-k" }, h("span", {}, "Saldo do dia a dia"), grande, h("p", {}, `Previsto em ${ddmm(p.fim)}: ${brl(p.previsto)}`)),
    kpi("Resultado do mês", dinheiro(resultado, true), a ? [variou(p.resultado, a.resultado, { emReais: p.resultado <= 0 }), contra(a.mes)] : h("span", { class: "contra" }, p.entradas_previstas ? `Entradas do mês: ${brl(entradas)}` : `Entraram ${brl(p.entradas)}`), { ruim: resultado < 0, mais: falta && `Até hoje: ${brl(p.resultado)}` }),
    kpi("Gastos do mês", dinheiro(gastos), a ? [variou(p.gastos, a.gastos, { gasto: true }), contra(a.mes)] : h("span", { class: "contra" }, p.gastos_previstos ? "Pago e previsto" : parte || "Até hoje"), { mais: p.gastos_previstos !== 0 && `Já pago: ${brl(p.gastos)}` }),
    kpi("Patrimônio", dinheiro(patrimonio), t ? [variou(t.depois, t.antes), h("span", { class: "contra" }, ` em ${nomeDoMes(t.mes)}`)] : h("span", { class: "contra" }, "Ver investimentos"), { ruim: patrimonio < 0, href: "#rendimento" })),
  h("p", { class: "apoio nota-v" }, a ? `Variação contra ${nomeDoMes(a.mes)}, até o dia ${a.dia}${falta ? ", só com o que já aconteceu" : ""}.` : "A comparação aparece quando o mês anterior estiver lançado desde o começo.",
    t && ` A do patrimônio é de uma abertura à outra, em ${nomeDoMes(t.mes)}.`)];
}

/** O tamanho de cada pedaço do gráfico. Um reembolso maior que o gasto não tem tamanho. */
function medidas(p) {
  const mais = (x) => Math.max(0, x), entra = p.entradas + p.entradas_previstas, comPrevisao = p.gastos_previstos !== 0 || p.entradas_previstas !== 0;
  const pedacos = p.categorias.map((c) => ({ cor: c.cor, pago: mais(c.valor), previsto: mais(c.previsto) })), gasto = pedacos.reduce((s, c) => s + c.pago + c.previsto, 0);
  const por100 = (v) => `${Math.round(v / entra * 100)}%`;
  return { entra, pedacos, gasto, todo: Math.max(entra, gasto), pago: por100(p.gastos), total: p.gastos_previstos !== 0 && por100(p.gastos + p.gastos_previstos), doQue: comPrevisao ? "do que entra no mês" : "do que entrou" };
}

/** Um pedaço do círculo como figura fechada. `a` e `b` vão de 0 a 1. */
function fatia(a, b, fora, dentro) {
  const ponto = (x, r) => `${50 + r * Math.sin(x * 2 * Math.PI)} ${50 - r * Math.cos(x * 2 * Math.PI)}`, grande = b - a > 0.5 ? 1 : 0;
  return `M${ponto(a, fora)}A${fora} ${fora} 0 ${grande} 1 ${ponto(b, fora)}L${ponto(b, dentro)}A${dentro} ${dentro} 0 ${grande} 0 ${ponto(a, dentro)}Z`;
}

/** Cada categoria é um bloco: o pago e, colado nele, o previsto com tracejado. Quando se gasta mais do que entra, o círculo fecha só com os gastos. */
function anel(p) {
  const m = medidas(p), d = h("div", { class: "anel" }), vao = 0.0028, borda = 0.0016;
  let ja = 0;
  const arcos = m.pedacos.map((c, n) => {
    const soma = c.pago + c.previsto, de = ja + vao, ate = Math.max(de + 0.003, (ja += soma / m.todo) - vao), meio = de + (ate - de) * c.pago / soma;
    if (!soma) return "";
    return (c.pago ? `<path data-cor="${n}" d="${fatia(de, meio, 49.5, 38.5)}"/>` : "")
      + (c.previsto ? `<path data-cor="${n}" class="previsto" d="${fatia(meio, ate, 49.5, 38.5)}"/><path data-cor="${n}" class="traco" d="${fatia(Math.min(meio + borda, ate), Math.max(meio, ate - borda), 49, 39)}"/>` : "");
  });
  const resto = ja < 0.99 ? `<path class="resto" d="${fatia(ja + vao, 1 - vao, 49.5, 38.5)}"/>` : "";
  d.innerHTML = `<svg viewBox="0 0 100 100" aria-hidden="true">${resto}${arcos.join("")}</svg>`;
  for (const x of d.querySelectorAll("[data-cor]")) x.style.setProperty("--c", m.pedacos[x.dataset.cor].cor);
  d.append(h("span", {}, m.entra > 0 ? [m.total ? "Pago até hoje" : "Gasto", h("b", {}, m.pago), m.doQue, m.total && h("span", { class: "com-prev" }, `${m.total} com o previsto`)] : ["Sem entradas", h("br"), "no mês"]));
  return d;
}

function barra(p) {
  const m = medidas(p), parte = Math.round(p.gastos / m.entra * 100), pedaco = (v, classe) => v > 0 && h("i", { class: classe, vars: { "--v": v } });
  const direita = m.total ? ["Com o previsto: ", h("b", {}, m.total)] : parte > 100 ? `Passou ${parte - 100}%` : `Sobra ${100 - parte}%`;
  return [h("p", { class: "tira-l" }, m.entra > 0 ? [h("span", {}, m.total ? "Pago: " : "Gasto: ", h("b", {}, m.pago), ` ${m.doQue}`), h("span", {}, direita)] : h("span", {}, "Sem entradas no mês")),
    h("div", { class: "tira", "aria-hidden": "true" }, m.pedacos.map((c) => c.pago + c.previsto > 0 && h("span", { vars: { "--v": c.pago + c.previsto, "--c": c.cor } }, pedaco(c.pago), pedaco(c.previsto, "prev"))), pedaco(m.entra - m.gasto, "resto"))];
}

/** Cada célula é [conteúdo, classe]. A classe `largo-so` some no celular e em janelas médias. */
const quadro = (titulos, linhas) => h("table", { class: "quadro" }, h("thead", {}, h("tr", {}, titulos.map(([t, c]) => h("th", { scope: "col", class: c }, t)))),
  h("tbody", {}, linhas.map(([classe, ...cs]) => h("tr", { class: classe }, cs.map(([t, c]) => h("td", { class: c }, t))))));

/** Sem nada previsto, a tabela mostra a parte de cada categoria e o mês anterior. Com previsto, mostra o total do mês. */
export function gastosPorCategoria(p) {
  const a = p.antes, mes = nomeDoMes(p.fim.slice(0, 7)), some = a && "largo-so", parte = (v) => `${umaCasa(v / p.gastos * 100)}%`, temPrevisto = p.categorias.some((c) => c.previsto !== 0);
  if (!p.gastos && !temPrevisto) return h("p", { class: "vazio" }, `Nenhum gasto em ${mes} ainda.`);
  const mudou = (c) => variou(c.valor, c.antes, { gasto: true }), nome = (c) => [h("i", { class: c.sem_detalhe ? "cor contorno" : "cor", vars: { "--c": c.cor } }), c.nome];
  const titulos = temPrevisto ? [["Categoria"], ["Pago"], ...(a ? [["Variação", "largo-so"]] : []), ["Previsto"], ["Total do mês"]]
    : [["Categoria"], [maiuscula(mes)], ["Parte", some], ...(a ? [[maiuscula(nomeDoMes(a.mes)), some], ["Variação"]] : [])];
  const linha = (classe, rotulo, c) => [classe, [rotulo], [brl(c.valor)], ...(temPrevisto ? [...(a ? [[mudou(c), "largo-so"]] : []), [brl(c.previsto), "fraco"], [brl(c.valor + c.previsto), "tot"]]
    : [[parte(c.valor), some], ...(a ? [[brl(c.antes), some], [mudou(c)]] : [])])];
  return [barra(p), temPrevisto && h("p", { class: "chave-p" }, h("span", {}, h("i"), "Pago"), h("span", {}, h("i", { class: "prev" }), "Previsto")),
    h("div", { class: temPrevisto ? "anel-e com-previsto" : "anel-e" }, anel(p), quadro(titulos, [...p.categorias.map((c) => linha(null, nome(c), c)), linha("fim", "Total", { valor: p.gastos, previsto: p.gastos_previstos, antes: a?.gastos })]))];
}

/** `ver`: como a tela escreve um lançamento e o que abre ao tocar. */
export function compromissos(p, { ver }) {
  if (!p.compromissos.length) return h("p", { class: "vazio" }, "Nada previsto. Um lançamento em aberto ou agendado aparece aqui.");
  return [quadro([["Compromisso"], ["Valor"], ["Saldo após"]], p.compromissos.map((l) => [null,
    [h("button", { class: "comp", "data-foco": `comp-${l.id ?? `f${l.cartao_id}-${l.fatura}`}`, "aria-label": ver.rotulo(l), onclick: () => ver.abrir(l) }, desenhoDa(situacaoDe(l)), h("span", {}, h("b", {}, ver.nome(l)), h("small", { class: `sit-t ${situacaoDe(l)}` }, dizSituacao(l, true))))], [ver.valor(l), l.tipo === "receita" && "bom"], [brl(l.saldo_apos), "fraco"]])),
  p.tem_mais && h("p", { class: "apoio" }, "Há mais previstos em Lançamentos.")];
}
