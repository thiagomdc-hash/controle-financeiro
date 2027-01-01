# Histórico de saldos

Situação: simulação aprovada e publicada em 31/12/2026. Em 01/01/2027, o saldo passou de fechamento para abertura do mês.

**Para quê:** ver quanto havia em cada banco na abertura de cada mês, com os anos anteriores ao app.

## Regras
- **O saldo é sempre o da abertura do mês:** no começo do dia 1º, igual ao do fim do mês anterior. Vale para a planilha e para o que se digita. O que foi gravado antes como fechamento andou um mês (fim de dezembro virou abertura de janeiro), sem mudar valores.
- Um saldo por pessoa, banco, parte e mês. As partes são **conta corrente** e **investimentos**; a soma das duas é o patrimônio. Sempre em centavos.
- **É separado das contas do app.** Não entra no saldo nem no patrimônio da tela Contas, e não cria lançamentos.
- **Campo vazio é "sem registro", não zero.** Ele não entra na soma, e a tela avisa quando falta um banco.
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
- **Celular (até 560 px):** uma coluna por mês no alto e os bancos logo embaixo.

## Limites
Arquivo `.xlsx` de até 5 MB e 20 mil linhas. Ele é lido na memória e não fica guardado.

## Caminhos considerados
- **Tabela própria (escolhido):** o histórico tem bancos e meses anteriores às contas do app.
- **Lançamentos de ajuste em cada conta:** encheria a lista de lançamentos e mudaria os resumos.

## Fora desta versão
Preencher o mês sozinho com o saldo do Belvo ou do Pluggy.
