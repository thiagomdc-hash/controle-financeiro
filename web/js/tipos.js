// O que a pessoa tem em cada banco (conta corrente, poupança e investimento) e a transferência entre eles.
import { bancoDe, bancoEscrito, campoFechado, carregarBancos, contaEmTexto, contaNaTela, opcoesDeConta, quemE, tituloDaConta } from "./banco.js";
import { contasAtivas, estado, mudar } from "./estado.js";
import { comCalendario } from "./campos.js";
import { campo, campoValor, janela } from "./janelas.js";
import { api, avisar, brl, centavos, h, nomeDoMes } from "./util.js";

const DICA = { corrente: "Entra em Hoje", poupanca: "Dinheiro guardado", investimento: "Dinheiro guardado" };
const NOME = { corrente: "Conta corrente", poupanca: "Poupança", investimento: "Investimento", carteira: "Dinheiro em espécie" };
const ORDEM = Object.keys(NOME);
/** A finalidade da transferência sai dos tipos das duas contas: a pessoa não escolhe, e ela nunca contradiz o que aconteceu. */
const FINALIDADES = {
  aporte: ["Aporte", "Entra no total aplicado e no cálculo do rendimento. Sai do saldo do dia a dia."],
  resgate: ["Resgate", "Sai do total aplicado e entra no cálculo do rendimento."],
  guardado: ["Dinheiro guardado", "Vai para a poupança. Não conta como gasto."],
  reserva: ["Uso da reserva", "Sai da poupança. Não conta como receita."],
  entre: ["Entre suas contas", "O dinheiro só muda de conta. Não conta como gasto nem receita."],
};
export const finalidade = (movimento) => FINALIDADES[movimento] ?? FINALIDADES.entre;
const movimentoDe = (a, b) => (a === b ? "entre" : b === "investimento" ? "aporte" : a === "investimento" ? "resgate" : b === "poupanca" ? "guardado" : a === "poupanca" ? "reserva" : "entre");
export const nomeDoTipo = (t) => NOME[t];
export const emOrdem = (tem) => tem.sort((a, b) => ORDEM.indexOf(a.tipo) - ORDEM.indexOf(b.tipo));

/** `tem`: os tipos que a conta já tem. Cada tipo novo pede o saldo; o que já existe mostra quanto há. */
export function secaoDeTipos(tem, { nova, detalhes } = {}) {
  const data = h("input", { type: "date", max: estado.hoje, min: "2000-01-01", value: estado.hoje }), blocoData = campo("Data desses saldos", comCalendario(data, estado.hoje));
  const linhas = Object.keys(DICA).map((tipo) => {
    const ja = tem.find((t) => t.tipo === tipo), marcado = Boolean(ja) || (nova && tipo === "corrente");
    const valor = campoValor(0, { "aria-label": `Saldo: ${NOME[tipo]}` });
    const negativo = tipo === "corrente" && h("button", { type: "button", class: "link", "aria-pressed": "false", onclick: () => negativo.setAttribute("aria-pressed", String(negativo.getAttribute("aria-pressed") !== "true")) }, "Está negativo");
    const caixa = h("input", { type: "checkbox", "aria-label": NOME[tipo], checked: marcado, onchange: () => { mostrar(); if (caixa.checked && !ja) valor.focus(); } });
    const lado = h("div", { class: "quanto" }, ja ? [h("span", { class: ja.saldo < 0 && "bad" }, brl(ja.saldo)), ja.conta && h("button", { type: "button", class: "link", "aria-label": `Detalhes: ${NOME[tipo]}`, onclick: (e) => { e.target.closest("dialog").close(); detalhes(ja.conta); } }, "Detalhes")]
      : [h("div", { class: "field" }, valor), negativo]);
    const el = h("div", { class: "um-tipo" }, h("label", { class: "na" }, caixa, h("span", {}, NOME[tipo], h("small", {}, ja?.conta && ja.conta.dia_a_dia !== (tipo === "corrente") ? (ja.conta.dia_a_dia ? DICA.corrente : "Fora de Hoje") : ja && !ja.conta ? "Da planilha" : DICA[tipo]))), lado);
    return { tipo, ja, caixa, lado, el, saldo: () => centavos(valor.value) * (negativo && negativo.getAttribute("aria-pressed") === "true" ? -1 : 1) || 0 };
  });
  const novos = () => linhas.filter((l) => l.caixa.checked && !l.ja);
  function mostrar() {
    for (const l of linhas) l.lado.hidden = !l.caixa.checked;
    blocoData.hidden = !novos().length;
  }
  mostrar();
  return {
    el: h("div", { class: "tem", role: "group", "aria-label": "O que você tem neste banco" }, h("h3", {}, "O que você tem neste banco"), linhas.map((l) => l.el), blocoData),
    ler() {
      if ((nova || tem.length) && !linhas.some((l) => l.caixa.checked)) throw new Error("Marque pelo menos um tipo.");
      const n = novos().map((l) => ({ tipo: l.tipo, saldo: l.saldo() }));
      if (n.length && !data.value) throw new Error("Escolha a data desses saldos.");
      return { novos: n, tirar: linhas.filter((l) => l.ja && !l.caixa.checked).map((l) => l.tipo), data_inicial: data.value || null };
    },
  };
}

