// Cartões de crédito: as faturas em aberto, o cadastro e o pagamento. As regras estão em docs/plano-cartao.md.
import { assinaturasEFaturas } from "./assinaturas.js";
import { bancoDoNome, carregarBancos, logo } from "./banco.js";
import { comCalendario } from "./campos.js";
import { carregar, contasAtivas, estado, mudar, podeMudar } from "./estado.js";
import { vencimento } from "./fatura.js";
import { campo, campoValor, janela, janelaLancamento } from "./janelas.js";
import { contaPorId, escolhaDeConta, textoPorId } from "./tipos.js";
import { faixa, nomeDo, vazio } from "./telas.js";
import { api, avisar, brl, centavos, ddmm, diasNoMes, h, maiuscula, nomeDoMes, partes, plural, somarMes, valoresEscondidos } from "./util.js";

const redesenhar = () => dispatchEvent(new Event("redesenhar"));
const dma = (iso) => `${ddmm(iso)}/${iso.slice(0, 4)}`;
const doMes = (mes) => nomeDoMes(mes) + (mes.slice(0, 4) === estado.hoje.slice(0, 4) ? "" : ` de ${mes.slice(0, 4)}`);
export const emAberto = (c) => c.faturas.filter((f) => f.resto > 0);
const paga = (c) => c.tipo !== "investimento", quePagam = () => contasAtivas().filter(paga); // de onde uma fatura pode ser paga

// ---------- cadastro ----------

/** Para no primeiro campo da conta que falta escolher. */
function exigir(conta) {
  if (conta.value) return;
  const [el, texto] = conta.falta();
  el.focus();
  throw new Error(texto);
}

/** `depois` recebe o id do cartão novo. */
export function janelaCartao(c, depois) {
  const contas = quePagam();
  if (!contas.length) return avisar("Inclua uma conta antes: é dela que sai o pagamento da fatura.");
  const dias = () => Array.from({ length: 31 }, (_, k) => h("option", { value: k + 1 }, h("span", {}, "Dia "), k + 1));
  const nome = h("input", { autocomplete: "off", maxlength: 60, placeholder: "Ex.: Nubank, Itaú Visa", value: c?.nome ?? "" });
  const vence = h("select", { class: "grade" }, dias()), melhor = h("select", { class: "grade" }, dias()), conta = escolhaDeConta({ titulo: "Conta que paga a fatura", qual: "que paga", conta_id: contas.find((x) => x.id === c?.conta_id)?.id, nova: !c, serve: paga });
  const exemplo = h("div", { class: "entra", role: "status" });
  vence.value = c?.vence ?? 10; melhor.value = c?.melhor ?? 3;
  function ver() {
    const x = { vence: Number(vence.value), melhor: Number(melhor.value) }, mes = "2027-03";
    const noDia = `${mes}-${String(Math.min(x.melhor, diasNoMes(mes))).padStart(2, "0")}`, vespera = new Date(Date.parse(`${noDia}T12:00:00Z`) - 864e5).toISOString().slice(0, 10);
    exemplo.replaceChildren(h("b", {}, "Como fica, por exemplo"), h("ul", {}, [vespera, noDia].map((d) => h("li", {}, h("span", {}, `Compra em ${ddmm(d)}`), h("span", {}, `vence em ${ddmm(vencimento(x, d))}`)))));
  }
  for (const e of [vence, melhor]) e.addEventListener("change", ver);
  ver();
  janela({
    titulo: c ? "Editar cartão" : "Cadastrar cartão",
    campos: [campo("Nome do cartão", nome), h("div", { class: "pair" }, campo("Dia do vencimento", vence), campo("Melhor dia de compra", melhor)),
      h("p", { class: "apoio nota" }, "O melhor dia aparece no app ou na fatura do cartão. A partir dele, a compra só vence no mês seguinte."), exemplo,
      conta, h("p", { class: "apoio nota" }, "O app não pede o número do cartão.")],
    async salvar() {
      if (!nome.value.trim()) { nome.focus(); throw new Error("Dê um nome para o cartão."); }
      exigir(conta);
      const novo = await api(c ? "PUT" : "POST", c ? `cartoes/${c.id}` : "cartoes", { nome: nome.value, vence: Number(vence.value), melhor: Number(melhor.value), conta_id: Number(conta.value) });
      await carregar();
      depois?.(novo.id);
      avisar(c ? `${novo.nome}: mudança salva. O melhor dia vale para as próximas compras` : `${novo.nome}: cartão cadastrado`);
    },
    excluir: c && { rotulo: "Arquivar", acao: async () => {
      await api("POST", `cartoes/${c.id}/arquivar`);
      return mudar(() => {}, `${c.nome}: arquivado`, () => api("POST", `cartoes/${c.id}/reativar`));
    } },
  });
  nome.focus();
}

