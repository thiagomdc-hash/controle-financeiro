// Quem é a conta: banco com ícone, titular com marcador, apelido, agência e número. Usado nas duas janelas de conta e na lista.
import { api, h, valoresEscondidos } from "./util.js";

const campo = (rotulo, el) => h("label", { class: "field" }, rotulo, el);
const limpo = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
const junto = (s) => s.trim().split(/\s+/).join(" ");

// ---------- a lista de bancos ----------

let lista = [], porId = {}, pedido = null;
/** Busca a lista uma vez. Sem internet, a pessoa ainda pode escrever o nome do banco. */
export function carregarBancos(depois) {
  if (lista.length) return;
  pedido ??= api("GET", "bancos").then((l) => { lista = l; porId = Object.fromEntries(l.map((b) => [b.id, b])); }).finally(() => { pedido = null; });
  pedido.then(depois, () => {});
}
export const nomeDoBanco = (id) => porId[id]?.nome ?? id;
const SIGLAS = { bb: "00000000", btg: "30306294" };
const pelaSigla = (texto) => SIGLAS[limpo(texto)] ?? lista.find((b) => b.popular && limpo(b.nome) === limpo(texto))?.id ?? "";
/** O banco que dá nome ao cartão: "Nubank Ana" usa o ícone do Nubank. */
export const bancoDoNome = (nome) => SIGLAS[limpo(nome).split(" ")[0]] ?? lista.filter((b) => b.popular && `${limpo(nome)} `.startsWith(`${limpo(b.nome)} `)).sort((a, b) => b.nome.length - a.nome.length)[0]?.id ?? "";
/** O banco que a pessoa escolheu ou, enquanto ela não disser, o que o nome da planilha sugere. */
export const bancoDe = (i) => (i.semBanco ? "" : i.instituicao ?? pelaSigla((i.banco ?? i.nome).split("|")[0]));
export const apelidoDe = (i) => (i.instituicao != null || !bancoDe(i) ? i.apelido ?? "" : pelaSigla(i.nome.split("|")[0]) === bancoDe(i) ? "" : i.nome);
/** BrasilPrev não tem agência nem número: já vem marcada até a pessoa dizer outra coisa. */
export const semDadosDe = (i) => !!i.sem_dados || (i.instituicao == null && bancoDe(i) === "brasilprev" && !i.agencia && !i.numero);
/** Banco e apelido. Sem banco, o nome que a pessoa deu. */
export const tituloDaConta = (i) => (bancoDe(i) ? [nomeDoBanco(bancoDe(i)), apelidoDe(i)].filter(Boolean).join(", ") : i.nome);

export function procurar(texto) {
  const s = limpo(texto);
  if (!s) return [];
  const nota = (b) => (b.codigo && b.codigo === s.padStart(3, "0") ? 0 : limpo(b.nome).startsWith(s) ? 1 : limpo(b.nome).split(" ").some((x) => x.startsWith(s)) ? 2 : ` ${limpo(b.oficial)}`.includes(` ${s}`) ? 3 : 9) + (b.popular ? 0 : 3);
  return lista.map((b) => [nota(b), b]).filter(([n]) => n < 9).sort((a, b) => a[0] - b[0] || a[1].nome.length - b[1].nome.length).slice(0, 5).map(([, b]) => b);
}

/** O ícone do banco: o enviado pela pessoa, o da lista ou as iniciais. O nome vem sempre escrito ao lado. */
export function logo(id, nome, imagens = {}, tamanho = "") {
  const src = imagens[id] ?? (porId[id]?.icone && `/bancos/${id}.png`), escrito = id ? nomeDoBanco(id) : nome;
  return src ? h("img", { class: `logo ${tamanho}`, src, alt: "" }) : h("i", { class: `logo letra ${tamanho}`, "aria-hidden": "true" }, escrito ? iniciais(escrito) : "?");
}
/** Reduz a imagem aqui mesmo e guarda como PNG. */
async function reduzir(arquivo) {
  const foto = await createImageBitmap(arquivo), tela = h("canvas", { width: 96, height: 96 }), z = Math.min(96 / foto.width, 96 / foto.height);
  tela.getContext("2d").drawImage(foto, (96 - foto.width * z) / 2, (96 - foto.height * z) / 2, foto.width * z, foto.height * z);
  return tela.toDataURL("image/png");
}

// ---------- o marcador do titular ----------

