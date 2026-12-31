# Fase 1: plano técnico

**Objetivo:** contas, categorias, lançamentos e transferências com saldo certo, login Google, gravação sem internet, CSV, backup e publicação.
**Especificação:** `PROMPT-INICIAL.md`, `DESIGN.md` e `docs/plano-fase-1.md`.
**Base:** Python 3.13, FastAPI, SQLite (tabelas STRICT, WAL), HTML/CSS/JS sem build. Testes: pytest, `node --test` e Playwright com o Chrome instalado.

## Restrições
- Dinheiro é `int` em centavos em todo o caminho; a API recusa número quebrado.
- Toda rota de dados recebe o usuário da sessão; o banco reforça com chave estrangeira `(usuario_id, id)`.
- Segredos só em variáveis de ambiente. Respostas da API com `no-store`. CSP sem código nem estilo embutido.
- Nenhuma cor, tamanho ou sombra fora do `DESIGN.md`.

## Arquivos
| Arquivo | Responsabilidade |
|---|---|
| `app/dinheiro.py` | `ler(texto) -> int`, `formatar(centavos) -> str` |
| `app/datas.py` | `hoje() -> date` em Brasília, `limites_do_mes("AAAA-MM") -> (date, date)` |
| `app/banco.py`, `app/migracoes/*.sql` | `conectar(caminho)`, `gravar(con)` (transação), `migrar(caminho, pasta_backup)` |
| `app/regras.py` | contas, categorias, lançamentos, saldo e resumo; `Recusa(mensagem, status)` |
| `app/login.py` | Google com PKCE, `state` e `nonce`; sessões |
| `app/exportar.py` | `gerar_zip(con, usuario_id) -> bytes` |
| `app/backup.py` | `criar`, `conferir`, `limpar`, `restaurar`; também por linha de comando |
| `app/main.py`, `app/config.py` | rotas, proteções, configuração |
| `web/` | telas, fila do modo sem internet (`fila.js`), service worker |

## Tarefas (teste antes do código em cada uma)
- [ ] 1. Dinheiro, datas e banco com migração
- [ ] 2. Regras de contas, categorias, lançamentos e saldo
- [ ] 3. Login, sessão, rotas e isolamento entre contas
- [ ] 4. CSV e backup com restauração
- [ ] 5. Telas e fila sem internet
- [ ] 6. Docker, Caddy, GitHub Actions e README
- [ ] 7. Conferência em 1280 px e 390 px

## Onde é mais provável errar (cada item tem teste)
1. A resposta se perde depois de gravar: o reenvio com o mesmo código devolve o original, inclusive se já foi excluído.
2. Previsto digitado sem internet que só sobe depois da data: continua previsto.
3. Outra pessoa entra no mesmo aparelho com lançamentos na fila: nada sobe na conta errada.
4. Transferência com uma ponta em conta de outro usuário ou arquivada: nada é gravado.
5. E-mail retirado da lista permitida: a sessão aberta para de valer.
