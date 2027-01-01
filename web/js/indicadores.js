// A aba Indicadores: números do mercado e da economia, sempre com a hora de cada um.
import { carregar, estado } from "./estado.js";
import { janela } from "./janelas.js";
import { coluna, faixa, vazio } from "./telas.js";
import { api, ddmm, diaEHora, h, hojeAqui } from "./util.js";

const GRUPOS = [
  { titulo: "Câmbio e mercado", fontes: "Fontes: AwesomeAPI, B3 e Yahoo Finance.", itens: [
    { id: "dolar", nome: "Dólar", tipo: "cotacao", antes: "R$", casas: 2, sobre: "Quanto custa um dólar no câmbio comercial. No cartão ou em espécie, o preço é maior." },
    { id: "euro", nome: "Euro", tipo: "cotacao", antes: "R$", casas: 2, sobre: "Quanto custa um euro no câmbio comercial." },
    { id: "ibovespa", nome: "Ibovespa", tipo: "cotacao", casas: 0, sobre: "Média das ações mais negociadas na bolsa brasileira, em pontos." },
    { id: "bitcoin_usd", nome: "Bitcoin", tipo: "cotacao", periodo: "em 24 h", antes: "US$", casas: 0, sobre: "Preço de um bitcoin em dólares. É negociado 24 horas, todos os dias." }] },
  { titulo: "Juros", fontes: "Fonte: Banco Central. Juro real calculado pelo app.", itens: [
    { id: "selic", nome: "Selic", tipo: "taxa", unidade: "ao ano", sobre: "O juro básico do país, definido pelo Banco Central. Serve de base para empréstimos e para a renda fixa." },
    { id: "cdi", nome: "CDI", tipo: "taxa", unidade: "ao ano", sobre: "A taxa que CDBs e fundos usam como referência: “100% do CDI” rende isto, antes do imposto." },
    { id: "poupanca", nome: "Poupança", tipo: "taxa", unidade: "ao mês", quando: "Depósitos de", sobre: "Quanto rende em um mês o dinheiro depositado nessa data." },
    { id: "juro_real", nome: "Juro real", tipo: "mensal", unidade: "ao ano", quando: "Com o IPCA de", sobre: "Quanto a Selic rende acima da inflação: a Selic descontada do IPCA de 12 meses." }] },
  { titulo: "Inflação", fontes: "Fontes: IBGE e FGV, pelo Banco Central.", itens: [
    { id: "ipca", nome: "IPCA", tipo: "mensal", quando: "12 meses, até", sobre: "A inflação oficial: quanto subiram os preços para as famílias." },
    { id: "igpm", nome: "IGP-M", tipo: "mensal", quando: "12 meses, até", sobre: "Muito usado para reajustar aluguel. Pesa mais os preços no atacado." },
    { id: "inpc", nome: "INPC", tipo: "mensal", quando: "12 meses, até", sobre: "Inflação das famílias de renda menor. Usado em reajustes de salário." }] },
];

const QUANTOS = GRUPOS.flatMap((g) => g.itens).length;
let dados = null, faltam = [], tentativa = 0, pressa = 12;

/** Pede ao servidor o que ele já tem guardado. A tela só é redesenhada se ainda estiver aberta. */
async function atualizar() {
  if (Date.now() - tentativa < 55000) return;
  tentativa = Date.now();
  try {
    ({ itens: dados, faltam } = await api("GET", "indicadores"));
  } catch (e) {
    if (e.status) carregar();
    return;
  }
  // Servidor recém-ligado: os números chegam aos poucos, em segundos. O limite evita insistir se uma fonte estiver fora
  const incompleto = Object.keys(dados).length < QUANTOS || !Object.values(dados).some((i) => i.projecao);
  if (incompleto && pressa-- > 0) tentativa -= 50000;
  if (location.hash === "#indicadores") dispatchEvent(new Event("redesenhar"));
}
setInterval(() => { if (!document.hidden && location.hash === "#indicadores") atualizar(); }, 5000);

