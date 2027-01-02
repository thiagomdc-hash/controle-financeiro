// Investimentos: conectar o Belvo e o Pluggy, escolher o que trazer e conferir antes de gravar.
import { carregar, ehDono, estado, mudar } from "./estado.js";
import { campo, grupo, janela, opcoes } from "./janelas.js";
import { coluna, faixa, vazio } from "./telas.js";
import { api, avisar, brl, ddmm, diaEHora, h, plural } from "./util.js";

let dados = null, dono = null, pedindo = false, lido = 0, erro = "", aba = "", certeza = false, pediu = false;
const SERVICOS = ["belvo", "pluggy"], NOME = { belvo: "Belvo", pluggy: "Pluggy" };
const fora = new Set(); // o que a pessoa desmarcou na conferência
let volta = new URLSearchParams(location.search).get("belvo");

const aberta = () => location.hash === "#investimentos" && !document.hidden;
const redesenhar = () => { if (location.hash === "#investimentos") window.dispatchEvent(new Event("redesenhar")); };
function receber(d) {
  d.buscando = SERVICOS.some((s) => d.conexoes[s].buscando);
  const terminou = dados?.buscando && !d.buscando;
  dados = d; lido = Date.now(); erro = "";
  if (terminou && pediu && d.conferir.length && aba === "trazer") aba = "conferir";
  if (terminou) pediu = false;
}

async function atualizar() {
  if (pedindo) return;
  pedindo = true;
  try { receber(await api("GET", "investimentos")); } catch (e) {
    erro = e.message; lido = Date.now();
    if (e.status === 401 || e.status === 412) await carregar();
  }
  pedindo = false;
  redesenhar();
}
setInterval(() => { if (aberta() && estado.situacao === "pronto" && !estado.semRede && Date.now() - lido > (dados?.buscando ? 1500 : 60000)) atualizar(); }, 500);

/** Mudança feita nesta tela. A resposta já traz como ficou. */
async function fazer(metodo, caminho, corpo) {
  try { receber(await api(metodo, caminho, corpo)); return true; } catch (e) {
    avisar(e.message);
    if (e.status) await atualizar();
    return false;
  } finally { redesenhar(); }
}

const link = (texto, foco, onclick, extra = {}) => h("button", { class: "link", "data-foco": foco, onclick, ...extra }, texto);
const principal = (texto, foco, onclick, parado) => h("button", { class: "btn primary", "data-foco": foco, onclick, disabled: parado }, texto);
const caixa = (foco, marcada, nome, apoio, valor, aoTrocar) => h("label", { class: "marcar" },
  h("input", { type: "checkbox", "data-foco": foco, checked: marcada, onchange: (e) => aoTrocar(e.target.checked) }),
  h("span", {}, h("b", {}, nome), h("small", {}, apoio)), valor && h("span", { class: "valor" }, valor));
const porBanco = (lista) => lista.reduce((m, i) => { const k = `${i.servico} ${i.conexao}`; return m.set(k, [...(m.get(k) || []), i]); }, new Map());
const logo = (servico, classe) => h("img", { class: classe, src: `/icones/${servico}.svg`, alt: "" });
const origem = (servico) => h("span", { class: "status origem" }, logo(servico), NOME[servico]);
const conectado = (s) => dados.conexoes[s].situacao === "conectado";
const paraEntrar = (s) => dados.conexoes[s].situacao === "entrar";

export function investimentos() {
  if (dono !== estado.usuario.id) { dono = estado.usuario.id; dados = null; lido = 0; aba = ""; fora.clear(); }
  if (volta) { volta = null; setTimeout(() => avisar("A conexão com o Belvo não foi concluída. Tente de novo.")); }
  const so = (texto, ...resto) => [faixa("Investimentos"), h("div", { class: "largo" }, vazio(texto), resto)];
  if (!ehDono()) return so(`Só ${estado.usuario.dona} pode ligar bancos.`);
  if (estado.semRede) return so("Sem conexão. Esta tela precisa de internet.");
  if (Date.now() - lido > 60000 && !pedindo) atualizar();
  if (!dados) return so(erro || "Abrindo.");
  if (SERVICOS.every((s) => dados.conexoes[s].situacao === "desligado")) return so("As conexões ainda não foram ativadas no servidor. O passo a passo está no arquivo README, em “Investimentos conectados”.");
  aba ||= SERVICOS.some(conectado) && !SERVICOS.some(paraEntrar) ? (dados.conferir.length ? "conferir" : "trazer") : "conexoes";
  const n = dados.conferir.length;
  return [
    faixa("Investimentos", dados.buscando ? "Buscando" : n ? `${n} para conferir` : null,
      h("div", { class: "options" }, [["conexoes", "Conexões"], ["trazer", "O que trazer"], ["conferir", "Conferir"]].map(([qual, nome]) =>
        h("button", { "aria-pressed": String(aba === qual), "data-foco": `aba-${qual}`, onclick: () => { aba = qual; redesenhar(); } }, nome)))),
    { conexoes, trazer, conferir }[aba](),
  ];
}