export const deQuem = (i) => (bancoDe(i) ? [tituloDaConta(i), quemE(i)].filter(Boolean).join(", ") : i.nome);
const ativaHoje = (c) => (c.mudancas ?? []).filter((m) => m <= estado.hoje).length % 2 === 0;

/** As contas entre as quais o dinheiro anda, cada uma com os tipos dela, também as da planilha que ainda não são conta do app.
 *  `novo`: a conta ainda não tem esse tipo, que nasce com a transferência. `usadas`: contas que entram mesmo paradas. */
function contasComTipos(usadas) {
  const grupos = new Map(), por = (chave, quem) => grupos.get(chave) ?? grupos.set(chave, { chave, quem, tipos: [] }).get(chave);
  for (const c of contasAtivas().filter((c) => ativaHoje(c) || usadas.includes(c.id))) por(c.grupo ?? c.id, { ...c, nome: c.titulo ?? c.nome }).tipos.push({ tipo: c.tipo, saldo: c.saldo, conta: c, corpo: { conta_id: c.id } });
  for (const p of estado.partesLivres) por(p.grupo ?? p.banco, p).tipos.push({ tipo: p.parte, saldo: p.saldo, novo: !p.tem, corpo: { banco: p.banco, parte: p.parte } });
  return [...grupos.values()].map((g) => {
    const base = (g.tipos.find((t) => t.conta) ?? g.tipos.find((t) => !t.novo) ?? g.tipos[0]).corpo;
    g.carteira = g.tipos.some((t) => t.tipo === "carteira");
    if (!g.carteira) for (const tipo of Object.keys(DICA)) if (!g.tipos.some((t) => t.tipo === tipo)) g.tipos.push({ tipo, saldo: 0, novo: true, corpo: { ...base, tipo } });
    for (const t of emOrdem(g.tipos)) t.dona = g;
    return g;
  });
}

/** O tipo que o servidor pôs no fim do nome, quando pode haver dúvida. */
const tipoNoNome = (c, nome) => (c.titulo && nome.startsWith(c.titulo) ? nome.slice(c.titulo.length).replace(/^: /, "") : "");
/** A conta de um lançamento, pelo número dela. Sem achar, vale o nome que veio. */
const achar = (id) => estado.contas.find((c) => c.id === Number(id));
export const contaPorId = (id, nome) => { const c = achar(id); return c ? contaNaTela(c, tipoNoNome(c, nome ?? c.nome)) : nome; };
export const textoPorId = (id, nome) => { const c = achar(id); return c ? contaEmTexto(c, tipoNoNome(c, nome ?? c.nome)) : nome; };

