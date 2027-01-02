// Contas cadastradas: a lista com titular, agência e situação, e a janela que edita a ficha de cada uma.
import { carregar, contasAtivas, estado, mudar, podeMudar } from "./estado.js";
import { bancoDe, camposDaConta, carregarBancos, contaEmTexto, logo, quemE, selo, semDadosDe, tituloDaConta } from "./banco.js";
import { comCalendario } from "./campos.js";
import { janela } from "./janelas.js";
import { nomeDoTipo, secaoDeTipos } from "./tipos.js";
import { dadosDoBanco, faixa, vazio } from "./telas.js";
import { api, avisar, brl, ddmm, h, maiuscula, nomeDoMes, plural, somarMes } from "./util.js";

let situacao = "ativas", titular = "";
/** Abre a lista só com as contas de uma pessoa. */
export const filtrarPorTitular = (quem) => { titular = quem; situacao = "todas"; };
/** O que vem embaixo do nome: agência e conta, N/A ou o que falta preencher. */
export const abaixoDoNome = (i) => { const falta = (t) => h("span", { class: "falta" }, t);
  return i.semBanco ? falta("Sem agência") : semDadosDe(i) ? h("span", { title: "Não se aplica: esta conta não tem agência nem número" }, "N/A") : dadosDoBanco(i) || falta("Agência e conta a preencher"); };
const redesenhar = () => dispatchEvent(new Event("redesenhar"));
const dia = (iso) => `${ddmm(iso)}/${iso.slice(0, 4)}`;

/** A conta começa ativa, e cada data troca a situação. */
export const ativaEm = (mudancas = [], quando = estado.hoje) => mudancas.filter((m) => m <= quando).length % 2 === 0;
const ativa = (i) => ativaEm(i.mudancas);
/** Parada há pelo menos três meses, sem ninguém ter respondido. Uma conta zerada no mês ainda pode voltar. */
const parou = (i) => ativa(i) && i.ultimo && i.mesesSemSaldo >= 3 && i.continua !== i.ultimo;

function escolha(rotulo, lista, atual, trocar) {
  return h("div", { class: "anos", role: "group", "aria-label": rotulo }, lista.map(([v, nome]) =>
    h("button", { "data-foco": `${rotulo}-${encodeURIComponent(v)}`, "aria-pressed": String(v === atual), onclick: () => { trocar(v); redesenhar(); } }, nome)));
}
const textoDaSituacao = (i) => (ativa(i) ? (i.mudancas.length ? `Reativada em ${dia(i.mudancas.at(-1))}` : "Ativa") : `Inativa desde ${dia(i.mudancas.at(-1))}`);

/** `itens`: uma entrada por conta. `acoes`: voltar, incluir, transferir, detalhes, receber, que guarda o histórico que o servidor devolve,
 *  e também os titulares, com o marcador de cada um. */