// ---------- conexões ----------

function conexoes() {
  const linha = (s) => { const c = dados.conexoes[s]; return h("button", { class: "servico", "data-foco": s, onclick: () => (s === "belvo" ? janelaBelvo() : janelaPluggy()) }, logo(s), h("b", {}, NOME[s]),
    c.situacao === "conectar" ? h("em", {}, "Conectar") : h("span", { class: "status", vars: { "--c": c.situacao === "entrar" || c.problema || c.vencendo ? "var(--partial)" : "var(--done)" } },
      c.situacao === "entrar" ? "Conectar de novo" : c.problema || c.vencendo ? "Precisa de atenção" : "Conectado")); };
  const passo = (titulo, texto) => h("li", {}, h("b", {}, titulo), h("small", {}, texto));
  const respondidos = dados.pares.length > 0, dois = SERVICOS.every((s) => dados.bancos.some((b) => b.servico === s));
  return h("div", { class: "cols" },
    coluna("De onde trazer", null, SERVICOS.map(linha)),
    coluna("Como funciona", null, h("ol", { class: "steps" },
      passo("Você conecta", "O app nunca vê a senha do seu banco."),
      passo("Você escolhe o que trazer", "Tudo começa desmarcado."),
      passo("O app busca uma vez por dia", "Você confere cada mudança antes de ela entrar."))),
    coluna("O mesmo banco nos dois?", null,
      h("p", { class: "apoio" }, "Quando os nomes ou os investimentos são parecidos, o app pergunta de onde trazer. Assim, o dinheiro não conta duas vezes."),
      dois && link(respondidos ? "Indicar outro banco repetido" : "Indicar um banco repetido", "mesmo", janelaMesmo),
      h("p", { class: "notice nota" }, "As autorizações ficam cifradas no servidor. Você pode apagar cada uma quando quiser.")));
}

const situacaoDe = (s) => { const c = dados.conexoes[s]; return [
  h("dl", { class: "stats nota" },
    h("div", {}, h("dt", {}, "Bancos com investimento"), h("dd", {}, dados.bancos.filter((b) => b.servico === s).length)),
    h("div", {}, h("dt", {}, "Última busca"), h("dd", {}, c.buscado ? diaEHora(c.buscado) : "Nenhuma")),
    c.trocar_ate && h("div", {}, h("dt", {}, "Trocar o código secreto até"), h("dd", {}, `${ddmm(c.trocar_ate)}/${c.trocar_ate.slice(0, 4)}`))),
  c.trocar_ate && h("p", { class: "apoio" }, "O código secreto vale 180 dias. O prazo conta do dia em que você o colou aqui: se criou antes, vence antes."),
  avisoDe(s) && h("p", { class: "notice nota", vars: { "--c": "var(--partial)" } }, avisoDe(s))]; };

function avisoDe(s) {
  const c = dados.conexoes[s];
  if (c.situacao === "entrar") return s === "belvo" ? "O Belvo pediu para você entrar de novo. Suas escolhas continuam aqui." : "O Pluggy não aceitou mais o código secreto. Crie outro no site deles e cole aqui. Suas escolhas continuam.";
  if (c.problema === "falha") return `A última busca no ${NOME[s]} não deu certo. O app tenta de novo sozinho; os valores de antes continuam.`;
  if (c.problema === "instituicao") return `Um banco precisa da sua atenção no site do ${NOME[s]}. O último valor dele continua aqui.`;
  return c.vencendo ? "O código secreto do Pluggy está perto de vencer. Crie outro no site deles e cole aqui." : "";
}

const desligar = (s) => ({ rotulo: "Desconectar", acao: async () => {
  if (certeza !== s) { certeza = s; throw new Error(`Toque de novo em Desconectar para confirmar. O que já foi gravado continua em Contas. A permissão dada ao banco só acaba quando você também a retira no site do ${s === "belvo" ? "Belvo" : "Pluggy"}.`); }
  certeza = false;
  receber(await api("DELETE", `conexoes/${s}`));
  aba = "conexoes";
  redesenhar();
  avisar(`${NOME[s]} desconectado`);
} });

