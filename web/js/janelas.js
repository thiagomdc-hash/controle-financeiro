// Janelas de incluir e editar.
import { abrirCobranca, listarFins } from "./assinaturas.js";
import { camposDaConta } from "./banco.js";
import { comCalendario } from "./campos.js";
import { janelaCartao } from "./cartoes.js";
import { contasAtivas, descartar, estado, mudar, podeMudar, salvarNovo } from "./estado.js";
import { cobrancas, parcelar, proximo, vencimento } from "./fatura.js";
import { campoSituacao } from "./situacao.js";
import { contaPorId, escolhaDeConta, gravarTransferencia, quemRecebe, secaoDeTipos, trocaDeContas, textoPorId } from "./tipos.js";
import { $, api, avisar, brl, centavos, ddmm, diasEntre, h, nomeDoMes, partes, plural, somarMes, valoresEscondidos } from "./util.js";

let focoAoVoltar = null, tela = "";
/** Depois de redesenhar, devolve o foco a quem abriu a janela. Enquanto ele não está na tela, ou se saiu dela, o foco fica no título. */
export function devolverFoco() {
  if (!focoAoVoltar || $("dialog[open]")) return;
  const titulo = $("h1");
  if (![document.body, null, tela === location.hash ? titulo : null].includes(document.activeElement)) return;
  const el = $(`[data-foco="${CSS.escape(focoAoVoltar)}"]`);
  (el ?? titulo)?.focus({ preventScroll: true });
  if (el) focoAoVoltar = null;
}

/** `salvar` lança erro para manter a janela aberta com a mensagem. */
/** `noAparelho`: o que ainda não foi enviado. Quem só vê abre as outras janelas sem poder mudar nada. */
export function janela({ titulo, campos, salvar, rotulo = "Salvar", excluir, solida, larga, marca, noAparelho }) {
  if (!podeMudar() && !noAparelho) {
    if (salvar) { campos = h("fieldset", { class: "travado", disabled: true }, campos); titulo = titulo.replace(/^Editar/, "Ver"); }
    salvar = excluir = null;
  }
  focoAoVoltar = document.activeElement?.dataset?.foco || focoAoVoltar;
  tela = location.hash;
  let salvando = false;
  const erro = h("p", { class: "erro", role: "alert", hidden: true });
  const botao = salvar && h("button", { class: "btn primary" }, rotulo);
  const fechar = () => d.close();
  const tentar = async (acao) => {
    erro.hidden = true;
    salvando = true;
    d.querySelectorAll(".actions button").forEach((b) => { b.disabled = true; });
    try { if (await acao() !== false) fechar(); } catch (e) {
      erro.textContent = e.message; erro.hidden = false;
      if (!d.open) avisar(e.message); // o navegador fecha a janela no segundo Esc, mesmo salvando
    }
    salvando = false;
    d.querySelectorAll(".actions button").forEach((b) => { b.disabled = false; });
  };
  const d = h("dialog", { "aria-label": titulo, ...((solida || larga) && { class: larga ? "solida larga" : "solida" }) },
    h("form", { novalidate: true, onsubmit: (e) => { e.preventDefault(); if (salvar && !botao.disabled) tentar(salvar); } },
      h("h2", {}, marca, titulo), campos, erro,
      h("div", { class: "actions" },
        excluir && h("button", { type: "button", class: "btn danger", onclick: () => tentar(excluir.acao) }, excluir.rotulo),
        h("button", { type: "button", class: "btn", onclick: fechar }, salvar ? "Cancelar" : "Fechar"), botao)));
  d.addEventListener("cancel", (e) => { if (salvando && e.target === d) e.preventDefault(); });
  d.addEventListener("close", () => {
    const a = $("#aviso", d);
    if (a) document.body.append(a);
    d.remove();
    devolverFoco();
  });
  document.body.append(d);
  d.showModal();
  return d;
}

export const campo = (rotulo, el) => h("label", { class: "field" }, rotulo, el);

/** Com os valores escondidos, o que já vem preenchido não aparece. O que a pessoa digita num campo vazio, sim. */
export function campoValor(inicial, mais = { class: "dinheiro" }) {
  const el = h("input", { type: inicial && valoresEscondidos() ? "password" : "text", ...mais, inputmode: "numeric", autocomplete: "off", placeholder: "0,00", value: inicial ? partes(inicial).join(",") : "" });
  el.addEventListener("input", () => { const c = centavos(el.value); el.value = c ? partes(c).join(",") : ""; });
  return el;
}

/** Escolha exclusiva, em texto simples. */
export function opcoes(rotulo, lista, atual, aoTrocar = () => {}) {
  const el = h("div", { class: "options", role: "group", "aria-label": rotulo }, lista.map(([v, nome]) =>
    h("button", { type: "button", "aria-pressed": String(v === atual), onclick: () => {
      el.valor = v;
      [...el.children].forEach((b, i) => b.setAttribute("aria-pressed", String(lista[i][0] === v)));
      aoTrocar(v);
    } }, nome)));
  el.valor = atual;
  return el;
}
export const grupo = (rotulo, el) => h("div", { class: "grupo" }, h("span", {}, rotulo), el);

function escolha(lista, atual, vazio) {
  const el = h("select", {}, vazio && h("option", { value: "" }, vazio), lista.map((i) => h("option", { value: i.id }, i.nome)));
  el.value = atual ?? (vazio ? "" : lista[0]?.id);
  if (!el.value && !vazio) { // o que estava escolhido não existe mais: a pessoa decide, o app não adivinha
    el.prepend(h("option", { value: "", disabled: true }, "Escolha"));
    el.value = "";
  }
  return el;
}

