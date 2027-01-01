// O que a pessoa tem em cada banco (conta corrente, poupança e investimento) e a transferência entre eles.
import { bancoDe, carregarBancos, quemE, tituloDaConta } from "./banco.js";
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
const ativaHoje = (c) => c.mudancas.filter((m) => m <= estado.hoje).length % 2 === 0;

/** As contas entre as quais o dinheiro anda, cada uma com os tipos dela, também as da planilha que ainda não são conta do app.
 *  `novo`: a conta ainda não tem esse tipo, que nasce com a transferência. `usadas`: contas que entram mesmo paradas. */
function contasComTipos(usadas) {
  const grupos = new Map(), por = (chave, quem) => grupos.get(chave) ?? grupos.set(chave, { chave, quem, tipos: [] }).get(chave);
  for (const c of contasAtivas().filter((c) => ativaHoje(c) || usadas.includes(c.id))) por(c.grupo, { ...c, nome: c.titulo }).tipos.push({ tipo: c.tipo, saldo: c.saldo, conta: c, corpo: { conta_id: c.id } });
  for (const p of estado.partesLivres) por(p.grupo ?? p.banco, p).tipos.push({ tipo: p.parte, saldo: p.saldo, novo: !p.tem, corpo: { banco: p.banco, parte: p.parte } });
  return [...grupos.values()].map((g) => {
    const base = (g.tipos.find((t) => t.conta) ?? g.tipos.find((t) => !t.novo) ?? g.tipos[0]).corpo;
    g.carteira = g.tipos.some((t) => t.tipo === "carteira");
    if (!g.carteira) for (const tipo of Object.keys(DICA)) if (!g.tipos.some((t) => t.tipo === tipo)) g.tipos.push({ tipo, saldo: 0, novo: true, corpo: { ...base, tipo } });
    for (const t of emOrdem(g.tipos)) t.dona = g;
    return g;
  });
}

/** Um lado da transferência: primeiro a conta, depois o tipo. */
function lado(rotulo, qual, contas, comNovos, aoTrocar) {
  const conta = h("select", { "aria-label": rotulo, onchange: () => { listarTipos(); aoTrocar(); } }, h("option", { value: "", disabled: true }, "Escolha a conta"), contas.map((g, k) => h("option", { value: k })));
  const tipo = h("select", { "aria-label": `Tipo de conta ${qual}`, onchange: () => aoTrocar() }), blocoTipo = campo("Tipo de conta", tipo);
  const tiposDe = (g) => (g ? g.tipos.filter((t) => comNovos || !t.novo) : []);
  /** Só vem escolhido quando não há dúvida: a conta tem um tipo só. */
  function listarTipos(escolhido) {
    const g = contas[conta.value], lista = tiposDe(g), vivos = lista.filter((t) => !t.novo), novos = lista.filter((t) => t.novo), opcao = (t) => h("option", { value: t.tipo }, NOME[t.tipo]), marcado = escolhido ?? (vivos.length === 1 ? vivos[0] : null);
    tipo.replaceChildren(h("option", { value: "", disabled: true }, "Escolha o tipo"), ...vivos.map(opcao), ...(novos.length ? [h("optgroup", { label: "Ainda sem uso" }, novos.map(opcao))] : []));
    tipo.value = marcado ? marcado.tipo : "";
    tipo.disabled = !g;
    blocoTipo.hidden = Boolean(g?.carteira);
  }
  const escrever = () => contas.forEach((g, k) => { conta.options[k + 1].textContent = deQuem(g.quem); });
  const por = (t, g = t?.dona) => { conta.value = g ? contas.indexOf(g) : ""; listarTipos(t); };
  escrever();
  return { el: h("div", { class: "par" }, campo(rotulo, conta), blocoTipo), conta, tipo, por, escrever, ler: () => tiposDe(contas[conta.value]).find((t) => t.tipo === tipo.value) };
}