// ---------- pagamento ----------

export function janelaPagar(c, f) {
  const contas = quePagam(), pedido = crypto.randomUUID();
  const conta = escolhaDeConta({ titulo: "Sai de", qual: "que paga", conta_id: contas.find((x) => x.id === c.conta_id)?.id, serve: paga }), data = h("input", { type: "date", value: estado.hoje, min: "2000-01-01", max: "2100-12-31" });
  const antes = h("input", { type: "checkbox", onchange: () => ver() }), nota = h("p", { class: "apoio nota" }), deOnde = h("div", {}, conta, campo("Data", comCalendario(data, estado.hoje)));
  function ver() {
    deOnde.hidden = antes.checked;
    d.querySelector(".btn.primary").textContent = antes.checked ? "Marcar como paga" : data.value > estado.hoje ? "Agendar" : "Pagar";
    const x = contas.find((y) => String(y.id) === conta.value), futura = data.value > estado.hoje;
    nota.replaceChildren(...(antes.checked ? [ "Use só se o dinheiro já saiu da conta. A fatura conta como paga, e o saldo não muda."] : [...(futura ? ["Fica agendado, e o app pergunta se saiu. "] : x ? [contaPorId(x.id), `: ${brl(x.saldo)} → ${brl(x.saldo - f.resto)}. `] : []), `Conta nos gastos de ${doMes(f.mes)}, o mês em que a fatura vence.`]));
  }
  const d = janela({
    titulo: "Pagar fatura", rotulo: "Pagar",
    campos: [h("p", { class: "entra" }, h("b", {}, `${c.nome}, vence em ${dma(f.vence)}`), brl(f.resto), f.pago > 0 && `, além de ${brl(f.pago)} já pagos`), deOnde, h("label", { class: "na" }, antes, "Já paguei antes de usar o app"), nota],
    async salvar() {
      const caminho = `cartoes/${c.id}/faturas/${f.mes}`;
      if (antes.checked) {
        await api("POST", `${caminho}/quitar`);
        return mudar(() => {}, `${c.nome}: fatura de ${doMes(f.mes)} marcada como paga`, () => api("POST", `${caminho}/reabrir`, { valor: f.resto }));
      }
      exigir(conta);
      if (!data.value) { data.focus(); throw new Error("Escolha a data."); }
      const l = await api("POST", `${caminho}/pagar`, { conta_id: Number(conta.value), data: data.value, pedido });
      return mudar(() => {}, l.situacao === "previsto" ? `Pagamento agendado para ${ddmm(l.data)}` : `Fatura paga: ${brl(-l.valor)} saiu de ${textoPorId(l.conta_id, l.conta)}`, () => api("DELETE", `lancamentos/${l.id}`));
    },
  });
  for (const el of [data, conta]) { el.addEventListener("input", ver); el.addEventListener("change", ver); }
  ver();
}

// ---------- o valor da fatura ----------

const daFatura = (c, mes) => c.faturas.find((f) => f.mes === mes);
const venceEm = (c, mes) => `${mes}-${String(Math.min(c.vence, diasNoMes(mes))).padStart(2, "0")}`;
/** A fatura que vem: a primeira em aberto ou a do próximo vencimento. */
const aQueVem = (c) => emAberto(c)[0]?.mes ?? (venceEm(c, estado.hoje.slice(0, 7)) >= estado.hoje ? estado.hoje.slice(0, 7) : somarMes(estado.hoje.slice(0, 7), 1));