function campoSaldo(inicial) {
  const valor = campoValor(Math.abs(inicial));
  const sinal = opcoes("Situação do saldo", [[1, "Positivo"], [-1, "Negativo"]], inicial < 0 ? -1 : 1);
  return { campos: [campo("Saldo em reais", valor), sinal], ler: () => centavos(valor.value) * sinal.valor || 0 };
}

// ---------- lançamento ----------

export const NOMES_DE_TIPO = { gasto: "Gasto", receita: "Receita", transferencia: "Transferência", ajuste: "Ajuste de saldo" };

/** O que ajuda a escolher cada origem. As que a pessoa criou não têm explicação. */
const ORIGENS = {
  "Salário": "Salário, pró-labore ou aposentadoria.", "Trabalho extra": "Freelance, comissão ou bico.",
  "Juros e dividendos": "O que caiu na conta. O que rende dentro do investimento o app já calcula em Investimentos.",
  "Aluguel": "Aluguel que você recebe.", "Venda": "Algo seu que você vendeu.", "Presente ou ajuda": "Dinheiro que alguém deu.", "Outras receitas": "Qualquer outra entrada.",
};
const REEMBOLSO = "reembolso";
const DICAS = { gasto: "Ex.: Padaria", receita: "Ex.: nome da empresa", transferencia: "Opcional" };
const dma = (iso) => `${ddmm(iso)}/${iso.slice(0, 4)}`;

/** A diferença entre pagar e vencer, só quando ela existe. */
export function diferenca(vence, pago) {
  const d = vence && pago ? diasEntre(vence, pago) : 0;
  return d ? `${plural(Math.abs(d), "dia", "dias")} ${d > 0 ? "depois" : "antes"} do vencimento` : "";
}
/** O dia em que foi digitado. Quem preenche é o app. */
function diaLancado(l, dia) {
  const sem = l && !l.lancado_em;
  return h("dl", { class: "datas" }, h("div", {}, h("dt", {}, "Lançado em"), h("dd", {}, sem ? "Não registrado" : dma(l?.lancado_em ?? dia ?? estado.hoje), h("small", {}, sem ? "Foi lançado antes de o app guardar este dia" : "Preenchido pelo app"))));
}

