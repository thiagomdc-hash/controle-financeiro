# Histórico de saldos

Situação: simulação aprovada e publicada em 31/12/2026. Em 01/01/2027, o saldo passou de fechamento para abertura do mês.

**Para quê:** ver quanto havia em cada banco na abertura de cada mês, com os anos anteriores ao app.

## Regras
- **O saldo é sempre o da abertura do mês:** no começo do dia 1º, igual ao do fim do mês anterior. Vale para a planilha e para o que se digita. O que foi gravado antes como fechamento andou um mês (fim de dezembro virou abertura de janeiro), sem mudar valores.
- Um saldo por pessoa, banco, parte e mês. As partes são **conta corrente** e **investimentos**; a soma das duas é o patrimônio. Sempre em centavos.
- **É separado das contas do app.** Não entra no saldo nem no patrimônio da tela Contas, e não cria lançamentos.
- **Campo vazio é "sem registro", não zero.** Ele não entra na soma, e a tela avisa quando falta um banco. Nas listas e na tabela, ele aparece como 0,00 (pedido de 01/01/2027); só o campo de digitar fica vazio.
- **Planilha:** colunas Data, Banco, Conta corrente e Investimentos, com uma linha por banco em cada mês. A data diz o mês, seja qual for o dia.
- Antes de gravar, a pessoa confere os totais e vê o que ficou de fora. Linha repetida não soma duas vezes.
- O mesmo banco escrito com outro acento ou maiúscula é um só, com o nome mais usado. Sigla de até três letras fica em maiúsculas.
- Banco com "prev" no nome é tratado como investimento. Dá para desmarcar na conferência.
- **Enviar de novo** troca o que veio da planilha anterior. O que foi digitado continua.
- **Saldo do mês:** a pessoa digita o saldo de cada banco na abertura do mês, um mês de cada vez, sem pular.
- **Mês que a planilha pulou** é estimado, banco por banco, em linha reta entre o mês anterior e o seguinte. Aparece como "Estimado", é refeito a cada mudança e dá lugar ao valor digitado. Sem as duas pontas, não há estimativa. Falta de um só banco num mês que existe não é estimada.
- Apagar tira tudo, inclusive o digitado, e pede confirmação.
- O CSV de Ajustes leva o arquivo `saldos-mensais.csv`.

## Telas
Em Contas, no link **Histórico de saldos**.
- **Computador:** gráfico à esquerda; à direita, colunas de conta corrente, investimentos e total. O mês abre e mostra os bancos.
- As telas abrem nos últimos 12 meses, para o começo do ano não ficar com um mês só.
- **Período pela curva do tempo**, escolha da pessoa em 01/01/2027, no lugar da fileira de anos, que não caberia com muitos anos. A linha segue o saldo do que está no gráfico (aba e conta). As setas andam o tamanho do período, as pontas aumentam ou diminuem, com no mínimo 3 meses, e tocar fora leva o período até ali. Mais de 24 meses: uma coluna por ano, com o último saldo dele. Mês sem registro interrompe a linha. Até 12 meses de histórico, a curva não aparece.
- **Celular (até 560 px):** uma coluna por mês no alto e os bancos logo embaixo.

## Limites
- Da planilha, o app lê até 50 colunas. Data antes de 2000 ou depois do próximo mês fica de fora, com aviso da linha.
Arquivo `.xlsx` de até 5 MB e 20 mil linhas. Ele é lido na memória e não fica guardado.

## Caminhos considerados
- **Tabela própria (escolhido):** o histórico tem bancos e meses anteriores às contas do app.
- **Lançamentos de ajuste em cada conta:** encheria a lista de lançamentos e mudaria os resumos.

## Fora desta versão
Preencher o mês sozinho com o saldo do Belvo ou do Pluggy.

