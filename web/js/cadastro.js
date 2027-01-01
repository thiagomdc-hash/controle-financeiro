// Contas cadastradas: a lista com titular, agência e situação, e a janela que edita a ficha de cada uma.
import { carregar, estado } from "./estado.js";
import { campo, janela } from "./janelas.js";
import { dadosDoBanco, faixa, vazio } from "./telas.js";
import { api, avisar, brl, ddmm, h, maiuscula, nomeDoMes, plural, somarMes } from "./util.js";

let situacao = "ativas", titular = "";
const redesenhar = () => dispatchEvent(new Event("redesenhar"));
const dia = (iso) => `${ddmm(iso)}/${iso.slice(0, 4)}`;

/** A conta começa ativa, e cada data troca a situação. */
export const ativaEm = (mudancas = [], quando = estado.hoje) => mudancas.filter((m) => m <= quando).length % 2 === 0;
/** Em "Banco | Pessoa", a pessoa é a sugestão de titular, até alguém escrever outro. */
export const quemE = (i) => i.titular ?? (i.banco ?? i.nome).split("|")[1]?.trim() ?? "";
const ativa = (i) => ativaEm(i.mudancas);
/** Parada há pelo menos três meses, sem ninguém ter respondido. Uma conta zerada no mês ainda pode voltar. */
const parou = (i) => ativa(i) && i.ultimo && i.mesesSemSaldo >= 3 && i.continua !== i.ultimo;