/** Em "Banco | Pessoa", a pessoa é a sugestão de titular, até alguém escrever outro. */
export const quemE = (i) => i.titular ?? (i.banco ?? i.nome).split("|")[1]?.trim() ?? "";
const CORES = [["dourado", "Dourado"], ["verde", "Verde"], ["azul", "Azul"], ["terra", "Terracota"], ["lilas", "Lilás"], ["agua", "Água"], ["bege", "Bege"], ["cinza", "Cinza"]];
const LIGACAO = new Set(["de", "da", "do", "das", "dos", "e"]);
function iniciais(nome) {
  const p = nome.split(/\s+/).filter((x) => /[\p{L}\p{N}]/u.test(x) && !LIGACAO.has(x.toLocaleLowerCase("pt-BR"))), letra = (x) => [...(x ?? nome)][0].toLocaleUpperCase("pt-BR");
  return letra(p[0]) + (p.length > 1 ? letra(p.at(-1)) : "");
}
/** Sugestão para quem ainda não tem marcador: as iniciais e a primeira cor livre. */
function sugerir(nome, usadas) {
  const livre = CORES.find(([c]) => !Object.values(usadas).some((m) => m.cor === c));
  return { cor: (livre ?? CORES[Object.keys(usadas).length % CORES.length])[0], letras: iniciais(nome) };
}
/** O marcador é da pessoa, igual em todas as contas dela. */
export function marcasDe(titulares, salvas) {
  const todas = Object.fromEntries(titulares.filter((t) => salvas[t]).map((t) => [t, salvas[t]]));
  for (const t of titulares) todas[t] ??= sugerir(t, todas);
  return todas;
}
// O nome da pessoa vem sempre escrito ao lado: a cor e as letras só ajudam a achar
export const selo = (m, tamanho) => h("i", { class: `selo ${m ? `cor-${m.cor}` : "sem"}${tamanho ? ` ${tamanho}` : ""}`, "aria-hidden": "true" }, m?.letras);


// ---------- a conta nas telas: banco, marcador e número ----------

