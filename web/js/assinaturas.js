// Assinaturas no cartão: a janela de mudar, a lista e as próximas faturas. As regras estão em docs/plano-cartao.md.
import { estado, mudar, podeMudar } from "./estado.js";
import { campo, campoValor, grupo, janela, janelaLancamento, opcoes } from "./janelas.js";
import { vazio } from "./telas.js";
import { api, brl, centavos, ddmm, h, nomeDoMes, partes, somarMes, valoresEscondidos } from "./util.js";

const redesenhar = () => dispatchEvent(new Event("redesenhar"));
const dma = (iso) => `${ddmm(iso)}/${iso.slice(0, 4)}`;
const nomeDa = (s) => s.descricao || "Assinatura";
const cartaoDe = (s) => estado.cartoes.find((c) => c.id === s.cartao_id);

/** "Até quando": sem fim, ou o mês da última cobrança. Mantém o que estava escolhido se ele ainda serve. */
export function listarFins(el, inicio, repete, atual = el.value) {
  const passo = repete === "ano" ? 12 : 1, agora = estado.hoje.slice(0, 7);
  let mes = inicio.slice(0, 7);
  while (mes < agora) mes = somarMes(mes, passo);
  const meses = Array.from({ length: passo === 12 ? 10 : 24 }, (_, k) => somarMes(mes, k * passo));
  if (atual && atual >= inicio.slice(0, 7) && !meses.includes(atual)) meses.push(atual);
  el.replaceChildren(h("option", { value: "" }, "Sem data para acabar"), ...meses.sort().map((m) => h("option", { value: m }, `Até ${nomeDoMes(m)} de ${m.slice(0, 4)}`)));
  el.value = meses.includes(atual) ? atual : "";
}

/** `c`: a cobrança tocada. Sem ela, a próxima. */
export function janelaAssinatura(s, c = s.proxima) {
  let vale = "todas";
  const x = cartaoDe(s), antes = c?.valor ?? s.valor, mes = c?.mes ?? s.fim, valor = campoValor(antes), descricao = h("input", { autocomplete: "off", maxlength: 80, value: s.descricao });
  const categorias = estado.categorias.filter((k) => k.tipo === "gasto" && (!k.arquivada || k.id === s.categoria_id)), categoria = h("select", {}, h("option", { value: "" }, "Sem categoria"), categorias.map((k) => h("option", { value: k.id }, k.nome)));
  const fim = h("select"), nota = h("p", { class: "apoio nota" }), escolher = h("div", {}, grupo("O valor novo vale para", opcoes("O valor novo vale para", [["todas", "Esta e as próximas"], ["uma", "Só esta"]], vale, (v) => { vale = v; ver(); })), nota);
  categoria.value = s.categoria_id ?? "";
  listarFins(fim, s.inicio, s.repete, s.fim ?? "");
  function ver() {
    escolher.hidden = !c || centavos(valor.value) === antes;
    if (c) nota.textContent = vale === "uma" ? `Só a cobrança de ${ddmm(c.data)} muda. As seguintes continuam como estavam.` : `Muda de ${ddmm(c.data)} em diante. As cobranças anteriores ficam como estão.`;
  }
  valor.addEventListener("input", ver);
  ver();
  const sai = c && (c.data < estado.hoje ? s.proxima : c); // o que já foi cobrado fica
  janela({
    titulo: "Editar assinatura",
    campos: [h("div", { class: "entra" }, h("b", {}, c ? `Cobrança de ${dma(c.data)}` : "Encerrada"), c ? `${x.nome}, fatura que vence em ${dma(c.vence)}` : `${x.nome}${s.ultima ? `, última cobrança em ${dma(s.ultima)}` : ""}`),
      c && [campo("Valor em reais", valor), escolher], campo("Descrição", descricao), campo("Categoria", categoria), campo("Até quando", fim)],
    async salvar() {
      const v = centavos(valor.value);
      if (!v) { valor.focus(); throw new Error("Digite um valor maior que zero."); }
      const r = await api("PUT", `assinaturas/${s.id}`, { valor: v === antes ? null : v, vale, cobranca: mes, fim: fim.value || null, descricao: descricao.value.trim(), categoria_id: Number(categoria.value) || null });
      return mudar(() => {}, `${nomeDa(r)}: mudança salva`);
    },
    excluir: sai && { rotulo: "Encerrar", acao: async () => {
      await api("POST", `assinaturas/${s.id}/encerrar`, { cobranca: sai.mes });
      return mudar(() => {}, `${nomeDa(s)}: encerrada. A cobrança de ${ddmm(sai.data)} e as próximas saíram`, () => api("POST", `assinaturas/${s.id}/reabrir`, { fim: s.fim }));
    } },
  });
}

/** A partir de um item da fatura ou de Lançamentos. */
export function abrirCobranca(l) {
  const s = estado.assinaturas.find((x) => x.id === l.assinatura_id);
  return s && janelaAssinatura(s, { mes: l.cobranca, data: l.data_da_compra, valor: l.valor_da_compra, vence: l.vence });
}

// ---------- a lista e o gráfico, em Cartões ----------

const SEGUINTES = 3;
let mesAberto = null, so = "";
const inteiro = (v) => (valoresEscondidos() ? "••••" : partes(Math.round(v / 100) * 100)[0]);
const linha = (nome, valor, apoio, selo, extra) => h(extra ? "button" : "div", { class: "lin-as", ...extra }, h("b", {}, nome, selo && h("span", { class: "selo-a" }, "Assinatura")), h("span", { class: "n" }, brl(valor)), h("small", {}, apoio));
const titulo = (texto, resumo) => h("header", {}, h("h3", {}, texto), resumo);