const numero = (v, casas) => v.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const porcento = (v) => `${numero(v, 2)}%`;
const ehCotacao = (x) => x.tipo === "cotacao";
const escrever = (x, v) => (ehCotacao(x) ? `${x.antes ? x.antes + "\u00a0" : ""}${numero(v, x.casas)}` : porcento(v));
function grande(x) {
  const [inteiro, resto] = numero(x.valor, x.casas ?? 2).split(",");
  return [x.antes && h("small", { class: "cifra" }, x.antes), inteiro, h("small", {}, `${resto ? "," + resto : ""}${ehCotacao(x) ? "" : "%"}`)];
}
const seta = (v) => `${v > 0 ? "▲ " : v < 0 ? "▼ " : ""}${porcento(Math.abs(v))}`;
const variou = (x) => (x.variacao === null ? "" : `${seta(x.variacao)} ${x.periodo ?? "no dia"}`);
const mesAno = (iso) => `${iso.slice(5, 7)}/${iso.slice(0, 4)}`;
const dataDe = (x, iso) => (x.tipo === "mensal" ? mesAno(iso) : `${ddmm(iso)}/${iso.slice(0, 4)}`);
const comMaiuscula = (t) => t[0].toUpperCase() + t.slice(1);

/** De quando é o número. Para cotação, a hora que a fonte informou. */
function deQuando(x) {
  if (ehCotacao(x)) return comMaiuscula(diaEHora(x.quando));
  return `${x.quandoTexto ?? "Em"} ${x.tipo === "mensal" ? mesAno(x.quando) : ddmm(x.quando)}`;
}
const detalhe = (x) => (ehCotacao(x) ? variou(x) : x.no_mes !== undefined ? `${porcento(x.no_mes)} no mês` : x.unidade);

// ---------- desenho das linhas ----------

function pontos(serie, largura, altura, folga = 3) {
  const v = serie.map((p) => p[1]), menor = Math.min(...v), faixaDeValor = Math.max(...v) - menor;
  return serie.map((p, i) => [(i / (serie.length - 1)) * largura, faixaDeValor ? folga + (1 - (p[1] - menor) / faixaDeValor) * (altura - 2 * folga) : altura / 2]);
}
function risco(serie, largura, altura, folga) {
  const t = document.createElement("template");
  const d = serie.length > 1 ? "M" + pontos(serie, largura, altura, folga).map((p) => p.map((n) => n.toFixed(1)).join(" ")).join("L") : "";
  t.innerHTML = `<svg viewBox="0 0 ${largura} ${altura}" preserveAspectRatio="none" aria-hidden="true"><path class="traco" d="${d}"/></svg>`;
  return t.content.firstChild;
}
const passado = (iso) => Date.parse(iso);
/** O passado em linha cheia e a projeção em tracejado, na mesma escala de tempo. Com a faixa, mostra da menor à maior previsão. */
function adiante(x, altura, folga, comFaixa) {
  const futuro = x.projecao.pontos, ultimo = x.serie.at(-1), todos = [...x.serie, ...futuro], de = passado(todos[0][0]), ate = passado(todos.at(-1)[0]);
  const v = [...x.serie.map((p) => p[1]), ...futuro.flatMap((p) => (comFaixa ? p.slice(1, 4) : [p[1]]))], menor = Math.min(...v), vao = Math.max(...v) - menor;
  const px = (iso) => ((passado(iso) - de) / (ate - de)) * 100, py = (n) => (vao ? folga + (1 - (n - menor) / vao) * (altura - 2 * folga) : altura / 2);
  const em = (d, n) => `${(px(d) * 5).toFixed(1)} ${py(n).toFixed(1)}`, caminho = [ultimo, ...futuro];
  // a Selic muda de uma vez, no dia da reunião: a linha desce em degraus
  const risca = caminho.map((p, i) => (i && x.id === "selic" ? `H${(px(p[0]) * 5).toFixed(1)}V${py(p[1]).toFixed(1)}` : `${i ? "L" : "M"}${em(p[0], p[1])}`)).join("");
  const t = document.createElement("template");
  t.innerHTML = `<svg viewBox="0 0 500 ${altura}" preserveAspectRatio="none" aria-hidden="true">${comFaixa ? `<path class="leque" d="M${caminho.map((p) => em(p[0], p[3] ?? p[1])).join("L")}L${caminho.toReversed().map((p) => em(p[0], p[2] ?? p[1])).join("L")}Z"/>` : ""}<path class="traco" d="M${x.serie.map((p) => em(p[0], p[1])).join("L")}"/><path class="traco previsto" d="${risca}"/></svg>`;
  const hoje = Math.max(px(ultimo[0]), Math.min(100, px(hojeAqui())));
  return { svg: t.content.firstChild, hoje, zona: h("s", { vars: { "--x": `${hoje}%` } }), todos, lugar: todos.map((p) => [px(p[0]), py(p[1])]), ponto: x.serie.length - 1 };
}
const emQueAno = (x, [ano, valor]) => `${escrever(x, valor)} em ${ano}`;
const comecoEFim = (x) => [x.serie[0][0], x.projecao.pontos.at(-1)[0]].map(mesAno);
function linhaDoFuturo(x, altura, classe) {
  const a = adiante(x, altura, 5), [cx, cy] = a.lugar[a.ponto];
  return [h("span", { class: `futuro ${classe}`, vars: { "--alt": `${altura}px` }, role: "img", "aria-label": `Projeção: ${x.projecao.anos.map((p) => emQueAno(x, p)).join(", ")}` }, a.zona, a.svg, h("i", { vars: { "--x": `${cx}%`, "--y": `${cy}px` } })), a.hoje];
}

