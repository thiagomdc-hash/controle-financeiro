// O que o app sabe agora, e a conversa com o servidor.
import { enviarFila, fila, nomes, recusado } from "./fila.js";
import { guardarMarcas, marcasDoApp } from "./banco.js";
import { api, avisar, brl, definirUsuario, hojeAqui, plural, SemRede } from "./util.js";

export const estado = {
  situacao: "abrindo", // abrindo | entrar | pronto | sem-nada
  usuario: null, hoje: hojeAqui(), contas: [], categorias: [], cores: [],
  resumo: null, painel: null, ultimos: [], ultimaCopia: null, investimentos: [], abertura: null, imagens: {}, partesLivres: [], cartoes: [], assinaturas: [], digital: null, faturasComoGasto: [],
  semRede: false, pendentes: [],
};
let desenhar = () => {};
export const aoMudar = (f) => { desenhar = f; };

export const contasAtivas = () => estado.contas.filter((c) => !c.arquivada);
export const cartoesAtivos = () => estado.cartoes.filter((c) => !c.arquivado);
export const meusPendentes = () => estado.pendentes.filter((p) => p.usuario === estado.usuario?.id);

/** Outra pessoa entrou neste aparelho: recarregar apaga tudo o que as telas guardaram da primeira. */
/** Quem foi convidado só para ver não muda nada. Quem foi convidado, de qualquer jeito, não liga bancos nem apaga o histórico. */
export const podeMudar = () => estado.usuario?.papel !== "ve";
export const ehDono = () => !estado.usuario || (estado.usuario.papel ?? "dono") === "dono";

let quem = null;
const recomecar = () => { location.reload(); return new Promise(() => {}); };

async function lerPendentes() {
  estado.pendentes = await fila.listar().catch(() => []);
}

/** A página só se recarregou, com o app aberto e destrancado? A marca é de digital.js, vale 15 segundos e uma vez. */
function soAtualizou() {
  try {
    const passou = Date.now() - Number(sessionStorage.getItem("recarregou"));
    sessionStorage.removeItem("recarregou");
    return performance.getEntriesByType("navigation")[0]?.type === "reload" && passou >= 0 && passou < 15000; // sair para outra página e voltar não conta
  } catch { return false; }
}
let abrindo = !soAtualizou(); // até o servidor responder pela primeira vez: é o que faz "Sempre que eu abrir" pedir a digital
export async function carregar() {
  await lerPendentes();
  try {
    const d = await api("GET", abrindo ? "inicio?abrindo=1" : "inicio");
    abrindo = false;
    if (quem && quem !== d.usuario.id) return recomecar();
    quem = d.usuario.id;
    Object.assign(estado, { situacao: "pronto", semRede: false, usuario: d.usuario, hoje: d.hoje, contas: d.contas, categorias: d.categorias,
      cores: d.cores, resumo: d.resumo, painel: d.painel, ultimos: d.ultimos, ultimaCopia: d.ultima_copia, investimentos: d.investimentos, abertura: d.abertura, imagens: d.imagens, partesLivres: d.partes_livres, cartoes: d.cartoes, assinaturas: d.assinaturas, digital: d.digital, faturasComoGasto: d.faturas_como_gasto });
    definirUsuario(d.usuario.id);
    guardarMarcas([...d.contas, ...d.partes_livres, ...d.donos], d.pessoas, d.marcas);
    const { id, nome, email, papel, dona, compartilhada } = d.usuario;
    await nomes.guardar({
      usuario: { id, nome, email, papel, dona, compartilhada },
      contas: contasAtivas().map(({ id, nome, tipo, dia_a_dia, titulo, grupo, banco, instituicao, apelido, titular, numero, sem_dados, mudancas }) => ({ id, nome, tipo, dia_a_dia, titulo, grupo, banco, instituicao, apelido, titular, numero, sem_dados, mudancas })),
      marcas: marcasDoApp(),
      categorias: d.categorias,
      cartoes: cartoesAtivos().map(({ id, nome, vence, melhor, conta_id }) => ({ id, nome, vence, melhor, conta_id })),
    }).catch(() => {});
  } catch (e) {
    if (e.status) abrindo = false;
    if (e.status === 412) return recomecar();
    if (e.status === 423) return; // trancado: a tela fica como está, por baixo do pedido da digital
    if (e.status === 401) { // o que falta enviar continua guardado; os nomes de contas e pessoas, não
      Object.assign(estado, { situacao: "entrar", usuario: null, digital: null });
      await nomes.apagar().catch(() => {});
    } else {
      estado.semRede = true;
      estado.hoje = hojeAqui();
      if (!estado.usuario) {
        const g = await nomes.ler().catch(() => null);
        Object.assign(estado, g ? { situacao: "pronto", ...g } : { situacao: "sem-nada" });
        if (g) { definirUsuario(g.usuario.id); guardarMarcas(g.contas, [], g.marcas ?? {}); }
      }
    }
  }
  desenhar();
}

