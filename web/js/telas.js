// As telas. Cada função devolve o conteúdo do painel.
import { investimentosGravados } from "./investimentos.js";
import { contasAtivas, estado, meusPendentes, mudar, sair } from "./estado.js";
import { cartoesEmHoje, emAberto, janelaPagar } from "./cartoes.js";
import { devolverFoco, diferenca, excluirCategoria, janelaAjuste, janelaCategoria, janelaIncluirConta, janelaLancamento, janelaPendente, nomeDaCor, NOMES_DE_TIPO, TIPOS_DE_CONTA } from "./janelas.js";
import { compromissos, gastosPorCategoria, indicadores } from "./painel.js";
import { agenda, situacoesDoMes } from "./agenda.js";
import { saldosEContas } from "./saldos.js";
import { desenhoDa, dizSituacao, janelaSituacao, situacaoDe } from "./situacao.js";
import { finalidade } from "./tipos.js";
import { $, api, avisar, brl, ddmm, diaLongo, diasEntre, h, icone, maiuscula, nomeDoMes, partes, plural, somarMes, valoresEscondidos, versao } from "./util.js";

export const faixa = (titulo, resumo, ...resto) => h("div", { class: "band" }, h("h2", {}, titulo), resumo && h("span", {}, resumo), resto);
export const coluna = (titulo, acao, ...resto) => h("section", {}, h("header", {}, h("h3", {}, titulo), acao), resto);
const link = (texto, foco, onclick, extra = {}) => h("button", { class: "link", "data-foco": foco, onclick, ...extra }, texto);
export const vazio = (texto) => h("p", { class: "vazio" }, texto);
const linhaDeResumo = (rotulo, c, apoio) => h("div", {}, h("dt", {}, rotulo, apoio && h("small", {}, apoio)), h("dd", { class: c < 0 && "bad" }, brl(c)));
const semParcela = (l) => l.descricao || (l.terceiro ? `Para ${l.terceiro}` : l.tipo === "transferencia" ? finalidade(l.movimento)[0] : l.categoria || (l.compra_id ? "Compra no cartão" : NOMES_DE_TIPO[l.tipo]));
export const nomeDo = (l) => semParcela(l) + (l.vezes > 1 ? `, ${l.parcela} de ${l.vezes}` : "");
/** De onde saiu ou para onde foi: a conta, as duas contas ou o cartão. */
const ondeDe = (l) => (l.compra_id ? `Cartão ${l.cartao}` : l.tipo === "transferencia" ? `${l.valor < 0 ? l.conta : l.outra_conta} para ${l.valor < 0 ? l.outra_conta : l.conta}` : l.terceiro ? `${l.conta} para ${l.terceiro}` : l.conta);
/** O que ainda não aconteceu abre a situação. O resto abre para editar. A fatura em aberto é paga na janela do cartão. */
function abrir(l) {
  if (estado.semRede) return avisar("Para editar, é preciso ter internet.");
  const c = l.tipo === "fatura" && estado.cartoes.find((x) => x.id === l.cartao_id), f = c && c.faturas.find((x) => x.mes === l.fatura);
  return f ? janelaPagar(c, f) : l.situacao === "previsto" && !l.compra_id ? janelaSituacao(l, nomeDo(l)) : janelaLancamento({ l });
}
const abrirLancamento = (l) => () => abrir(l);
const etiqueta = (l) => l.categoria && h("span", { class: "tag", vars: { "--c": l.cor } }, l.categoria);

/** Gasto comum é preto e sem sinal; receita leva +. Transferência só tem sinal quando se olha uma conta. */
function valorDe(l, naConta) {
  if (["gasto", "fatura"].includes(l.tipo)) return brl(-l.valor);
  if (l.tipo === "transferencia" && !naConta) return brl(Math.abs(l.valor));
  return (l.valor > 0 && !valoresEscondidos() ? "+" : "") + brl(l.valor);
}