function janelaBelvo() {
  certeza = false;
  const nova = dados.conexoes.belvo.situacao === "conectar";
  janela({ titulo: "Belvo", marca: logo("belvo"), larga: true, rotulo: "Entrar no Belvo", ...(!nova && { excluir: desligar("belvo") }),
    campos: nova ? [h("p", { class: "apoio nota" }, "Você vai para o site do Belvo, entra com a sua conta e autoriza a leitura. Depois, volta para cá sozinho."),
      h("p", { class: "apoio nota" }, "O app nunca vê a senha do Belvo nem a do banco. O Belvo continua com tudo o que você autorizar lá.")] : situacaoDe("belvo"),
    ...(!conectado("belvo") && { salvar: () => { location.href = "/entrar/belvo"; return false; } }) });
}

function janelaPluggy() {
  certeza = false;
  const c = dados.conexoes.pluggy, nova = c.situacao === "conectar", exemplo = dados.simulado, trava = exemplo && { readonly: true };
  const site = (texto, caminho) => h("a", { href: `https://passport.pluggy.ai${caminho}`, target: "_blank", rel: "noopener noreferrer", class: "fora" }, texto);
  const cliente = h("input", { value: exemplo ? "exemplo-de-codigo" : c.client_id, autocomplete: "off", spellcheck: "false", ...trava });
  const segredo = h("input", { type: "password", value: exemplo ? "exemplo" : "", autocomplete: "new-password", ...trava });
  const itens = h("textarea", { rows: 3, spellcheck: "false", autocapitalize: "off", ...trava });
  itens.value = (exemplo ? ["exemplo-banco-1", "exemplo-banco-2"] : c.itens).join("\n");
  const passo = (titulo, ...texto) => h("li", {}, h("b", {}, titulo), h("small", {}, texto));
  janela({ titulo: "Pluggy", marca: logo("pluggy"), larga: true, rotulo: nova ? "Conectar" : "Salvar", ...(!nova && { excluir: desligar("pluggy") }),
    campos: [nova ? h("ol", { class: "steps nota" },
      passo("Abra o Pluggy Passport", "Conecte seus bancos em ", site("passport.pluggy.ai", "/connections"), ". É gratuito para uso pessoal."),
      passo("Crie o acesso", "Em ", site("Acesso via API", "/acesso-api"), ", escolha os bancos e toque em Criar acesso."),
      passo("Cole os códigos aqui", "O secreto aparece uma vez só no site deles.")) : situacaoDe("pluggy"),
    campo("Client ID", cliente),
    campo(conectado("pluggy") ? "Client Secret (deixe vazio para manter o atual)" : "Client Secret", segredo),
    campo("Código de cada banco (itemId), um por linha", itens),
    exemplo && h("p", { class: "apoio nota" }, "Aqui os dados são fictícios. Não cole códigos reais: os campos não aceitam.")],
    salvar: async () => {
      receber(await api("POST", "conexoes/pluggy", { client_id: cliente.value, segredo: segredo.value, itens: itens.value.split(/[\s,;]+/).filter(Boolean) }));
      segredo.value = "";
      aba = "trazer";
      redesenhar();
      avisar(nova ? "Pluggy conectado. Agora escolha o que trazer." : "Pluggy: mudança salva");
    } });
}

function janelaMesmo() {
  const lista = (s) => { const el = h("select", {}, dados.bancos.filter((b) => b.servico === s).map((b) => h("option", { value: b.conexao }, b.nome))); return el; };
  const b = lista("belvo"), p = lista("pluggy"), fonte = opcoes("De onde trazer", SERVICOS.map((s) => [s, NOME[s]]), "belvo");
  janela({ titulo: "Banco repetido", larga: true, campos: [h("p", { class: "apoio" }, "Escolha o mesmo banco nos dois lados. O app passa a trazer só de um."),
    campo("No Belvo", b), campo("No Pluggy", p), grupo("De onde trazer", fonte)],
    salvar: async () => { receber(await api("PUT", "investimentos/mesmo-banco", { belvo: b.value, pluggy: p.value, fonte: fonte.valor })); await carregar(); redesenhar(); } });
}

// ---------- o que trazer ----------