/** O que o banco cobrou. As compras lançadas ficam dentro desse valor. */
function janelaValor(c, mes = aQueVem(c)) {
  const agora = estado.hoje.slice(0, 7), meses = [...new Set([mes, ...Array.from({ length: 8 }, (_, k) => somarMes(agora, k - 1))])].sort();
  const qual = h("select", {}, meses.map((m) => h("option", { value: m }, `${maiuscula(nomeDoMes(m))} de ${m.slice(0, 4)}`))), lugar = h("div"), entra = h("div", { class: "entra", role: "status" });
  let valor;
  const gravar = (m, v) => () => api("PUT", `cartoes/${c.id}/faturas/${m}`, { valor: v });
  const d = janela({
    titulo: "Valor da fatura",
    campos: [h("p", { class: "apoio nota" }, c.nome), h("div", { class: "pair" }, campo("Fatura de", qual), lugar), entra],
    async salvar() {
      const v = centavos(valor.value), antes = daFatura(c, qual.value)?.informada ?? null;
      if (!v) { valor.focus(); throw new Error("Digite o valor da fatura."); }
      await gravar(qual.value, v)();
      return mudar(() => {}, `${c.nome}: fatura de ${doMes(qual.value)}, ${brl(v)}`, gravar(qual.value, antes));
    },
    excluir: { rotulo: "Tirar o valor", acao: async () => {
      const antes = daFatura(c, qual.value).informada;
      await gravar(qual.value, null)();
      return mudar(() => {}, `${c.nome}: a fatura de ${doMes(qual.value)} volta a ser a soma das compras`, gravar(qual.value, antes));
    } },
  });
  function ver() {
    const compras = daFatura(c, qual.value)?.detalhado ?? 0, v = centavos(valor.value), falta = v - compras;
    entra.replaceChildren(h("b", {}, `Vence em ${dma(venceEm(c, qual.value))}`), h("span", { class: "linha-aviso" }, `Compras lançadas: ${brl(compras)}`),
      v > 0 && h("span", { class: "linha-aviso" }, falta >= 0 ? `Sem detalhe: ${brl(falta)}. Diminui a cada compra que você lançar.` : `As compras passam ${brl(-falta)} do valor. Vale a soma delas.`));
  }
  function trocar() {
    const f = daFatura(c, qual.value);
    valor = campoValor(f?.informada);
    valor.addEventListener("input", ver);
    lugar.replaceChildren(campo("Valor em reais", valor));
    d.querySelector(".btn.danger").hidden = !f?.informada;
    ver();
  }
  qual.value = mes;
  qual.addEventListener("change", trocar);
  trocar();
  valor.focus();
}

/** A pessoa lançou a fatura inteira como gasto. Mostra o que muda antes de gravar. */
function janelaUsarGasto(g) {
  const ativos = estado.cartoes.filter((c) => !c.arquivado && !daFatura(c, g.mes)?.informada), qual = h("select", {}, ativos.map((c) => h("option", { value: c.id }, c.nome)));
  qual.value = g.cartao_id;
  const linha = (o_que, valor) => h("div", {}, h("dt", {}, o_que), h("dd", {}, valor));
  janela({
    titulo: "Usar como valor da fatura", rotulo: "Usar este valor",
    campos: [campo("Cartão", qual), h("dl", { class: "stats" }, linha(`Gasto de ${ddmm(g.data)}, que sai da lista`, brl(g.valor)), linha(`Valor da fatura de ${doMes(g.mes)}`, brl(g.valor))),
      h("p", { class: "apoio nota" }, "O total do mês e o saldo não mudam. Cada compra que você lançar no cartão passa a aparecer na categoria dela, dentro desse valor."),
      g.situacao === "realizado" && h("p", { class: "apoio nota" }, "O pagamento que já saiu da conta continua, agora como pagamento da fatura.")],
    async salvar() {
      const caminho = `cartoes/${qual.value}/faturas/${g.mes}`, r = await api("POST", `${caminho}/do-gasto`, { lancamento_id: g.id });
      return mudar(() => {}, `Fatura de ${doMes(g.mes)}: ${brl(g.valor)}`, () => api("POST", `${caminho}/desfazer-gasto`, { lancamento_id: g.id, pagamento_id: r.pagamento_id }));
    },
  });
}
const perguntasDaFatura = () => podeMudar() && estado.faturasComoGasto.map((g) => h("div", { class: "notice", vars: { "--c": "var(--partial)" } },
  `O gasto de ${brl(g.valor)} em ${ddmm(g.data)} parece ser a fatura inteira. Ele pode virar o valor da fatura, e as compras entram dentro dele. `,
  h("button", { class: "link", "data-foco": `usar-${g.id}`, onclick: () => janelaUsarGasto(g) }, "Ver o que muda")));

