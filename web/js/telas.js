// As telas. Cada função devolve o conteúdo do painel.
import { investimentosGravados } from "./investimentos.js";
import { contasAtivas, estado, meusPendentes, mudar, sair } from "./estado.js";
import { devolverFoco, janelaAjuste, janelaCategoria, janelaIncluirConta, janelaLancamento, janelaPendente, NOMES_DE_TIPO, TIPOS_DE_CONTA } from "./janelas.js";
import { compromissos, gastosPorCategoria, indicadores } from "./painel.js";
import { api, avisar, brl, ddmm, diaLongo, diasEntre, h, icone, maiuscula, nomeDoMes, partes, plural, somarMes, valoresEscondidos, versao } from "./util.js";

export const faixa = (titulo, resumo, ...resto) => h("div", { class: "band" }, h("h2", {}, titulo), resumo && h("span", {}, resumo), resto);
export const coluna = (titulo, acao, ...resto) => h("section", {}, h("header", {}, h("h3", {}, titulo), acao), resto);
const link = (texto, foco, onclick, extra = {}) => h("button", { class: "link", "data-foco": foco, onclick, ...extra }, texto);
export const vazio = (texto) => h("p", { class: "vazio" }, texto);
const linhaDeResumo = (rotulo, c, apoio) => h("div", {}, h("dt", {}, rotulo, apoio && h("small", {}, apoio)), h("dd", { class: c < 0 && "bad" }, brl(c)));
const nomeDo = (l) => l.descricao || (l.terceiro ? `Para ${l.terceiro}` : l.tipo === "transferencia" ? `${l.valor < 0 ? l.conta : l.outra_conta} para ${l.valor < 0 ? l.outra_conta : l.conta}` : l.categoria || NOMES_DE_TIPO[l.tipo]);
const etiqueta = (l) => l.categoria && h("span", { class: "tag", vars: { "--c": l.cor } }, l.categoria);

/** Gasto comum é preto e sem sinal; receita leva +. Transferência só tem sinal quando se olha uma conta. */
function valorDe(l, naConta) {
  if (l.tipo === "gasto") return brl(-l.valor);
  if (l.tipo === "transferencia" && !naConta) return brl(Math.abs(l.valor));
  return (l.valor > 0 && !valoresEscondidos() ? "+" : "") + brl(l.valor);
}

function linhaLancamento(l, { comData, naConta } = {}) {
  const contas = l.tipo === "transferencia" ? `${l.valor < 0 ? l.conta : l.outra_conta} para ${l.valor < 0 ? l.outra_conta : l.conta}` : l.terceiro ? `${l.conta} para ${l.terceiro}` : l.conta;
  return h("li", {}, h("button", { class: "linha", "data-foco": `l${l.id}`, onclick: () => (estado.semRede ? avisar("Para editar, é preciso ter internet.") : janelaLancamento({ l })) },
    h("b", {}, nomeDo(l)), h("span", { class: "valor" }, valorDe(l, naConta)),
    h("small", {}, etiqueta(l), l.situacao === "previsto" && h("span", {}, "Previsto"), l.tipo === "transferencia" && h("span", {}, { aporte: "Aporte", resgate: "Resgate" }[l.movimento] ?? "Transferência"), l.terceiro && h("span", {}, "Conta de terceiro"),
      nomeDo(l) !== contas && h("span", {}, contas), comData && h("span", {}, ddmm(l.data)))),
  l.situacao === "previsto" && botaoConfirmar(l));
}

