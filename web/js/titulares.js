// Titulares: quem são as pessoas, o marcador de cada uma e de quem é cada conta.
import { apelidoDe, bancoDe, carregarBancos, logo, marcadorDe, quemE, selo, tituloDaConta } from "./banco.js";
import { filtrarPorTitular } from "./cadastro.js";
import { carregar } from "./estado.js";
import { campo, janela } from "./janelas.js";
import { faixa, vazio } from "./telas.js";
import { api, avisar, brl, h, plural } from "./util.js";

const redesenhar = () => dispatchEvent(new Event("redesenhar"));
const limpo = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim(), junto = (s) => s.trim().split(/\s+/).join(" ");
const soma = (l) => l.reduce((a, i) => a + (i.saldo ?? 0), 0);

/** Uma conta do app ou, sem ela, o banco da planilha. O banco e o apelido vão junto, para o nome acompanhar o titular. */
const corpoDe = (i, titular) => ({ ...(i.conta ? { conta_id: i.conta.id } : { banco: i.banco }), titular, ...(bancoDe(i) && { instituicao: bancoDe(i), apelido: apelidoDe(i) }) });

/** `itens`: uma entrada por conta. `acoes`: voltar, verContas, receber, titulares, pessoas, marcas e sugeridas. */
export function titulares(itens, acoes) {
  const { pessoas, marcas } = acoes;
  carregarBancos(redesenhar);
  const daPessoa = (p) => itens.filter((i) => quemE(i) === p), semDono = itens.filter((i) => !quemE(i));

  /** Grava tudo de uma vez e oferece desfazer. `mudancas`: [conta, novo titular]. */
  async function guardar(texto, { mudancas = [], novas = {}, sair = [] }) {
    const volta = { contas: mudancas.map(([i]) => corpoDe(i, quemE(i))), esquecer: Object.keys(novas).filter((p) => !pessoas.includes(p)),
      marcas: Object.fromEntries([...sair, ...Object.keys(novas)].filter((p) => marcas[p]).map((p) => [p, marcas[p]])) };
    const gravar = async (corpo) => { acoes.receber(await api("PUT", "titulares", corpo)); await carregar(); };
    // as cores sugeridas que já estão à vista também são gravadas, para a de ninguém mudar depois
    const vistas = Object.fromEntries(Object.entries(acoes.sugeridas).filter(([p]) => !sair.includes(p)));
    await gravar({ contas: mudancas.map(([i, quem]) => corpoDe(i, quem)), marcas: { ...vistas, ...novas }, esquecer: sair });
    avisar(texto, () => gravar(volta).catch((e) => avisar(e.message)));
  }

  function editar(p) {
    const nome = h("input", { autocomplete: "off", maxlength: 60, placeholder: "Nome da pessoa", value: p ?? "" }), junta = h("p", { class: "junta", hidden: true });
    const marcador = marcadorDe(nome, { marcas: p ? Object.fromEntries(Object.entries(marcas).filter(([q]) => q !== p)) : marcas, sugeridas: {} }, p && { nome: p, ...marcas[p] });
    const outra = () => pessoas.find((q) => q !== p && limpo(q) === limpo(nome.value));
    const nota = (i) => (p && quemE(i) === p ? 0 : quemE(i) ? 2 : 1);
    const caixas = [...itens].sort((a, b) => nota(a) - nota(b) || (b.saldo ?? 0) - (a.saldo ?? 0)).map((i) => ({ i, el: h("input", { type: "checkbox", checked: Boolean(p) && quemE(i) === p }) }));
    const contas = h("div", { class: "dele" }, h("h3", {}, "Contas desta pessoa"), caixas.map(({ i, el }) => h("label", { class: "na" }, el, logo(bancoDe(i), i.nome, acoes.imagens, "mini"),
      h("span", {}, h("b", {}, tituloDaConta(i)), h("small", {}, p && quemE(i) === p ? "Já é desta pessoa" : quemE(i) ? `Hoje é de ${quemE(i)}` : "Sem titular")))));
    function ver() {
      const o = outra();
      junta.hidden = !o; contas.hidden = Boolean(o);
      if (o) marcador.caixa.hidden = true;
      junta.textContent = !o ? "" : p ? `${o} já está na lista. Ao continuar, as contas de ${p} passam para ${o}, com o marcador de ${o}.` : `${o} já está na lista.`;
      if (d) d.querySelector(".btn.primary").textContent = o && p ? "Juntar" : "Salvar";
    }
    let d = null;
    nome.addEventListener("input", ver);
    d = janela({
      titulo: p ? "Editar titular" : "Incluir titular", campos: [campo("Nome", nome), junta, marcador.caixa, contas],
      async salvar() {
        const n = junto(nome.value), o = outra();
        if (!n) { nome.focus(); throw new Error("Escreva o nome da pessoa."); }
        if (o && !p) throw new Error(`${o} já está na lista. Use Editar na linha dessa pessoa.`);
        if (o) return guardar(`As contas de ${p} agora são de ${o}`, { mudancas: daPessoa(p).map((i) => [i, o]), novas: { [o]: marcas[o] }, sair: [p] });
        const mudancas = caixas.map(({ i, el }) => [i, el.checked ? n : p && quemE(i) === p ? "" : quemE(i)]).filter(([i, quem]) => quem !== quemE(i));
        return guardar(p ? `${n}: mudança salva` : `${n} entrou na lista`, { mudancas, novas: marcador.ler(), sair: p && p !== n ? [p] : [] });
      },
      excluir: p && { rotulo: "Remover", acao: () => { const l = daPessoa(p);
        return guardar(`${p} saiu da lista${l.length ? `. ${l.length === 1 ? "A conta ficou" : `As ${l.length} contas ficaram`} sem titular` : ""}`, { mudancas: l.map((i) => [i, ""]), sair: [p] }); } },
    });
    ver();
    nome.focus();
  }

  function definir() {
    const linhas = semDono.map((i) => ({ i, el: h("select", { "aria-label": `Titular: ${tituloDaConta(i)}` }, h("option", { value: "" }, "Escolher"), pessoas.map((p) => h("option", { value: p }, p))) }));
    janela({
      titulo: "De quem são estas contas?",
      campos: h("div", { class: "dele" }, linhas.map(({ i, el }) => h("div", { class: "defi" }, logo(bancoDe(i), i.nome, acoes.imagens, "mini"), h("span", {}, h("b", {}, tituloDaConta(i)), h("small", {}, brl(i.saldo ?? 0))), h("div", { class: "field" }, el)))),
      async salvar() {
        const mudancas = linhas.filter((l) => l.el.value).map((l) => [l.i, l.el.value]);
        if (!mudancas.length) throw new Error("Escolha o titular de pelo menos uma conta.");
        return guardar(`${plural(mudancas.length, "conta ganhou", "contas ganharam")} titular`, { mudancas });
      },
    });
  }

  const linha = (p) => { const l = daPessoa(p), chave = encodeURIComponent(p);
    return h("div", { class: "cad pt" }, selo(marcas[p]), h("span", { class: "quem-e" }, h("b", {}, p), h("span", { class: "ban" }, l.length ? plural(l.length, "conta", "contas") : "Nenhuma conta ainda")),
      h("span", { class: "bcs" }, l.map((i) => h("span", {}, logo(bancoDe(i), i.nome, acoes.imagens, "mini"), tituloDaConta(i)))), h("span", { class: "n tot" }, brl(soma(l))),
      l.length ? h("button", { class: "link tra", "data-foco": `contas-de-${chave}`, "aria-label": `Ver contas: ${p}`, onclick: () => { filtrarPorTitular(p); acoes.verContas(); } }, "Ver contas") : h("span", { class: "tra" }),
      h("button", { class: "link edi", "data-foco": `pessoa-${chave}`, "aria-label": `Editar: ${p}`, onclick: () => editar(p) }, "Editar")); };
  return [
    faixa("Titulares", plural(pessoas.length, "pessoa", "pessoas"), h("div", { class: "options" }, h("button", { "data-foco": "nova-pessoa", onclick: () => editar() }, "Incluir titular"), h("button", { "data-foco": "volta", onclick: acoes.verContas }, "Voltar"))),
    h("div", { class: "cadastro" },
      semDono.length > 0 && h("div", { class: "pergunta" }, h("span", {}, h("b", {}, plural(semDono.length, "conta", "contas")), " sem titular."), pessoas.length > 0 && h("div", {}, h("button", { "data-foco": "definir", onclick: definir }, "Definir titulares"))),
      pessoas.length ? [h("div", { class: "cad pt titulos", "aria-hidden": "true" }, ["", "Pessoa", "Contas", "Total", "", ""].map((t, k) => h("span", { class: k === 3 && "n" }, t))),
        [...pessoas].sort((a, b) => soma(daPessoa(b)) - soma(daPessoa(a)) || a.localeCompare(b)).map(linha)] : vazio("Ninguém na lista ainda. Inclua a primeira pessoa e marque as contas dela.")),
  ];
}