/** Sem argumento, inclui. Com `l`, edita o que está no servidor. Com `pendente`, corrige um recusado. */
export function janelaLancamento({ l, pendente, tipo: comecaEm, assinatura } = {}) {
  if (l?.assinatura_id) return abrirCobranca(l);
  const contas = contasAtivas();
  if (!contas.length && !(comecaEm && estado.partesLivres.some((p) => p.tem))) {
    if (estado.semRede) return avisar("Inclua uma conta quando a internet voltar.");
    avisar("Inclua uma conta antes do primeiro lançamento.");
    return janelaIncluirConta();
  }
  if (l?.tipo === "ajuste") return pagamentoDeFatura(l);
  const compra = Boolean(l?.compra_id), entrou = l?.tipo === "transferencia" && l.valor > 0;
  const base = compra ? { tipo: "gasto", valor: l.valor_da_compra, data: l.data_da_compra, descricao: l.descricao, categoria_id: l.categoria_id, cartao_id: l.cartao_id, vezes: l.vezes }
    : l ? { tipo: l.tipo, valor: Math.abs(l.valor), data: l.data, vencimento: l.vencimento, previsto: l.situacao === "previsto", agendado: Boolean(l.agendado), descricao: l.descricao, categoria_id: l.categoria_id, reembolso: Boolean(l.reembolso),
      conta_id: entrou ? l.outra_conta_id : l.conta_id, destino_id: l.tipo === "transferencia" ? (entrou ? l.conta_id : l.outra_conta_id) : null }
      : { ...pendente?.corpo };
  // Um código por janela aberta: tocar duas vezes em Salvar não grava duas vezes
  const pedido = crypto.randomUUID();
  base.terceiro = l?.terceiro || pendente?.corpo.terceiro || "";
  let tipo = base.terceiro && !estado.semRede ? "transferencia" : base.tipo ?? comecaEm ?? "gasto", forma = base.cartao_id || assinatura ? "cartao" : "conta", modo = base.vezes > 1 ? "parcelado" : assinatura ? "assinatura" : "vista", repete = "mes";
  let espera;
  const daPessoa = new Set(); // as listas em que alguém já escolheu: o app não sugere por cima nem apaga

  const valor = campoValor(base.valor), descricao = h("input", { autocomplete: "off", maxlength: 80, value: base.descricao ?? "" });
  // Gasto na conta e receita dizem a situação: o dia do pagamento ou do agendamento e o vencimento são campos separados
  const simples = base.tipo === "transferencia" || base.terceiro, s = simples || !base.previsto ? "pago" : base.agendado ? "agendado" : "aberto";
  const datas = campoSituacao({ tipo: base.tipo, s, pago: s === "pago" ? base.data : undefined, agendado: s === "agendado" ? base.data : undefined, vencimento: base.vencimento || (s === "aberto" ? base.data : undefined),
    desde: s === "agendado" && base.data < estado.hoje ? base.data : undefined }, () => ver()), data = datas.campos.pago;
  const daSituacao = h("h3", {}), resumo = h("div", { class: "entra", role: "status" }), dica = h("span", { class: "dica", role: "status" });
  const osGastos = () => estado.categorias.filter((c) => c.tipo === "gasto" && (!c.arquivada || c.id === base.categoria_id)), gastos = osGastos(), origens = estado.categorias.filter((c) => c.tipo === "receita" && (!c.arquivada || c.id === base.categoria_id));
  const ehReceita = base.tipo === "receita" && !base.reembolso;

  // gasto: categoria e forma de pagamento
  const categoria = escolha(gastos, base.tipo === "gasto" ? base.categoria_id : null, "Sem categoria"), novaCategoria = h("button", { type: "button", class: "link", onclick: () => janelaCategoria("gasto", null, (nova) => {
    categoria.replaceChildren(h("option", { value: "" }, "Sem categoria"), ...osGastos().map((c) => h("option", { value: c.id }, c.nome)));
    categoria.value = nova.id; daPessoa.add(categoria); dica.textContent = "";
  }) }, "Nova categoria");
  const blocoCategoria = h("div", {}, h("div", { class: "pair nova" }, campo("Categoria", categoria), !estado.semRede && novaCategoria), dica);
  const deFora = !l && !pendente, contaDoGasto = escolhaDeConta({ conta_id: base.conta_id, nova: deFora }), cartao = h("select", {}), vezes = h("select", { class: "grade seis" }, Array.from({ length: 23 }, (_, k) => h("option", { value: k + 2 }, k + 2, h("span", {}, " vezes"))));
  const daConta = h("div", {}, !l && h("p", { class: "apoio nota" }, "Débito, Pix, boleto ou dinheiro."), contaDoGasto), blocoVezes = campo("Parcelas", vezes), doCartao = h("div", {}), campoCartao = campo("Cartão", cartao);
  const cadastrar = h("button", { type: "button", class: "link novo", onclick: () => janelaCartao(null, (id) => { listarCartoes(id); ver(); }) }, "Cadastrar cartão");
  function listarCartoes(id) {
    const lista = estado.cartoes.filter((c) => !c.arquivado || c.id === base.cartao_id);
    cartao.replaceChildren(...lista.map((c) => h("option", { value: c.id }, c.nome)));
    if (id && lista.some((c) => c.id === id)) cartao.value = id;
    campoCartao.hidden = !lista.length;
  }
  listarCartoes(base.cartao_id);
  if (base.vezes > 1) vezes.value = base.vezes;
  // a assinatura entra sozinha em cada fatura. Precisa de internet, e a compra que já existe não vira assinatura
  const podeRepetir = !l && !pendente && !estado.semRede, ate = h("select", {}), seRepete = () => noCartao() && modo === "assinatura";
  const blocoRepete = h("div", {}, grupo("Repete", opcoes("Repete", [["mes", "Todo mês"], ["ano", "Todo ano"]], repete, (v) => { repete = v; ver(); })), campo("Até quando", ate));
  doCartao.append(h("div", { class: "pair" }, campoCartao, !estado.semRede && !l && cadastrar), opcoes("Como pagou", [["vista", "À vista"], ["parcelado", "Parcelado"], ...(podeRepetir ? [["assinatura", "Assinatura"]] : [])], modo, (v) => { modo = v; ver(); }), blocoVezes, blocoRepete);
  const pagamento = h("div", { class: "forma" }, h("h3", {}, "Forma de pagamento"), !l && opcoes("Forma de pagamento", [["conta", "Sai da conta"], ["cartao", "Cartão de crédito"]], forma, (v) => { forma = v; ver(); }), daConta, doCartao);

  // receita: de onde veio
  const origem = h("select", {}, h("option", { value: "", disabled: !(l && !base.categoria_id) }, l && !base.categoria_id ? "Não informado" : "Escolha"), origens.map((c) => h("option", { value: c.id }, c.nome)), h("option", { value: REEMBOLSO }, "Reembolso"));
  origem.value = base.reembolso ? REEMBOLSO : ehReceita ? base.categoria_id ?? "" : "";
  const devolve = escolha(gastos, base.reembolso ? base.categoria_id : null, "Escolha"), blocoDevolve = campo("Devolve um gasto de", devolve), contaDaReceita = escolhaDeConta({ titulo: "Entra em", qual: "que recebe", conta_id: base.conta_id, nova: deFora }), explica = h("p", { class: "apoio nota" });
  // com internet, a conta e o tipo são dois campos. Sem ela, só as contas que o aparelho conhece
  const recebe = !estado.semRede && quemRecebe({ conta_id: base.conta_id, nova: deFora, aoMudar: () => { const id = recebe.conta_id(); if (id) contaDoGasto.value = sai.value = id; ver(); } });
  const receita = h("div", {}, campo("De onde veio", origem), explica, blocoDevolve, recebe ? recebe.el : contaDaReceita);

  // transferência. Com internet, escolhe também o tipo de cada lado. Sem ela, só as contas que o aparelho conhece
  const sai = escolhaDeConta({ titulo: "De", qual: "de origem", conta_id: base.conta_id, nova: deFora }), destino = escolhaDeConta({ titulo: "Para", qual: "de destino", conta_id: base.destino_id ?? contas.find((c) => String(c.id) !== sai.value)?.id });
  const troca = !estado.semRede && trocaDeContas({ valor, data, corrigindo: Boolean(l), terceiro: base.terceiro, aoMudar: () => { ver(); sugerir(); }, ...((base.tipo === "transferencia" || base.terceiro) && { de_id: base.conta_id, para_id: base.destino_id }) });
  const transferencia = troca ? troca.el : h("div", {}, sai, destino);
  /** O que vai para a conta de um terceiro é gasto: tem categoria. */
  const comoGasto = () => tipo === "gasto" || (tipo === "transferencia" && Boolean(troca) && troca.terceiro());
  const noCartao = () => tipo === "gasto" && forma === "cartao";
  /** Transferência e cartão têm uma data só. O vencimento do cartão sai do cartão. */
  const duasDatas = () => tipo !== "transferencia" && !noCartao(), dia = () => datas.dia();

  /** O que acontece com o saldo, antes de salvar. */
  function contaFicaria(id, sinal) {
    const c = contas.find((x) => String(x.id) === id), v = centavos(valor.value), aberta = c?.abertura?.mes;
    if (l || !v || c?.saldo === undefined) return "";
    if (aberta && dia() < `${aberta}-01`) return ["O saldo de ", contaPorId(c.id), ` já parte da abertura de ${nomeDoMes(aberta)}, e não muda.`];
    return [contaPorId(c.id), `: ${brl(c.saldo)} → ${brl(c.saldo + sinal * v)}`];
  }
  const efeito = () => recebe.efeito(l ? 0 : centavos(valor.value), dia(), origens.some((c) => String(c.id) === origem.value && c.rende));
  function explicarCartao() {
    const c = estado.cartoes.find((x) => String(x.id) === cartao.value), v = centavos(valor.value), q = modo === "vista" ? 1 : Number(vezes.value);
    if (!c) return [h("b", {}, "Nenhum cartão ainda"), "Cadastre um, com o dia do vencimento e o melhor dia de compra."];
    if (modo === "assinatura") {
      const n = Number(data.value.slice(8));
      return [h("b", {}, repete === "ano" ? `Entra sozinha todo ano, em ${ddmm(data.value)}` : `Entra sozinha todo mês, no dia ${n}`),
        h("ul", {}, cobrancas(data.value, repete, ate.value, 3).map((d) => h("li", {}, h("span", {}, `Cobrança de ${repete === "ano" ? dma(d) : ddmm(d)}, vence em ${ddmm(vencimento(c, d))}`), h("span", {}, v > 0 && brl(v))))),
        n > 28 && repete === "mes" && h("span", { class: "linha-aviso" }, "Nos meses mais curtos, vale o último dia."), h("span", { class: "linha-aviso" }, "O saldo da conta só muda quando você pagar a fatura.")].filter(Boolean);
    }
    if (data.value > estado.hoje) return [h("b", {}, "Escolha a data em que comprou"), "No cartão, a data não pode ser futura."];
    // corrigir só o valor ou as parcelas não troca a fatura em que a compra já está
    const ja = compra && c.id === base.cartao_id && data.value === base.data ? somarMes(l.fatura, 1 - l.parcela) : "", ficou = ja && ja !== vencimento(c, data.value).slice(0, 7);
    const ps = parcelar(c, v, q, data.value, ja), antes = proximo(c.melhor, data.value).slice(0, 7) === data.value.slice(0, 7);
    return [h("b", {}, `${q > 1 ? "A primeira entra" : "Entra"} na fatura que vence em ${dma(ps[0].vence)}`),
      `${ficou ? "A compra continua na fatura em que já estava." : antes ? `A compra é antes do dia ${c.melhor}, o melhor dia: entra no próximo vencimento.` : `A compra é no melhor dia (${c.melhor}) ou depois dele: fica para o vencimento seguinte.`} O saldo da conta só muda quando você pagar a fatura.`,
      h("span", { class: "linha-aviso" }, q > 1 ? "Cada parcela conta nos gastos do mês em que a fatura dela vence." : `Conta nos gastos de ${nomeDoMes(ps[0].vence.slice(0, 7))}, o mês em que a fatura vence.`),
      q > 1 && v >= q && h("ul", {}, ps.slice(0, 3).map((p) => h("li", {}, h("span", {}, `${p.numero} de ${q}, vence em ${dma(p.vence)}`), h("span", {}, brl(p.valor)))),
        q > 3 && h("li", {}, h("span", {}, `Mais ${q - 3}, até ${nomeDoMes(ps.at(-1).vence.slice(0, 7))} de ${ps.at(-1).vence.slice(0, 4)}`), h("span", {}, `${brl(ps[1].valor)} cada`)))];
  }
  function ver() {
    const quando = dia(), futura = quando > estado.hoje, feito = datas.qual() === "pago", reembolso = origem.value === REEMBOLSO, tr = tipo === "transferencia";
    blocoCategoria.hidden = !comoGasto();
    pagamento.hidden = tipo !== "gasto"; daConta.hidden = noCartao(); doCartao.hidden = !noCartao(); blocoVezes.hidden = modo !== "parcelado"; blocoRepete.hidden = modo !== "assinatura";
    if (seRepete() && data.value) listarFins(ate, data.value, repete);
    receita.hidden = tipo !== "receita"; blocoDevolve.hidden = !reembolso;
    transferencia.hidden = !tr;
    datas.pintar(tipo, seRepete() ? "Primeira cobrança" : noCartao() ? "Comprado em" : tr ? "Data" : "");
    daSituacao.textContent = duasDatas() ? "Situação" : "Data";
    descricao.placeholder = DICAS[tipo];
    explica.textContent = reembolso ? "Devolve um gasto: diminui os gastos do mês, em vez de contar como receita." : ORIGENS[origem.selectedOptions[0]?.textContent] ?? "";
    explica.hidden = !explica.textContent;
    const linhas = (...l) => l.filter(Boolean).map((x) => h("span", { class: "linha-aviso" }, x)), receitaMesmo = tipo === "receita" && !reembolso;
    const devolvido = reembolso && devolve.value && `Diminui os gastos em ${devolve.selectedOptions[0].textContent}. Não conta como receita.`;
    const atraso = duasDatas() && feito && diferenca(datas.vence(), data.value), mes = quando && nomeDoMes(quando.slice(0, 7));
    const textos = !quando ? [] : noCartao() ? explicarCartao()
      : tr ? (!troca && futura ? [h("b", {}, "Fica previsto para essa data")] : [])
      : !feito ? [...datas.explicar(), linhas(devolvido)]
      : futura ? [h("b", {}, "Esta data ainda não chegou"), tipo === "receita" ? "Escolha A receber." : "Escolha Em aberto ou Agendado."]
      : [h("b", {}, reembolso ? `Diminui os gastos de ${mes}` : `Conta ${receitaMesmo ? "nas receitas" : "nos gastos"} de ${mes}`), linhas(atraso && `${tipo === "receita" ? "Recebido" : "Pago"} ${atraso}.`, ...(tipo === "receita" && recebe ? efeito() : [contaFicaria(tipo === "receita" ? contaDaReceita.value : contaDoGasto.value, tipo === "receita" ? 1 : -1)]), devolvido)];
    resumo.replaceChildren(...h("div", {}, textos).childNodes);
  }
  function sugerir() {
    clearTimeout(espera);
    const qual = comoGasto() ? "gasto" : tipo, el = qual === "receita" ? origem : categoria;
    if (daPessoa.has(el) || qual === "transferencia" || estado.semRede) return;
    const texto = descricao.value.trim(), por = (id) => { el.value = id ?? ""; if (!el.value) el.value = ""; dica.textContent = id && el === categoria ? "Sugerida pelos lançamentos anteriores" : ""; ver(); };
    if (!texto) return por(null);
    espera = setTimeout(async () => {
      const r = await api("GET", `sugestao?${new URLSearchParams({ tipo: qual, descricao: texto })}`).catch(() => null);
      if (r && !daPessoa.has(el) && qual === (comoGasto() ? "gasto" : tipo) && texto === descricao.value.trim()) por(r.categoria_id);
    }, 250);
  }
  if (l || pendente) daPessoa.add(ehReceita || base.reembolso ? origem : categoria);
  for (const el of [categoria, origem]) el.addEventListener("change", () => { daPessoa.add(el); dica.textContent = ""; });
  // a conta escolhida continua a mesma quando a pessoa troca o tipo
  for (const el of [contaDoGasto, contaDaReceita, sai]) el.addEventListener("change", () => {
    if (!el.value) return; // a escolha ainda está pela metade
    for (const x of [contaDoGasto, contaDaReceita, sai]) if (x !== el) x.value = el.value;
    if (recebe) recebe.por(el.value);
  });
  for (const el of [valor, contaDoGasto, contaDaReceita, origem, devolve, cartao, vezes, ate]) { el.addEventListener("input", ver); el.addEventListener("change", ver); }
  descricao.addEventListener("input", sugerir);
  const tipos = !l && opcoes("Tipo", ["gasto", "receita", "transferencia"].map((t) => [t, NOMES_DE_TIPO[t]]), tipo, (t) => { tipo = t; ver(); sugerir(); });
  ver();

  const falhar = (texto, el) => { el.focus(); throw new Error(texto); };
  const faltaConta = (c) => { if (!c.value) { const [el, texto] = c.falta(); falhar(texto, el); } };
  /** Grava a transferência pelos tipos das contas. Devolve as pontas quando ela pode ir pelo caminho comum, que espera no aparelho. */
  async function salvarTroca(comum) {
    const { texto, ...pontas } = troca.ler(), { de, para, terceiro } = pontas, categoria_id = terceiro && categoria.value ? Number(categoria.value) : null;
    if (l) {
      await api("PUT", `transferencias/${l.id}`, { ...pontas, ...comum, categoria_id });
      return mudar(() => {}, `${comum.descricao || terceiro || "Transferência"}: mudança salva`);
    }
    if (terceiro && de.conta_id) { // gasto comum com o nome de quem recebeu: também espera no aparelho se a internet cair
      await salvarNovo({ ...comum, conta_id: de.conta_id, destino_id: null, categoria_id, terceiro, tipo: "gasto", pedido, previsto: comum.data > estado.hoje }, comum.descricao || `Para ${terceiro}`);
    } else if (terceiro || !de.conta_id || !para.conta_id || para.tipo) await gravarTransferencia({ ...pontas, ...comum, categoria_id, pedido }, `${brl(comum.valor)} ${texto}`);
    else return { conta_id: de.conta_id, destino_id: para.conta_id }; // as duas já existem: se a internet cair agora, fica guardado no aparelho
    if (pendente) await descartar(pendente.pedido);
    return null;
  }

  async function salvar() {
    const comum = { valor: centavos(valor.value), data: dia(), descricao: descricao.value.trim() };
    if (!comum.valor) falhar("Digite um valor maior que zero.", valor);
    datas.conferir();
    const agora = datas.qual(), situacao = duasDatas() && { previsto: agora !== "pago", agendado: agora === "agendado", ...(agora !== "aberto" && { vencimento: datas.vence() }) };
    let corpo;
    if (tipo === "transferencia") {
      const pontas = troca ? await salvarTroca(comum) : { conta_id: Number(sai.value), destino_id: Number(destino.value) };
      if (typeof pontas !== "object") return pontas;
      if (!pontas) return;
      if (!troca) { faltaConta(sai); faltaConta(destino); }
      if (pontas.conta_id === pontas.destino_id) falhar("Escolha duas contas diferentes.", destino.querySelector("select"));
      corpo = { ...comum, ...pontas, categoria_id: null };
    } else if (tipo === "receita") {
      const reembolso = origem.value === REEMBOLSO, escolhida = reembolso ? devolve.value : origem.value;
      if (!escolhida && !(l && !reembolso && !base.categoria_id)) falhar(reembolso ? "Escolha qual gasto foi devolvido." : "Escolha de onde veio.", reembolso ? devolve : origem);
      if (!recebe) faltaConta(contaDaReceita);
      corpo = { ...comum, ...(recebe ? recebe.ler() : { conta_id: Number(contaDaReceita.value) }), categoria_id: Number(escolhida) || null, reembolso };
    } else if (noCartao()) {
      if (!cartao.value) falhar("Cadastre um cartão para continuar.", cadastrar);
      if (seRepete()) {
        const s = await api("POST", "assinaturas", { ...comum, cartao_id: Number(cartao.value), repete, fim: ate.value || null, categoria_id: Number(categoria.value) || null, pedido });
        return mudar(() => {}, `${s.descricao || "Assinatura"}: entra sozinha ${repete === "ano" ? "todo ano" : "todo mês"}`, () => api("DELETE", `assinaturas/${s.id}`));
      }
      if (comum.data > estado.hoje) falhar("A compra no cartão não pode ter data futura.", data);
      corpo = { ...comum, cartao_id: Number(cartao.value), vezes: modo === "vista" ? 1 : Number(vezes.value), categoria_id: Number(categoria.value) || null };
      if (comum.valor < corpo.vezes) falhar("O valor é baixo demais para dividir assim.", valor);
    } else {
      faltaConta(contaDoGasto);
      corpo = { ...comum, conta_id: Number(contaDoGasto.value), categoria_id: Number(categoria.value) || null };
      if (base.terceiro) corpo.terceiro = base.terceiro;
    }
    Object.assign(corpo, situacao);
    const nome = corpo.descricao || (tipo === "receita" ? origem.selectedOptions[0].textContent : NOMES_DE_TIPO[tipo]);
    if (l) {
      await api("PUT", compra ? `compras/${l.compra_id}` : `lancamentos/${l.id}`, corpo);
      return mudar(() => {}, `${nome}: mudança salva`);
    }
    const novo = { previsto: corpo.data > estado.hoje, ...corpo, tipo, pedido, ...(base.lancado_em && { lancado_em: base.lancado_em }) };
    if (corpo.entra) { // a conta ainda não tem este tipo: ele nasce com o dinheiro, e isso precisa de internet
      const feito = await api("POST", "lancamentos", novo);
      await mudar(() => {}, `${nome}: ${brl(comum.valor)}${feito.situacao === "previsto" ? ", a receber" : ""}`, () => api("DELETE", `lancamentos/${feito.id}`));
    } else await salvarNovo(novo, nome);
    if (pendente) await descartar(pendente.pedido);
  }

  janela({
    noAparelho: Boolean(pendente),
    titulo: compra ? "Editar compra no cartão" : l ? `Editar ${NOMES_DE_TIPO[tipo].toLowerCase()}` : pendente ? "Corrigir lançamento" : "Incluir lançamento",
    campos: [
      pendente && h("p", { class: "erro" }, pendente.erro), tipos, campo("Valor em reais", valor), campo("Descrição", descricao),
      receita, transferencia, blocoCategoria, pagamento,
      h("div", { class: "forma" }, daSituacao, datas.el), resumo, diaLancado(l, base.lancado_em),
    ],
    salvar,
    excluir: l ? { rotulo: "Excluir", acao: () => (compra ? excluirCompra(l) : excluirLancamento(l)) } : pendente && { rotulo: "Descartar", acao: () => descartar(pendente.pedido) },
  });
  if (!l) valor.focus();
}