function linhaLancamento(l, { comData, naConta } = {}) {
  const onde = ondeDe(l);
  return h("li", {}, h("button", { class: "linha", "data-foco": `l${l.compra_id ? "c" : ""}${l.id}`, onclick: abrirLancamento(l) },
    h("b", {}, nomeDo(l)), h("span", { class: "valor" }, valorDe(l, naConta)),
    h("small", {}, etiqueta(l), l.reembolso === 1 && h("span", {}, "Reembolso"), l.tipo === "transferencia" && l.descricao && h("span", {}, finalidade(l.movimento)[0]), l.terceiro && h("span", {}, "Conta de terceiro"),
      h("span", {}, onde), l.compra_id && h("span", {}, `Vence em ${ddmm(l.vence)}`), comData && h("span", {}, ddmm(l.data)))));
}

function avisoSemRede() {
  return estado.semRede && h("p", { class: "notice", vars: { "--c": "var(--partial)" }, role: "status" },
    "Sem conexão. Você pode incluir lançamentos: eles sobem quando a internet voltar. Saldos e histórico aparecem de novo com a conexão.");
}
function listaPendentes() {
  const p = meusPendentes();
  return p.length > 0 && [h("div", { class: "dia" }, "Aguardando envio"), h("ul", { class: "linhas" }, p.map((i) => h("li", {},
    h("button", { class: "linha", "data-foco": `p${i.pedido}`, onclick: () => janelaPendente(i) },
      h("b", {}, i.corpo.descricao || NOMES_DE_TIPO[i.corpo.tipo]), h("span", { class: "valor" }, brl(i.corpo.valor)),
      h("small", { class: i.erro && "bad" }, i.erro ? `Precisa de correção: ${i.erro}` : `Guardado neste aparelho, ${ddmm(i.corpo.data)}`)))))];
}

// ---------- hoje ----------

const abertos = new Set();
/** O detalhe que a pessoa abriu continua aberto depois de lançar algo. */
const dobra = (titulo, ...resto) => h("details", { class: "dobra", open: abertos.has(titulo), ontoggle: (e) => abertos[e.target.open ? "add" : "delete"](titulo) }, h("summary", { "data-foco": `dobra-${titulo}` }, titulo), resto);

export function hoje() {
  const c = contasAtivas(), dia = diaLongo(estado.hoje);
  if (estado.semRede || !estado.resumo) return [faixa(dia, "Sem conexão"), h("div", { class: "largo" }, avisoSemRede(), listaPendentes())];
  const p = estado.painel, quantos = (s) => p.compromissos.filter((l) => situacaoDe(l) === s).length, atrasados = quantos("atrasado"), conferir = quantos("conferir"), lancamentos = (foco) => h("a", { class: "link", href: "#lancamentos", "data-foco": foco }, "Ver lançamentos");
  return [
    faixa(dia, [atrasados && plural(atrasados, "previsto atrasado", "previstos atrasados"), conferir && `${conferir} para confirmar`].filter(Boolean).join(", ")),
    h("div", { class: "painel" },
      listaPendentes(),
      !c.length && [vazio("Nenhuma conta ainda. Inclua a primeira para começar."), link("Incluir conta", "nova-conta", () => janelaIncluirConta())],
      avisosDaAbertura(),
      (c.length > 0 || estado.abertura.patrimonio) && [
        indicadores(p, estado.resumo.patrimonio, numeroGrande(p.saldo)),
        h("div", { class: "ex" },
          coluna("Gastos por categoria", lancamentos("ver-gastos"), gastosPorCategoria(p), cartoesEmHoje()),
          coluna("Próximos compromissos", p.compromissos.length > 0 && lancamentos("ver-previstos"), compromissos(p, { ver: comoEscrever() }))),
        dobra("Saldos e contas", saldosEContas(verInvestimentos())),
        dobra("Últimos lançamentos", estado.ultimos.length ? [h("ul", { class: "linhas" }, estado.ultimos.map((l) => linhaLancamento(l, { comData: true }))), h("a", { class: "link", href: "#lancamentos", "data-foco": "ver-todos" }, "Ver todos")]
          : vazio("Nada lançado ainda. Use + Lançamento para incluir."))]),
  ];
}

const verInvestimentos = () => h("a", { class: "link", href: "#rendimento", "data-foco": "ver-rendimento" }, "Ver investimentos");

