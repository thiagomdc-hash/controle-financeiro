// Lançamentos feitos sem internet. Ficam no aparelho até o servidor confirmar.

/** Resposta definitiva: o servidor entendeu e recusou. Repetir não adianta. */
export const recusado = (e) => [403, 404, 409, 422].includes(e.status);

/** Envia, em ordem, só o que é deste usuário. Para no primeiro problema passageiro. */
export async function enviarFila(armazem, usuario, enviar) {
  const r = { enviados: 0, recusados: 0, parou: null };
  for (const item of await armazem.listar()) {
    if (item.usuario !== usuario || item.erro) continue;
    try {
      await armazem.guardar({ ...item, tentado: true });
      await enviar(item.corpo);
      await armazem.remover(item.pedido);
      r.enviados++;
    } catch (e) {
      if (!recusado(e)) { r.parou = e; break; }
      await armazem.guardar({ ...item, tentado: true, erro: e.message });
      r.recusados++;
    }
  }
  return r;
}

let banco;
function abrir() {
  banco ??= new Promise((ok, falha) => {
    const p = indexedDB.open("financas", 1);
    p.onupgradeneeded = () => { p.result.createObjectStore("fila", { keyPath: "pedido" }); p.result.createObjectStore("guardado"); };
    p.onsuccess = () => ok(p.result);
    p.onerror = () => falha(p.error);
  }).catch((e) => { banco = null; throw e; });
  return banco;
}
async function fazer(loja, modo, acao) {
  const t = (await abrir()).transaction(loja, modo), pedido = acao(t.objectStore(loja));
  return new Promise((ok, falha) => {
    t.oncomplete = () => ok(pedido.result);
    t.onerror = t.onabort = () => falha(t.error);
  });
}
export const fila = {
  listar: async () => (await fazer("fila", "readonly", (l) => l.getAll())).sort((a, b) => a.criado - b.criado),
  guardar: (item) => fazer("fila", "readwrite", (l) => l.put(item)),
  remover: (pedido) => fazer("fila", "readwrite", (l) => l.delete(pedido)),
};
/** Nomes de contas e categorias, para o formulário funcionar sem internet. Sem saldos. */
export const nomes = {
  ler: () => fazer("guardado", "readonly", (l) => l.get("nomes")),
  guardar: (d) => fazer("guardado", "readwrite", (l) => l.put(d, "nomes")),
  apagar: () => fazer("guardado", "readwrite", (l) => l.delete("nomes")),
};