function lista() {
  const vivas = estado.assinaturas.filter((s) => s.proxima), fim = estado.assinaturas.filter((s) => !s.proxima), por = (r) => vivas.filter((s) => s.repete === r).reduce((t, s) => t + s.proxima.valor, 0);
  return h("section", { class: "assina" }, titulo("Assinaturas", vivas.length > 0 && h("span", {}, `${brl(por("mes"))} por mês`)),
    vivas.map((s) => linha(nomeDa(s), s.proxima.valor, `${s.repete === "ano" ? `Todo ano, em ${ddmm(s.proxima.data)}` : `Todo dia ${Number(s.inicio.slice(8))}`}, ${s.cartao}${s.fim ? `, até ${nomeDoMes(s.fim)} de ${s.fim.slice(0, 4)}` : ""}`, false, { "data-foco": `assinatura-${s.id}`, onclick: () => janelaAssinatura(s) })),
    !vivas.length && vazio(podeMudar() ? "Nenhuma assinatura ainda. Inclua uma, e a cobrança entra sozinha em cada fatura." : "Nenhuma assinatura ainda."),
    por("ano") > 0 && h("p", { class: "apoio" }, `Além disso, ${brl(por("ano"))} por ano.`),
    podeMudar() && h("button", { class: "link", "data-foco": "nova-assinatura", onclick: () => janelaLancamento({ tipo: "gasto", assinatura: true }) }, "Incluir assinatura"),
    fim.length > 0 && h("details", { class: "fim-as" }, h("summary", { "data-foco": "encerradas" }, `Encerradas (${fim.length})`),
      fim.map((s) => linha(nomeDa(s), s.valor, s.ultima ? `Última cobrança em ${dma(s.ultima)}, ${s.cartao}` : `Sem cobranças, ${s.cartao}`, false, { "data-foco": `assinatura-${s.id}`, onclick: () => janelaAssinatura(s) }))));
}

/** `itensDa`: lê as compras da fatura de um cartão; devolve a lista ou um texto enquanto não chega. */
function proximas(ativos, itensDa) {
  const agora = estado.hoje.slice(0, 7), meses = Array.from({ length: SEGUINTES + 1 }, (_, k) => somarMes(agora, k)), daqui = ativos.filter((c) => !so || c.id === Number(so));
  if (!meses.includes(mesAberto)) mesAberto = meses.find((m) => daqui.some((c) => c.faturas.some((f) => f.mes === m && f.resto > 0))) ?? agora;
  const soma = (m) => daqui.flatMap((c) => c.faturas.filter((f) => f.mes === m)).reduce((t, f) => ({ total: t.total + f.total, fixo: t.fixo + f.assinaturas, outras: t.outras + f.detalhado - f.assinaturas, falta: t.falta + f.falta }), { total: 0, fixo: 0, outras: 0, falta: 0 });
  const fs = meses.map(soma), maior = Math.max(1, ...fs.map((f) => f.total)), qual = h("select", { "data-foco": "cartao-as", onchange: () => { so = qual.value; redesenhar(); } }, h("option", { value: "" }, "Todos os cartões"), ativos.map((c) => h("option", { value: c.id }, c.nome)));
  qual.value = so;
  const lidas = daqui.filter((c) => c.faturas.some((f) => f.mes === mesAberto && f.compras)).map((c) => itensDa(c, mesAberto)), texto = lidas.find((l) => l.texto)?.texto;
  const itens = lidas.flatMap((l) => l.l ?? []).sort((a, b) => a.data_da_compra.localeCompare(b.data_da_compra)), f = fs[meses.indexOf(mesAberto)];
  const parte = (v, classe) => v > 0 && h("i", { class: classe, vars: { "--h": v / maior } });
  return h("section", { class: "proximas" }, titulo("Próximas faturas", h("span", {}, "Toque num mês")),
    ativos.length > 1 && campo("Cartão", qual),
    h("div", { class: "meses-as", role: "group", "aria-label": "Próximas faturas" }, meses.map((m, k) => h("button", { "aria-pressed": String(m === mesAberto), "aria-label": `Fatura de ${nomeDoMes(m)}: ${brl(fs[k].total)}`, "data-foco": `mes-as-${m}`, onclick: () => { mesAberto = m; redesenhar(); } },
      h("b", {}, inteiro(fs[k].total)), parte(fs[k].falta, "falta-l"), parte(fs[k].outras, ""), parte(fs[k].fixo, "fixo"), h("span", {}, nomeDoMes(m).slice(0, 3))))),
    h("p", { class: "chave-as" }, h("span", {}, h("i", { class: "fixo" }), "Assinaturas"), h("span", {}, h("i"), "Outras compras"), fs.some((x) => x.falta > 0) && h("span", {}, h("i", { class: "falta-l" }), "Sem detalhe")),
    titulo(`Fatura de ${nomeDoMes(mesAberto)}`, h("span", {}, brl(f.total))),
    h("div", { class: "itens-f" }, texto ? h("p", { class: "apoio" }, texto) : itens.length ? itens.map((i) => linha(`${i.descricao || i.categoria || "Compra no cartão"}${i.vezes > 1 ? `, ${i.parcela} de ${i.vezes}` : ""}`, -i.valor,
      `${i.data_da_compra > estado.hoje ? "Prevista para" : i.assinatura_id ? "Cobrada em" : "Comprada em"} ${ddmm(i.data_da_compra)}, ${i.cartao}`, i.assinatura_id, { "data-foco": `item-as-${i.compra_id}-${i.parcela}`, onclick: () => janelaLancamento({ l: i }) })) : h("p", { class: "apoio" }, f.total ? "Nenhuma compra lançada nesta fatura." : "Nada nesta fatura ainda.")));
}

export const assinaturasEFaturas = (ativos, itensDa) => h("div", { class: "duas-as" }, lista(), proximas(ativos, itensDa));