const excluirCompra = (l) => mudar(() => api("DELETE", `compras/${l.compra_id}`), `${l.descricao || "Compra"}: excluída${l.vezes > 1 ? `, com as ${l.vezes} parcelas` : ""}`,
  () => api("POST", `compras/${l.compra_id}/restaurar`));
const excluirLancamento = (l) => mudar(() => api("DELETE", `lancamentos/${l.id}`), `${l.descricao || NOMES_DE_TIPO[l.tipo]}: excluído`,
  () => api("POST", `lancamentos/${l.id}/restaurar`));

export function pagamentoDeFatura(l) {
  janela({
    titulo: l.fatura ? "Pagamento de fatura" : "Ajuste de saldo",
    campos: [h("p", { class: "apoio nota" }, l.fatura ? [`${brl(-l.valor)} de `, contaPorId(l.conta_id, l.conta), `, ${l.situacao === "previsto" ? "agendado para" : "no dia"} ${ddmm(l.data)}. Cartão ${l.cartao}, fatura de ${nomeDoMes(l.fatura)}. Não conta como gasto de novo, porque as compras já contaram.`]
      : [`${brl(l.valor)} em `, contaPorId(l.conta_id, l.conta), `, no dia ${ddmm(l.data)}. Não conta como gasto nem receita.`]), diaLancado(l)],
    excluir: { rotulo: "Excluir", acao: () => excluirLancamento(l) },
  });
}