/** Dia a dia, investimentos e o que sobra somam o total, com todos os bancos. */
function linhasDeAgora() {
  const r = estado.resumo, resto = r.saldo_total - r.saldo_dia_a_dia - r.aplicado;
  return [linhaDeResumo("Dia a dia", r.saldo_dia_a_dia), linhaDeResumo("Aplicado", r.aplicado, r.aportes > 0 && `${brl(r.aportes)} de aportes em ${nomeDoMes(estado.hoje.slice(0, 7))}`),
    resto !== 0 && linhaDeResumo("Outras contas", resto), h("div", { class: "fim" }, h("dt", {}, "Saldo de todas as contas"), h("dd", { class: r.saldo_total < 0 && "bad" }, brl(r.saldo_total)))];
}

const aviso = (...texto) => h("div", { class: "notice", vars: { "--c": "var(--partial)" } }, texto);
/** O que pede atenção no saldo. Sem conta ligada ao histórico, convida a escolher. */
function avisosDaAbertura() {
  const { dia, diferencas, a_escolher } = estado.abertura;
  if (a_escolher) return [aviso(`O histórico tem a abertura do mês em ${plural(a_escolher, "conta corrente", "contas correntes")}. Ela ainda não entra neste saldo.`), h("a", { class: "btn primary", href: "#do-historico", "data-foco": "do-historico" }, "Escolher o que entra em Hoje")];
  if (!dia) return null;
  const mes = nomeDoMes(dia.mes), dia1 = `01/${dia.mes.slice(5)}/${dia.mes.slice(0, 4)}`;
  return [dia.faltam > 0 && aviso(`Falta informar a abertura de ${mes} em ${plural(dia.faltam, "conta", "contas")}. Até lá, o app segue pelos lançamentos. `, h("a", { class: "link", href: "#historico", "data-foco": "informar-abertura" }, "Informar no histórico")),
    diferencas.map((d) => aviso(`${d.conta}: pelos lançamentos, haveria ${brl(d.esperado)} em ${dia1}. A abertura informada é ${brl(d.abertura)}. ${d.diferenca < 0 ? `Faltou lançar ${brl(-d.diferenca)} em gastos.` : `Sobraram ${brl(d.diferenca)} sem lançamento de entrada.`}`))];
}

/** Só aparece quando há investimentos conectados. */
function linhasDoPatrimonio(total = true) {
  const r = estado.resumo;
  return r.investimentos !== null && [linhaDeResumo("Investimentos", r.investimentos), r.repetido !== 0 && h("div", {}, h("dt", {}, "Contas fora da soma"), h("dd", {}, brl(-r.repetido))),
    total && linhaDeResumo("Patrimônio total", r.patrimonio)];
}

/** Conta de investimento feita à mão pode ser o mesmo dinheiro que veio de uma conexão: quem sabe é a pessoa. */
function perguntasDeContaRepetida() {
  if (estado.resumo.investimentos === null) return null;
  const responder = (c, sim) => () => mudar(() => api("POST", `contas/${c.id}/conectada`, { ja_conectada: sim }), sim ? `${c.nome}: fora da soma, já está nos conectados` : `${c.nome}: entra no patrimônio`);
  return contasAtivas().filter((c) => c.tipo === "investimento" && c.ja_conectada === null).map((c) => h("div", { class: "notice", role: "group", "aria-label": `${c.nome} e os investimentos conectados`, vars: { "--c": "var(--partial)" } },
    h("p", {}, `O dinheiro da conta ${c.nome} já aparece nos investimentos conectados? Até você responder, ela fica fora do patrimônio total.`),
    h("div", { class: "respostas" }, link("Sim, já aparece", `conectada-sim${c.id}`, responder(c, true)), link("Não, somar", `conectada-nao${c.id}`, responder(c, false)))));
}

export function numeroGrande(c, medio) {
  const [reais, cent] = partes(c);
  return h("p", { class: `hero${c < 0 ? " bad" : ""}${medio ? " medio" : reais.length > 7 ? " longo" : ""}` }, h("small", { class: "cifra" }, `${c < 0 && !valoresEscondidos() ? "-" : ""}R$`),
    valoresEscondidos() ? "••••" : [reais, h("small", {}, `,${cent}`)]);
}

// ---------- lançamentos ----------

const filtros = { mes: null, tudo: false, ordem: "data", conta: "", categoria: "", busca: "", grupo: "", aberto: false }; // conta: o número dela, ou "c" e o número do cartão
let lista = null, chaveDaLista = "", rodada = 0, mesDeHoje = null;