/** De onde sai e para onde vai. `valor` e `data` são os campos da janela; `corrigindo`, quando o lançamento já existe; `aoMudar` avisa quando vira ou deixa de ser conta de terceiro. */
export function trocaDeContas({ valor, data, chave, de_id, para_id, tipo, terceiro = "", corrigindo, aoMudar = () => {} }) {
  const contas = contasComTipos([de_id, para_id]), todos = contas.flatMap((g) => g.tipos), vivos = todos.filter((t) => !t.novo), meu = (t) => t.dona.chave === chave;
  const nome = (t) => (t.dona.carteira ? deQuem(t.dona.quem) : `${deQuem(t.dona.quem)}: ${NOME[t.tipo]}`);
  const depois = h("ul", { class: "depois", "aria-live": "polite" }), titulo = h("b"), nota = h("span"), caixa = h("div", { class: "entra", role: "status" }, titulo, nota, depois);
  const de = lado("De", "de origem", contas.filter((g) => g.tipos.some((t) => !t.novo)), false, () => ver()), para = lado("Para", "de destino", contas, true, () => ver());
  const outro = h("input", { type: "checkbox", checked: Boolean(terceiro), onchange: () => { mostrar(); aoMudar(); if (outro.checked) quem.focus(); } });
  const quem = h("input", { autocomplete: "off", maxlength: 60, placeholder: "Nome de quem recebeu", value: terceiro, oninput: () => ver() }), blocoQuem = campo("Para quem foi enviado", quem);
  const daConta = (id) => todos.find((t) => t.conta && t.conta.id === id);
  const primeiro = daConta(de_id) ?? vivos.find((t) => meu(t) && t.tipo === tipo) ?? vivos.find(meu) ?? vivos[0];
  // com mais de um destino possível, quem escolhe é a pessoa
  const segundo = daConta(para_id) ?? vivos.find((t) => meu(t) && t !== primeiro) ?? (vivos.length === 2 ? vivos.find((t) => t !== primeiro) : null);
  de.por(primeiro); para.por(segundo);
  /** Antes da abertura do mês, o saldo de agora já conta com o que passou. */
  const jaContado = (t) => { const m = t?.conta?.abertura?.mes; return m && data.value < `${m}-01` ? m : null; };
  /** O nome e o que a transferência significa para o saldo do dia e para os investimentos. */
  const sentido = (a, b) => (outro.checked ? ["Gasto", "O dinheiro sai das suas contas e conta nos gastos do mês, na categoria escolhida."] : finalidade(movimentoDe(a.tipo, b.tipo)));
  function ver() {
    const v = centavos(valor.value), a = de.ler(), b = outro.checked ? null : para.ler(), futura = data.value > estado.hoje;
    inverter.disabled = !a || !b || Boolean(b.novo);
    depois.hidden = Boolean(corrigindo);
    if (!a || (!b && !outro.checked) || a === b) { depois.replaceChildren(); titulo.textContent = ""; nota.textContent = a && a === b ? "Escolha duas contas diferentes." : ""; caixa.hidden = !nota.textContent; return; }
    const linha = (t, s) => h("li", {}, h("span", {}, nome(t)), h("span", {}, brl(t.saldo), v > 0 && !futura && !jaContado(t) && [" → ", h("b", { class: t.saldo + s * v < 0 && "bad" }, brl(t.saldo + s * v))])), mes = jaContado(a) ?? jaContado(b);
    depois.replaceChildren(linha(a, -1), ...(b ? [linha(b, 1)] : []));
    const [chamada, explica] = sentido(a, b);
    caixa.hidden = false; titulo.textContent = chamada;
    nota.textContent = [explica, futura ? "Data futura: fica previsto até você confirmar." : mes && `O saldo de agora já parte da abertura de ${nomeDoMes(mes)}. Nesta data, a transferência fica registrada e não muda o saldo.`].filter(Boolean).join(" ");
  }
  const inverter = h("button", { type: "button", class: "icon", "aria-label": "Inverter", title: "Inverter", onclick: () => { const a = de.ler(), b = para.ler(); de.por(b); para.por(a); ver(); } }, "⇅");
  const lados = h("div", { class: "troca" }, h("div", {}, de.el, para.el), inverter);
  function mostrar() {
    para.el.hidden = inverter.hidden = outro.checked; blocoQuem.hidden = !outro.checked;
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
      if (!a) falta(de.conta.value === "" ? de.conta : de.tipo, de.conta.value === "" ? "Escolha de onde sai o dinheiro." : "Escolha o tipo da conta de onde sai o dinheiro.");
      if (outro.checked) {
        const nomeDele = quem.value.trim();
        if (!nomeDele) falta(quem, "Escreva para quem foi enviado.");
        return { de: a.corpo, terceiro: nomeDele, texto: `de ${nome(a)} para ${nomeDele}` };
      }
      if (!b) falta(para.conta.value === "" ? para.conta : para.tipo, para.conta.value === "" ? "Escolha para onde vai o dinheiro." : "Escolha o tipo da conta que recebe o dinheiro.");
      if (a === b) falta(para.tipo, "Escolha duas contas diferentes.");
      return { de: a.corpo, para: b.corpo, texto: `de ${nome(a)} para ${nome(b)}` };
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