function trazer() {
  const ligados = SERVICOS.filter((s) => dados.conexoes[s].situacao !== "conectar");
  if (!ligados.length) return h("div", { class: "largo" }, vazio("Conecte o Belvo ou o Pluggy para escolher o que trazer."), link("Ver conexões", "ver-conexoes", () => { aba = "conexoes"; redesenhar(); }));
  const trocar = (o) => (sim) => fazer("PUT", "investimentos/opcoes", { servico: o.servico, conexao: o.conexao, tipo: o.tipo, escolhida: sim }).then((ok) => { if (ok && !sim) carregar(); });
  const doBanco = (s, conexao) => dados.opcoes.filter((o) => o.servico === s && o.conexao === conexao);
  const caixas = (os) => os.map((o) => caixa(`o-${o.servico}-${o.conexao}-${o.tipo}`, o.escolhida, o.nome, o.escolhida ? "Entra na busca diária" : "Fica de fora", null, trocar(o)));
  const nome = (s, conexao) => dados.bancos.find((b) => b.servico === s && b.conexao === conexao)?.nome || NOME[s];
  const repetido = (par) => {
    const nomes = [...new Set(SERVICOS.map((s) => nome(s, par[s])))];
    const el = opcoes(`De onde trazer ${nomes[0]}`, [["belvo", "Belvo"], ["pluggy", "Pluggy"], ["nenhum", "São diferentes"]], par.fonte, async (fonte) => {
      if (fonte === par.fonte) return;
      if (await fazer("PUT", "investimentos/mesmo-banco", { belvo: par.belvo, pluggy: par.pluggy, fonte })) await carregar();
      redesenhar();
    });
    [...el.children].forEach((b, i) => { b.dataset.foco = `par-${par.belvo}-${par.pluggy}-${i}`; });
    return [h("header", {}, h("h3", {}, nomes.join(" e "))),
      h("div", { class: "notice repetido", vars: { "--c": par.fonte ? "var(--done)" : "var(--partial)" } }, h("p", {}, par.fonte ? "Está no Belvo e no Pluggy. Trazendo só de:" : "Parece ser o mesmo banco no Belvo e no Pluggy. De onde trazer?"), el),
      par.fonte && caixas(doBanco(par.fonte, par[par.fonte]))];
  };
  const emPar = (s, conexao) => dados.pares.some((p) => p[s] === conexao);
  const lista = [dados.pares.map(repetido), [...porBanco(dados.opcoes).values()].filter(([o]) => !emPar(o.servico, o.conexao)).map((os) => [h("header", {}, h("h3", {}, os[0].instituicao), origem(os[0].servico)), caixas(os)])];
  const escolhidas = dados.opcoes.filter((o) => o.escolhida).length, avisos = ligados.map(avisoDe).filter(Boolean), falta = dados.pares.some((p) => !p.fonte);
  return h("div", { class: "cols" },
    h("section", {}, dados.opcoes.length || dados.pares.length ? lista : [h("header", {}, h("h3", {}, "O que trazer")), vazio(dados.buscando ? "Vendo quais investimentos existem. Pode levar alguns minutos."
      : "Nenhum investimento encontrado. Confira no site do serviço se a sua corretora ou banco está conectado.")]),
    coluna("Como funciona", null,
      h("p", { class: "apoio" }, "O app busca uma vez por dia, a partir das 6h, só o que você marcou. Nada entra sem você conferir."),
      h("p", { class: "apoio nota" }, "O valor é o bruto, antes de imposto. Ele aparece em Contas e entra no patrimônio total, não no saldo."),
      h("p", { class: "apoio nota" }, "Desmarcar tira o valor do app. Trocar de onde vem um banco também tira, até você conferir o novo.")),
    coluna("Busca", null, h("dl", { class: "stats" },
      h("div", {}, h("dt", {}, "Tipos escolhidos"), h("dd", {}, escolhidas)),
      ligados.map((s) => h("div", {}, h("dt", {}, ligados.length > 1 ? `Última busca no ${NOME[s]}` : "Última busca"), h("dd", {}, dados.conexoes[s].buscado ? diaEHora(dados.conexoes[s].buscado) : "Nenhuma")))),
    avisos.map((a) => h("p", { class: "notice nota", role: "status", vars: { "--c": "var(--partial)" } }, a)),
    principal(dados.buscando ? "Buscando" : "Buscar agora", "buscar", () => { pediu = true; return fazer("POST", "investimentos/buscar"); }, dados.buscando || !escolhidas || !SERVICOS.some(conectado)),
    falta ? h("p", { class: "apoio nota" }, "Falta dizer de onde trazer um banco.") : !escolhidas && dados.opcoes.length > 0 && h("p", { class: "apoio nota" }, "Marque ao menos um tipo para buscar.")));
}