export function lancamentos() {
  const agora = estado.hoje.slice(0, 7);
  if (!filtros.mes || (filtros.mes === mesDeHoje && agora !== mesDeHoje)) filtros.mes = agora; // o mês virou com a tela aberta
  mesDeHoje = agora;
  if (estado.semRede) return [faixa("Lançamentos", "Sem conexão"), h("div", { class: "largo" }, avisoSemRede(), listaPendentes())];
  const naAgenda = !filtros.tudo && filtros.ordem === "data"; // a agenda é de um mês só
  const corpo = h("div", { "aria-live": "off" }), numeros = naAgenda ? h("div", {}) : h("div", { class: "nums", hidden: filtros.tudo });
  const procurar = () => buscar(corpo, numeros), opcao = (i) => h("option", { value: i.id }, i.nome + (i.arquivada ? " (arquivada)" : ""));
  const seletor = (rotulo, chave, todos, ...resto) => {
    const s = h("select", { "data-foco": `f-${chave}`, onchange: () => { filtros[chave] = s.value; procurar(); } }, h("option", { value: "" }, todos), resto);
    s.value = filtros[chave];
    if (!s.value) s.value = filtros[chave] = "";
    return h("label", { class: "field" }, rotulo, s);
  };
  const dasCategorias = (tipo, rotulo) => { const l = estado.categorias.filter((c) => c.tipo === tipo); return l.length > 0 && h("optgroup", { label: rotulo }, l.map(opcao)); };
  let espera;
  const busca = h("input", { type: "search", "data-foco": "f-busca", placeholder: "Ex.: padaria", value: filtros.busca, autocomplete: "off",
    oninput: () => { clearTimeout(espera); espera = setTimeout(() => { filtros.busca = busca.value; procurar(); }, 250); } });
  const ir = (n) => { filtros.mes = somarMes(filtros.mes, n); window.dispatchEvent(new Event("redesenhar")); };
  const abreFiltros = link("Conta, categoria e busca", "mais-f", () => { filtros.aberto = !$("#mais-f").classList.toggle("aberto") ? false : true; abreFiltros.setAttribute("aria-expanded", String(filtros.aberto)); }, { class: "link so-cel", "aria-controls": "mais-f", "aria-expanded": String(filtros.aberto || Boolean(temFiltro())) });
  const titulo = `${maiuscula(nomeDoMes(filtros.mes))} de ${filtros.mes.slice(0, 4)}`;
  const mostrar = (tudo) => () => { filtros.tudo = tudo; window.dispatchEvent(new Event("redesenhar")); };
  if (!naAgenda) preencher(numeros, null);
  procurar();
  return [
    h("div", { class: "band" },
      filtros.tudo ? h("h2", {}, "Todos os meses") : h("div", { class: "mes" },
        h("button", { class: "icon", "aria-label": "Mês anterior", "data-foco": "mes-antes", onclick: () => ir(-1) }, icone("antes")), h("h2", {}, titulo),
        h("button", { class: "icon", "aria-label": "Mês seguinte", "data-foco": "mes-depois", onclick: () => ir(1) }, icone("depois"))),
      h("div", { class: "options" }, h("button", { "aria-pressed": String(!filtros.tudo), "data-foco": "por-mes", onclick: mostrar(false) }, "Por mês"),
        h("button", { "aria-pressed": String(filtros.tudo), "data-foco": "tudo", onclick: mostrar(true) }, "Tudo"), h("a", { class: "link", href: "#cartoes", "data-foco": "cartoes" }, "Cartões"))),
    h("div", { class: "cadastro" }, naAgenda && listaPendentes(), numeros, abreFiltros,
      h("div", { class: `mais-f${filtros.aberto || temFiltro() ? " aberto" : ""}`, id: "mais-f" }, h("div", { class: "busca-l" }, seletor("Conta", "conta", "Todas", estado.contas.map(opcao), estado.cartoes.length > 0 && h("optgroup", { label: "Cartões" }, estado.cartoes.map((c) => h("option", { value: `c${c.id}` }, c.nome)))),
        seletor("Categoria", "categoria", "Todas", dasCategorias("gasto", "Gastos"), dasCategorias("receita", "Receitas")), h("label", { class: "field" }, "Busca", busca)),
      h("div", { class: "options ordem", role: "group", "aria-label": "Ordenar" }, [["data", filtros.tudo ? "Por data" : "Agenda"], ["lancado", "Por dia lançado"]].map(([v, t]) =>
        h("button", { "aria-pressed": String(filtros.ordem === v), "data-foco": `ordem-${v}`, onclick: () => { filtros.ordem = v; window.dispatchEvent(new Event("redesenhar")); } }, t)))), !naAgenda && listaPendentes(), corpo),
  ];
}