export function janelaPendente(p) {
  if (p.erro) return janelaLancamento({ pendente: p });
  janela({
    titulo: "Aguardando envio", noAparelho: true,
    campos: h("p", { class: "apoio" }, `${p.corpo.descricao || NOMES_DE_TIPO[p.corpo.tipo]}, ${brl(p.corpo.valor)}. Está guardado neste aparelho e será enviado quando a internet voltar, com o app aberto.`),
    // Se já houve tentativa, o servidor pode ter gravado: descartar aqui não apagaria lá
    excluir: !p.tentado && { rotulo: "Descartar", acao: () => descartar(p.pedido) },
  });
}

// ---------- conta ----------

export const TIPOS_DE_CONTA = [["corrente", "Conta corrente"], ["carteira", "Dinheiro em espécie"], ["poupanca", "Poupança"], ["investimento", "Investimento"]];

/** Conta nova: o banco e tudo o que a pessoa tem nele, ou dinheiro em espécie. `acoes`: o que a página Contas sabe dos titulares. */
export function janelaIncluirConta(acoes) {
  const quem = camposDaConta(null, acoes ?? { titulares: [...new Set(contasAtivas().map((x) => x.titular).filter(Boolean))] });
  const tipos = secaoDeTipos([], { nova: true }), saldo = campoValor(0), data = h("input", { type: "date", max: estado.hoje, min: "2000-01-01", value: estado.hoje });
  const soCarteira = h("div", {}, campo("Saldo em reais", saldo), campo("Data desse saldo", comCalendario(data, estado.hoje)));
  const oQue = opcoes("O que é", [[false, "Banco"], [true, "Dinheiro em espécie"]], false, mostrar);
  function mostrar(sim) { quem.carteira(sim); tipos.el.hidden = sim; soCarteira.hidden = !sim; }
  mostrar(false);
  janela({
    titulo: "Incluir conta", campos: [oQue, quem.campos, tipos.el, soCarteira],
    async salvar() {
      const ficha = quem.ler(), { novos, data_inicial } = oQue.valor ? { novos: [{ tipo: "carteira", saldo: centavos(saldo.value) || 0 }], data_inicial: data.value } : tipos.ler();
      await api("POST", "cadastros", { ...ficha, tipos: novos, data_inicial });
      if (acoes) acoes.receber(await api("GET", "historico"));
      return mudar(() => {}, `${quem.chama()}: conta incluída`);
    },
  });
  quem.focar();
}