/** Toda escolha de conta do app: banco, conta e tipo, cada um no seu campo. `qual` completa o nome de cada campo ("de origem"). `titulo`: o que a escolha significa. */
function lado(titulo, qual, contas, comNovos, aoTrocar) {
  const dito = (nome) => (qual ? `${nome} ${qual}` : nome), seletor = (nome, mudou) => h("select", { "aria-label": dito(nome), onchange: () => { mudou(); aoTrocar(); } });
  const banco = seletor("Banco", () => listarContas()), conta = seletor("Conta", () => listarTipos()), tipo = seletor("Tipo de conta", () => {});
  const blocoConta = campo("Conta", conta), blocoTipo = campo("Tipo de conta", tipo), par = h("div", { class: "par" }, blocoConta, blocoTipo);
  const vaga = (texto) => h("option", { value: "", disabled: true }, texto), doBanco = () => contas.filter((g) => bancoEscrito(g.quem) === banco.value), daConta = () => contas[conta.value === "" ? -1 : conta.value];
  const tiposDe = (g) => (g ? g.tipos.filter((t) => comNovos || !t.novo) : []);
  let lista = []; // as contas do banco escolhido
  function listarBancos(escolhido = "") {
    banco.replaceChildren(vaga("Escolha o banco"), ...[...new Set(contas.map((g) => bancoEscrito(g.quem)))].map((n) => h("option", { value: n }, n)));
    banco.value = escolhido;
  }
  /** Só vem escolhido quando não há dúvida: o banco tem uma conta só, ou a conta tem um tipo só. */
  function listarContas(g, t) {
    lista = doBanco();
    const marcada = g ?? (lista.length === 1 ? lista[0] : null);
    conta.replaceChildren(campoFechado(), vaga("Escolha a conta"), ...opcoesDeConta(lista.map((x) => x.quem)).map((o, k) => h("option", { value: contas.indexOf(lista[k]) }, o)));
    conta.value = marcada ? contas.indexOf(marcada) : "";
    conta.disabled = !lista.length;
    listarTipos(t);
  }
  function listarTipos(escolhido) {
    const g = daConta(), dela = tiposDe(g), vivos = dela.filter((t) => !t.novo), novos = dela.filter((t) => t.novo), opcao = (t) => h("option", { value: t.tipo }, NOME[t.tipo]), marcado = escolhido ?? (vivos.length === 1 ? vivos[0] : null);
    tipo.replaceChildren(vaga("Escolha o tipo"), ...vivos.map(opcao), ...(novos.length ? [h("optgroup", { label: "Ainda sem uso" }, novos.map(opcao))] : []));
    tipo.value = marcado ? marcado.tipo : "";
    tipo.disabled = !g;
    par.hidden = Boolean(g?.carteira);
  }
  const por = (t, g = t?.dona, um = g) => { listarBancos(um ? bancoEscrito(um.quem) : ""); listarContas(g, t); };
  const ler = () => tiposDe(daConta()).find((t) => t.tipo === tipo.value);
  por();
  return { el: h("div", { class: "tres" }, titulo && h("h3", {}, titulo), campo("Banco", banco), par), por, ler,
    /** Depois que a lista de bancos chega, os nomes mudam e a escolha fica. */
    escrever: () => por(ler(), daConta(), daConta() ?? lista[0]),
    /** O primeiro campo que falta, e o que dizer. */
    falta: (textos = ["Escolha o banco.", "Escolha a conta.", "Escolha o tipo de conta."]) => { const k = [banco, conta, tipo].findIndex((c) => c.value === ""); return [[banco, conta, tipo][k], textos[k]]; } };
}

/** Escolhe entre as contas que já existem no app, também sem internet. Funciona como um campo só: `value` é o número da conta. `serve`: quais tipos entram. */
export function escolhaDeConta({ titulo = "", qual = "", conta_id, nova, serve = () => true }) {
  const contas = contasComTipos([conta_id]);
  for (const g of contas) g.tipos = g.tipos.filter((t) => t.conta && serve(t.conta));
  const com = contas.filter((g) => g.tipos.length), todos = com.flatMap((g) => g.tipos), daConta = (id) => todos.find((t) => String(t.conta.id) === String(id));
  const um = lado(titulo, qual, com, false, () => {});
  um.por(daConta(conta_id) ?? (nova && conta_id == null ? daConta(contasAtivas().find(serve)?.id) ?? todos[0] : undefined));
  carregarBancos(um.escrever);
  Object.defineProperty(um.el, "value", { get: () => String(um.ler()?.conta.id ?? ""), set: (id) => um.por(daConta(id)) });
  um.el.falta = () => um.falta();
  return um.el;
}

const nomeDoLado = (t) => contaNaTela(t.dona.quem, t.dona.carteira ? "" : NOME[t.tipo]);
const emTexto = (t) => contaEmTexto(t.dona.quem, t.dona.carteira ? "" : NOME[t.tipo]);
/** Antes da abertura do mês, o saldo de agora já conta com o que passou. */
const jaContado = (t, dia) => { const m = t?.conta?.abertura?.mes; return m && dia < `${m}-01` ? m : null; };