/** Os números do mês escolhido. Os filtros não mudam estes totais. */
function preencher(numeros, m) {
  const abertas = estado.cartoes.map((c) => emAberto(c)[0]).filter(Boolean), proxima = abertas.map((f) => f.vence).sort()[0], um = (rotulo, c, apoio) => h("div", {}, h("span", {}, rotulo), h("b", { class: c < 0 && "bad" }, c === null ? "\u00a0" : brl(c)), h("small", {}, apoio));
  numeros.replaceChildren(um("Saldo do dia a dia", estado.resumo.saldo_dia_a_dia, "Agora, nas contas do dia a dia"), um("Receitas do mês", m && m.entradas, "Sem transferências e reembolsos"),
    um("Gastos do mês", m && m.gastos, m && m.no_cartao ? `${brl(m.no_cartao)} no cartão` : "Contas e cartões"),
    um("Faturas em aberto", abertas.reduce((a, f) => a + f.resto, 0), proxima ? `A próxima vence em ${ddmm(proxima)}` : estado.cartoes.length ? "Nada em aberto" : "Nenhum cartão cadastrado"));
}

const temFiltro = () => filtros.conta || filtros.categoria || filtros.busca;
/** Como a agenda e a tela Hoje escrevem um lançamento. */
const comoEscrever = (naConta) => ({
  nome: nomeDo, valor: (l) => valorDe(l, naConta), onde: ondeDe, abrir,
  categoria: (l) => etiqueta(l) || (l.tipo === "fatura" || l.fatura && !l.compra_id ? "Fatura do cartão" : detalheDe(l)),
  tom: (l) => (l.tipo === "receita" ? "good" : ["transferencia", "ajuste"].includes(l.tipo) && !l.fatura && !naConta ? "neutro" : ""),
  rotulo: (l) => (l.tipo === "fatura" ? `Pagar fatura: ${l.cartao}, ${brl(-l.valor)}, vence em ${ddmm(l.data)}` : `Mudar a situação: ${nomeDo(l)}, ${valorDe(l, naConta)}. ${h("i", {}, dizSituacao(l, true)).textContent}`),
});

async function buscar(corpo, numeros, mais) {
  const minha = ++rodada, chave = JSON.stringify({ ...filtros, grupo: "", aberto: "" }), noCartao = filtros.conta.startsWith("c");
  if (lista && chave === chaveDaLista) mostrarLista(corpo, numeros); // enquanto atualiza, mantém o que já estava
  const q = new URLSearchParams({ busca: filtros.busca, ordem: !filtros.tudo && filtros.ordem === "data" ? "agenda" : filtros.ordem, ...(!filtros.tudo && { mes: filtros.mes }), ...(filtros.conta && (noCartao ? { cartao: filtros.conta.slice(1) } : { conta: filtros.conta })), ...(filtros.categoria && { categoria: filtros.categoria }), ...(mais && { pular: lista.itens.length }) });
  try {
    const r = await api("GET", `lancamentos?${q}`);
    if (minha !== rodada) return;
    lista = mais ? { ...r, itens: [...lista.itens, ...r.itens] } : r;
    chaveDaLista = chave;
    mostrarLista(corpo, numeros);
  } catch (e) {
    if (minha === rodada) corpo.replaceChildren(vazio(e.message));
  }
}