// ---------- conferir ----------

function conferir() {
  if (!dados.conferir.length) return h("div", { class: "largo" }, vazio(dados.buscando ? "Buscando no banco. Pode levar alguns minutos." : "Nada para conferir. Quando um valor mudar, ele aparece aqui."));
  const vao = dados.conferir.filter((i) => !fora.has(i.id)), antes = vao.reduce((s, i) => s + (i.antes ?? 0), 0), depois = vao.reduce((s, i) => s + i.total, 0);
  const ids = vao.map((i) => i.id), falta = dados.pares.some((p) => !p.fonte && dados.conferir.some((i) => i.conexao === p[i.servico]));
  return h("div", { class: "cols" },
    h("section", {}, [...porBanco(dados.conferir).values()].flatMap((is) => [h("header", {}, h("h3", {}, is[0].instituicao), origem(is[0].servico)),
      is.map((i) => caixa(`i${i.id}`, !fora.has(i.id), i.nome, i.antes === null ? "Novo no app" : `Antes: ${brl(i.antes)}`, brl(i.total),
        (sim) => { fora[sim ? "delete" : "add"](i.id); redesenhar(); }))])),
    coluna("Detalhes", null, dados.conferir.map((i) => [h("div", { class: "dia" }, i.nome), avisoDaPosicao(i), produtos(i)])),
    coluna("O que será gravado", null, h("dl", { class: "stats" },
      h("div", {}, h("dt", {}, "Antes"), h("dd", {}, brl(antes))), h("div", {}, h("dt", {}, "Depois"), h("dd", {}, brl(depois)))),
    falta && h("p", { class: "notice nota", role: "status", vars: { "--c": "var(--partial)" } }, "Um banco parece estar no Belvo e no Pluggy. Diga de onde trazer antes de gravar, para o dinheiro não contar duas vezes."),
    falta && link("Escolher de onde trazer", "repetido", () => { aba = "trazer"; redesenhar(); }),
    principal("Gravar", "gravar", async () => {
      if (!await fazer("POST", "investimentos/gravar", { ids })) return;
      await carregar();
      avisar(`${plural(ids.length, "investimento gravado", "investimentos gravados")}`, async () => { await fazer("POST", "investimentos/desfazer", { ids }); await carregar(); });
    }, !ids.length || falta),
    h("p", { class: "apoio nota" }, "O que você desmarcar continua aqui para outra hora.")));
}

/** O serviço pode ter lido hoje uma posição que o banco não atualiza há dias. */
const DIAS_DE_FOLGA = 5; // fim de semana prolongado
const antiga = (g) => g.posicao && (new Date(estado.hoje) - new Date(g.posicao)) / 864e5 > DIAS_DE_FOLGA;
const avisoDaPosicao = (g) => antiga(g) && h("p", { class: "notice nota", vars: { "--c": "var(--partial)" } }, `O ${NOME[g.servico]} ainda tem a posição de ${diaCompleto(g.posicao)}. Confira no banco antes de confiar neste valor.`);

const numero = (q) => Number(q).toLocaleString("pt-BR", { maximumFractionDigits: 8 });
const diaCompleto = (d) => `${ddmm(d)}/${d.slice(0, 4)}`;
const vezes = (d) => d?.quantidade && (d.cotacao === null ? `Quantidade: ${numero(d.quantidade)}` : `${numero(d.quantidade)} × ${brl(d.cotacao)}`);

/** Na janela de Contas, "abre" liga o toque que mostra cotação e compras, um investimento por vez. */
function produtos(g, abre) {
  if (!g.itens.length) return vazio("Nenhum investimento deste tipo hoje.");
  const lista = h("ul", { class: "linhas" }, g.itens.map((i, n) => {
    const miolo = [h("b", {}, i.nome), h("span", { class: "valor" }, i.valor === null ? "Sem valor informado" : brl(i.valor)),
      vezes(i.detalhe) && h("small", {}, vezes(i.detalhe)), i.vencimento && h("small", {}, `Vence em ${diaCompleto(i.vencimento)}`)];
    if (!abre || !i.detalhe) return h("li", {}, h("div", { class: "linha" }, miolo));
    const parte = h("div", { class: "compras", id: `compras-${g.id}-${n}`, hidden: true }, detalhe(i.detalhe, g.servico));
    return h("li", { class: "abre" }, h("button", { type: "button", class: "linha", "aria-expanded": "false", "aria-controls": parte.id, onclick: (e) => {
      const abrir = parte.hidden;
      lista.querySelectorAll(".compras").forEach((c) => { c.hidden = true; });
      lista.querySelectorAll("[aria-expanded]").forEach((b) => b.setAttribute("aria-expanded", "false"));
      parte.hidden = !abrir;
      e.currentTarget.setAttribute("aria-expanded", String(abrir));
    } }, miolo), parte);
  }));
  return lista;
}

