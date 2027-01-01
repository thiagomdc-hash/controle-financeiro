// Janelas de incluir e editar.
import { camposDaConta } from "./banco.js";
import { contasAtivas, descartar, estado, mudar, salvarNovo } from "./estado.js";
import { gravarTransferencia, secaoDeTipos, trocaDeContas } from "./tipos.js";
import { $, api, avisar, brl, centavos, ddmm, h, nomeDoMes, partes } from "./util.js";

let focoAoVoltar = null;
/** Depois de redesenhar, devolve o foco a quem abriu a janela. */
export function devolverFoco() {
  if (!focoAoVoltar || $("dialog[open]")) return;
  const el = $(`[data-foco="${focoAoVoltar}"]`);
  if (el && [document.body, null].includes(document.activeElement)) { el.focus({ preventScroll: true }); focoAoVoltar = null; }
}

/** `salvar` lança erro para manter a janela aberta com a mensagem. */
export function janela({ titulo, campos, salvar, rotulo = "Salvar", excluir, solida, larga, marca }) {
  focoAoVoltar = document.activeElement?.dataset?.foco || focoAoVoltar;
  const erro = h("p", { class: "erro", role: "alert", hidden: true });
  const botao = salvar && h("button", { class: "btn primary" }, rotulo);
  const fechar = () => d.close();
  const tentar = async (acao) => {
    erro.hidden = true;
    d.querySelectorAll(".actions button").forEach((b) => { b.disabled = true; });
    try { if (await acao() !== false) fechar(); } catch (e) { erro.textContent = e.message; erro.hidden = false; }
    d.querySelectorAll(".actions button").forEach((b) => { b.disabled = false; });
  };
  const d = h("dialog", { "aria-label": titulo, ...((solida || larga) && { class: larga ? "solida larga" : "solida" }) },
    h("form", { novalidate: true, onsubmit: (e) => { e.preventDefault(); if (salvar && !botao.disabled) tentar(salvar); } },
      h("h2", {}, marca, titulo), campos, erro,
      h("div", { class: "actions" },
        excluir && h("button", { type: "button", class: "btn danger", onclick: () => tentar(excluir.acao) }, excluir.rotulo),
        h("button", { type: "button", class: "btn", onclick: fechar }, salvar ? "Cancelar" : "Fechar"), botao)));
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

export function campoValor(inicial, mais = { class: "dinheiro" }) {
  const el = h("input", { ...mais, inputmode: "numeric", autocomplete: "off", placeholder: "0,00", value: inicial ? partes(inicial).join(",") : "" });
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

/** Sem argumento, inclui. Com `l`, edita o que está no servidor. Com `pendente`, corrige um recusado. */
export function janelaLancamento({ l, pendente, tipo: comecaEm } = {}) {
  const contas = contasAtivas();
  if (!contas.length && !(comecaEm && estado.partesLivres.some((p) => p.tem))) {
    if (estado.semRede) return avisar("Inclua uma conta quando a internet voltar.");
    avisar("Inclua uma conta antes do primeiro lançamento.");
    return janelaIncluirConta();
  }
  if (l?.tipo === "ajuste") return janelaAjusteFeito(l);
  const base = l ? {
    tipo: l.tipo, valor: Math.abs(l.valor), data: l.data, descricao: l.descricao, categoria_id: l.categoria_id,
    conta_id: l.tipo === "transferencia" && l.valor > 0 ? l.outra_conta_id : l.conta_id,
    destino_id: l.tipo === "transferencia" ? (l.valor > 0 ? l.conta_id : l.outra_conta_id) : null,
  } : pendente?.corpo ?? {};
  // Um código por janela aberta: tocar duas vezes em Salvar não grava duas vezes
  const pedido = crypto.randomUUID();
  base.terceiro = l?.terceiro || pendente?.corpo.terceiro || "";
  let tipo = base.terceiro && !estado.semRede ? "transferencia" : base.tipo ?? comecaEm ?? "gasto", escolheu = Boolean(l || pendente), espera;

  const valor = campoValor(base.valor), descricao = h("input", { autocomplete: "off", maxlength: 80, placeholder: "Ex.: Padaria", value: base.descricao ?? "" });
  const data = h("input", { type: "date", value: base.data ?? estado.hoje, min: "2000-01-01", max: "2100-12-31" });
  const conta = escolha(contas, base.conta_id), destino = escolha(contas, base.destino_id ?? contas.find((c) => String(c.id) !== conta.value)?.id);
  const categoria = h("select", {}), dica = h("span", { class: "dica", role: "status" }), dicaData = h("span", { class: "dica", role: "status" });
  const blocoCategoria = h("div", {}, campo("Categoria", categoria), dica), nomeConta = h("span", {});
  const blocoDestino = campo("Para", destino), blocoConta = h("label", { class: "field" }, nomeConta, conta);
  // Com internet, a transferência escolhe também o tipo de cada lado. Sem ela, só as contas que o aparelho conhece
  const transfere = base.tipo === "transferencia", troca = !estado.semRede && trocaDeContas({ valor, data, corrigindo: Boolean(l), terceiro: base.terceiro, aoMudar: () => { escolheu = false; montar(); }, ...((transfere || base.terceiro) && { de_id: base.conta_id, para_id: base.destino_id }) });
  /** O que vai para a conta de um terceiro é gasto: tem categoria. */
  const comoGasto = () => tipo === "transferencia" && Boolean(troca) && troca.terceiro(), tipoDaCategoria = () => (comoGasto() ? "gasto" : tipo);

  function montar() {
    const tr = tipo === "transferencia";
    blocoCategoria.hidden = tr && !comoGasto();
    blocoDestino.hidden = !tr || Boolean(troca);
    blocoConta.hidden = tr && Boolean(troca);
    if (troca) troca.el.hidden = !tr;
    verData();
    nomeConta.textContent = tr ? "De" : "Conta";
    const lista = estado.categorias.filter((c) => c.tipo === tipoDaCategoria() && (!c.arquivada || c.id === base.categoria_id));
    categoria.replaceChildren(...escolha(lista, null, "Sem categoria").children);
    categoria.value = tipoDaCategoria() === base.tipo ? base.categoria_id ?? "" : "";
    dica.textContent = "";
    sugerir();
  }
  function sugerir() {
    clearTimeout(espera);
    if (escolheu || tipoDaCategoria() === "transferencia" || estado.semRede) return;
    const texto = descricao.value.trim(), noTipo = tipoDaCategoria();
    if (!texto) { categoria.value = ""; dica.textContent = ""; return; }
    espera = setTimeout(async () => {
      const r = await api("GET", `sugestao?${new URLSearchParams({ tipo: noTipo, descricao: texto })}`).catch(() => null);
      if (!r || escolheu || noTipo !== tipoDaCategoria() || texto !== descricao.value.trim()) return;
      categoria.value = r.categoria_id ?? "";
      dica.textContent = r.categoria_id ? "Sugerida pelos lançamentos anteriores" : "";
    }, 250);
  }
  const verData = () => { dicaData.textContent = data.value > estado.hoje && !(troca && tipo === "transferencia") ? "Data futura: fica previsto até você confirmar" : ""; };
  categoria.addEventListener("change", () => { escolheu = true; dica.textContent = ""; });
  descricao.addEventListener("input", sugerir);
  data.addEventListener("input", verData);

  const tipos = !l && opcoes("Tipo", ["gasto", "receita", "transferencia"].map((t) => [t, NOMES_DE_TIPO[t]]), tipo, (t) => { tipo = t; escolheu = false; montar(); });
  montar();
  verData();

  async function salvar() {
    const tr = tipo === "transferencia";
    const corpo = {
      valor: centavos(valor.value), data: data.value, descricao: descricao.value.trim(), conta_id: Number(conta.value),
      destino_id: tr ? Number(destino.value) : null, categoria_id: tr || !categoria.value ? null : Number(categoria.value),
    };
    const falhar = (texto, el) => { el.focus(); throw new Error(texto); };
    if (!corpo.valor) falhar("Digite um valor maior que zero.", valor);
    if (!corpo.data) falhar("Escolha a data.", data);
    if (tr && troca) {
      const { texto, ...pontas } = troca.ler(), { de, para, terceiro } = pontas, categoria_id = terceiro && categoria.value ? Number(categoria.value) : null;
      const comum = { ...pontas, categoria_id, valor: corpo.valor, data: corpo.data, descricao: corpo.descricao };
      if (l) {
        await api("PUT", `transferencias/${l.id}`, comum);
        return mudar(() => {}, `${corpo.descricao || terceiro || "Transferência"}: mudança salva`);
      }
      if (terceiro && de.conta_id) { // gasto comum com o nome de quem recebeu: também espera no aparelho se a internet cair
        await salvarNovo({ valor: corpo.valor, data: corpo.data, descricao: corpo.descricao, conta_id: de.conta_id, destino_id: null, categoria_id, terceiro, tipo: "gasto", pedido, previsto: corpo.data > estado.hoje }, corpo.descricao || `Para ${terceiro}`);
        if (pendente) await descartar(pendente.pedido);
        return;
      }
      if (terceiro || !de.conta_id || !para.conta_id || para.tipo) {
        await gravarTransferencia({ ...comum, pedido }, `${brl(corpo.valor)} ${texto}`);
        if (pendente) await descartar(pendente.pedido);
        return;
      }
      Object.assign(corpo, { conta_id: de.conta_id, destino_id: para.conta_id }); // as duas já existem: se a internet cair agora, fica guardado no aparelho
    }
    if (!corpo.conta_id) falhar("Escolha a conta.", conta);
    if (tr && !corpo.destino_id) falhar("Escolha a conta de destino.", destino);
    if (tr && corpo.conta_id === corpo.destino_id) falhar("Escolha duas contas diferentes.", destino);
    const nome = corpo.descricao || NOMES_DE_TIPO[tipo];
    if (l) {
      await api("PUT", `lancamentos/${l.id}`, corpo);
      return mudar(() => {}, `${nome}: mudança salva`);
    }
    if (base.terceiro && tipo === "gasto") corpo.terceiro = base.terceiro;
    await salvarNovo({ ...corpo, tipo, pedido, previsto: corpo.data > estado.hoje }, nome);
    if (pendente) await descartar(pendente.pedido);
  }

  janela({
    titulo: l ? `Editar ${NOMES_DE_TIPO[tipo].toLowerCase()}` : pendente ? "Corrigir lançamento" : "Incluir lançamento",
    campos: [
      pendente && h("p", { class: "erro" }, pendente.erro), tipos, campo("Valor em reais", valor), campo("Descrição", descricao), troca && troca.el, blocoCategoria,
      h("div", { class: "pair" }, blocoConta, blocoDestino, campo("Data", data)), dicaData,
    ],
    salvar,
    excluir: l ? { rotulo: "Excluir", acao: () => excluirLancamento(l) } : pendente && { rotulo: "Descartar", acao: () => descartar(pendente.pedido) },
  });
  if (!l) valor.focus();
}

const excluirLancamento = (l) => mudar(() => api("DELETE", `lancamentos/${l.id}`), `${l.descricao || NOMES_DE_TIPO[l.tipo]}: excluído`,
  () => api("POST", `lancamentos/${l.id}/restaurar`));

function janelaAjusteFeito(l) {
  janela({
    titulo: "Ajuste de saldo", campos: h("p", { class: "apoio" }, `${brl(l.valor)} em ${l.conta}, no dia ${ddmm(l.data)}. Não conta como gasto nem receita.`),
    excluir: { rotulo: "Excluir", acao: () => excluirLancamento(l) },
  });
}

export function janelaPendente(p) {
  if (p.erro) return janelaLancamento({ pendente: p });
  janela({
    titulo: "Aguardando envio",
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
  const soCarteira = h("div", {}, campo("Saldo em reais", saldo), campo("Data desse saldo", data));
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
      h("p", { class: "apoio" }, c.nome), campo("Tipo", tipo), grupo("Uso", uso), conectada && grupo("Já aparece nos investimentos conectados?", conectada),
      c.abertura ? h("p", { class: "nota apoio" }, `O saldo parte da abertura de ${nomeDoMes(c.abertura.mes)}: ${brl(c.abertura.saldo)}. Para mudar, escolha o mês em Contas e toque em Corrigir este mês.`)
        : [h("p", { class: "nota apoio" }, "Saldo no dia em que a conta começou no app:"), saldo.campos, campo("Data do saldo inicial", data)],
      h("button", { type: "button", class: "link", onclick: (e) => { e.target.closest("dialog").close(); janelaAjuste(c); } }, "Ajustar saldo"),
    ],
    async salvar() {
      await api("PUT", `contas/${c.id}`, { nome: c.titulo, tipo: tipo.value, dia_a_dia: uso.valor, saldo_inicial: c.abertura ? c.saldo_inicial : saldo.ler(), data_inicial: data.value });
      if (conectada && conectada.valor !== c.ja_conectada && tipo.value === "investimento") await api("POST", `contas/${c.id}/conectada`, { ja_conectada: conectada.valor });
      receber?.(await api("GET", "historico"));
      return mudar(() => {}, `${c.nome}: mudança salva`);
    },
  });
}

export function janelaAjuste(c) {
  const saldo = campoSaldo(c.saldo), pedido = crypto.randomUUID();
  janela({
    titulo: `Ajustar saldo: ${c.nome}`, rotulo: "Ajustar",
    campos: [h("p", { class: "apoio" }, `No app: ${brl(c.saldo)}. Digite quanto há de verdade. A diferença não conta como gasto nem receita.`), saldo.campos],
    async salvar() {
      await api("POST", `contas/${c.id}/ajuste`, { saldo_real: saldo.ler(), pedido });
      return mudar(() => {}, `${c.nome}: saldo ajustado`);
    },
  });
}

// ---------- categoria ----------

export function janelaCategoria(tipo, c) {
  const nomesDasCores = ["Ameixa", "Petróleo", "Oliva", "Rosa", "Violeta", "Café", "Grafite"];
  let cor = c?.cor ?? estado.cores[0];
  const nome = h("input", { autocomplete: "off", maxlength: 60, value: c?.nome ?? "" });
  const cores = h("div", { class: "cores", role: "group", "aria-label": "Cor" }, estado.cores.map((x, i) =>
    h("button", { type: "button", "aria-label": nomesDasCores[i], "aria-pressed": String(x === cor), vars: { "--c": x }, onclick: (e) => {
      cor = x;
      for (const b of cores.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
    } })));
  janela({
    titulo: `${c ? "Editar" : "Incluir"} categoria de ${tipo}`, campos: [campo("Nome", nome), grupo("Cor", cores)],
    async salvar() {
      if (!nome.value.trim()) { nome.focus(); throw new Error("Dê um nome para a categoria."); }
      await api(c ? "PUT" : "POST", c ? `categorias/${c.id}` : "categorias", { nome: nome.value, cor, ...(!c && { tipo }) });
      return mudar(() => {}, `${nome.value.trim()}: categoria salva`);
    },
    excluir: c && { rotulo: "Arquivar", acao: () => mudar(() => api("POST", `categorias/${c.id}/arquivar`), `${c.nome}: arquivada`, () => api("POST", `categorias/${c.id}/reativar`)) },
  });
  if (!c) nome.focus();
}