/** Na lista em colunas, o pago diz a diferença para o vencimento. Na ordem do dia lançado, diz também a data que saiu da primeira coluna. */
function situacaoNaLista(l) {
  const s = situacaoDe(l), pago = s === "pago", lancado = filtros.ordem === "lancado", dif = pago && !lancado && ["gasto", "receita"].includes(l.tipo) && diferenca(l.vencimento, l.data);
  const texto = l.compra_id ? `Vence em ${ddmm(l.vence)}` : pago && !lancado ? h("em", {}, { gasto: "Pago", receita: "Recebido", transferencia: "Feita", ajuste: l.fatura ? "Paga" : "Ajuste" }[l.tipo]) : dizSituacao(l, lancado);
  return [desenhoDa(s), h("span", { class: `sit-t ${s}` }, texto, dif && h("small", {}, dif.replace(" depois do vencimento", " de atraso").replace(" do vencimento", "")))];
}
/** Embaixo do nome: a categoria ou, quando ela já é o nome, o tipo. */
function detalheDe(l) {
  const nome = semParcela(l), tipo = l.fatura && !l.compra_id ? "Pagamento de fatura" : NOMES_DE_TIPO[l.tipo];
  if (l.reembolso) return `Reembolso de ${l.categoria}`;
  const texto = l.tipo === "transferencia" ? finalidade(l.movimento)[0] : l.tipo === "ajuste" ? tipo : l.categoria ?? "Sem categoria";
  return texto === nome ? (tipo === nome ? "" : tipo) : texto;
}

/** Cada informação na própria coluna. No celular, o CSS junta em duas linhas. */
function linhaDaLista(l, naConta) {
  const neutro = ["transferencia", "ajuste"].includes(l.tipo) && !naConta;
  const quando = filtros.ordem === "lancado" ? l.lancado_em : l.data, detalhe = detalheDe(l);
  return h("li", { class: "lan" }, h("button", { "data-foco": `l${l.compra_id ? `c${l.id}-${l.parcela}` : l.id}`, onclick: abrirLancamento(l), ...(l.situacao === "previsto" && !l.compra_id && { "aria-label": comoEscrever(naConta).rotulo(l) }) },
    h("span", { class: "quando-l" }, quando ? ddmm(quando) : "Sem dia", filtros.tudo && quando && quando.slice(0, 4) !== estado.hoje.slice(0, 4) && h("small", {}, quando.slice(0, 4))), h("span", { class: "nome-l" }, h("b", {}, nomeDo(l)), h("small", {}, detalhe && detalhe === l.categoria ? etiqueta(l) : detalhe)),
    h("span", { class: "onde" }, ondeDe(l)), h("span", { class: "est" }, situacaoNaLista(l)),
    h("span", { class: `valor-l${l.tipo === "receita" ? " good" : neutro ? " neutro" : ""}` }, valorDe(l, naConta))));
}

/** O lançamento excluído não está mais na lista: o foco vai para o título, e não se perde. */
const focarOuTitulo = (foco) => ($(`[data-foco="${CSS.escape(foco)}"]`) ?? $("h1"))?.focus({ preventScroll: true });

function mostrarLista(corpo, numeros) {
  const foco = corpo.contains(document.activeElement) ? document.activeElement.dataset.foco : null;
  const filtrado = temFiltro(), naConta = Boolean(filtros.conta) && !filtros.conta.startsWith("c");
  const vazia = () => vazio(filtrado ? "Nada encontrado com esses filtros." : "Nenhum lançamento neste período. Use + Lançamento para incluir.");
  if (!filtros.tudo && filtros.ordem === "data") {
    const tinha = numeros.contains(document.activeElement) ? document.activeElement.dataset.foco : foco;
    numeros.replaceChildren(...(lista.itens.length ? [situacoesDoMes(lista.itens, filtros.grupo, (g) => { filtros.grupo = g; mostrarLista(corpo, numeros); })] : []));
    const l = lista.itens.length && agenda(lista.itens, { hoje: estado.hoje, mes: filtros.mes, grupo: filtros.grupo, naConta, filtrado, ver: comoEscrever(naConta) });
    corpo.replaceChildren(l ? (l.querySelector(".dia-a") ? l : vazio("Nada nesta situação.")) : vazia());
    if (tinha) focarOuTitulo(tinha);
    return devolverFoco();
  }
  if (lista.do_mes) preencher(numeros, lista.do_mes);
  corpo.replaceChildren(lista.itens.length ? h("ul", { class: "lans" },
    h("li", { class: "lan titulos", "aria-hidden": "true" }, [filtros.ordem === "lancado" ? "Lançado" : "Data", "Lançamento", "Conta ou cartão", "Situação", "Valor"].map((t, k) => h("span", { class: k === 4 && "n" }, t))), lista.itens.map((l) => linhaDaLista(l, naConta)))
    : vazia(),
  ...(lista.tem_mais ? [link("Mostrar mais", "mais", () => buscar(corpo, numeros, true))] : []));
  if (foco) focarOuTitulo(foco);
  devolverFoco();
}