// ---------- em Hoje ----------

const SEGUINTES = 3, ALTURA = 78;
const comCompras = new Set();
const curto = (v) => (valoresEscondidos() ? "••••" : partes(Math.round(v / 100) * 100)[0]);

/** A fatura do mês e as três seguintes, no mesmo gráfico. Na coluna de agora, a parte clara é o que falta lançar. */
function umEmHoje(c) {
  const meses = Array.from({ length: SEGUINTES + 1 }, (_, k) => somarMes(estado.hoje.slice(0, 7), k)), vazia = (mes) => ({ mes, vence: venceEm(c, mes), total: 0, resto: 0, detalhado: 0, falta: 0, passou: 0, informada: null });
  const fs = meses.map((m) => daFatura(c, m) ?? vazia(m)), f = fs[0], maior = Math.max(1, ...fs.map((x) => x.total)), sim = comCompras.has(c.id), atrasada = f.resto > 0 && f.vence < estado.hoje;
  const quando = f.total > 0 && f.resto <= 0 ? (f.agendado > 0 ? "Pagamento agendado" : f.quitada ? "Marcada como paga" : "Paga") : `${atrasada ? "Venceu" : "Vence"} em ${ddmm(f.vence)}`;
  const coluna = (x, k) => h("div", { class: "col-h" }, h("b", {}, curto(x.total)), h("span", { class: "pilha", vars: { "--h": `${Math.max(2, Math.round(x.total / maior * ALTURA))}px` } },
    x.falta > 0 && h("i", { class: "falta-l", vars: { "--v": x.falta } }), (x.detalhado > 0 || !x.total) && h("i", { vars: { "--v": x.detalhado || 1 } })), h("span", { class: k === 0 && "agora-h" }, nomeDoMes(x.mes).slice(0, 3)));
  return h("div", { class: "cartao-h" },
    h("div", { class: "duas-h" },
      h("div", {}, h("div", { class: "cab-h" }, h("b", {}, c.nome), h("span", { class: atrasada && "bad" }, quando)),
        h("p", { class: "vlr" }, brl(f.total)),
        f.total > 0 ? h("ul", { class: "lg2" }, h("li", {}, h("i"), "Lançados", h("b", {}, brl(f.detalhado))), f.falta > 0 ? h("li", {}, h("i", { class: "falta-l" }), "Faltam", h("b", {}, brl(f.falta))) : f.informada && !f.passou && h("li", {}, "Tudo lançado"))
          : h("p", { class: "apoio" }, "Nenhum valor nesta fatura ainda."),
        f.passou > 0 && h("p", { class: "apoio bad" }, `As compras passam ${brl(f.passou)} do valor informado.`),
        h("button", { class: "link", "data-foco": `valor-h${c.id}`, "aria-label": `${f.informada ? "Mudar valor" : "Informar valor"} da fatura: ${c.nome}`, onclick: () => janelaValor(c, f.mes) }, f.informada ? "Mudar valor" : "Informar valor"),
        f.quitada && f.resto <= 0 && h("button", { class: "link reabre-h", "data-foco": `reabre-h${c.id}`, "aria-label": `Ainda não paguei a fatura: ${c.nome}`, onclick: () => mudar(() => api("POST", `cartoes/${c.id}/faturas/${f.mes}/reabrir`), `Fatura de ${doMes(f.mes)}: em aberto`) }, "Ainda não paguei")),
      h("div", {}, h("div", { class: "cab-h" }, h("b", {}, "Agora e depois"),
        h("button", { class: "abre-h", "aria-expanded": String(sim), "aria-label": `${sim ? "Fechar compras" : "Ver compras"}: ${c.nome}`, "data-foco": `compras-h${c.id}`, onclick: () => { comCompras[sim ? "delete" : "add"](c.id); redesenhar(); } }, sim ? "Fechar compras" : "Ver compras")),
        h("div", { class: "cols-h", role: "group", "aria-label": `Faturas de ${c.nome}` }, fs.map(coluna)))),
    sim && h("div", { class: "fat" }, itensDe(c, f), h("a", { class: "link", href: "#cartoes", "data-foco": `todas-h${c.id}` }, "Ver todas as faturas")));
}
export const cartoesEmHoje = () => [perguntasDaFatura(), estado.cartoes.filter((c) => !c.arquivado).map(umEmHoje)];