/** No gráfico pequeno, pontos demais viram borrão. */
function ralear(serie) {
  const passo = Math.ceil(serie.length / 40);
  return serie.filter((_, i) => (serie.length - 1 - i) % passo === 0);
}

// ---------- janela de um indicador ----------

function recortar(x, meses) {
  const d = new Date(x.serie.at(-1)[0] + "T12:00:00Z");
  d.setUTCMonth(d.getUTCMonth() - meses);
  const desde = d.toISOString().slice(0, 10), s = x.serie.filter((p) => p[0] >= desde);
  return s.length > 1 ? s : x.serie;
}

/** O Focus dá o dólar por mês, a Selic por reunião e a inflação por ano. */
function quandoSeEspera(rotulo) {
  if (rotulo[0] === "R") return `projetado para a ${rotulo[1]}ª reunião de ${rotulo.slice(3)}`;
  return `projetado para ${rotulo.length === 4 ? "o fim de " : ""}${rotulo}`;
}
function comProjecao(x) {
  const a = adiante(x, 170, 6, true), [de, ate] = comecoEFim(x);
  return [...apontavel(x, a, a.todos, (p) => (p[4] ? ` ${quandoSeEspera(p[4])}` : ` em ${dataDe(x, p[0])}`), de, ate),
    h("dl", { class: "stats" }, x.projecao.anos.map(([ano, valor, menor, maior]) => h("div", {}, h("dt", {}, `Fim de ${ano}`), h("dd", {}, `${escrever(x, valor)} `, h("span", { class: "apoio" }, `de ${escrever(x, menor)} a ${escrever(x, maior)}`))))),
    h("p", { class: "apoio" }, `Boletim Focus, do Banco Central, em ${ddmm(x.projecao.quando)}. A faixa cinza vai da menor à maior previsão. É o que o mercado espera, não uma garantia.`)];
}