## O histórico em Hoje e Contas
Programado em 01/01/2027, para a pessoa testar antes de publicar.
- A pessoa escolhe quais contas correntes do histórico entram em Hoje. Cada banco vira uma conta nova ou se junta a uma que já existe, nunca sem ela escolher. Investimentos não entram.
- **Saldo da conta ligada:** a última abertura informada que já chegou, mais os lançamentos realizados do dia 1º daquele mês em diante. Estimativa não serve. Sem abertura nova, a conta segue pelos lançamentos.
- Abertura anterior ao começo da conta no app não conta: vale o saldo inicial.
- Quando a abertura não bate com os lançamentos do mês anterior, Hoje mostra a diferença. Nada é lançado sozinho.
- Desmarcar um banco só o tira de Hoje: a conta fica em Guardado, com os lançamentos.
- Apagar o histórico não muda o saldo das contas: a diferença passa para o saldo inicial.
- **Contas e histórico ficam numa página só**, escolha da pessoa em 01/01/2027: os meses no alto e, ao tocar num mês, o saldo de cada conta na abertura dele. Tocar numa conta mostra só ela no gráfico. Sem histórico, Contas é só a lista.
- A lista mostra a abertura do mês. Quando o saldo da conta já mudou com os lançamentos, aparece também o de agora. Conta que não está no histórico fica em Outras contas, com o saldo de agora.
- Mês a mês mostra cada mês numa linha, só no computador.
- Banco do histórico que não é conta do app, como uma corretora, também tem nome, agência e número. Isso não cria conta nem muda soma. Se depois ele virar conta, os dados vão junto.
- Hoje também mostra o patrimônio da última abertura, com conta corrente e investimentos.
- Cada conta pode ter outro nome, sem perder a ligação com o banco do histórico, e agência e número, opcionais. Os dois somem quando a pessoa esconde os valores.

## Contas cadastradas (01/01/2027)
- A lista junta os bancos do histórico e as contas do app que não estão nele, como a carteira.
- Cada conta tem nome, titular, agência, número e situação. Em "Banco | Pessoa", a pessoa é a sugestão de titular.
- Dois nomes iguais são recusados, mesmo com titulares diferentes: o app usa o nome para escolher a conta.
- A conta começa ativa. Cada data troca a situação: parou, voltou, parou de novo. As datas vêm em ordem, depois do começo da conta e até hoje.
- Banco da planilha marcado como inativo continua no total, com o último saldo. Ele só deixa de aparecer para transferir.
- Marcar como inativa não muda nenhum valor nem apaga o passado. O app só deixa de pedir o saldo nos meses em que ela já estava inativa no dia 1º.
- Sem saldo há 3 meses ou mais, o app pergunta se a conta parou. "Continua ativa" encerra a pergunta até ela ter saldo de novo e parar outra vez.
- Cada titular tem um marcador, com uma das 8 cores e até 2 letras. Ele é da pessoa: mudar numa conta muda em todas as dela. Sem escolha, o app sugere as iniciais e a primeira cor livre.

## Tipos da conta e transferência (01/01/2027)
- Um cadastro pode ter conta corrente, poupança e investimento, cada um com o próprio saldo. Ficha, marcador e situação valem para todos. Dinheiro em espécie fica sozinho.
- Conta corrente e dinheiro em espécie novos entram em Hoje; poupança e investimento contam como guardado. Dá para mudar em Detalhes.
- Transferir não muda o total nem conta como gasto ou receita.
- Banco que só existe na planilha vira conta do app quando a pessoa transfere ou muda os tipos. Ele parte da última abertura e não entra em Hoje sozinho, a não ser o tipo que a pessoa acabou de marcar.
- A transferência não muda a abertura informada. Quando a abertura seguinte chega, ela volta a valer nos dois lados.
- Tipo com saldo não pode ser tirado. Arquivar e reativar levam a conta inteira.
- Poupança não está na planilha: o saldo dela parte só do que a pessoa informou.
- Toda transferência diz o tipo dos dois lados, também em Incluir lançamento. Com mais de um destino possível, o app não escolhe sozinho. Sem internet, só aparecem as contas que o aparelho conhece.
- Para conta corrente, o dinheiro continua no saldo do dia a dia: se a conta estava fora de Hoje, ela entra. Quem ainda não escolheu nada para Hoje continua com o convite.
- De outro tipo para investimento é **aporte**; o contrário é **resgate**; entre investimentos, nenhum dos dois. O app deduz pelo tipo das contas. Isso vai servir para calcular o rendimento, ainda não programado.
- Nas janelas de transferência, conta e tipo são dois campos. O tipo só vem escolhido quando a conta tem um só.
- **Conta de terceiro:** só existe a saída. É gravada como gasto, com categoria opcional e o nome de quem recebeu (`lancamentos.terceiro`, migração 012). Sai do patrimônio e entra nos gastos do mês. Ao corrigir entre conta própria e de terceiro, sai o lançamento antigo e entra um novo.

