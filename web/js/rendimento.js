// Investimentos mês a mês: quanto está aplicado, o que entrou e saiu, e quanto rendeu.
import { carregarBancos } from "./banco.js";
import { carregar, estado } from "./estado.js";
import { campo, janela, janelaLancamento } from "./janelas.js";
import { faixa, numeroGrande, vazio } from "./telas.js";
import { contaEmTexto, contaNaTela } from "./banco.js";
import { contaPorId } from "./tipos.js";
import { api, avisar, brl, centavos, ddmm, diasNoMes, h, icone, maiuscula, nomeDoMes, partes, valoresEscondidos } from "./util.js";

let dados = null, lidoCom = null, mes = null, pedindo = false, erro = "";
const aqui = () => location.hash === "#rendimento";
const redesenhar = () => { if (aqui()) dispatchEvent(new Event("redesenhar")); };

async function buscar() {
  pedindo = true;
  const com = estado.resumo; // qualquer mudança no app traz um resumo novo, e esta tela lê de novo
  try { dados = await api("GET", `rendimento/${mes}`); erro = ""; } catch (e) { erro = e.message; }
  lidoCom = com;
  pedindo = false;
  redesenhar();
}

const dia1 = (m) => `01/${m.slice(5)}`;
const sinal = (c) => (c > 0 && !valoresEscondidos() ? "+" : "") + brl(c);
const pct = (t) => `${(t * 100).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`;
const cor = (c) => c !== 0 && (c < 0 ? "bad" : "good");
const linha = (rotulo, valor, { apoio, fim, classe } = {}) => h("div", { class: fim && "fim" }, h("dt", {}, rotulo, apoio && h("small", {}, apoio)), h("dd", { class: classe }, valor));
const porExtenso = (m) => `${maiuscula(nomeDoMes(m))} de ${m.slice(0, 4)}`;

/** A conta inteira, de cima para baixo. */
const aConta = (x) => h("dl", { class: "stats" }, linha(`Saldo em ${dia1(mes)}`, brl(x.inicial), { apoio: x.inicial_certo === false && "Pelos lançamentos: falta informar" }), linha("Aportes", sinal(x.aportes)), linha("Resgates", brl(-x.resgates)),
  x.entre !== 0 && linha("Entre investimentos", sinal(x.entre)),
  linha("Total aplicado", brl(x.aplicado), { apoio: "Saldo inicial + aportes - resgates", fim: true }),
  linha(`Saldo em ${dia1(dados.seguinte)}`, x.final === null ? "A informar" : brl(x.final)),
  x.rendeu !== null && linha("Rendimento", sinal(x.rendeu), { apoio: x.taxa !== null && `${pct(x.taxa)} no mês`, fim: true, classe: cor(x.rendeu) }));

const diasDe = (data) => diasNoMes(mes) - Number(data.slice(8)) + 1;
/** Aporte, resgate ou troca, visto por um investimento ou pelo todo. */
function movimento(l, conta) {
  const entrou = l.valor > 0 ? l.conta_id : l.outra_conta_id, v = Math.abs(l.valor);
  const esta = contaPorId(l.conta_id, l.conta), outra = l.outra_conta && contaPorId(l.outra_conta_id, l.outra_conta);
  if (l.terceiro) return { nome: "Resgate", valor: -v, onde: [esta, ` para ${l.terceiro}`] };
  if (l.movimento === "aporte") return { nome: "Aporte", valor: v, onde: l.valor < 0 ? outra : esta };
  if (l.movimento === "resgate") return { nome: "Resgate", valor: -v, onde: l.valor < 0 ? esta : outra };
  return { nome: "Entre investimentos", valor: conta && entrou !== conta ? -v : v, onde: [esta, " para ", outra], neutro: !conta };
}
const doInvestimento = (i) => (i.conta_id ? dados.lancamentos.filter((l) => [l.conta_id, l.outra_conta_id].includes(i.conta_id)) : []);