/** O gráfico que responde ao dedo ou ao mouse, com as datas embaixo. */
function apontavel(x, { svg, zona, lugar, ponto: parado }, s, diz, de, ate) {
  const ponto = h("i"), guia = h("u", { hidden: true }), lido = h("span", {}, "Aponte para ver cada data");
  const marcar = (n) => { ponto.style.left = guia.style.left = `${lugar[n][0]}%`; ponto.style.top = `${lugar[n][1]}px`; };
  const apontar = (e) => {
    const r = area.getBoundingClientRect(), onde = ((e.clientX - r.left) / r.width) * 100;
    const n = lugar.reduce((melhor, p, i) => (Math.abs(p[0] - onde) < Math.abs(lugar[melhor][0] - onde) ? i : melhor), 0);
    marcar(n);
    guia.hidden = false;
    lido.replaceChildren(h("strong", {}, escrever(x, s[n][1])), diz(s[n]));
  };
  const area = h("div", { class: "grafico", role: "img", onpointermove: apontar, onpointerdown: apontar,
    "aria-label": `De ${escrever(x, s[0][1])} em ${dataDe(x, s[0][0])} para ${escrever(x, s.at(-1)[1])} em ${dataDe(x, s.at(-1)[0])}` }, zona, svg, guia, ponto);
  marcar(parado);
  return [area, h("p", { class: "datas" }, h("span", {}, de), lido, h("span", {}, ate))];
}

function grafico(x, meses) {
  if (!meses) return comProjecao(x);
  const s = recortar(x, meses), v = s.map((p) => p[1]), maior = Math.max(...v), menor = Math.min(...v);
  const quandoFoi = (n) => dataDe(x, s.findLast((p) => p[1] === n)[0]);
  const extremo = (nome, n) => h("div", {}, h("dt", {}, nome), h("dd", {}, `${escrever(x, n)} `, h("span", { class: "apoio" }, quandoFoi(n))));
  return [...apontavel(x, { svg: risco(s, 500, 170, 6), lugar: pontos(s, 100, 170, 6), ponto: s.length - 1 }, s, (p) => ` em ${dataDe(x, p[0])}`, dataDe(x, s[0][0]), dataDe(x, s.at(-1)[0])),
    h("dl", { class: "stats" }, extremo("Maior no período", maior), extremo("Menor no período", menor))];
}

function abrir(x) {
  const temGrafico = x.serie.length > 1, corpo = h("div", {});
  const dias = temGrafico ? (new Date(x.serie.at(-1)[0]) - new Date(x.serie[0][0])) / 864e5 : 0;
  const periodos = dias > 200 ? [[1, "1 mês"], [6, "6 meses"], [12, "12 meses"]].filter(([m]) => m > 1 || (x.tipo !== "mensal" && x.id !== "poupanca")) : [];
  if (x.projecao && temGrafico) periodos.unshift([0, "Projeção"]);
  const botoes = periodos.map(([m, nome]) => h("button", { type: "button", onclick: () => mostrar(m) }, nome));
  const mostrar = (meses) => {
    botoes.forEach((b, i) => b.setAttribute("aria-pressed", String(periodos[i][0] === meses)));
    if (temGrafico) corpo.replaceChildren(...grafico(x, meses));
  };
  mostrar(x.projecao ? 0 : 12);
  janela({ titulo: x.nome, larga: true, campos: [
    h("p", { class: "hero num" }, grande(x)), h("p", { class: "apoio" }, detalhe(x)),
    botoes.length > 1 && h("div", { class: "options", role: "group", "aria-label": "Período" }, botoes), corpo,
    h("dl", { class: "stats" },
      h("div", {}, h("dt", {}, ehCotacao(x) ? "Hora da cotação" : "Referência"), h("dd", {}, deQuando(x))),
      h("div", {}, h("dt", {}, "Última busca"), h("dd", { class: x.atrasado && "bad" }, comMaiuscula(diaEHora(x.buscado))))),
    h("p", { class: "nota apoio" }, x.sobre)] });
}