let marcas = {};
export const marcasDoApp = () => marcas;
const semTipo = (q) => ({ ...q, nome: q.titulo ?? q.nome }); // o nome completo pode trazer o tipo no fim
/** Guarda o marcador de todo mundo, para qualquer tela mostrar. */
export function guardarMarcas(contas, pessoas, salvas) {
  const donos = [...new Set(contas.map((c) => quemE(semTipo(c))).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  marcas = marcasDe([...new Set([...donos, ...pessoas])], salvas);
}
/** O nome do banco. Sem internet não há a lista: vale o começo do nome da conta. */
export function bancoEscrito(c) {
  const q = semTipo(c), id = bancoDe(q);
  return id ? (nomeDoBanco(id) === id ? q.nome.split(",")[0] : nomeDoBanco(id)) : q.nome.split("|")[0].trim();
}
/** Banco e apelido, para as listas em que o marcador e o número têm lugar próprio. */
export const nomeSemDono = (c) => { const q = semTipo(c); return bancoDe(q) ? tituloDaConta(q) : q.nome.split("|")[0].trim(); };
export const donoDe = (c) => quemE(semTipo(c));
/** O número. Sem ele, o apelido, que é o que a pessoa escreveu para diferenciar. */
export const numeroDe = (c) => { const q = semTipo(c); return (!semDadosDe(q) && q.numero && (valoresEscondidos() ? "••••" : q.numero)) || (bancoDe(q) ? apelidoDe(q) : ""); };
const letrasDe = (c) => marcas[donoDe(c)]?.letras ?? "";
export const seloDaConta = (c) => { const dono = donoDe(c), m = marcas[dono]; return m && h("i", { class: `selo cor-${m.cor} mini`, role: "img", "aria-label": `Titular: ${dono}`, title: dono }, m.letras); };
/** O titular não vem escrito: quem diz é o marcador. O leitor de tela fala o nome. */
export function contaNaTela(c, tipo = "") {
  const m = seloDaConta(c), numero = numeroDe(c);
  return h("span", { class: "chama" }, h("span", {}, bancoEscrito(c)), m && [" ", m], numero && [" ", h("span", {}, numero)], tipo && h("span", { class: "chama-t" }, `: ${tipo}`));
}
/** O mesmo, só com texto: avisos e títulos de janela. */
export const contaEmTexto = (c, tipo = "") => [bancoEscrito(c), letrasDe(c), numeroDe(c)].filter(Boolean).join(" ") + (tipo && `: ${tipo}`);
/** O campo fechado repete o marcador com a cor. Navegador que não conhece mostra só o texto. */
export const campoFechado = () => h("button", { type: "button", tabindex: -1 }, h("selectedcontent"));
/** As contas de um banco num campo de escolha: marcador e número. Se duas ficarem iguais, entra o nome da pessoa. */
export function opcoesDeConta(contas, depois = () => "") {
  const texto = (c) => [letrasDe(c), numeroDe(c) || (donoDe(c) ? "Sem número" : contas.length > 1 ? "Sem titular" : "Conta única")].filter(Boolean).join(" "), todos = contas.map(texto);
  return contas.map((c, k) => { const m = marcas[donoDe(c)], igual = todos.filter((t) => t === todos[k]).length > 1 && donoDe(c);
    return [m && [h("i", { class: `selo cor-${m.cor} mini`, title: donoDe(c) }, m.letras), " "], todos[k].slice(m ? m.letras.length + 1 : 0) + (igual ? `, ${donoDe(c)}` : "") + depois(c)]; });
}

/** `antes`: a pessoa que está mudando de nome. Ela leva a cor, e as letras só mudam se eram as iniciais. */
export function marcadorDe(dono, acoes, antes) {
  // o que a pessoa mexeu no marcador vale por cima da sugestão, mesmo se ela corrigir o nome depois
  let mexido = {};
  const quem = () => junto(dono.value), levado = () => antes && { cor: antes.cor, letras: antes.letras === iniciais(antes.nome) ? iniciais(quem()) : antes.letras };
  const daPessoa = () => ({ ...(acoes.marcas[quem()] ?? levado() ?? sugerir(quem(), acoes.marcas)), ...mexido });
  const exemplo = h("span"), letras = h("input", { autocomplete: "off", maxlength: 2, "aria-label": "Letras do marcador", oninput: () => { mexido.letras = letras.value.trim().toLocaleUpperCase("pt-BR").slice(0, 2) || iniciais(quem()); marcar(); } });
  const cores = CORES.map(([cor, rotulo]) => h("button", { type: "button", class: `cor-${cor}`, "aria-label": rotulo, title: rotulo, onclick: () => { mexido.cor = cor; marcar(); } }));
  const titulo = h("h3"), vale = h("p", { class: "apoio" });
  const caixa = h("div", { class: "marcador" }, titulo, h("div", { class: "marca-linha" }, exemplo, h("div", { class: "field" }, letras), h("div", { class: "cores", role: "group", "aria-label": "Cor do marcador" }, cores)), vale);
  function marcar() {
    caixa.hidden = !quem();
    if (!quem()) return;
    const m = daPessoa();
    exemplo.replaceChildren(selo(m, "grande"));
    if (document.activeElement !== letras) letras.value = m.letras;
    cores.forEach((b, k) => b.setAttribute("aria-pressed", String(CORES[k][0] === m.cor)));
    titulo.textContent = `Marcador de ${quem()}`; vale.textContent = `Vale para todas as contas de ${quem()}.`;
  }
  dono.addEventListener("input", () => { if (acoes.marcas[quem()]) mexido = {}; marcar(); });
  marcar();
  return { caixa, ler: () => (quem() ? { ...acoes.sugeridas, [quem()]: daPessoa() } : {}) }; // grava também as sugestões que já estão à vista, para a cor de ninguém mudar depois
}

// ---------- listas que abrem embaixo do campo ----------

/** Setas e Esc. `aoSair` é o Esc no próprio campo. */
function teclas(el, caixa, fechar, aoSair = fechar) {
  el.addEventListener("keydown", (e) => {
    if (caixa.hidden) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); aoSair(); }
    if (e.key === "ArrowDown") { e.preventDefault(); caixa.querySelector("button").focus(); }
  });
  caixa.addEventListener("keydown", (e) => {
    const todos = [...caixa.querySelectorAll("button")], k = todos.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); el.focus(); fechar(); }
    if (e.key === "ArrowDown") { e.preventDefault(); todos[k + 1]?.focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); (todos[k - 1] ?? el).focus(); }
  });
}
let apertado = false;
for (const [evento, sim] of [["pointerdown", true], ["pointerup", false], ["pointercancel", false]]) addEventListener(evento, () => { apertado = sim; }, true);