// Um envio por vez: o salvamento da tela e a fila não se atropelam
let vez = Promise.resolve();
const umPorVez = (f) => (vez = vez.then(f, f));

export function sincronizar() {
  return umPorVez(async () => {
    await lerPendentes();
    if (!estado.usuario || !navigator.onLine || !meusPendentes().some((p) => !p.erro)) return;
    const r = await enviarFila(fila, estado.usuario.id, (corpo) => api("POST", "lancamentos", corpo));
    if (r.enviados || r.recusados || r.parou?.status) await carregar();
    if (r.recusados) avisar(`${plural(r.recusados, "lançamento precisa", "lançamentos precisam")} de correção`);
    else if (r.enviados) avisar(`${plural(r.enviados, "lançamento enviado", "lançamentos enviados")}`);
  });
}

/** Grava um lançamento novo. Sem internet, guarda no aparelho. Recusado pelo servidor, devolve o erro para a janela. */
export function salvarNovo(corpo, nome) {
  return umPorVez(async () => {
    const item = { pedido: corpo.pedido, usuario: estado.usuario.id, corpo: { lancado_em: hojeAqui(), ...corpo }, criado: Date.now(), tentado: navigator.onLine };
    const guardou = await fila.guardar(item).then(() => true, () => false);
    const texto = `${nome}: ${brl(corpo.valor)}`;
    try {
      if (!navigator.onLine) throw new SemRede();
      const l = await api("POST", "lancamentos", corpo);
      if (guardou) await fila.remover(corpo.pedido);
      avisar(`${texto} ${l.agendado ? "agendado" : l.situacao === "previsto" ? "previsto" : "salvo"}`, () => mudar(() => api("DELETE", l.compra_id ? `compras/${l.compra_id}` : `lancamentos/${l.id}`)));
    } catch (e) {
      if (recusado(e)) { if (guardou) await fila.remover(corpo.pedido); throw e; }
      if (!guardou) throw e;
      if (e instanceof SemRede) {
        estado.semRede = true;
        avisar(`${texto} guardado neste aparelho`, item.tentado ? null : () => descartar(corpo.pedido));
      } else avisar(`${texto} guardado neste aparelho. O servidor não respondeu, e o app tenta de novo`);
    }
    await carregar();
  });
}

export function descartar(pedido) {
  return umPorVez(async () => {
    const existe = (await fila.listar()).some((p) => p.pedido === pedido);
    if (existe) await fila.remover(pedido);
    else avisar("Este lançamento já foi enviado. Exclua pela lista.");
    await carregar();
  });
}

/** Mudança que precisa de internet. Devolve true quando deu certo. */
export async function mudar(acao, texto, desfazer) {
  try {
    await acao();
  } catch (e) {
    avisar(e.message);
    if (e.status) await carregar();
    return false;
  }
  await carregar();
  if (texto) avisar(texto, desfazer && (() => mudar(desfazer)));
  return true;
}

export async function sair() {
  await sincronizar();
  if (meusPendentes().length) throw new Error("Há lançamentos que ainda não foram enviados. Corrija ou descarte antes de sair.");
  await api("POST", "sair");
  await nomes.apagar().catch(() => {});
  definirUsuario(null);
  await carregar();
}