function janelaDoInvestimento(i) {
  const n = diasNoMes(mes), meus = doInvestimento(i);
  janela({ titulo: contaEmTexto(i), campos: [aConta(i), meus.length > 0 && h("p", { class: "apoio" },
    meus.map((l) => { const m = movimento(l, i.conta_id); return `${m.nome} de ${ddmm(l.data)}: vale por ${diasDe(l.data)} dos ${n} dias. `; }), i.rendeu !== null && `Na média do mês, havia ${brl(i.medio)} aplicados, e a porcentagem é sobre esse valor.`)] });
}

/** Zero também é saldo: quem resgatou tudo precisa poder dizer. Apagar o zero deixa o campo vazio. */
function campoSaldo(inicial) {
  const texto = (c) => partes(c).join(","), el = h("input", { type: inicial && valoresEscondidos() ? "password" : "text", inputmode: "numeric", autocomplete: "off", placeholder: "0,00", value: inicial === null ? "" : texto(inicial) });
  let antes = el.value;
  el.addEventListener("input", () => { const c = centavos(el.value); el.value = c || (/\d/.test(el.value) && antes !== "0,00") ? texto(c) : ""; antes = el.value; });
  return el;
}
function janelaInformar() {
  const nota = h("p", { class: "apoio", "aria-live": "polite" }), linhas = dados.itens.map((i) => ({ i, el: campoSaldo(i.final) }));
  const ver = () => {
    const prontos = linhas.filter((x) => x.el.value && x.i.inicial_certo), rendeu = prontos.reduce((s, x) => s + centavos(x.el.value) - x.i.aplicado, 0);
    nota.textContent = prontos.length ? `Rendimento de ${nomeDoMes(mes)} até aqui: ${sinal(rendeu)}.` : "O rendimento aparece conforme você digita. Campo vazio fica para depois.";
  };
  for (const { el } of linhas) el.addEventListener("input", ver);
  ver();
  janela({
    titulo: `Saldo em ${dia1(dados.seguinte)}`,
    campos: [h("p", { class: "apoio" }, "O saldo de cada investimento no começo do dia. Ele também vira a abertura do mês em Contas."), linhas.map(({ i, el }) => campo([contaNaTela(i), ` (aplicado: ${brl(i.aplicado)})`], el)), nota],
    async salvar() {
      const saldos = linhas.filter((x) => x.el.value && centavos(x.el.value) !== x.i.final).map(({ i, el }) => ({ ...(i.conta_id ? { conta_id: i.conta_id } : { banco: i.banco }), saldo: centavos(el.value) }));
      if (!saldos.length) { linhas[0].el.focus(); throw new Error("Digite o saldo de pelo menos um investimento."); }
      dados = await api("PUT", `rendimento/${mes}`, { saldos });
      await carregar();
      avisar(`Saldo em ${dia1(dados.seguinte)} gravado`);
    },
  });
}

/** O que falta para apurar o mês: o saldo do começo ou o do fim. */
function falta() {
  const semInicio = dados.itens.filter((i) => !i.inicial_certo), semFim = dados.itens.filter((i) => i.final === null), nomes = (l) => (l.length > 3 ? `${l.length} investimentos` : l.map((i) => contaEmTexto(i)).join(", "));
  return [semInicio.length > 0 && h("p", { class: "apoio" }, `Falta o saldo de ${dia1(mes)} de ${nomes(semInicio)}. Informe no mês anterior para apurar este.`),
    semFim.length > 0 && h("p", { class: "apoio" }, semFim.length < dados.itens.length ? `Falta o saldo de ${dia1(dados.seguinte)} de ${nomes(semFim)}. O rendimento acima é só dos que já têm.` : `O rendimento de ${nomeDoMes(mes)} aparece quando você informar o saldo de ${dia1(dados.seguinte)}.`),
    h("button", { class: semFim.length ? "btn primary" : "btn", "data-foco": "informar-saldos", onclick: janelaInformar }, semFim.length ? `Informar saldo de ${dia1(dados.seguinte)}` : `Corrigir saldo de ${dia1(dados.seguinte)}`)];
}