/** O titular: quem já tem conta aparece embaixo, com o marcador. Um nome novo também vale. */
function campoTitular(valor, acoes) {
  const dono = h("input", { role: "combobox", "aria-expanded": "false", "aria-controls": "pessoas", autocomplete: "off", maxlength: 60, placeholder: "De quem é a conta", value: valor });
  const caixa = h("div", { class: "achados pessoas", id: "pessoas", hidden: true });
  const fechar = () => { caixa.hidden = true; dono.setAttribute("aria-expanded", "false"); };
  const escolher = (t) => { dono.value = t; dono.dispatchEvent(new Event("input")); dono.focus(); fechar(); };
  function listar(todas) {
    const s = limpo(dono.value), l = (acoes.pessoas ?? acoes.titulares).filter((t) => limpo(t) !== s && (todas || limpo(t).split(" ").some((x) => x.startsWith(s)) || limpo(t).startsWith(s))).slice(0, 5);
    if (!l.length) return fechar();
    caixa.replaceChildren(h("ul", { "aria-label": "Pessoas que já têm conta" }, l.map((t) => h("li", {}, h("button", { type: "button", onmousedown: (e) => e.preventDefault(), onclick: () => escolher(t) }, selo(acoes.marcas?.[t]), h("b", {}, t))))));
    caixa.hidden = false; dono.setAttribute("aria-expanded", "true");
  }
  dono.addEventListener("focus", () => listar(true));
  dono.addEventListener("input", () => listar(false));
  teclas(dono, caixa, fechar);
  // com o botão apertado, espera soltar: fechar antes tiraria do lugar o que a pessoa está clicando
  const bloco = h("div", { onfocusout: (e) => { if (bloco.contains(e.relatedTarget)) return; if (apertado) addEventListener("pointerup", () => setTimeout(() => { if (!bloco.contains(document.activeElement)) fechar(); }), { once: true }); else fechar(); } }, campo("Titular", dono), caixa);
  return { dono, bloco };
}

// ---------- os campos da janela ----------