export function cadastro(itens, acoes) {
  const { titulares, marcas } = acoes;
  carregarBancos(redesenhar);
  if (!titulares.includes(titular)) titular = "";
  const filtros = { ativas: ativa, inativas: (i) => !ativa(i), todas: () => true }, quantas = (f) => itens.filter(filtros[f]).length;
  const lista = itens.filter((i) => filtros[situacao](i) && (!titular || quemE(i) === titular)).sort((a, b) => (b.saldo ?? 0) - (a.saldo ?? 0) || tituloDaConta(a).localeCompare(tituloDaConta(b)));
  const continua = async (i) => {
    try { acoes.receber(await api("POST", "historico/continua", { banco: i.banco })); await carregar(); } catch (e) { avisar(e.message); }
  };
  const falta = (texto) => h("span", { class: "falta" }, texto);
  const linha = (i) => h("div", { class: "cad" }, logo(bancoDe(i), i.nome, acoes.imagens),
    h("span", { class: "quem-e" }, h("b", {}, tituloDaConta(i)), h("span", { class: "ban" }, abaixoDoNome(i)),
      i.banco && i.banco !== tituloDaConta(i) && h("small", {}, `Na planilha: ${i.banco}`)),
    h("span", { class: "tit" }, quemE(i) ? [selo(marcas[quemE(i)], "mini"), quemE(i)] : falta("Titular a preencher")),
    h("span", { class: `sit${ativa(i) ? "" : " parou"}` }, textoDaSituacao(i), h("small", {}, `${i.banco ? "No histórico" : "No app"} desde ${nomeDoMes(i.inicio.slice(0, 7)).slice(0, 3)}/${i.inicio.slice(0, 4)}`)),
    h("ul", { class: "tipos" }, i.tem.length ? i.tem.map((t) => h("li", {}, h("span", {}, nomeDoTipo(t.tipo)), h("span", { class: t.saldo < 0 && "bad" }, brl(t.saldo)))) : h("li", {}, falta("Sem saldo"))),
    h("span", { class: "n tot" }, brl(i.saldo ?? 0)),
    i.tem.length > 0 && ativa(i) ? h("button", { class: "link tra", "data-foco": `transferir-${encodeURIComponent(i.banco ?? i.id)}`, "aria-label": `Transferir: ${i.nome}`, onclick: () => acoes.transferir(i) }, "Transferir") : h("span", { class: "tra" }),
    h("button", { class: "link edi", "data-foco": `ficha-${encodeURIComponent(i.banco ?? i.id)}`, "aria-label": `Editar: ${i.nome}`, onclick: () => janelaFicha(i, acoes) }, "Editar"));
  return [
    faixa("Contas cadastradas", plural(itens.length, "conta", "contas"), h("div", { class: "options" }, h("button", { "data-foco": "titulares", onclick: acoes.verPessoas }, "Titulares"), h("button", { "data-foco": "nova-conta", onclick: acoes.incluir }, "Incluir conta"), h("button", { "data-foco": "volta", onclick: acoes.voltar }, "Voltar"))),
    h("div", { class: "cadastro" },
      podeMudar() && itens.filter(parou).map((i) => { const desde = somarMes(i.ultimo, 1);
        return h("div", { class: "pergunta" }, h("span", {}, h("b", {}, tituloDaConta(i)), `: sem saldo desde ${nomeDoMes(desde)} de ${desde.slice(0, 4)}. A conta deixou de estar ativa?`),
          h("div", {}, h("button", { onclick: () => janelaFicha(i, acoes, `${desde}-01`) }, "Marcar como inativa"), h("button", { onclick: () => continua(i) }, "Continua ativa"))); }),
      h("div", { class: "filtros" }, escolha("Situação", Object.keys(filtros).map((f) => [f, `${maiuscula(f)} (${quantas(f)})`]), situacao, (v) => { situacao = v; }),
        titulares.length > 1 && escolha("Titular", [["", "Todos"], ...titulares.map((t) => [t, [selo(marcas[t], "mini"), t]])], titular, (v) => { titular = v; })),
      h("div", { class: "cad titulos", "aria-hidden": "true" }, ["", "Conta", "Titular", "Situação", "O que tem nela", "Total", "", ""].map((t, k) => h("span", { class: k === 5 && "n" }, t))),
      lista.length ? lista.map(linha) : vazio(situacao === "inativas" ? "Nenhuma conta inativa." : "Nenhuma conta aqui.")),
  ];
}

/** Conta sem lançamentos sai de vez, com todos os tipos. O que o banco tem no histórico continua lá. */
function confirmarExclusao(i, acoes) {
  const total = contasAtivas().filter((c) => c.grupo === i.conta.grupo).reduce((s, c) => s + c.saldo, 0);
  janela({ titulo: `Excluir ${i.nome}`, campos: [h("p", { class: "apoio nota" }, [i.banco ? "Ela sai da lista de contas do app. O saldo dela no histórico continua guardado e no patrimônio." : total ? `${brl(total)} saem do patrimônio.` : "O patrimônio não muda.", "Não dá para desfazer."].join(" "))],
    excluir: { rotulo: "Excluir", acao: async () => {
      await api("DELETE", `contas/${i.conta.id}`);
      acoes.receber(await api("GET", "historico"));
      return mudar(() => {}, `${i.nome}: excluída`);
    } } });
}