// ---------- a tela ----------

const MAIS = 4; // faturas em aberto à vista por cartão
let aberta = null, lidos = {}, lidoCom = null;

async function abrir(c, f) {
  const chave = `${c.id}|${f.mes}`;
  aberta = aberta === chave ? null : chave;
  redesenhar();
}
/** As compras de uma fatura, lidas quando ela se abre e de novo quando algo muda. */
function lerItens(c, mes) {
  const chave = `${c.id}|${mes}`;
  if (lidoCom !== estado.cartoes) { lidos = {}; lidoCom = estado.cartoes; }
  if (!lidos[chave]) {
    lidos[chave] = { texto: "Abrindo." };
    api("GET", `cartoes/${c.id}/faturas/${mes}`).then((l) => { lidos[chave] = { l }; }, (e) => { lidos[chave] = { texto: e.message }; }).then(redesenhar);
  }
  return lidos[chave];
}
function itensDe(c, f) {
  const { l, texto } = lerItens(c, f.mes);
  return l && !l.length ? h("p", { class: "apoio" }, "Nenhuma compra lançada nesta fatura.") : l ? h("ul", {}, l.map((i) => h("li", {}, h("button", { "data-foco": `item-${i.compra_id}-${i.parcela}`, onclick: () => janelaLancamento({ l: i }) }, h("span", {}, ddmm(i.data_da_compra)), h("b", {}, nomeDo(i)), h("span", {}, brl(-i.valor)))))) : h("p", { class: "apoio" }, texto);
}

function umaFatura(c, f, primeira) {
  const chave = `${c.id}|${f.mes}`, sim = aberta === chave, atrasada = f.vence < estado.hoje;
  return h("div", { class: "fat" },
    h("button", { "aria-expanded": String(sim), "data-foco": `fatura-${chave}`, onclick: () => abrir(c, f) }, h("span", {}, `Fatura de ${doMes(f.mes)}`),
      h("small", { class: atrasada && "bad" }, `${atrasada ? "Venceu" : "Vence"} em ${ddmm(f.vence)}, ${f.falta > 0 ? `${brl(f.falta)} sem detalhe` : plural(f.compras, "compra", "compras")}`), h("b", {}, brl(f.resto))),
    sim && [itensDe(c, f), f.pago > 0 && h("p", { class: "apoio" }, `${brl(f.pago)} já pagos nesta fatura.`), !primeira && h("button", { class: "link", "data-foco": `pagar-${chave}`, "aria-label": `Pagar a fatura de ${doMes(f.mes)}: ${c.nome}`, onclick: () => janelaPagar(c, f) }, "Pagar esta fatura")]);
}