function umInvestimento(i) {
  const pronto = i.rendeu !== null;
  return h("li", {}, h("button", { class: "linha", "data-foco": `investimento-${i.conta_id ?? i.banco}`, onclick: () => janelaDoInvestimento(i) }, h("b", {}, contaNaTela(i)),
    h("span", { class: `valor ${(pronto && cor(i.rendeu)) || ""}` }, pronto ? sinal(i.rendeu) : brl(i.aplicado)),
    h("small", {}, pronto ? [h("span", {}, `Aplicado: ${brl(i.aplicado)}`), i.taxa !== null && h("span", {}, `${pct(i.taxa)} no mês`)] : [h("span", {}, `Saldo em ${dia1(mes)}: ${brl(i.inicial)}`), h("span", {}, "Rendimento a apurar")])));
}
function umMovimento(l) {
  const m = movimento(l);
  return h("li", {}, h("button", { class: "linha", "data-foco": `mov-${l.id}`, onclick: () => janelaLancamento({ l }) }, h("b", {}, m.nome), h("span", { class: "valor" }, m.neutro ? brl(m.valor) : sinal(m.valor)),
    h("small", {}, h("span", {}, m.onde), h("span", {}, ddmm(l.data)), h("span", {}, `Vale por ${diasDe(l.data)} de ${diasNoMes(mes)} dias`))));
}

export function rendimento() {
  const voltar = h("a", { class: "link", href: "#contas", "data-foco": "ver-contas" }, "Ver contas"), so = (texto) => [faixa("Investimentos", null, voltar), h("div", { class: "largo" }, vazio(texto))];
  if (estado.semRede) return so("Sem conexão. Esta tela precisa de internet.");
  mes ??= estado.hoje.slice(0, 7);
  if ((lidoCom !== estado.resumo || dados?.mes !== mes) && !pedindo && !(erro && lidoCom === estado.resumo)) buscar();
  if (erro) return so(erro);
  if (!dados || dados.mes !== mes) return so("Abrindo.");
  carregarBancos(redesenhar);
  const t = dados.total, k = dados.meses.indexOf(mes), ir = (d) => () => { mes = dados.meses[k + d]; erro = ""; redesenhar(); }, apurado = t.rendeu !== null && !dados.faltam.length;
  const seta = (nome, desenho, d) => h("button", { class: "icon", "aria-label": nome, "data-foco": `rend-${desenho}`, disabled: !dados.meses[k + d], onclick: ir(d) }, icone(desenho));
  return [
    faixa("Investimentos", null, h("div", { class: "meses" }, seta("Mês anterior", "antes", -1), h("b", { "aria-live": "polite" }, porExtenso(mes)), seta("Próximo mês", "depois", 1))),
    dados.itens.length ? h("div", { class: "cols rendimento" },
      h("section", {}, h("header", {}, h("h3", {}, apurado ? `Rendimento de ${nomeDoMes(mes)}` : "Total aplicado"), voltar), numeroGrande(apurado ? t.rendeu : t.aplicado), aConta(t), falta()),
      h("section", {}, h("header", {}, h("h3", {}, "Por investimento")), h("ul", { class: "linhas" }, dados.itens.map(umInvestimento))),
      h("section", {}, h("header", {}, h("h3", {}, "Aportes e resgates"), h("button", { class: "link", "data-foco": "novo-aporte", onclick: () => janelaLancamento({ tipo: "transferencia" }) }, "Incluir")),
        dados.lancamentos.length ? h("ul", { class: "linhas" }, dados.lancamentos.map(umMovimento)) : vazio("Nenhum aporte ou resgate neste mês.")))
      : h("div", { class: "largo" }, vazio("Nenhum investimento neste mês. Inclua uma conta com o tipo Investimento."), voltar),
  ];
}