// ---------- contas ----------

/** "Ag. 0001, conta 12345-6", ou vazio quando a pessoa não informou. */
export function dadosDoBanco({ agencia, numero }) {
  const texto = [agencia && `Ag. ${agencia}`, numero && `conta ${numero}`].filter(Boolean).join(", ");
  return texto && (valoresEscondidos() ? "Ag. e conta ••••" : maiuscula(texto));
}

/** `acoes`: incluir, editar e transferir, que a página Contas sabe fazer com a ficha completa. */
function listaDeContas(l, acoes) {
  const tipo = Object.fromEntries(TIPOS_DE_CONTA);
  return h("ul", { class: "linhas" }, l.map((c) => h("li", { class: "conta" }, h("button", { class: "linha", "data-foco": `conta${c.id}`, onclick: () => acoes.editar(c) },
    h("b", {}, c.nome), h("span", { class: c.saldo < 0 ? "valor bad" : "valor" }, brl(c.saldo)), h("small", {}, h("span", {}, tipo[c.tipo]), dadosDoBanco(c) && h("span", {}, dadosDoBanco(c)), c.ja_conectada && h("span", {}, "Já está nos conectados"))),
  h("div", { class: "acoes-conta" }, link("Editar", `editar${c.id}`, () => acoes.editar(c), { "aria-label": `Editar: ${c.nome}` }),
    link("Transferir", `transferir${c.id}`, () => acoes.transferir(c), { "aria-label": `Transferir: ${c.nome}` }),
    link("Ajustar saldo", `ajuste${c.id}`, () => janelaAjuste(c), { "aria-label": `Ajustar saldo: ${c.nome}` })))));
}

/** Os totais de agora e as contas arquivadas. */
function somaDeAgora(semConexao) {
  const r = estado.resumo, arquivadas = estado.contas.filter((c) => c.arquivada);
  return [h("header", {}, h("h3", {}, r.investimentos === null ? semConexao : "Patrimônio total")), r.investimentos !== null && numeroGrande(r.patrimonio, true),
    h("dl", { class: "stats" }, linhasDeAgora(), linhasDoPatrimonio(false)), verInvestimentos(),
    arquivadas.length > 0 && [h("header", {}, h("h3", {}, "Arquivadas")), h("ul", { class: "linhas" }, arquivadas.map((c) => h("li", {}, h("div", { class: "linha" }, h("b", {}, c.nome)),
      link("Reativar", `reativar${c.id}`, () => mudar(() => api("POST", `contas/${c.id}/reativar`), `${c.nome}: reativada`), { "aria-label": `Reativar: ${c.nome}` }))))]];
}

/** Na página com histórico: o que não vem dele. Só aparece quando há conta no app. */
export function foraDoHistorico(acoes) {
  const outras = contasAtivas().filter((c) => !c.banco);
  return [outras.length > 0 && [h("header", {}, h("h3", {}, "Outras contas")), listaDeContas(outras, acoes)], investimentosGravados(), perguntasDeContaRepetida(),
    (estado.contas.length > 0 || estado.resumo.investimentos !== null) && somaDeAgora("Saldo de agora"),
    h("p", {}, h("a", { class: "link", href: "#do-historico", "data-foco": "do-historico" }, "O que entra em Hoje"))];
}

/** Sem histórico, só a lista de contas. */
export function contas(acoes) {
  if (estado.semRede) return [faixa("Contas", "Sem conexão"), h("div", { class: "largo" }, avisoSemRede())];
  const ativas = contasAtivas();
  const lista = (dia, texto) => { const l = ativas.filter((c) => c.dia_a_dia === dia); return l.length ? listaDeContas(l, acoes) : vazio(texto); };
  return [
    faixa("Contas", plural(ativas.length, "conta", "contas"), h("div", { class: "options" }, h("a", { class: "link", href: "#historico", "data-foco": "historico" }, "Trazer histórico"), link("Titulares", "titulares", acoes.verPessoas), link("Incluir conta", "nova-conta", acoes.incluir))),
    h("div", { class: "cols" },
      coluna("Dia a dia", null, lista(true, "Nenhuma conta do dia a dia. Inclua a do banco ou a carteira.")),
      coluna("Guardado", null, lista(false, "Nenhuma conta aqui. Poupança e investimentos ficam nesta coluna."), investimentosGravados(), perguntasDeContaRepetida()),
      h("section", {}, somaDeAgora("Resumo"))),
  ];
}

