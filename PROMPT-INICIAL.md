# Prompt inicial: controle financeiro pessoal

> Antes de colar: coloque o `DESIGN.md` e a fonte `fonts/hanken-grotesk-latin.woff2` no projeto novo e troque **[NOME]** pelo nome do app. Cole tudo o que vem abaixo da linha.

---

Quero criar o **[NOME]**, um controle financeiro pessoal em português do Brasil. Ele responde, em poucos segundos:

1. Quanto ainda posso gastar neste mês?
2. O que preciso pagar nos próximos dias?
3. Para onde foi o meu dinheiro?

O visual segue o `DESIGN.md` deste projeto. Leia-o inteiro antes de criar qualquer tela.

## Como trabalhar

- Fale comigo em português simples, sem jargão.
- Comece pelo plano da **fase 1** e por uma prévia clicável da tela Hoje, em 1280 px e em 390 px, com dados fictícios. Só programe depois que eu aprovar.
- Faça uma fase por vez. No fim de cada uma, mostre as telas, diga o que foi testado e espere a minha aprovação.
- Se algo mudar o que será feito, pergunte. Se for detalhe, escolha, diga o que escolheu e siga.
- Nunca use dados financeiros reais em testes, exemplos ou imagens.

## Tecnologia

- Servidor em Python com FastAPI e banco SQLite, num arquivo só.
- Tela em HTML, CSS e JavaScript puros, sem etapa de build. Instalável no celular (PWA).
- Login só com Google, para uma lista de e-mails permitidos. Cada conta vê apenas os próprios dados.
- Docker Compose, pronto para publicar pelo Portainer a partir do GitHub, com HTTPS pelo Caddy.
- Cópia automática do banco todo dia e antes de cada mudança de versão, com instruções testadas para restaurar.
- Segredos só em variáveis de ambiente. Nada de senha, chave ou dado pessoal no repositório.

## Regras do dinheiro

Estas regras valem mais do que a conveniência. Cada uma precisa de teste automático.

- **Valores em centavos, como número inteiro.** Nunca use número com casas decimais para dinheiro. Na tela, `R$ 1.234,56`.
- **Saldo é calculado**, a partir do saldo inicial da conta e dos lançamentos. Nunca é um número solto que pode ficar errado.
- **Transferência entre contas não é gasto nem receita.** Sai de uma e entra na outra, as duas pontas juntas ou nenhuma.
- **Compra no cartão** conta como gasto na data da compra e entra na fatura conforme o dia de fechamento. **Pagar a fatura** diminui o saldo da conta, mas não conta como gasto de novo.
- **Compra parcelada** cria todas as parcelas, uma em cada fatura. A soma é exatamente o valor da compra; os centavos que sobrarem vão na primeira. No gasto do mês, conta a parcela daquele mês.
- **Estorno** diminui o gasto da categoria original. Não é receita.
- **Conta que se repete** gera uma ocorrência por mês. Mudar o valor pergunta: só esta ou esta e as próximas? As já pagas não mudam. Vencimento no dia 31 cai no último dia dos meses mais curtos.
- **Previsto e realizado são diferentes** e aparecem diferentes. Uma conta só mexe no saldo quando é marcada como paga.
- **Excluir** oferece "Desfazer". Um pedido repetido por falha de internet não pode gravar duas vezes.

**Livre no mês**, o número principal, é:

> saldo de hoje nas contas do dia a dia + receitas previstas até o fim do mês − contas e faturas em aberto que vencem até o fim do mês, incluindo as atrasadas

Poupança e investimentos ficam de fora. Tocar no número mostra essa conta, linha por linha.

## Telas

Menu com cinco itens: **Hoje, Lançamentos, Contas, Planos, Relatórios**. O botão preto do cabeçalho é sempre **+ Lançamento**, menos em Planos, onde é **+ Plano**.

**Hoje**
- Linha de progresso do mês: dias que passaram à esquerda, "Faltam N dias" à direita.
- Coluna 1: "Livre no mês" como número grande e leve e, embaixo, quanto dá por dia até o fim do mês.
- Coluna 2: próximos vencimentos em linha do tempo, com um toque para marcar como pago. As atrasadas vêm primeiro.
- Coluna 3: resumo com entradas, gastos, faturas abertas e saldo total.

**Lançamentos**
- Lista por dia, com busca e filtros por mês, conta e categoria.
- Incluir precisa ser rápido: valor primeiro, com teclado numérico; depois descrição, categoria e conta. A data já vem com hoje, e a categoria é sugerida pelos lançamentos anteriores com a mesma descrição.

**Contas**
- Contas, carteira e cartões, com o saldo de cada um.
- No cartão: fatura atual, fechamento, vencimento, limite usado e próximas faturas.
- Contas que se repetem: nome, valor, dia e situação no mês.

**Planos**
- Objetivos com valor, prazo e quanto já foi guardado, como "Viagem: R$ 3.000 de R$ 8.000", e quanto guardar por mês para chegar lá.
- Limite de gasto por categoria, com barra. Avisa ao passar de 80% e ao estourar.

**Relatórios**
- Gasto por categoria no mês, comparado com o mês anterior e com a média dos últimos três.
- Entradas e gastos mês a mês, em barras. Tocar numa barra ou categoria abre os lançamentos dela.

## Como o design se aplica aqui

- **Amarelo** só para hoje, a tela aberta e o mês atual. Nunca para dinheiro.
- **Gasto comum é preto.** O tom avermelhado fica para o atrasado, o saldo negativo e o limite estourado; verde, para o que foi pago ou recebido. Gastar não é erro.
- Situação sempre com texto ou forma junto da cor: pago, a vencer, vence hoje, atrasado.
- Valores alinhados à direita, com `tabular-nums`. Centavos menores nos números grandes.
- Um botão para **esconder os valores** na tela, lembrado em cada aparelho.
- Celular primeiro: é onde os lançamentos acontecem.

## Fases

1. **Base:** login, contas, categorias, lançamentos, transferências, saldo, exportar tudo em CSV, backup e publicação.
2. **Vencimentos:** contas que se repetem, "Livre no mês" e a tela Hoje completa.
3. **Cartões:** faturas, parcelas, estornos e pagamento da fatura.
4. **Importar extrato:** arquivos OFX e CSV do banco. Mostra uma conferência antes de gravar, reconhece o que já foi importado ou lançado à mão e sugere categorias.
5. **Planos e relatórios.**

**Fora do escopo, a não ser que eu peça:** ligação direta com bancos, pagamentos pelo app, carteira de investimentos, imposto de renda, várias moedas e contas compartilhadas. Nunca peça nem guarde senha de banco ou número completo de cartão.

## Pronto quer dizer

- Testes das regras do dinheiro passando, incluindo virada de mês, dia 31, fevereiro, parcelas com centavos e fatura que fecha no dia da compra.
- Telas conferidas em 1280 px e em 390 px pela lista do `DESIGN.md`.
- Uma conta não consegue ver nem mudar dados de outra, com teste.
- README com instalação, publicação, backup e como restaurar.

## Para começar

Leia o `DESIGN.md` e depois:

1. Diga em poucas linhas o que entendeu e aponte qualquer regra acima que pareça errada ou incompleta.
2. Faça só as perguntas cuja resposta muda a fase 1.
3. Mostre a prévia da tela Hoje e o plano da fase 1.