/** O que é só deste tipo: uso e saldo inicial. Banco, titular e agência ficam em Editar conta. */
export function janelaDetalhes(c, receber) {
  const uso = opcoes("Uso", [[true, "Dia a dia"], [false, "Guardado"]], c.dia_a_dia);
  const tipo = escolha(TIPOS_DE_CONTA.map(([id, n]) => ({ id, nome: n })), c.tipo);
  tipo.addEventListener("change", () => uso.children[["poupanca", "investimento"].includes(tipo.value) ? 1 : 0].click());
  const conectada = c.tipo === "investimento" && estado.investimentos.length > 0 && opcoes("Já aparece nos investimentos conectados?", [[true, "Sim"], [false, "Não"]], c.ja_conectada);
  const saldo = campoSaldo(c.saldo_inicial), data = h("input", { type: "date", max: estado.hoje, min: "2000-01-01", value: c.data_inicial });
  janela({
    titulo: "Tipo, uso e saldo inicial",
    campos: [
      h("p", { class: "apoio" }, contaPorId(c.id)), campo("Tipo", tipo), grupo("Uso", uso), conectada && grupo("Já aparece nos investimentos conectados?", conectada),
      c.abertura ? h("p", { class: "nota apoio" }, `O saldo parte da abertura de ${nomeDoMes(c.abertura.mes)}: ${brl(c.abertura.saldo)}. Para mudar, escolha o mês em Contas e toque em Corrigir este mês.`)
        : [h("p", { class: "nota apoio" }, "Saldo no dia em que a conta começou no app:"), saldo.campos, campo("Data do saldo inicial", comCalendario(data, estado.hoje))],
      h("button", { type: "button", class: "link", onclick: (e) => { e.target.closest("dialog").close(); janelaAjuste(c); } }, "Ajustar saldo"),
    ],
    async salvar() {
      await api("PUT", `contas/${c.id}`, { nome: c.titulo, tipo: tipo.value, dia_a_dia: uso.valor, saldo_inicial: c.abertura ? c.saldo_inicial : saldo.ler(), data_inicial: data.value });
      if (conectada && conectada.valor !== c.ja_conectada && tipo.value === "investimento") await api("POST", `contas/${c.id}/conectada`, { ja_conectada: conectada.valor });
      receber?.(await api("GET", "historico"));
      return mudar(() => {}, `${textoPorId(c.id)}: mudança salva`);
    },
  });
}