function botaoConfirmar(l) {
  const texto = { gasto: "Marcar como pago", receita: "Marcar como recebido", transferencia: "Marcar como feita" }[l.tipo];
  const feito = { gasto: "pago", receita: "recebido", transferencia: "feita" }[l.tipo];
  return link(texto, `c${l.id}`, () => mudar(() => api("POST", `lancamentos/${l.id}/confirmar`), `${nomeDo(l)}: ${feito}`,
    () => api("POST", `lancamentos/${l.id}/previsto`, { data: l.data })), { "aria-label": `${texto}: ${nomeDo(l)}` });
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
  const p = estado.painel, atrasados = p.compromissos.filter((l) => l.data < estado.hoje).length, lancamentos = (foco) => h("a", { class: "link", href: "#lancamentos", "data-foco": foco }, "Ver lançamentos");
  return [
    faixa(dia, atrasados ? plural(atrasados, "previsto atrasado", "previstos atrasados") : ""),
    h("div", { class: "painel" },
      listaPendentes(),
      !c.length && [vazio("Nenhuma conta ainda. Inclua a primeira para começar."), link("Incluir conta", "nova-conta", () => janelaIncluirConta())],
      avisosDaAbertura(),
      (c.length > 0 || estado.abertura.patrimonio) && [
        indicadores(p, estado.resumo.patrimonio, numeroGrande(p.saldo)),
        h("div", { class: "ex" },
          coluna("Gastos por categoria", lancamentos("ver-gastos"), gastosPorCategoria(p)),
          coluna("Próximos compromissos", p.compromissos.length > 0 && lancamentos("ver-previstos"), compromissos(p, estado.hoje, { nomeDo, valorDe, confirmar: botaoConfirmar }))),
        dobra("Saldos e contas", h("div", { class: "cols" },
          coluna("Saldo do dia a dia", null, daAbertura(), h("dl", { class: "stats" }, c.filter((x) => x.dia_a_dia).map((x) => linhaDeResumo(x.nome, x.saldo, x.abertura && `Abertura de ${nomeDoMes(x.abertura.mes)}: ${brl(x.abertura.saldo)}`)))),
          h("section", {}, patrimonioDeAgora()),
          estado.abertura.patrimonio && h("section", {}, patrimonioDaAbertura()))),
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
const patrimonioDeAgora = () => [h("header", {}, h("h3", {}, "Patrimônio agora"), verInvestimentos()), h("dl", { class: "stats" }, linhasDeAgora(), linhasDoPatrimonio())];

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

/** De onde vem o saldo: a abertura do mês mais o que foi lançado. */
function daAbertura() {
  const { dia } = estado.abertura;
  return dia && h("dl", { class: "stats" }, linhaDeResumo(`Abertura de ${nomeDoMes(dia.mes)}`, dia.partida, dia.faltam ? "Em parte calculada pelos lançamentos" : `Saldo em 01/${dia.mes.slice(5)}/${dia.mes.slice(0, 4)}`),
    linhaDeResumo("Entradas", dia.entradas), linhaDeResumo("Gastos", -dia.gastos), dia.outros !== 0 && linhaDeResumo("Transferências e ajustes", dia.outros));
}

function patrimonioDaAbertura() {
  const p = estado.abertura.patrimonio;
  return p && [h("header", {}, h("h3", {}, "Patrimônio na abertura"), h("a", { class: "link", href: "#historico", "data-foco": "ver-historico" }, `Ver desde ${p.desde.slice(0, 4)}`)),
    h("dl", { class: "stats" }, linhaDeResumo("Conta corrente", p.corrente), linhaDeResumo("Investimentos", p.investimento),
      linhaDeResumo("Total", p.corrente + p.investimento, `Abertura de ${nomeDoMes(p.mes)} de ${p.mes.slice(0, 4)}${p.faltam ? `. ${p.faltam > 1 ? `Faltam ${p.faltam} bancos` : "Falta 1 banco"}` : ""}`))];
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
  return h("p", { class: `hero${c < 0 ? " bad" : ""}${medio ? " medio" : ""}` }, h("small", { class: "cifra" }, `${c < 0 && !valoresEscondidos() ? "-" : ""}R$`),
    valoresEscondidos() ? "••••" : [reais, h("small", {}, `,${cent}`)]);
}

// ---------- lançamentos ----------

const filtros = { mes: null, tudo: false, conta: "", categoria: "", busca: "" };
let lista = null, chaveDaLista = "", rodada = 0;

export function lancamentos() {
  filtros.mes ??= estado.hoje.slice(0, 7);
  if (estado.semRede) return [faixa("Lançamentos", "Sem conexão"), h("div", { class: "largo" }, avisoSemRede(), listaPendentes())];
  const corpo = h("div", { "aria-live": "off" });
  const seletor = (rotulo, chave, itens, todos) => {
    const s = h("select", { "data-foco": `f-${chave}`, onchange: () => { filtros[chave] = s.value; buscar(corpo); } }, h("option", { value: "" }, todos), itens.map((i) => h("option", { value: i.id }, i.nome + (i.arquivada ? " (arquivada)" : ""))));
    s.value = filtros[chave];
    return h("label", { class: "field" }, rotulo, s);
  };
  let espera;
  const busca = h("input", { type: "search", "data-foco": "f-busca", placeholder: "Ex.: padaria", value: filtros.busca, autocomplete: "off",
    oninput: () => { clearTimeout(espera); espera = setTimeout(() => { filtros.busca = busca.value; buscar(corpo); }, 250); } });
  const ir = (n) => { filtros.mes = somarMes(filtros.mes, n); window.dispatchEvent(new Event("redesenhar")); };
  const titulo = `${maiuscula(nomeDoMes(filtros.mes))} de ${filtros.mes.slice(0, 4)}`;
  const mostrar = (tudo) => () => { filtros.tudo = tudo; window.dispatchEvent(new Event("redesenhar")); };
  buscar(corpo);
  return [
    h("div", { class: "band" },
      filtros.tudo ? h("h2", {}, "Todos os meses") : h("div", { class: "mes" },
        h("button", { class: "icon", "aria-label": "Mês anterior", "data-foco": "mes-antes", onclick: () => ir(-1) }, icone("antes")), h("h2", {}, titulo),
        h("button", { class: "icon", "aria-label": "Mês seguinte", "data-foco": "mes-depois", onclick: () => ir(1) }, icone("depois"))),
      h("div", { class: "options" }, h("button", { "aria-pressed": String(!filtros.tudo), "data-foco": "por-mes", onclick: mostrar(false) }, "Por mês"),
        h("button", { "aria-pressed": String(filtros.tudo), "data-foco": "tudo", onclick: mostrar(true) }, "Tudo"))),
    h("div", { class: "largo" },
      h("div", { class: "filtros" }, seletor("Conta", "conta", estado.contas, "Todas"),
        seletor("Categoria", "categoria", estado.categorias, "Todas"), h("label", { class: "field" }, "Busca", busca)),
      listaPendentes(), corpo),
  ];
}

async function buscar(corpo, mais) {
  const minha = ++rodada, chave = JSON.stringify(filtros);
  if (lista && chave === chaveDaLista) mostrarLista(corpo); // enquanto atualiza, mantém o que já estava
  const q = new URLSearchParams({ busca: filtros.busca, ...(!filtros.tudo && { mes: filtros.mes }), ...(filtros.conta && { conta: filtros.conta }), ...(filtros.categoria && { categoria: filtros.categoria }), ...(mais && { pular: lista.itens.length }) });
  try {
    const r = await api("GET", `lancamentos?${q}`);
    if (minha !== rodada) return;
    lista = mais ? { itens: [...lista.itens, ...r.itens], tem_mais: r.tem_mais } : r;
    chaveDaLista = chave;
    mostrarLista(corpo);
  } catch (e) {
    if (minha === rodada) corpo.replaceChildren(vazio(e.message));
  }
}

function mostrarLista(corpo) {
  const foco = corpo.contains(document.activeElement) ? document.activeElement.dataset.foco : null;
  const dias = Map.groupBy ? Map.groupBy(lista.itens, (l) => l.data) : lista.itens.reduce((m, l) => m.set(l.data, [...(m.get(l.data) || []), l]), new Map());
  const filtrado = filtros.conta || filtros.categoria || filtros.busca;
  const total = (ls) => ls.reduce((s, l) => s + (l.tipo === "gasto" && l.situacao === "realizado" ? -l.valor : 0), 0);
  corpo.replaceChildren(...(lista.itens.length ? [...dias].flatMap(([d, ls]) => [
    h("div", { class: "dia" }, diaLongo(d) + (d.slice(0, 4) !== estado.hoje.slice(0, 4) ? ` de ${d.slice(0, 4)}` : ""), total(ls) > 0 && h("small", { class: "num" }, `Gastos: ${brl(total(ls))}`)),
    h("ul", { class: "linhas" }, ls.map((l) => linhaLancamento(l, { naConta: Boolean(filtros.conta) }))),
  ]) : [vazio(filtrado ? "Nada encontrado com esses filtros." : "Nenhum lançamento neste período. Use + Lançamento para incluir.")]),
  ...(lista.tem_mais ? [link("Mostrar mais", "mais", () => buscar(corpo, true))] : []));
  if (foco) corpo.querySelector(`[data-foco="${foco}"]`)?.focus({ preventScroll: true });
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
    faixa("Contas", plural(ativas.length, "conta", "contas"), h("div", { class: "options" }, h("a", { class: "link", href: "#historico", "data-foco": "historico" }, "Trazer histórico"), link("Incluir conta", "nova-conta", acoes.incluir))),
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
  const categorias = (tipo) => h("ul", { class: "linhas" }, estado.categorias.filter((c) => c.tipo === tipo).map((c) => h("li", {},
    c.arquivada ? [h("div", { class: "linha" }, h("small", {}, `${c.nome}, arquivada`)), link("Reativar", `cat${c.id}`, () => mudar(() => api("POST", `categorias/${c.id}/reativar`), `${c.nome}: reativada`), { "aria-label": `Reativar: ${c.nome}` })]
      : h("button", { class: "linha", "data-foco": `cat${c.id}`, onclick: () => janelaCategoria(tipo, c) }, h("small", {}, h("span", { class: "tag", vars: { "--c": c.cor } }, c.nome))))));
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
