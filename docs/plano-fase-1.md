# Plano da fase 1: base

Situação: aprovado em 30/12/2026, com as regras ajustadas. As respostas abaixo foram incorporadas.

- **Nome:** FinUP, trocável por uma variável de ambiente.
- **Servidor:** já existe, com Portainer, domínio e Caddy. O app usa o Caddy que já roda.
- **Sem internet:** precisa gravar lançamentos.
- **Pasta:** repositório próprio, separado dos apps de trabalho.

## O que fica pronto

Você entra com o Google, cadastra contas e categorias, lança gastos, receitas e transferências, vê o saldo certo, exporta tudo em CSV e tem cópia de segurança diária. O app fica publicado e instalável no celular.

A tela Hoje da prévia só fica completa na fase 2. Na fase 1 ela mostra a linha do mês, o **saldo do dia a dia** como número grande, os últimos lançamentos e o resumo. O nome "Livre no mês" só aparece quando a conta existir de verdade.

## Ajustes propostos nas regras

| # | Situação | Proposta | Fase |
|---|---|---|---|
| 1 | Gastar no cartão depois do fechamento não muda o "Livre no mês", porque a fatura vence no mês seguinte. O número pode passar folga falsa. | Manter a fórmula e mostrar embaixo "Já no cartão para abril: R$ X", como na prévia. | 3 |
| 2 | Compra parcelada: "conta na data da compra" e "conta a parcela daquele mês" se contradizem. | A primeira parcela conta no mês da compra e as outras nos meses seguintes, uma por mês. | 3 |
| 3 | Receita prevista que não chegou na data. | Aparece como atrasada e sai do "Livre no mês" até você confirmar o recebimento. | 2 |
| 4 | Entre as fases 2 e 3 ainda não há faturas, e o "Livre no mês" ficaria alto demais. | Na fase 2, a fatura é lançada à mão como conta a pagar. | 2 |
| 5 | O saldo do app pode não bater com o do banco. | "Ajustar saldo" cria um lançamento de ajuste, visível, que não é gasto nem receita. | 1 |
| 6 | Lançamento com data futura. | Fica como previsto e só mexe no saldo quando você confirma. | 1 |
| 7 | Excluir conta ou categoria que já tem lançamentos. | Arquiva: some das listas, e o histórico continua. A categoria sem nenhum lançamento, previsto ou compra no cartão pode ser excluída (01/01/2027). | 1 |
| 8 | Fatura paga em parte, com juros. | O resto passa para a próxima fatura; juros entram como gasto. Detalhar na fase 3. | 3 |

## Dados

Todo registro pertence a um usuário, e toda consulta filtra por ele.

- **usuarios**: identificador do Google, e-mail, nome.
- **contas**: nome, tipo (corrente, carteira, poupança, investimento), se é do dia a dia, saldo inicial em centavos e sua data, arquivada em.
- **categorias**: nome, cor do guia, gasto ou receita, arquivada em. Vêm algumas prontas, editáveis.
- **lancamentos**: conta, tipo (gasto, receita, transferência, ajuste), valor inteiro em centavos, data, previsto ou realizado, descrição, categoria, código da transferência, código do pedido, excluído em.

As duas pontas da transferência têm o mesmo código e são gravadas, alteradas e excluídas juntas. O código do pedido é único por usuário e impede gravação repetida. O saldo não tem campo próprio: é sempre calculado.

## Etapas

Em cada uma, os testes vêm antes do código.

1. **Dinheiro e datas.** Leitura e escrita de `R$ 1.234,56` em centavos, "hoje" no horário de Brasília, fim de mês e fevereiro.
2. **Banco.** Tabelas, mudanças de versão numeradas e cópia automática antes de cada uma.
3. **Contas, categorias e lançamentos.** Saldo, transferência, ajuste, previsto, excluir e desfazer, pedido repetido.
4. **Login com Google.** Lista de e-mails permitidos, sessão segura e proteção contra pedidos vindos de outros sites. Teste de que uma conta não vê nem muda dados de outra, em todas as rotas.
5. **Telas.** Estrutura do `DESIGN.md`, Contas, Lançamentos com busca e filtros, inclusão rápida com categoria sugerida, Hoje inicial e esconder valores. Planos e Relatórios aparecem no menu com o aviso do que virá.
6. **Exportar CSV.** Separador `;`, acentos certos no Excel e proteção para texto que o Excel leria como fórmula.
7. **Backup.** Cópia diária conferida, retenção de 30 dias e restauração testada de ponta a ponta. Sem botão para baixar o banco: ele tem os dados de todas as contas. Cada pessoa baixa só o próprio CSV.
8. **Celular e publicação.** App instalável, gravação sem internet, Docker Compose ligado ao Caddy existente, passo a passo do Portainer e README.
9. **Conferência.** Lista do `DESIGN.md` em 1280 px e 390 px, todos os testes, e demonstração com dados fictícios.

## Escolhas feitas

- **Sem internet, dá para incluir** gasto, receita e transferência. Eles ficam no aparelho como "Aguardando envio" e sobem sozinhos quando o app está aberto e a internet volta. Editar, excluir e ajustar saldo precisam de internet.
- **Se o servidor recusar um lançamento guardado,** ele continua no aparelho, com o motivo, para corrigir ou descartar.
- **Lançamento guardado só sobe na conta de quem o digitou,** mesmo que outra pessoa entre no mesmo aparelho.
- **Excluído pode ser desfeito** pelo aviso, por 6 segundos. O registro fica guardado por 30 dias antes de sumir de vez.
- **Cópias no mesmo servidor não bastam** se o servidor for perdido. O README explicará como levá-las a outro lugar.
- **O aparelho guarda o mínimo:** as telas, os nomes de contas e categorias e os lançamentos ainda não enviados. Nunca guarda saldos nem histórico.
- **Lançamento antes da data inicial da conta é recusado,** porque já está dentro do saldo inicial.
- **Só se arquiva conta com saldo zero** e sem previstos, para o saldo total nunca mudar sem explicação.

## Limites conhecidos

- Este computador não tem Docker. A montagem e a publicação precisam ser testadas no GitHub ou no servidor antes de a fase ser dada como pronta.
- O login real depende de você criar a credencial no Google. Até lá, os testes usam um login simulado, que não existe na versão publicada.