// ---------- ainda por vir ----------

const porVir = (titulo, texto) => () => [faixa(titulo, "Chega na fase 5"), h("div", { class: "largo" }, vazio(texto))];
export const planos = porVir("Planos", "Aqui vão ficar os seus objetivos, com prazo e quanto guardar por mês, e o limite de gasto por categoria.");
export const relatorios = porVir("Relatórios", "Aqui você vai ver para onde foi o dinheiro, por categoria e mês a mês.");

// ---------- ajustes ----------

export function ajustes() {
  if (estado.semRede) return [faixa("Ajustes", "Sem conexão"), h("div", { class: "largo" }, avisoSemRede(), versao())];
  const categorias = (tipo) => h("ul", { class: "cats" }, estado.categorias.filter((c) => c.tipo === tipo).map((c) => h("li", {}, c.arquivada
    ? [h("span", { class: "bola", vars: { "--c": c.cor } }), h("span", {}, c.nome, h("small", {}, "Arquivada")), h("span", { class: "acoes-c" }, c.usos === 0 && link("Excluir", `tirar${c.id}`, () => excluirCategoria(c), { "aria-label": `Excluir: ${c.nome}` }), link("Reativar", `cat${c.id}`, () => mudar(() => api("POST", `categorias/${c.id}/reativar`), `${c.nome}: reativada`), { "aria-label": `Reativar: ${c.nome}` }))]
    : [h("button", { class: "bola", "aria-label": `Trocar a cor: ${c.nome}`, "data-foco": `cor${c.id}`, vars: { "--c": c.cor }, onclick: () => janelaCategoria(tipo, c) }), h("span", {}, h("b", {}, c.nome), h("small", {}, nomeDaCor(c.cor))),
      link("Editar", `cat${c.id}`, () => janelaCategoria(tipo, c), { "aria-label": `Editar nome e cor: ${c.nome}` })])));
  const atrasada = !estado.ultimaCopia || diasEntre(estado.ultimaCopia, estado.hoje) > 1;
  return [
    faixa("Ajustes"),
    h("div", { class: "cols" },
      coluna("Categorias de gasto", link("Incluir", "nova-gasto", () => janelaCategoria("gasto"), { "aria-label": "Incluir categoria de gasto" }), categorias("gasto")),
      coluna("Categorias de receita", link("Incluir", "nova-receita", () => janelaCategoria("receita"), { "aria-label": "Incluir categoria de receita" }), categorias("receita")),
      h("section", {},
        h("header", {}, h("h3", {}, "Investimentos")),
        h("p", { class: "apoio" }, "Traga o valor dos seus investimentos pelo Belvo ou pelo Pluggy, uma vez por dia. Você escolhe o que entra."),
        h("a", { class: "link", href: "#investimentos", "data-foco": "investimentos" }, "Abrir investimentos"),
        h("header", {}, h("h3", {}, "Seus dados")),
        h("p", { class: "apoio" }, "Baixe contas, categorias e lançamentos em planilhas CSV, que abrem no Excel."),
        h("a", { class: "link", href: "/api/exportar", download: true }, "Baixar tudo em CSV"),
        h("p", { class: "notice", vars: { "--c": atrasada ? "var(--stopped)" : "var(--done)" } }, estado.ultimaCopia ? `Última cópia de segurança: ${ddmm(estado.ultimaCopia)}.${atrasada ? " Está atrasada: confira o servidor." : ""}` : "Ainda não há cópia de segurança. Confira o servidor."),
        h("header", {}, h("h3", {}, "Sua conta")),
        h("p", { class: "apoio" }, `${estado.usuario.nome}, ${estado.usuario.email}`),
        link("Sair", "sair", () => sair().catch((e) => avisar(e.message))),
        versao())),
  ];
}