// ---------- tela ----------

function destaque(x) {
  const [linha, hoje] = linhaDoFuturo(x, 84, ""), [de, ate] = comecoEFim(x);
  return [linha, h("span", { class: "eixo-p" }, h("span", {}, de), h("b", { vars: { "--x": `${hoje}%` } }, "hoje"), h("span", {}, ate)),
    h("span", { class: "anos-p" }, x.projecao.anos.map(([ano, valor]) => h("span", {}, h("small", {}, `Fim de ${ano}`), escrever(x, valor))))];
}

export function indicadores() {
  atualizar();
  const semRede = estado.semRede;
  if (!dados || !Object.keys(dados).length) {
    return [faixa("Mercado e economia", semRede && "Sem conexão"), h("div", { class: "largo" },
      vazio(semRede ? "Sem conexão. Os indicadores aparecem quando a internet voltar." : "Buscando os indicadores. Isso leva alguns segundos."))];
  }
  const grupos = GRUPOS.map((g) => ({ ...g, itens: g.itens.filter((i) => dados[i.id]).map((i) => ({ ...i, quandoTexto: i.quando, ...dados[i.id] })) })).filter((g) => g.itens.length);
  const todos = grupos.flatMap((g) => g.itens), atrasados = todos.filter((x) => x.atrasado).map((x) => x.nome);
  const projetado = todos.find((x) => x.projecao);
  const buscas = todos.map((x) => x.buscado).sort();
  const aviso = semRede ? "Sem conexão. Estes são os últimos números recebidos; confira a hora de cada um."
    : atrasados.length > 0 && `Sem resposta da fonte: ${atrasados.join(", ")}. O número mostrado é o último recebido; confira a hora dele.`;
  return [
    faixa("Mercado e economia", `Última busca ${diaEHora(buscas.at(-1))}`),
    aviso && h("p", { class: "notice", vars: { "--c": "var(--partial)" }, role: "status" }, aviso),
    !semRede && faltam.length > 0 && h("p", { class: "notice", vars: { "--c": "var(--partial)" }, role: "status" },
      `Não carregou: ${[...GRUPOS.flatMap((g) => g.itens), { id: "projecao", nome: "projeções do Focus" }].filter((i) => faltam.includes(i.id)).map((i) => i.nome).join(", ")}. O app tenta de novo a cada 15 minutos.`),
    h("div", { class: "cols" }, grupos.map((g) => coluna(g.titulo, null, g.itens.map((x, i) => {
      const comum = { "data-foco": `ind-${x.id}`, onclick: () => abrir(x) };
      const projeta = x.projecao && x.serie.length > 1;
      if (i === 0) return h("button", { class: "principal", ...comum }, h("b", {}, x.nome), h("span", { class: "hero num" }, grande(x)),
        h("span", { class: "apoio" }, detalhe(x)), h("span", { class: "apoio" }, deQuando(x)), projeta ? destaque(x) : risco(x.serie, 300, 56));
      return h("button", { class: "ind", ...comum }, h("span", {}, h("b", {}, x.nome), h("small", {}, deQuando(x))),
        projeta ? linhaDoFuturo(x, 28, "mini")[0] : risco(ralear(x.serie), 64, 28), h("span", { class: "valor" }, escrever(x, x.valor), h("small", {}, projeta ? emQueAno(x, x.projecao.anos[0]) : detalhe(x))));
    }), h("p", { class: "apoio fonte" }, `${g.fontes} Última busca: ${diaEHora(g.itens.map((x) => x.buscado).sort()[0])}.`)))),
    projetado && h("p", { class: "apoio legenda-p" }, h("span", {}, h("i"), "Até agora"), h("span", {}, h("i", { class: "previsto" }), "Projeção"),
      `Boletim Focus, do Banco Central, em ${ddmm(projetado.projecao.quando)}. É o que o mercado espera, não uma garantia.`),
  ];
}