const PRIMEIRAS = 5;
function detalhe(d, servico) {
  const par = (nome, valor) => h("div", {}, h("dt", {}, nome), h("dd", {}, brl(valor)));
  const precos = (nome, valor) => h("dl", { class: "stats" }, d.cotacao !== null && par(d.cotacao_em ? `Cotação de ${diaCompleto(d.cotacao_em)}` : "Cotação", d.cotacao), valor != null && par(nome, valor));
  if (servico === "belvo") return [precos("Preço de compra informado", d.pago), h("p", { class: "apoio" }, "O Belvo não envia a data de cada compra.")];
  if (!d.compras) return [precos(), h("p", { class: "apoio" }, "As compras ainda não vieram. O app tenta de novo na próxima busca.")];
  if (!d.compras.length) return [precos(), h("p", { class: "apoio" }, "O banco não enviou as compras deste investimento.")];
  const linhas = [...d.compras].reverse().map((c, n) => h("tr", { hidden: n >= PRIMEIRAS }, h("td", {}, diaCompleto(c.data), c.venda && h("small", {}, "Venda")), h("td", {}, `${numero(c.quantidade)} × ${brl(c.preco)}`), h("td", {}, brl(c.total))));
  return [precos("Preço médio de compra", d.medio), h("h4", {}, d.compras.some((c) => c.venda) ? "Compras e vendas" : "Compras"),
    h("table", {}, h("thead", {}, h("tr", {}, ["Data", "Quantidade × preço", "Total"].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, linhas)),
    linhas.length > PRIMEIRAS && h("button", { type: "button", class: "link", onclick: (e) => { linhas.forEach((l) => { l.hidden = false; }); e.currentTarget.closest("li").querySelector("button").focus({ preventScroll: true }); e.currentTarget.remove(); } }, `Ver todas as ${linhas.length}`),
    d.medio === null && h("p", { class: "notice", vars: { "--c": "var(--partial)" } }, d.soma === d.quantidade || !d.quantidade ? "Histórico incompleto. Por isso o preço médio não aparece."
      : `Histórico incompleto: as compras e vendas somam ${numero(d.soma)}, e a quantidade atual é ${numero(d.quantidade)}. Por isso o preço médio não aparece.`)];
}

/** Para a tela Contas. */
export function investimentosGravados() {
  const l = estado.investimentos;
  if (!l?.length) return null;
  const abrir = (g) => janela({ titulo: `${g.nome}: ${g.instituicao}`, larga: true, campos: [h("p", { class: "apoio nota" }, `Valor bruto, informado pelo ${NOME[g.servico]} ${diaEHora(g.quando)}.${g.itens.some((i) => i.detalhe) ? " Toque em um investimento para ver os detalhes." : ""}`), avisoDaPosicao(g), produtos(g, true)],
    excluir: ehDono() && { rotulo: "Tirar do app", acao: () => mudar(() => api("DELETE", `investimentos/${g.id}`), `${g.nome}: fora do app`).then((ok) => { lido = 0; return ok; }) } });
  return [h("header", {}, h("h3", {}, "Investimentos"), ehDono() && h("a", { class: "link", href: "#investimentos" }, "Ver conexões")),
    h("ul", { class: "linhas" }, l.map((g) => h("li", {}, h("button", { class: "linha", "data-foco": `inv${g.id}`, onclick: () => abrir(g) },
      h("b", {}, g.nome), h("span", { class: "valor" }, brl(g.total)), h("small", {}, `${g.instituicao}, ${antiga(g) ? `posição de ${diaCompleto(g.posicao)}` : diaEHora(g.quando)}`))))),
    h("dl", { class: "stats" }, h("div", {}, h("dt", {}, "Total investido"), h("dd", {}, brl(l.reduce((s, g) => s + g.total, 0))))),
    h("p", { class: "apoio" }, "Entra no patrimônio total. Não soma no saldo das contas.")];
}