/** `i`: a conta, ou null para uma nova. `acoes`: titulares e, quando a tela os conhece, marcadores e imagens enviadas. */
export function camposDaConta(i, acoes) {
  const nova = !i;
  i ??= { nome: "", banco: null, instituicao: "", apelido: "", titular: "", agencia: "", numero: "" };
  let banco = bancoDe(i), imagem = null, carteira = false, mexeu = false;
  const curto = { autocomplete: "off", maxlength: 20 };
  const nome = h("input", { autocomplete: "off", maxlength: 60, value: banco ? apelidoDe(i) : i.nome }), rotulo = h("span");
  const { dono, bloco: titular } = campoTitular(quemE(i), acoes);
  const agencia = h("input", { ...curto, value: i.agencia }), numero = h("input", { ...curto, value: i.numero });
  const na = h("input", { type: "checkbox", "aria-label": "Não se aplica (N/A)", checked: semDadosDe(i), onchange: () => travar() });
  const busca = h("input", { role: "combobox", "aria-expanded": "false", "aria-controls": "achados", autocomplete: "off", maxlength: 60, placeholder: "Digite o nome ou o código", value: banco && nomeDoBanco(banco) });
  const achados = h("div", { class: "achados", id: "achados", hidden: true }), icone = h("span"), envio = h("div"), resumo = h("p", { class: "apoio" });
  const antes = new Map();
  function travar() {
    for (const [el, dica] of [[agencia, "Ex.: 0001"], [numero, "Ex.: 12345-6"]]) {
      el.disabled = na.checked; el.placeholder = na.checked ? "N/A" : dica;
      if (na.checked) { antes.set(el, el.value); el.value = ""; } else if (!el.value) el.value = antes.get(el) ?? "";
    }
  }
  const imagens = () => ({ ...acoes.imagens, ...(imagem && { [banco]: imagem }) });
  const chama = () => (banco && !carteira ? [nomeDoBanco(banco), junto(nome.value), junto(dono.value)].filter(Boolean).join(", ") : junto(nome.value));
  function pintar() {
    icone.replaceChildren(logo(banco, junto(nome.value), imagens(), "medio"));
    rotulo.textContent = banco && !carteira ? "Apelido (opcional)" : "Nome";
    nome.placeholder = banco && !carteira ? "Ex.: conta conjunta, salário" : "Ex.: Dinheiro em casa";
    resumo.hidden = !banco || carteira; resumo.textContent = `Nas outras telas: ${chama()}.`;
    envio.hidden = !banco || !!porId[banco]?.icone || carteira;
    const erro = h("span", { role: "alert" });
    envio.replaceChildren(h("label", { class: "link enviar" }, imagens()[banco] ? "Trocar a imagem" : "Este banco não tem ícone na lista. Enviar uma imagem",
      h("input", { type: "file", accept: "image/png,image/jpeg,image/webp", onchange: async (e) => {
        if (!e.target.files[0]) return;
        try { imagem = await reduzir(e.target.files[0]); pintar(); } catch { erro.textContent = " Não deu para abrir essa imagem."; }
      } })), erro);
  }
  const fechar = () => { achados.hidden = true; busca.setAttribute("aria-expanded", "false"); };
  const definir = (id) => {
    if (id !== banco) imagem = null;
    banco = id; fechar(); busca.value = id && nomeDoBanco(id);
    // o nome que veio da planilha, ou igual ao do banco, não vira apelido
    if (id && ((!mexeu && nome.value === i.nome && [i.banco, ""].includes(i.nome)) || limpo(nome.value) === limpo(nomeDoBanco(id)))) nome.value = "";
    if (!id && !nome.value) nome.value = i.nome;
    pintar();
  };
  const item = (id, ...resto) => h("li", {}, h("button", { type: "button", onmousedown: (e) => e.preventDefault(), onclick: () => { definir(id); busca.focus(); } }, resto));
  /** Só mostra o que a pessoa procurou. */
  function listar() {
    const s = junto(busca.value), l = procurar(s);
    if (!s) return fechar();
    achados.hidden = false; busca.setAttribute("aria-expanded", "true");
    achados.replaceChildren(h("ul", { "aria-label": "Bancos encontrados" },
      l.map((b) => item(b.id, logo(b.id, "", acoes.imagens, "mini"), h("b", {}, b.nome), h("span", {}, b.codigo), !b.popular && limpo(b.oficial) !== limpo(b.nome) && h("small", {}, b.oficial))),
      !l.some((b) => limpo(b.nome) === limpo(s)) && item(s, logo("", s, {}, "mini"), h("b", {}, `Usar “${s}”`), h("span", {}, "fora da lista"))));
  }
  const pelaBusca = () => { const s = junto(busca.value); if (s !== (banco && nomeDoBanco(banco))) definir(s && (lista.find((b) => limpo(b.nome) === limpo(s) && b.popular) ?? lista.find((b) => limpo(b.nome) === limpo(s)))?.id || s); else fechar(); };
  busca.addEventListener("input", listar);
  busca.addEventListener("keydown", (e) => { if (e.key === "Enter" && !achados.hidden) { e.preventDefault(); achados.querySelector("button").click(); } });
  teclas(busca, achados, fechar, () => { busca.value = banco && nomeDoBanco(banco); fechar(); });
  const bloco = h("div", { onfocusout: (e) => { if (!bloco.contains(e.relatedTarget)) pelaBusca(); } }, h("div", { class: "qual" }, icone, campo("Banco", busca)), achados);
  nome.addEventListener("input", () => { mexeu = true; pintar(); }); dono.addEventListener("input", pintar);
  const marcador = acoes.marcas && marcadorDe(dono, acoes);
  const doBanco = h("div", {}, h("div", { class: "par" }, campo("Agência (opcional)", agencia), campo("Número da conta (opcional)", numero)), h("label", { class: "na" }, na, "Não se aplica (N/A): não tem agência nem conta"));
  const semCarteira = [bloco, doBanco];
  travar(); pintar();
  carregarBancos(() => { // a janela pode abrir antes de a lista chegar
    if (!bloco.isConnected || document.activeElement === busca) return;
    if (!banco && !mexeu && bancoDe(i)) { banco = bancoDe(i); nome.value = apelidoDe(i); na.checked = semDadosDe(i); travar(); }
    if (banco) busca.value = nomeDoBanco(banco);
    pintar();
  });
  return {
    campos: [bloco, envio, i.banco && h("p", { class: "apoio" }, `Na planilha: ${i.banco}. Trocar o banco ou o nome não muda os saldos.`), titular,
      marcador?.caixa, campo(rotulo, nome), resumo, doBanco],
    focar: () => (nova ? busca : nome).focus(), chama,
    carteira(sim) { carteira = sim; semCarteira.forEach((e) => { e.hidden = sim; }); pintar(); },
    ler() {
      if (!carteira) pelaBusca();
      if (!chama()) { nome.focus(); throw new Error(carteira ? "Dê um nome para a conta." : "Escolha o banco ou dê um nome para a conta."); }
      const comBanco = banco && !carteira;
      return { nome: comBanco ? "" : nome.value, instituicao: comBanco ? banco : "", apelido: comBanco ? nome.value : "", titular: dono.value, agencia: agencia.value, numero: numero.value, sem_dados: na.checked && !carteira,
        ...(imagem && comBanco && { imagem }), ...(marcador && { marcas: marcador.ler() }) };
    },
  };
}