/** Sem tipo novo nem tirado, a ficha vai sozinha. */
const mudouTipos = (t) => (t.novos.length || t.tirar.length ? t : {});

/** Banco, titular, agência, situação e os tipos da conta. O saldo dos tipos que ela já tem não muda aqui. */
export function janelaFicha(i, acoes, sugerida) {
  const mudancas = [...i.mudancas], caixa = h("div", { class: "fases" }), quem = camposDaConta(i, acoes), tipos = !i.semBanco && secaoDeTipos(i.tem, { detalhes: acoes.detalhes });
  const acao = (texto, fazer) => h("button", { type: "button", class: "link", onclick: () => { fazer(); mostrar(); } }, texto);
  const trocarSituacao = (quando = estado.hoje) => mudancas.push(quando > (mudancas.at(-1) ?? i.inicio) ? quando : estado.hoje);
  function mostrar() {
    const agora = mudancas.length % 2 === 0;
    caixa.replaceChildren(...h("div", {}, h("h3", {}, agora ? "Conta ativa" : "Conta inativa"),
      h("ul", {}, h("li", {}, h("span", {}, i.banco ? "No histórico desde" : "No app desde"), h("span", {}, i.banco ? `${nomeDoMes(i.inicio.slice(0, 7))} de ${i.inicio.slice(0, 4)}` : dia(i.inicio))),
        mudancas.map((m, k) => { const rotulo = k % 2 ? "Reativada em" : "Inativa desde";
          return h("li", { class: k % 2 === 0 && "parou" }, h("span", {}, rotulo), h("div", { class: "field" }, comCalendario(h("input", { type: "date", "aria-label": rotulo, value: m, max: estado.hoje, onchange: (e) => { mudancas[k] = e.target.value; } }), estado.hoje))); })),
      acao(agora ? "Marcar como inativa" : "Reativar a conta", trocarSituacao), mudancas.length > 0 && acao("Tirar a última mudança", () => mudancas.pop()),
      !agora && h("p", { class: "apoio" }, i.saldo ? `Esta conta ainda tem ${brl(i.saldo)}. O valor continua no patrimônio até você informar que ela zerou.` : "O histórico continua guardado. O app deixa de pedir o saldo desta conta nos meses seguintes.")).childNodes);
  }
  if (sugerida) trocarSituacao(sugerida);
  mostrar();
  if (i.semBanco) quem.carteira(true);
  const arquivar = async () => {
    await api("POST", `contas/${i.conta.id}/arquivar`);
    acoes.receber(await api("GET", "historico"));
    return mudar(() => {}, `${contaEmTexto(i)}: arquivada`, () => api("POST", `contas/${i.conta.id}/reativar`));
  };
  const soArquivar = i.conta?.usos === 0 && h("button", { type: "button", class: "link", onclick: async (e) => { try { await arquivar(); e.target.closest("dialog").close(); } catch (erro) { avisar(erro.message); } } }, "Arquivar");
  janela({ titulo: "Editar conta", campos: [quem.campos, tipos && tipos.el, caixa,
    i.semBanco && h("button", { type: "button", class: "link", onclick: (e) => { e.target.closest("dialog").close(); acoes.detalhes(i.conta); } }, "Tipo, uso e saldo inicial"), soArquivar],
    excluir: i.conta && (i.conta.usos === 0 ? { rotulo: "Excluir", acao: () => confirmarExclusao(i, acoes) } : { rotulo: "Arquivar", acao: arquivar }),
    async salvar() {
      if (mudancas.some((m) => !m)) throw new Error("Escolha uma data válida.");
      const corpo = { ...quem.ler(), mudancas, ...(tipos && mudouTipos(tipos.ler())) };
      if (i.conta) { await api("PUT", `contas/${i.conta.id}/ficha`, corpo); acoes.receber(await api("GET", "historico")); }
      else acoes.receber(await api("PUT", "historico/banco", { ...corpo, banco: i.banco }));
      await carregar();
      avisar(`${quem.chama()}: mudança salva`);
    } });
}
