// Guarda só as telas. Dados financeiros nunca passam por aqui.
const CAIXA = "telas-__VERSAO__";
const ARQUIVOS = __ARQUIVOS__;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CAIXA).then((c) => c.addAll(ARQUIVOS.map((a) => new Request(a, { cache: "reload" })))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((n) => Promise.all(n.filter((x) => x !== CAIXA).map((x) => caches.delete(x)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || /^\/(api|entrar|saude)(\/|$)/.test(url.pathname)) return;
  const caminho = e.request.mode === "navigate" ? "/" : url.pathname;
  e.respondWith(caches.open(CAIXA).then((c) => c.match(caminho)).then((r) => r || fetch(e.request)));
});