## Contas repetidas (01/01/2027)
- Apagar o histórico solta as contas do app, que ficam com o saldo de agora. Quando a planilha volta, cada uma se religa ao banco de antes (`contas.banco_antes`, migração 017). Antes ela ficava solta, e o mesmo dinheiro contava duas vezes.
- O nome, o titular e os dados cadastrados no app valem sempre, no lugar do nome da planilha. Nenhuma carga muda, nem depois de apagar o histórico.
- Conta solta e banco do histórico que parecem ser o mesmo viram um aviso em Hoje e a tela `#repetidas`. O app sugere pelo banco, pelo titular e, sem isso, pelo saldo igual. Com mais de uma candidata, não sugere. Nada se junta sem a pessoa salvar.
- Ao juntar, a conta parte da abertura e os lançamentos continuam. "É outra conta" encerra a pergunta.
- Conta sem lançamentos pode ser excluída, com todos os tipos. Com lançamentos, só arquivada. O histórico do banco continua guardado.

## Investimentos e rendimento (01/01/2027)
Tela em Contas > Rendimento (`#rendimento`), cálculo em `app/rendimento.py`. Aprovada na prévia em 01/01/2027.
- **Total aplicado** = saldo no dia 1º + aportes - resgates. **Rendimento** = saldo no dia 1º do mês seguinte - total aplicado.
- As datas pesam só na porcentagem: cada movimento vale pelos dias do mês em que ficou aplicado, contando o próprio dia. A porcentagem é o rendimento sobre essa média.
- Entre investimentos, muda cada um e não o total. Envio a terceiro saindo de um investimento conta como resgate. Receita que entra direto num investimento é aporte, a não ser juros, dividendos, proventos e rendimentos (pelo nome da origem) ou sem origem: esses, gasto e ajuste na própria conta fazem parte do rendimento.
- **Conta que começou depois do saldo da planilha** parte do próprio saldo inicial, aqui e em Hoje. O valor antigo de um banco que saiu da planilha não volta para a soma (erro corrigido em 01/01/2027).
- Só há rendimento com os dois saldos informados. Estimativa não vale. Com parte dos saldos, o app apura só quem já tem.
- Começa no último mês da planilha, que não guarda aportes, ou no primeiro aporte lançado, o que vier antes.
- O saldo informado ali é a mesma abertura do mês de Contas. Conta de investimento feita no app passa a ter abertura por mês.
- **Saldo de todas as contas** soma também os bancos da planilha que ainda não são conta do app. Num mês digitado pela metade, cada parte vale pela última abertura informada.

## O painel de Hoje (01/01/2027)
- Uma tela só: painel executivo no computador e lista no celular. Modelos escolhidos na prévia.
- **Saldo do dia a dia:** o de sempre. O previsto para o fim do mês soma os previstos das contas do dia a dia, também os atrasados.
- **Gastos e Resultado do mês:** o destaque é o mês inteiro, com o previsto. Embaixo, o que já aconteceu. A variação compara só o que já aconteceu.
- **Resultado do mês:** entradas menos gastos. Transferência, aporte e resgate não entram.
- **Gastos por categoria:** as oito maiores, cada uma na cor dela. Se houver mais, as menores viram Outras. A porcentagem do círculo é a parte do que entrou no mês.
- **Gastos previstos:** os que vencem até o fim do mês e ainda não foram pagos, também os atrasados. Cada categoria mostra o pago e, colado nele, o previsto com tracejado. O atrasado de outro mês também entra, porque conta no mês em que for pago.
- **Com previsão:** a porcentagem do círculo passa a ser sobre o que entra no mês, com as receitas previstas. A fatura não entra na previsão, porque as compras dela já contaram.
- **Sem nada previsto no mês,** a tabela mostra a parte de cada categoria e o mês anterior. Com previsto, mostra Pago, Previsto e Total do mês.
- **Comparação:** contra o mês anterior até o mesmo dia. No último dia do mês, contra o mês inteiro. Só aparece quando o primeiro lançamento da pessoa é, no máximo, do dia 7 do mês anterior.
- **Variação do patrimônio:** de uma abertura do histórico à outra. Sem ela quando falta banco ou há estimativa.
- **Próximos compromissos:** os seis primeiros previstos, com o saldo do dia a dia depois de cada um.
- No fim, recolhidos: Saldos e contas, e Últimos lançamentos.
- **Saldos e contas** (modelo "Painel", 01/01/2027): o patrimônio dividido em dia a dia, aplicado, conectados e outras contas, que sempre somam o total; a evolução das últimas aberturas até agora; e as contas do dia a dia, da maior para a menor. As zeradas ficam recolhidas.
- **Desde a abertura:** o saldo de todas as contas menos a abertura do mês. A conta fora do histórico entra com o que tinha no dia 1º. Só aparece com a abertura de todos os bancos.
- **No mês, por conta:** sem cor de bom ou ruim, porque transferir entre contas também muda o saldo. A conta que começou no mês diz "Incluída em".