export function janelaAjuste(c) {
  const saldo = campoSaldo(c.saldo), pedido = crypto.randomUUID();
  janela({
    titulo: `Ajustar saldo: ${textoPorId(c.id)}`, rotulo: "Ajustar",
    campos: [h("p", { class: "apoio" }, `No app: ${brl(c.saldo)}. Digite quanto há de verdade. A diferença não conta como gasto nem receita.`), saldo.campos],
    async salvar() {
      await api("POST", `contas/${c.id}/ajuste`, { saldo_real: saldo.ler(), pedido });
      return mudar(() => {}, `${textoPorId(c.id)}: saldo ajustado`);
    },
  });
}

// ---------- categoria ----------

const NOMES_DAS_CORES = ["Azul", "Dourado", "Violeta", "Terracota", "Verde", "Rosa", "Turquesa", "Marrom", "Lilás", "Oliva", "Marinho", "Vermelho", "Cinza"];
export const nomeDaCor = (c) => NOMES_DAS_CORES[estado.cores.indexOf(c)] ?? "Cor montada por você";

/** Matiz e claridade viram um código. A força é fixa, para nenhuma categoria gritar. */
function codigoDaCor(matiz, claro) {
  const l = claro / 100, a = 0.48 * Math.min(l, 1 - l);
  return `#${[0, 8, 4].map((n) => { const k = (n + matiz / 30) % 12; return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, "0"); }).join("")}`;
}
function matizEClaridade(cor) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(cor.slice(i, i + 2), 16) / 255), M = Math.max(r, g, b), m = Math.min(r, g, b), d = M - m;
  return [d ? Math.round(60 * (M === r ? ((g - b) / d + 6) % 6 : M === g ? (b - r) / d + 2 : (r - g) / d + 4)) : 0, Math.round((M + m) * 50)];
}