/** Onde a receita entra: a conta e depois o tipo dela. `nova`: começa na primeira conta. Ao corrigir, vale a que estava. */
export function quemRecebe({ conta_id, nova, aoMudar }) {
  const contas = contasComTipos([conta_id]), todos = contas.flatMap((g) => g.tipos), daConta = (id) => todos.find((t) => t.conta && t.conta.id === Number(id));
  const um = lado("Entra em", "que recebe", contas, true, () => aoMudar());
  um.por(daConta(conta_id) ?? (nova ? daConta(contasAtivas()[0]?.id) ?? todos.find((t) => !t.novo) : null));
  carregarBancos(um.escrever);
  return {
    el: h("div", { class: "recebe" }, um.el), por: (id) => um.por(daConta(id)), conta_id: () => um.ler()?.conta?.id,
    /** O que muda no saldo e nos investimentos. `rende`: a receita veio do próprio investimento. */
    efeito(valor, dia, rende) {
      const t = um.ler(), mes = jaContado(t, dia);
      if (!t) return [];
      return [t.tipo === "investimento" ? (rende ? "Faz parte do rendimento deste investimento." : "Entra como aporte no total aplicado, e não como rendimento.") : t.tipo === "poupanca" && !t.conta?.dia_a_dia && "Fica guardado, fora do saldo do dia a dia.",
        mes ? ["O saldo de ", nomeDoLado(t), ` já parte da abertura de ${nomeDoMes(mes)}, e não muda.`] : valor > 0 && [nomeDoLado(t), `: ${brl(t.saldo)} → ${brl(t.saldo + valor)}`]];
    },
    ler() {
      const t = um.ler(), falta = (el, texto) => { el.focus(); throw new Error(texto); };
      if (!t) falta(...um.falta());
      return t.conta ? { conta_id: t.conta.id } : { entra: t.corpo }; // a que já existe também espera no aparelho, se a internet cair
    },
  };
}

/** De onde sai e para onde vai. `valor` e `data` são os campos da janela; `corrigindo`, quando o lançamento já existe; `aoMudar` avisa quando vira ou deixa de ser conta de terceiro. */
export function trocaDeContas({ valor, data, chave, de_id, para_id, tipo, terceiro = "", corrigindo, aoMudar = () => {} }) {
  const contas = contasComTipos([de_id, para_id]), todos = contas.flatMap((g) => g.tipos), vivos = todos.filter((t) => !t.novo), meu = (t) => t.dona.chave === chave;
  const nome = nomeDoLado;
  const depois = h("ul", { class: "depois", "aria-live": "polite" }), titulo = h("b"), nota = h("span"), caixa = h("div", { class: "entra", role: "status" }, titulo, nota, depois);
  const de = lado("De", "de origem", contas.filter((g) => g.tipos.some((t) => !t.novo)), false, () => ver()), para = lado("", "de destino", contas, true, () => ver());
  const outro = h("input", { type: "checkbox", checked: Boolean(terceiro), onchange: () => { mostrar(); aoMudar(); if (outro.checked) quem.focus(); } });
  const quem = h("input", { autocomplete: "off", maxlength: 60, placeholder: "Nome de quem recebeu", value: terceiro, oninput: () => ver() }), blocoQuem = campo("Para quem foi enviado", quem);
  const daConta = (id) => todos.find((t) => t.conta && t.conta.id === id);
  const primeiro = daConta(de_id) ?? vivos.find((t) => meu(t) && t.tipo === tipo) ?? vivos.find(meu) ?? vivos[0];
  // com mais de um destino possível, quem escolhe é a pessoa
  const segundo = daConta(para_id) ?? vivos.find((t) => meu(t) && t !== primeiro) ?? (vivos.length === 2 ? vivos.find((t) => t !== primeiro) : null);
  de.por(primeiro); para.por(segundo);
  /** O nome e o que a transferência significa para o saldo do dia e para os investimentos. */
  const sentido = (a, b) => (outro.checked ? ["Gasto", "O dinheiro sai das suas contas e conta nos gastos do mês, na categoria escolhida."] : finalidade(movimentoDe(a.tipo, b.tipo)));
  function ver() {
    const v = centavos(valor.value), a = de.ler(), b = outro.checked ? null : para.ler(), futura = data.value > estado.hoje;
    inverter.disabled = !a || !b || Boolean(b.novo);
    depois.hidden = Boolean(corrigindo);
    if (!a || (!b && !outro.checked) || a === b) { depois.replaceChildren(); titulo.textContent = ""; nota.textContent = a && a === b ? "Escolha duas contas diferentes." : ""; caixa.hidden = !nota.textContent; return; }
    const linha = (t, s) => h("li", {}, h("span", {}, nome(t)), h("span", {}, brl(t.saldo), v > 0 && !futura && !jaContado(t, data.value) && [" → ", h("b", { class: t.saldo + s * v < 0 && "bad" }, brl(t.saldo + s * v))])), mes = jaContado(a, data.value) ?? jaContado(b, data.value);
    depois.replaceChildren(linha(a, -1), ...(b ? [linha(b, 1)] : []));
    const [chamada, explica] = sentido(a, b);
    caixa.hidden = false; titulo.textContent = chamada;
    nota.textContent = [explica, futura ? "Data futura: fica previsto até você confirmar." : mes && `O saldo de agora já parte da abertura de ${nomeDoMes(mes)}. Nesta data, a transferência fica registrada e não muda o saldo.`].filter(Boolean).join(" ");
  }
  const inverter = h("button", { type: "button", class: "icon", "aria-label": "Inverter", title: "Inverter", onclick: () => { const a = de.ler(), b = para.ler(); de.por(b); para.por(a); ver(); } }, "⇅");
  const meio = h("div", { class: "meio" }, h("h3", {}, "Para"), inverter), lados = h("div", { class: "troca" }, de.el, meio, para.el);
  function mostrar() {
    para.el.hidden = meio.hidden = outro.checked; blocoQuem.hidden = !outro.checked;
    ver();
  }
  valor.addEventListener("input", ver); data.addEventListener("input", ver);
  mostrar();
  carregarBancos(() => { de.escrever(); para.escrever(); ver(); });
  return {
    bastam: vivos.length > 0, terceiro: () => outro.checked,
    el: h("div", {}, lados, h("label", { class: "na" }, outro, "Conta de terceiro"), blocoQuem, caixa),
    ler() {
      const falta = (el, texto) => { el.focus(); throw new Error(texto); }, a = de.ler(), b = para.ler();
      if (!a) falta(...de.falta(["Escolha de onde sai o dinheiro.", "Escolha a conta de onde sai o dinheiro.", "Escolha o tipo da conta de onde sai o dinheiro."]));
      if (outro.checked) {
        const nomeDele = quem.value.trim();
        if (!nomeDele) falta(quem, "Escreva para quem foi enviado.");
        return { de: a.corpo, terceiro: nomeDele, texto: `de ${emTexto(a)} para ${nomeDele}` };
      }
      if (!b) falta(...para.falta(["Escolha para onde vai o dinheiro.", "Escolha a conta que recebe o dinheiro.", "Escolha o tipo da conta que recebe o dinheiro."]));
      if (a === b) falta(para.el.querySelector("select"), "Escolha duas contas diferentes.");
      return { de: a.corpo, para: b.corpo, texto: `de ${emTexto(a)} para ${emTexto(b)}` };
    },
  };
}