function umCartao(c) {
  const fs = emAberto(c), pagas = c.faturas.filter((f) => f.resto <= 0 && f.pago > 0).reverse(), f = fs[0];
  return h("section", { class: "cartao" },
    h("div", { class: "cad cc" }, logo(bancoDoNome(c.nome), c.nome), h("span", { class: "quem-e" }, h("b", {}, c.nome), h("span", { class: "ban" }, `Vence dia ${c.vence}. Melhor dia de compra: ${c.melhor}`)),
      h("span", { class: "n tot" }, brl(f?.resto ?? 0), h("span", { class: "ban" }, f ? `${f.vence < estado.hoje ? "Venceu" : "Vence"} em ${ddmm(f.vence)}` : "Nada em aberto")),
      f ? h("button", { class: "link tra", "data-foco": `pagar-${c.id}`, "aria-label": `Pagar fatura: ${c.nome}`, onclick: () => janelaPagar(c, f) }, "Pagar fatura") : h("span", { class: "tra" }),
      h("button", { class: "link edi", "data-foco": `cartao-${c.id}`, "aria-label": `Editar: ${c.nome}`, onclick: () => janelaCartao(c) }, "Editar")),
    fs.slice(0, MAIS).map((x, k) => umaFatura(c, x, k === 0)),
    fs.length > MAIS && h("p", { class: "apoio resto" }, `Mais ${plural(fs.length - MAIS, "fatura", "faturas")}, até ${nomeDoMes(fs.at(-1).mes)} de ${fs.at(-1).mes.slice(0, 4)}.`),
    h("button", { class: "link resto", "data-foco": `valor-${c.id}`, "aria-label": `Valor da fatura: ${c.nome}`, onclick: () => janelaValor(c) }, "Informar o valor da fatura"),
    pagas.length > 0 && h("details", { class: "pagas" }, h("summary", { "data-foco": `pagas-${c.id}` }, "Faturas pagas"), h("ul", {}, pagas.slice(0, 12).map((x) => h("li", {}, h("span", {}, `Fatura de ${doMes(x.mes)}`), h("span", { class: "n" }, brl(x.total)),
      x.quitada ? h("button", { class: "link muda", "aria-label": `Reabrir: fatura de ${doMes(x.mes)}`, onclick: () => mudar(() => api("POST", `cartoes/${c.id}/faturas/${x.mes}/reabrir`), `Fatura de ${doMes(x.mes)}: em aberto`) }, "Reabrir") : h("span", { class: "apoio" }, "Paga"))))));
}

export function cartoes() {
  if (estado.semRede) return [faixa("Cartões", "Sem conexão"), h("div", { class: "cadastro" }, vazio("Sem conexão. As faturas aparecem de novo com a internet."))];
  carregarBancos(redesenhar);
  const ativos = estado.cartoes.filter((c) => !c.arquivado), arquivados = estado.cartoes.filter((c) => c.arquivado);
  return [
    faixa("Cartões", plural(ativos.length, "cartão", "cartões"), h("div", { class: "options" }, h("button", { "data-foco": "novo-cartao", onclick: () => janelaCartao() }, "Cadastrar cartão"), h("a", { class: "link", href: "#lancamentos", "data-foco": "volta" }, "Voltar"))),
    h("div", { class: "cadastro" }, perguntasDaFatura(), ativos.length ? [ativos.map(umCartao), assinaturasEFaturas(ativos, lerItens)] : vazio(podeMudar() ? "Nenhum cartão ainda. Cadastre o primeiro com o dia do vencimento e o melhor dia de compra." : "Nenhum cartão ainda."),
      arquivados.length > 0 && [h("h3", { class: "sub" }, "Arquivados"), h("ul", { class: "linhas" }, arquivados.map((c) => h("li", {}, h("div", { class: "linha" }, h("b", {}, c.nome)),
        h("button", { class: "link", "data-foco": `reativar-cartao-${c.id}`, "aria-label": `Reativar: ${c.nome}`, onclick: () => mudar(() => api("POST", `cartoes/${c.id}/reativar`), `${c.nome}: reativado`) }, "Reativar"))))]),
  ];
}