/** As cores prontas e uma montada pela pessoa. Devolve `{ el, ler }`; `ler` lança erro se o código não serve. */
function escolhaDeCor(tipo, c, nome) {
  const dona = (x) => estado.categorias.find((y) => y.tipo === tipo && !y.arquivada && y.cor === x && y.id !== c?.id);
  let cor = c?.cor ?? estado.cores.find((x) => !dona(x)) ?? estado.cores[0], livre = !estado.cores.includes(cor);
  const matiz = h("input", { type: "range", class: "matiz", min: 0, max: 359 }), claro = h("input", { type: "range", class: "claro", min: 30, max: 75 }), codigo = h("input", { autocomplete: "off", maxlength: 7, spellcheck: "false" });
  const diz = h("p", { class: "diz-cor", role: "status" }), amostra = h("div"), lerCodigo = () => codigo.value.trim().toLowerCase().replace(/^#?/, "#");
  const montar = h("div", { class: "montar" }, campo("Cor", matiz), h("div", { class: "pair" }, campo("Mais escura ou mais clara", claro), campo("Código", codigo)));
  const prontas = estado.cores.map((x, i) => h("button", { type: "button", class: dona(x) && "usada", "aria-label": dona(x) ? `${NOMES_DAS_CORES[i]}, já usada em ${dona(x).nome}` : NOMES_DAS_CORES[i], vars: { "--c": x }, onclick: () => { cor = x; livre = false; ver(); } }));
  const outra = h("button", { type: "button", class: "outra", "aria-label": "Outra cor", onclick: () => { livre = true; acertar(); ver(); } });
  const acertar = () => { [matiz.value, claro.value] = matizEClaridade(cor); codigo.value = cor; };
  function ver() {
    const d = dona(cor);
    amostra.replaceChildren(h("span", { class: "tag", vars: { "--c": cor } }, nome.value.trim() || "Como fica"));
    diz.textContent = `${nomeDaCor(cor)}${d ? `. Já é a cor de ${d.nome}: as duas ficam iguais no gráfico.` : ""}`;
    montar.hidden = !livre;
    claro.style.setProperty("--m", matiz.value);
    outra.style.setProperty("--c", livre ? cor : "transparent");
    prontas.forEach((b, i) => b.setAttribute("aria-pressed", String(!livre && estado.cores[i] === cor)));
    outra.setAttribute("aria-pressed", String(livre));
  }
  for (const e of [matiz, claro]) e.addEventListener("input", () => { cor = codigoDaCor(Number(matiz.value), Number(claro.value)); codigo.value = cor; ver(); });
  codigo.addEventListener("input", () => { const x = lerCodigo(); if (/^#[0-9a-f]{6}$/.test(x)) { cor = x; [matiz.value, claro.value] = matizEClaridade(x); ver(); } });
  nome.addEventListener("input", ver);
  acertar();
  ver();
  return {
    el: h("div", { class: "forma" }, h("h3", {}, "Cor"), h("div", { class: "cores", role: "group", "aria-label": "Cor" }, prontas, outra), montar, diz, amostra),
    ler() {
      if (livre && lerCodigo() !== cor) { codigo.focus(); throw new Error("O código tem # e 6 letras ou números, como #60a2d8."); }
      return cor;
    },
  };
}

/** Só a categoria sem lançamentos sai. Desfazer cria outra igual. */
export const excluirCategoria = (c) => mudar(() => api("DELETE", `categorias/${c.id}`), `${c.nome}: categoria excluída`, async () => {
  const nova = await api("POST", "categorias", { nome: c.nome, cor: c.cor, tipo: c.tipo });
  if (c.arquivada) await api("POST", `categorias/${nova.id}/arquivar`);
});

/** `aoSalvar` recebe a categoria nova: é como a janela de lançamento já a deixa escolhida. */
export function janelaCategoria(tipo, c, aoSalvar) {
  const nome = h("input", { autocomplete: "off", maxlength: 60, placeholder: tipo === "gasto" ? "Ex.: Pets" : "Ex.: Pensão", value: c?.nome ?? "" }), cores = escolhaDeCor(tipo, c, nome);
  janela({
    titulo: `${c ? "Editar" : "Incluir"} categoria de ${tipo}`, campos: [campo("Nome", nome), cores.el, c && h("p", { class: "apoio nota" }, c.usos ? `Tem ${plural(c.usos, "lançamento", "lançamentos")}. Por isso, só dá para arquivar.` : "Não tem lançamentos: pode ser excluída.")],
    async salvar() {
      const cor = cores.ler();
      if (!nome.value.trim()) { nome.focus(); throw new Error("Dê um nome para a categoria."); }
      const nova = await api(c ? "PUT" : "POST", c ? `categorias/${c.id}` : "categorias", { nome: nome.value, cor, ...(!c && { tipo }) });
      await mudar(() => {}, `${nome.value.trim()}: categoria salva`);
      aoSalvar?.(nova);
    },
    excluir: c && (c.usos === 0 ? { rotulo: "Excluir", acao: () => excluirCategoria(c) } : { rotulo: "Arquivar", acao: () => mudar(() => api("POST", `categorias/${c.id}/arquivar`), `${c.nome}: arquivada`, () => api("POST", `categorias/${c.id}/reativar`)) }),
  });
  if (!c) nome.focus();
}