/** Grava e oferece desfazer. */
export async function gravarTransferencia(corpo, texto) {
  const l = await api("POST", "transferencias", corpo);
  return mudar(() => {}, `${texto}${l.situacao === "previsto" ? ", previsto" : ""}`, () => api("DELETE", `lancamentos/${l.id}`));
}

/** `item`: a conta tocada, com a ficha dela. `tipo` escolhe de onde sai. */
export function janelaTransferir(item, receber, tipo) {
  const valor = campoValor(0), data = h("input", { type: "date", value: estado.hoje, min: "2000-01-01", max: "2100-12-31" }), pedido = crypto.randomUUID();
  const troca = trocaDeContas({ valor, data, chave: item.conta?.grupo ?? item.banco, tipo });
  if (!troca.bastam) return avisar("Para transferir, inclua outra conta.");
  janela({
    titulo: "Transferir", rotulo: "Transferir", campos: [campo("Valor em reais", valor), troca.el, campo("Data", comCalendario(data, estado.hoje))],
    async salvar() {
      const v = centavos(valor.value), { texto, ...pontas } = troca.ler();
      if (!v) { valor.focus(); throw new Error("Digite um valor maior que zero."); }
      if (!data.value) throw new Error("Escolha a data.");
      await gravarTransferencia({ ...pontas, valor: v, data: data.value, pedido }, `${brl(v)} ${texto}`);
      receber?.(await api("GET", "historico"));
    },
  });
  valor.focus();
}

/** Os tipos de uma conta do app: ela e as que dividem o mesmo cadastro. */
export const tiposDoApp = (c) => emOrdem(contasAtivas().filter((x) => x.grupo === c.grupo).map((x) => ({ tipo: x.tipo, saldo: x.saldo, conta: x })));
