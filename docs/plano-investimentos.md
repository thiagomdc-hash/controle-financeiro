# Investimentos conectados: Belvo e Pluggy

Situação: busca diária e telas aprovadas em 31/12/2026. A prévia das conexões é `previa/conexoes.html`; a de `previa/belvo.html` foi a primeira. Só investimentos: lançamentos do banco ficam para a fase 4, e cartões para a fase 3.

**Para quê:** ver quanto há em cada investimento sem digitar, escolhendo o que entra no app.

## Regras
- **Tudo começa desmarcado.** A pessoa marca cada tipo de investimento de cada instituição. Do que não foi marcado, o app guarda só o nome da instituição e o tipo, para poder oferecer a opção. Nunca o valor.
- **Uma busca por dia,** a partir das 6h de Brasília, só para quem marcou algo. Se falhar, tenta de novo a cada hora. Há também "Buscar agora".
- **Nada entra sem conferir.** A busca prepara os valores; a pessoa confirma e pode desfazer logo depois.
- **Não soma no saldo.** Aparece em Contas, separado do saldo: investimento não é dinheiro livre para gastar.
- **Patrimônio total,** em Contas e em Hoje: saldo de todas as contas, mais investimentos gravados, menos as contas feitas à mão que já aparecem nos conectados. Só aparece quando há investimento gravado.
- **Sem contar em dobro.** Para cada conta do tipo Investimento feita à mão, o app pergunta se ela já aparece nos investimentos conectados. Sem resposta ou com "sim", ela fica fora do patrimônio; com "não", soma. Sem nenhum investimento gravado, toda conta manual vale.
- **Valor bruto,** antes de imposto. Sem ele, vale o líquido e, depois, quantidade vezes preço. Sem nenhum, aparece "sem valor informado" e fica fora do total.
- Posição encerrada (valor e quantidade zero) e moeda diferente de real não entram.
- **O Belvo guarda uma cópia e só busca no banco quando o app pede.** Antes de ler, o app pede a posição nova de cada banco escolhido, no máximo uma vez por dia: o limite é de 30 pedidos por mês, e cada um pode levar minutos. Sem resposta do banco, vale a cópia.
- **De que dia é o valor.** Se a posição que veio do Belvo tiver mais de 5 dias, o app mostra a data em Contas e avisa em Conferir.
- **Busca incompleta não vale.** Se uma página falhar, nada muda. As compras são a exceção: veja abaixo.
- Banco com conexão vencida ou com falha no serviço não zera o investimento: fica o último valor e aparece um aviso. Banco ainda atualizando no Pluggy é tentado de novo em uma hora.
- Um serviço fora do ar não atrapalha o outro.
- Banco conectado de novo, com outro código e o mesmo nome, herda as escolhas e o valor, para não aparecer duas vezes.
- Desmarcar um tipo tira o valor dele do app. Desconectar apaga a autorização e mantém o que já foi gravado.

## Quantidade, cotação e compras
Só para "Ações e fundos imobiliários". A prévia aprovada é `previa/detalhe-investimento.html`.

- **Do Belvo:** quantidade, cotação com a data dela e, quando vier, o preço de compra. O acesso usado pelo app não oferece a lista de compras.
- **Do Pluggy:** quantidade, cotação com a data dela e as compras e vendas. O app só pede as compras do que foi marcado.
- **Conferência:** só mudança de dinheiro (nome, valor ou vencimento) pede conferência. Cotação, quantidade e compras se atualizam junto, sem perguntar.
- **Preço médio:** custo das compras dividido pela quantidade. Venda reduz a quantidade e não muda o preço médio; vender tudo recomeça a conta. No mesmo dia, a compra vem antes da venda. Não inclui taxas nem desdobramentos, então não serve para o imposto de renda.
- **Só aparece com o histórico completo:** as compras menos as vendas têm de bater com a quantidade atual, sem vender mais do que havia. Se não bater, o app avisa.
- **O preço de cada compra sai do total pago** dividido pela quantidade, porque o preço informado pode ser o de um lote.
- **Se as compras falharem,** o valor entra do mesmo jeito, ficam as compras da busca anterior e o app tenta de novo na próxima.

## O mesmo banco nos dois
- O app compara os nomes sem acento e sem palavras comuns, como "banco" e "pessoa física". Se parecerem iguais, pergunta de onde trazer. Até a resposta, nada novo desse banco pode ser marcado nem gravado.
- O Pluggy pode não dizer o nome do banco: ele vem como "MeuPluggy". Por isso, o app compara também os investimentos já marcados: valor com até 5% de diferença e o mesmo vencimento ou nome. Um só em comum basta apenas quando é pelo menos metade da lista menor.
- Cada banco vem de um serviço só. Ao responder, o outro lado sai do app na hora, e as escolhas passam para o que ficou. O valor novo passa pela conferência.
- "São diferentes" libera os dois. Se o app não perceber a repetição, a pessoa indica em "Indicar um banco repetido".
- O valor gravado de um serviço desconectado continua contando nessa regra.

## Segurança
- A pessoa entra no site do Belvo. O app nunca vê senha do Belvo nem do banco.
- Do Belvo, o servidor guarda só a autorização de renovar. Do Pluggy, os códigos que a pessoa colou: Client ID, Client Secret e o código de cada banco. O secreto nunca volta para a tela.
- Tudo isso fica cifrado com `INVESTIMENTOS_CHAVE`, que fica no Portainer e não no banco nem nas cópias. As chaves de acesso, de 10 minutos no Belvo e 2 horas no Pluggy, nunca são gravadas.
- O app só lê conexões, investimentos e as compras e vendas deles. Nada de lançamentos da conta ou documentos.
- Nenhum valor, nome de produto ou autorização vai para o registro do servidor.
- O filtro vale para o FinUP. O Belvo e o Pluggy continuam com tudo o que foi autorizado no banco.
- Desconectar apaga a autorização no FinUP. A permissão no site do Belvo ou do Pluggy a pessoa retira por lá, e a tela diz isso.
- A busca diária ignora quem saiu da lista `EMAILS_PERMITIDOS`.

## Como conecta
**Belvo:** identifica programas por uma ficha pública. O próprio app publica a dele em `/entrar/belvo/cliente.json`, por isso precisa estar no ar com HTTPS e acessível pela internet.

**Pluggy:** não tem login para outros apps. A pessoa cria o acesso pessoal em passport.pluggy.ai, gratuito para os próprios dados, e cola os códigos. O app testa antes de guardar. O código secreto vale 180 dias; o app conta do dia em que foi colado e avisa 20 dias antes.

Com o login simulado, a conexão usa dados fictícios e não sai do computador.

## Caminhos considerados
- **Guardar a autorização para buscar sozinho (escolhido pela pessoa):** exige a chave no servidor.
- **Entrar no Belvo a cada busca:** nada fica guardado, mas não atualiza sozinho.
- **Planilha da B3:** não depende do Belvo, mas é manual. Continua possível no futuro.