const CORES = [["dourado", "Dourado"], ["verde", "Verde"], ["azul", "Azul"], ["terra", "Terracota"], ["lilas", "Lilás"], ["agua", "Água"], ["bege", "Bege"], ["cinza", "Cinza"]];
const LIGACAO = new Set(["de", "da", "do", "das", "dos", "e"]);
function iniciais(nome) {
  const p = nome.split(/\s+/).filter((x) => !LIGACAO.has(x.toLocaleLowerCase("pt-BR"))), letra = (x) => [...(x ?? nome)][0].toLocaleUpperCase("pt-BR");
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
const selo = (m, tamanho) => h("i", { class: `selo ${m ? `cor-${m.cor}` : "sem"}${tamanho ? ` ${tamanho}` : ""}`, "aria-hidden": "true" }, m?.letras);

function escolha(rotulo, lista, atual, trocar) {
  return h("div", { class: "anos", role: "group", "aria-label": rotulo }, lista.map(([v, nome]) =>
    h("button", { "data-foco": `${rotulo}-${encodeURIComponent(v)}`, "aria-pressed": String(v === atual), onclick: () => { trocar(v); redesenhar(); } }, nome)));
}
const textoDaSituacao = (i) => (ativa(i) ? (i.mudancas.length ? `Reativada em ${dia(i.mudancas.at(-1))}` : "Ativa") : `Inativa desde ${dia(i.mudancas.at(-1))}`);

/** `itens`: uma entrada por conta. `acoes`: voltar, incluir, maisDaConta, receber, que guarda o histórico que o servidor devolve,
 *  e também os titulares, com o marcador de cada um. */
export function cadastro(itens, mes, acoes) {
  const { titulares, marcas } = acoes;
  if (!titulares.includes(titular)) titular = "";
  const filtros = { ativas: ativa, inativas: (i) => !ativa(i), todas: () => true }, quantas = (f) => itens.filter(filtros[f]).length;
  const lista = itens.filter((i) => filtros[situacao](i) && (!titular || quemE(i) === titular)).sort((a, b) => (b.saldo ?? 0) - (a.saldo ?? 0) || a.nome.localeCompare(b.nome));
  const continua = async (i) => {
    try { acoes.receber(await api("POST", "historico/continua", { banco: i.banco })); await carregar(); } catch (e) { avisar(e.message); }
  };
  const falta = (texto) => h("span", { class: "falta" }, texto);
  const linha = (i) => h("div", { class: "cad" }, selo(marcas[quemE(i)]),
    h("span", { class: "quem-e" }, h("b", {}, i.nome), h("small", {}, `${i.tipos}${i.banco && i.banco !== i.nome ? `. Na planilha: ${i.banco}` : ""}`)),
    h("span", { class: "tit" }, quemE(i) || falta("Titular a preencher")), h("span", { class: "ban" }, i.semBanco ? falta("Sem agência") : dadosDoBanco(i) || falta("Agência e conta a preencher")),
    h("span", { class: `sit${ativa(i) ? "" : " parou"}` }, textoDaSituacao(i), h("small", {}, `${i.banco ? "No histórico" : "No app"} desde ${nomeDoMes(i.inicio.slice(0, 7)).slice(0, 3)}/${i.inicio.slice(0, 4)}`)),
    h("span", { class: "n tot" }, i.saldo === null ? "Sem registro" : brl(i.saldo)),
    h("button", { class: "link", "data-foco": `ficha-${encodeURIComponent(i.banco ?? i.id)}`, "aria-label": `Editar: ${i.nome}`, onclick: () => janelaFicha(i, acoes) }, "Editar"));
  return [
    faixa("Contas cadastradas", plural(itens.length, "conta", "contas"), h("div", { class: "options" }, h("button", { "data-foco": "nova-conta", onclick: acoes.incluir }, "Incluir conta"), h("button", { "data-foco": "volta", onclick: acoes.voltar }, "Voltar"))),
    h("div", { class: "cadastro" },
      itens.filter(parou).map((i) => { const desde = somarMes(i.ultimo, 1);
        return h("div", { class: "pergunta" }, h("span", {}, h("b", {}, i.nome), `: sem saldo desde ${nomeDoMes(desde)} de ${desde.slice(0, 4)}. A conta deixou de estar ativa?`),
          h("div", {}, h("button", { onclick: () => janelaFicha(i, acoes, `${desde}-01`) }, "Marcar como inativa"), h("button", { onclick: () => continua(i) }, "Continua ativa"))); }),
      h("div", { class: "filtros" }, escolha("Situação", Object.keys(filtros).map((f) => [f, `${maiuscula(f)} (${quantas(f)})`]), situacao, (v) => { situacao = v; }),
        titulares.length > 1 && escolha("Titular", [["", "Todos"], ...titulares.map((t) => [t, [selo(marcas[t], "mini"), t]])], titular, (v) => { titular = v; })),
      h("div", { class: "cad titulos", "aria-hidden": "true" }, ["", "Conta", "Titular", "Agência e conta", "Situação", `Abertura de ${nomeDoMes(mes)}`, ""].map((t, k) => h("span", { class: k === 5 && "n" }, t))),
      lista.length ? lista.map(linha) : vazio(situacao === "inativas" ? "Nenhuma conta inativa." : "Nenhuma conta aqui.")),
  ];
}

/** Nome, titular, agência, número e situação. Nada aqui muda o saldo. */
export function janelaFicha(i, acoes, sugerida) {
  const curto = { autocomplete: "off", maxlength: 20 }, mudancas = [...i.mudancas], caixa = h("div", { class: "fases" });
  const nome = h("input", { autocomplete: "off", maxlength: 60, value: i.nome }), dono = h("input", { autocomplete: "off", maxlength: 60, placeholder: "De quem é a conta", list: "titulares", value: quemE(i) });
  const agencia = h("input", { ...curto, placeholder: "Ex.: 0001", value: i.agencia }), numero = h("input", { ...curto, placeholder: "Ex.: 12345-6", value: i.numero });
  const acao = (texto, fazer) => h("button", { type: "button", class: "link", onclick: () => { fazer(); mostrar(); } }, texto);
  const trocarSituacao = (quando = estado.hoje) => mudancas.push(quando > (mudancas.at(-1) ?? i.inicio) ? quando : estado.hoje);
  function mostrar() {
    const agora = mudancas.length % 2 === 0;
    caixa.replaceChildren(...h("div", {}, h("h3", {}, agora ? "Conta ativa" : "Conta inativa"),
      h("ul", {}, h("li", {}, h("span", {}, i.banco ? "No histórico desde" : "No app desde"), h("span", {}, i.banco ? `${nomeDoMes(i.inicio.slice(0, 7))} de ${i.inicio.slice(0, 4)}` : dia(i.inicio))),
        mudancas.map((m, k) => { const rotulo = k % 2 ? "Reativada em" : "Inativa desde";
          return h("li", { class: k % 2 === 0 && "parou" }, h("span", {}, rotulo), h("div", { class: "field" }, h("input", { type: "date", "aria-label": rotulo, value: m, max: estado.hoje, onchange: (e) => { mudancas[k] = e.target.value; } }))); })),
      acao(agora ? "Marcar como inativa" : "Reativar a conta", trocarSituacao), mudancas.length > 0 && acao("Tirar a última mudança", () => mudancas.pop()),
      !agora && h("p", { class: "apoio" }, i.saldo ? `Esta conta ainda tem ${brl(i.saldo)}. O valor continua no patrimônio até você informar que ela zerou.` : "O histórico continua guardado. O app deixa de pedir o saldo desta conta nos meses seguintes.")).childNodes);
  }
  // o que a pessoa mexeu no marcador vale por cima da sugestão, mesmo se ela corrigir o nome depois
  let mexido = {};
  const quem = () => dono.value.trim().split(/\s+/).join(" "), daPessoa = () => ({ ...(acoes.marcas[quem()] ?? sugerir(quem(), acoes.marcas)), ...mexido });
  const exemplo = h("span"), letras = h("input", { autocomplete: "off", maxlength: 2, "aria-label": "Letras do marcador", oninput: () => { mexido.letras = letras.value.trim().toLocaleUpperCase("pt-BR").slice(0, 2) || iniciais(quem()); marcar(); } });
  const cores = CORES.map(([cor, rotulo]) => h("button", { type: "button", class: `cor-${cor}`, "aria-label": rotulo, title: rotulo, onclick: () => { mexido.cor = cor; marcar(); } }));
  const titulo = h("h3"), vale = h("p", { class: "apoio" });
  const marcador = h("div", { class: "marcador" }, titulo, h("div", { class: "marca-linha" }, exemplo, h("div", { class: "field" }, letras), h("div", { class: "cores", role: "group", "aria-label": "Cor do marcador" }, cores)), vale);
  function marcar() {
    marcador.hidden = !quem();
    if (!quem()) return;
    const m = daPessoa();
    exemplo.replaceChildren(selo(m, "grande"));
    if (document.activeElement !== letras) letras.value = m.letras;
    cores.forEach((b, k) => b.setAttribute("aria-pressed", String(CORES[k][0] === m.cor)));
    titulo.textContent = `Marcador de ${quem()}`; vale.textContent = `Vale para todas as contas de ${quem()}.`;
  }
  dono.addEventListener("input", () => { if (acoes.marcas[quem()]) mexido = {}; marcar(); });
  marcar();
  if (sugerida) trocarSituacao(sugerida);
  mostrar();
  janela({ titulo: "Editar conta", campos: [campo("Nome", nome), i.banco && h("p", { class: "apoio" }, `Na planilha: ${i.banco}. Trocar o nome não muda os saldos.`), campo("Titular", dono), h("datalist", { id: "titulares" }, acoes.titulares.map((t) => h("option", { value: t }))), marcador,
    !i.semBanco && h("div", { class: "par" }, campo("Agência (opcional)", agencia), campo("Número da conta (opcional)", numero)), caixa,
    i.conta && h("button", { type: "button", class: "link", onclick: (e) => { e.target.closest("dialog").close(); acoes.maisDaConta(i.conta); } }, "Tipo, uso e saldo inicial")],
    async salvar() {
      if (!nome.value.trim()) { nome.focus(); throw new Error("Dê um nome para a conta."); }
      if (mudancas.some((m) => !m)) throw new Error("Escolha uma data válida.");
      const corpo = { nome: nome.value, titular: dono.value, agencia: agencia.value, numero: numero.value, mudancas,
        marcas: quem() ? { ...acoes.sugeridas, [quem()]: daPessoa() } : {} }; // grava também as sugestões que já estão à vista, para a cor de ninguém mudar depois
      if (i.conta) { await api("PUT", `contas/${i.conta.id}/ficha`, corpo); acoes.receber(await api("GET", "historico")); }
      else acoes.receber(await api("PUT", "historico/banco", { ...corpo, banco: i.banco }));
      await carregar();
      avisar(`${nome.value.trim()}: mudança salva`);
    } });
}
