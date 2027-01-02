// Quem usa esta base: convidar, mudar e tirar o acesso. O servidor confere cada permissão; aqui é só o que aparece.
import { selo } from "./banco.js";
import { estado, mudar } from "./estado.js";
import { campo, grupo, janela, opcoes } from "./janelas.js";
import { api, avisar, h } from "./util.js";

const PODE = { lanca: "Lança e edita", ve: "Só vê" };
const EXPLICA = { lanca: ["Vê tudo: contas, saldos, investimentos e relatórios.", "Inclui, corrige e exclui lançamentos, e muda contas e categorias."], ve: ["Vê tudo: contas, saldos, investimentos e relatórios.", "Não inclui nem muda nada."] };
const marca = (nome, cor, tamanho) => selo({ letras: nome[0].toUpperCase(), cor }, tamanho);
let gente = null, lidoCom = null;
const redesenhar = () => window.dispatchEvent(new Event("redesenhar"));

/** Na faixa de quem entrou numa base que não é a sua. */
export const deQuem = () => { const { papel, dona } = estado.usuario; return dona && papel !== "dono" && h("span", { class: "base" }, marca(dona, "dourado", "mini"), h("span", {}, `Base de ${dona}${papel === "ve" ? ", só para ver" : ""}`)); };
/** "lançado por Bruno". Só aparece quando mais de uma pessoa lança. */
export const quemLancou = (l) => (estado.usuario.compartilhada && l.autor ? `lançado por ${l.autor.split(" ")[0]}` : "");

function janelaAcesso(p) {
  const email = h("input", { type: "email", autocomplete: "off", maxlength: 254, placeholder: "nome@gmail.com", value: p?.email ?? "", disabled: Boolean(p) }), explica = h("ul", { class: "pode" });
  const ver = (v) => explica.replaceChildren(...[...EXPLICA[v], "Só você convida pessoas, liga bancos e apaga o histórico."].map((t) => h("li", {}, t)));
  const pode = opcoes("O que pode fazer", Object.entries(PODE), p?.pode ?? "lanca", ver);
  ver(pode.valor);
  janela({
    titulo: p ? `Acesso de ${p.nome}` : "Convidar para esta base", rotulo: p ? "Salvar" : "Liberar", solida: true,
    campos: [campo("Gmail da pessoa", email), grupo("O que pode fazer", pode), explica, !p && h("p", { class: "apoio nota" }, "A pessoa entra com o próprio Google. Nenhuma senha é dividida.")],
    async salvar() {
      if (!p && !/^[^\s@,]+@[^\s@,]+\.[^\s@,]+$/.test(email.value.trim())) { email.focus(); throw new Error("Escreva o Gmail da pessoa."); }
      gente = p ? await api("PUT", `acessos/${p.id}`, { pode: pode.valor }) : await api("POST", "acessos", { email: email.value, pode: pode.valor });
      return mudar(() => {}, p ? `${p.nome}: acesso mudado` : "Acesso liberado. Peça para a pessoa entrar com o Google");
    },
    excluir: p && { rotulo: "Tirar o acesso", acao: async () => { gente = await api("DELETE", `acessos/${p.id}`); return mudar(() => {}, `${p.nome}: sem acesso`); } },
  });
}

export function quemUsa() {
  const u = estado.usuario;
  if (lidoCom !== estado.resumo) { // a cada leitura do app, para saber quem já entrou
    lidoCom = estado.resumo;
    api("GET", "acessos").then((l) => { gente = l; redesenhar(); }, (e) => { if (!gente) avisar(e.message); });
  }
  return h("div", {}, h("header", {}, h("h3", {}, "Quem usa esta base"), h("button", { class: "link", "data-foco": "convidar", onclick: () => janelaAcesso() }, "Convidar")),
    h("ul", { class: "gente", "aria-label": "Quem usa esta base" },
      h("li", {}, marca(u.nome, "dourado"), h("span", {}, h("b", {}, `${u.nome}, você`), h("small", {}, u.email)), h("small", {}, "Criou esta base")),
      (gente ?? []).map((p) => h("li", {}, marca(p.nome, "verde"), h("span", {}, h("b", {}, p.nome), h("small", {}, p.email), h("small", {}, `${PODE[p.pode]}${p.entrou ? "" : ". Ainda não entrou"}`)),
        h("button", { class: "link", "data-foco": `acesso-${p.id}`, "aria-label": `Mudar: ${p.nome}`, onclick: () => janelaAcesso(p) }, "Mudar")))));
}
