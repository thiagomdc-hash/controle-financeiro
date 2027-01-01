// O que o app sabe agora, e a conversa com o servidor.
import { enviarFila, fila, nomes, recusado } from "./fila.js";
import { api, avisar, brl, definirUsuario, hojeAqui, plural, SemRede } from "./util.js";

export const estado = {
  situacao: "abrindo", // abrindo | entrar | pronto | sem-nada
  usuario: null, hoje: hojeAqui(), contas: [], categorias: [], cores: [],
  resumo: null, previstos: { itens: [] }, ultimos: [], ultimaCopia: null, investimentos: [], abertura: null, partesLivres: [],
  semRede: false, pendentes: [],
};
let desenhar = () => {};
export const aoMudar = (f) => { desenhar = f; };

export const contasAtivas = () => estado.contas.filter((c) => !c.arquivada);
export const meusPendentes = () => estado.pendentes.filter((p) => p.usuario === estado.usuario?.id);

async function lerPendentes() {
  estado.pendentes = await fila.listar().catch(() => []);
}

export async function carregar() {
  await lerPendentes();
  try {
    const d = await api("GET", "inicio");
    Object.assign(estado, { situacao: "pronto", semRede: false, usuario: d.usuario, hoje: d.hoje, contas: d.contas, categorias: d.categorias,
      cores: d.cores, resumo: d.resumo, previstos: d.previstos, ultimos: d.ultimos, ultimaCopia: d.ultima_copia, investimentos: d.investimentos, abertura: d.abertura, partesLivres: d.partes_livres });
    definirUsuario(d.usuario.id);
    const { id, nome, email } = d.usuario;
    await nomes.guardar({
      usuario: { id, nome, email },
      contas: contasAtivas().map(({ id, nome, tipo, dia_a_dia }) => ({ id, nome, tipo, dia_a_dia })),
      categorias: d.categorias,
    }).catch(() => {});
  } catch (e) {
    if (e.status === 412) { definirUsuario(null); return carregar(); }
    if (e.status === 401) Object.assign(estado, { situacao: "entrar", usuario: null });
    else {
      estado.semRede = true;
      estado.hoje = hojeAqui();
      if (!estado.usuario) {
        const g = await nomes.ler().catch(() => null);
        Object.assign(estado, g ? { situacao: "pronto", ...g } : { situacao: "sem-nada" });
        if (g) definirUsuario(g.usuario.id);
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
    const item = { pedido: corpo.pedido, usuario: estado.usuario.id, corpo, criado: Date.now(), tentado: navigator.onLine };
    const guardou = await fila.guardar(item).then(() => true, () => false);
    const texto = `${nome}: ${brl(corpo.valor)}`;
    try {
      if (!navigator.onLine) throw new SemRede();
      const l = await api("POST", "lancamentos", corpo);
      if (guardou) await fila.remover(corpo.pedido);
      avisar(`${texto} ${l.situacao === "previsto" ? "previsto" : "salvo"}`, () => mudar(() => api("DELETE", `lancamentos/${l.id}`)));
    } catch (e) {
      if (recusado(e)) { if (guardou) await fila.remover(corpo.pedido); throw e; }
      if (!guardou) throw e;
      if (e instanceof SemRede) {
        estado.semRede = true;
        avisar(`${texto} guardado neste aparelho`, item.tentado ? null : () => descartar(corpo.pedido));
      }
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
