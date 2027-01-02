# Cartão, receita e transferência: regras

Aprovado nas prévias em 01/01/2027. Programado com testes em `testes/test_cartoes.py`, `test_fatura.py`, `test_receita.py` e `test_titulares.py`.

## Cartão
- O cartão tem nome, dia do vencimento, melhor dia de compra e a conta que paga a fatura. O app não pede o número.
- Compra antes do melhor dia entra no próximo vencimento. A partir dele, vai para o vencimento seguinte.
- O saldo da conta só muda quando a fatura é paga.
- A compra conta nos gastos do **mês em que a fatura vence**. No parcelado, cada parcela conta no mês da fatura dela. Fica como previsto até o pagamento sair da conta, e depois vira pago. Pagar antes ou depois não troca o mês. (Até 01/01/2027, contava no mês da compra.)
- Na lista de Lançamentos, a compra continua no dia em que foi feita, com o vencimento ao lado.
- Os centavos que sobram da divisão ficam na primeira parcela.
- Pagar a fatura não soma um gasto novo: o que era previsto vira pago. Um pagamento em parte cobre primeiro as compras mais antigas.
- A fatura em aberto aparece nos próximos compromissos de Hoje.
- "Já paguei antes de usar o app" fecha a fatura sem mexer no saldo.
- As datas são calculadas no servidor (`app/cartoes.py`) e na tela (`web/js/fatura.js`). Os dois têm de dar o mesmo resultado.
- Corrigir o valor, o nome ou as parcelas de uma compra não troca a fatura em que ela já está, mesmo que o melhor dia do cartão tenha mudado. Trocar a data ou o cartão refaz a conta.
- Desfazer "Já paguei antes" devolve só o que essa marcação cobriu. Um pagamento só volta se a fatura ainda tiver esse valor em aberto.
- A conta que paga um cartão ativo não pode ser arquivada nem virar investimento. Antes, troque a conta do cartão.

## Valor da fatura
- A pessoa pode informar o valor que o banco cobrou. As compras ficam **dentro** dele, cada uma na sua categoria. O que sobra aparece como "Cartão sem detalhe" e diminui a cada compra lançada.
- O total da fatura é o maior entre o valor informado e a soma das compras. Se as compras passam, o app avisa.
- O valor informado não pode ficar abaixo do que já foi pago. Com valor informado que cobre o pagamento, dá para corrigir ou excluir compras de fatura paga.
- Um gasto deste mês em diante, numa categoria com nome de cartão ou fatura, pode ser a fatura inteira. O app pergunta, mostra o que muda e só troca quando a pessoa confirma. O saldo e o total do mês não mudam, e dá para desfazer.
- Em Hoje, cada cartão mostra a fatura do mês (lançados e faltam) e as três seguintes no mesmo gráfico.

## Assinaturas
- Em "Como pagou", a opção Assinatura serve para o que o cartão cobra todo mês ou todo ano. Precisa de internet.
- A cobrança entra sozinha, sem confirmar, na fatura em que cairia uma compra feita naquele dia. O saldo só muda quando a fatura é paga.
- O app mostra as cobranças até três faturas depois do mês atual, e completa sozinho quando o mês vira.
- Cobrança no dia 29, 30 ou 31: nos meses mais curtos, vale o último dia.
- "Até quando" é o mês da última cobrança. Vazio: sem data para acabar.
- O valor novo vale para a cobrança escolhida e as próximas, ou só para ela. O nome e a categoria valem para todas.
- Cobrança em fatura paga não muda.
- Encerrar tira a cobrança escolhida e as próximas. O que já foi cobrado fica. Dá para desfazer.
- Se o vencimento ou o melhor dia do cartão mudar, as cobranças que ainda vão acontecer seguem os dias novos.
- Cartão com assinatura não pode ser arquivado antes de encerrá-la. Para trocar de cartão: encerrar e incluir de novo.

## Datas do lançamento
- São três: **pago em** (ou recebido em), **vence em** e **lançado em**. A que conta no saldo e no mês é a do pagamento.
- Uma conta de dezembro paga em janeiro entra nos gastos de janeiro. Enquanto não é paga, fica prevista para o vencimento.
- Marcar como pago pergunta o dia e sugere hoje, ou o dia agendado. O pagamento não pode ter data futura. O vencimento fica guardado.
- "Lançado em" é preenchido pelo app e não muda ao editar. Sem internet, vale o dia do aparelho. O que é anterior a esta versão aparece como "Não registrado".
- No cartão, a pessoa informa o dia da compra, e o vencimento sai do cartão.

## Em aberto, agendado e pago
- Todo gasto que sai da conta tem uma situação: **em aberto**, **agendado** ou **pago**. Transferência pode ser agendada. Receita, não.
- Agendado é o pagamento já marcado no banco, com o dia em que vai sair. O vencimento é opcional, e o app avisa se o agendamento ficar depois dele. O dia agendado não pode ser passado.
- O saldo só muda quando o pagamento é confirmado. Passado o dia agendado, o app pergunta se saiu. Nunca confirma sozinho.
- Atrasado não é uma escolha: aparece sozinho quando o dia passa sem pagamento nem agendamento.
- Tocar no que falta pagar abre a situação. Tocar no que já foi pago abre a edição. Dá para desfazer.

## Agenda em Lançamentos
- O mês é o do dinheiro, e o dia é o do vencimento. Se o vencimento cai em outro mês, vale o dia do pagamento.
- O mês atual traz também o que ficou atrasado dos meses anteriores.
- As somas contam gastos e faturas. Receitas, transferências e compras no cartão aparecem só na lista, para nada contar duas vezes.
- O saldo após aparece só no que ainda vai acontecer, até o fim do mês seguinte, e some quando há filtro de conta.

## Receita
- No lugar de "categoria", a pergunta é "De onde veio". As origens são as categorias de receita, e dá para mudá-las em Ajustes.
- "Entra em" são dois campos: a conta e o tipo dela (corrente, poupança ou investimento). Um tipo que a conta ainda não tinha nasce com o dinheiro, e isso precisa de internet.
- Reembolso diminui os gastos da categoria devolvida. Não conta como receita.

## Transferência
- Não tem categoria. A finalidade sai das contas escolhidas: aporte, resgate, dinheiro guardado, conta de terceiro ou troca entre contas.

## Titulares
- A lista junta quem foi incluído e quem já é titular de alguma conta. A pessoa pode não ter conta.
- Mudar o nome leva as contas e o marcador. Usar um nome que já existe junta as duas pessoas.

## Fora desta versão
Estorno, pagamento de parte da fatura, limite do cartão e leitura do cartão pelo banco.

## Escolher uma conta

Toda escolha de conta tem três campos: banco, conta (o apelido e de quem é) e tipo de conta. Quando o banco só tem uma conta, ou a conta só tem um tipo, o campo já vem preenchido. Fatura de cartão não sai de investimento, por isso esse tipo não aparece ali. Dinheiro em espécie só tem o primeiro campo.

No filtro de Lançamentos, cada campo também funciona sozinho: só o banco, ou só o tipo. Os cartões ficam na lista de bancos.
