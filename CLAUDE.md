# FinUP: combinados

App pessoal de finanças. Leia antes de mexer:
- `PROMPT-INICIAL.md`: o pedido original, com as regras do dinheiro e as fases.
- `docs/plano-fase-1.md`: as regras ajustadas e aprovadas. **Onde divergir do pedido original, vale este.**
- `docs/plano-indicadores.md`: regras e fontes da aba Indicadores.
- `docs/plano-investimentos.md`: regras e segurança dos investimentos pelo Belvo e pelo Pluggy.
- `docs/plano-historico.md`: regras do histórico de saldos mensais.
- `docs/plano-cartao.md`: regras do cartão, da receita, da transferência e dos titulares.
- `docs/plano-digital.md`: regras da digital para entrar no celular.
- `DESIGN.md`: o visual. Nada de cor, tamanho ou sombra fora dele.
- `README.md`: como rodar, testar, publicar e restaurar.

## Como trabalhar
- Fale em português simples, sem jargão.
- Uma fase por vez. No fim, mostre as telas, diga o que foi testado e espere a aprovação.
- Tela nova: antes de programar, mostre uma prévia clicável no visual do app, em 1280 px e 390 px.
- Se algo mudar o que será feito, pergunte. Se for detalhe, escolha, diga o que escolheu e siga.
- Regra de dinheiro sempre com teste automático, escrito antes do código.
- Nunca use dados financeiros reais nem peça senhas, chaves ou tokens na conversa.

## Git
- Ao começar: `git pull`. Ao terminar: salve e envie, se a pessoa pedir. O projeto é usado em mais de um computador.
- Os registros usam o e-mail privado do GitHub, nunca o da empresa. Em computador novo, antes do primeiro commit:
  `git config user.email "320259690+thiagomdc-hash@users.noreply.github.com"`

## Testes
```powershell
.venv\Scripts\python -m pytest -q -n 4
node --test testes/fila.test.mjs testes/cartoes.test.mjs
```

## Decisões que não estão no código
- Nome do app: **FinUP**, com o P maiúsculo, decidido em 31/12/2026. A variável `APP_NOME` troca o nome sem mexer no código.
- Servidor com Portainer, domínio e Caddy já existentes.
- Sem botão para baixar o banco inteiro: ele tem os dados de todas as pessoas. Cada uma baixa só o próprio CSV.

## Situação (atualize ao avançar)
Em 31/12/2026:
- **Fase 1:** programada. Testes e montagem no Docker passam no GitHub. Aprovação final pendente.
- **Publicação:** no ar em https://finup.duckdns.org. No Portainer, a stack é `financas`, na rede `ponto_default`. O Caddy é o do Órbita: o trecho do FinUP fica em `docker-compose.portainer.yml`, no projeto `mdc`.
- **Ainda não testado:** login real do Google e instalação num celular.
- **Aba Indicadores:** programada, com testes. `INDICADORES=0` desliga a busca na internet, e os testes usam isso.
- **Investimentos conectados (Belvo e Pluggy):** programados, com testes. Os dois reais foram lidos em 31/12/2026, no computador da pessoa. O Pluggy não disse o nome do banco, e o app reconheceu a repetição pelos investimentos. Falta conferir os totais com os bancos e testar no app publicado, com `INVESTIMENTOS_CHAVE`.
- **Detalhe das ações e fundos imobiliários** (quantidade, cotação, compras e preço médio): programado, com testes e dados fictícios. No ar desde 31/12/2026. Falta ver se os bancos reais enviam as compras.
- **Posição antiga no Belvo:** o app só relia a cópia do Belvo. Agora pede a posição nova ao banco, uma vez por dia. Programado, com testes e dados fictícios. No ar desde 31/12/2026. Falta conferir o BTG.
- **Moedas sem carregar:** a AwesomeAPI não respondeu ao servidor. Dólar, euro e bitcoin ganharam o Yahoo como reserva, e a tela avisa o que faltar. No ar desde 31/12/2026.
- **Ícone de atualizar** (topo de todas as telas): traz os dados e a versão nova do app. No ar desde 31/12/2026.
- **Histórico de saldos** (planilha antiga, saldo do mês, estimativa dos meses que faltam): programado em Contas, com testes e dados fictícios. No ar desde 31/12/2026. Em 01/01/2027, o saldo passou de fechamento para **abertura do mês**, decisão da pessoa. No ar, com a planilha real enviada.
- **Hoje pela abertura do mês** (bancos do histórico viram contas, e o saldo parte da abertura): programado na ramificação `feat/hoje-pela-abertura`, com testes. Aprovado em 01/01/2027. No ar desde 01/01/2027.
- **Contas e histórico numa página só** (meses no alto, contas do mês embaixo ou ao lado): programada na mesma ramificação, com testes. Aprovado em 01/01/2027. No ar desde 01/01/2027.
- **Curva do tempo** (escolhe o período em Contas, no lugar da fileira de anos): programada, com testes. Aprovada em 01/01/2027. No ar desde 01/01/2027.
- **Contas cadastradas** (nome, titular, agência, número e desde quando a conta parou ou voltou): programada na ramificação `feat/contas-cadastradas`, com testes. Aprovada em 01/01/2027. No ar desde 01/01/2027. Cada titular tem um marcador com cor e letras, modelo 1 da prévia.
- **Ícones do símbolo** (menu e topo em traço, com cor só na tela aberta): programados na mesma ramificação, com testes. Aprovados em 01/01/2027. No ar desde 01/01/2027.
- **Bancos no cadastro** (lista com ícone, duas contas no mesmo banco, apelido e N/A, com uma linha por conta): programados na ramificação `feat/bancos-no-cadastro`, com testes. Modelo "Lista" escolhido em 01/01/2027, no lugar do agrupado por banco. No ar desde 01/01/2027. A lista vem em `app/bancos.zip` e se atualiza uma vez por semana. Para refazer o arquivo: `python -m app.bancos`. Quem não é banco (BrasilPrev, Clear, seguradoras, cripto) vem com ícone em `app/outras.zip`, feito à mão com o ícone de cada app na loja da Apple. No ar desde 01/01/2027.
- **Tipos da conta e transferência** (conta corrente, poupança e investimento no mesmo cadastro, com o botão Transferir): programados na mesma ramificação, com testes. Aprovados na prévia em 01/01/2027, inclusive para as contas da planilha: a parte do banco vira conta do app na primeira transferência, e a abertura seguinte volta a valer. Depois do teste da pessoa: conta e tipo em dois campos, aporte e resgate, e conta de terceiro (só a saída, com o nome). No ar desde 01/01/2027.
- **Investimentos e rendimento** (total aplicado, aportes, resgates e rendimento por mês, e o total com todos os bancos): programados na ramificação `feat/rendimento`, com testes. Aprovados na prévia em 01/01/2027. No ar desde 01/01/2027.
- **Painel de Hoje** (executivo no computador, lista no celular, com comparação com o mês anterior): programado na mesma ramificação, com testes. Modelos escolhidos na prévia em 01/01/2027. No ar desde 01/01/2027.
- **Ajustes em Contas** (R$ 0,00 no lugar de vazio, ícones de quem não é banco e lista de titulares no visual do app): programados na ramificação `feat/zero-nas-contas`, com testes. Pedidos em 01/01/2027. No ar desde 01/01/2027.
- **Lançamento completo** (forma de pagamento, cartões, faturas, parcelas, origem da receita, finalidade da transferência, Titulares, Lançamentos em colunas, e listas e calendário no visual do app): programado na ramificação `feat/lancamento-completo`, com testes. Prévias aprovadas em 01/01/2027. No ar desde 01/01/2027. No celular, a lista e o calendário são os do aparelho.
- **Gastos previstos em Hoje** (pago e previsto colados no gráfico, com tracejado, e Total do mês na tabela): programado na mesma ramificação, com testes. Modelo "Coladas" escolhido na prévia em 01/01/2027. No ar desde 01/01/2027.
- **Datas e cores** (pago em, vence em e lançado em; 13 cores prontas ou montada, com a cor da categoria no gráfico): programadas na mesma ramificação, com testes. Prévia aprovada em 01/01/2027. No ar desde 01/01/2027. A migração 014 troca as sete cores antigas pelas parecidas da lista nova.
- **Agenda e agendado** (situação em aberto, agendado ou pago, e a agenda do mês em Lançamentos com filtro por situação): programados na mesma ramificação, com testes. Agenda escolhida na prévia para o computador e modelo "Compacta" para o celular, em 01/01/2027. No ar desde 01/01/2027. A migração 015 guarda o agendamento.
- **Projeção nos Indicadores** (dólar, Selic, IPCA e IGP-M até o fim do próximo ano, pelo boletim Focus): programada na mesma ramificação, com testes. Modelo "Colunas com futuro" escolhido na prévia em 01/01/2027. No ar desde 01/01/2027.
- **Cartão em Hoje** (valor da fatura informado, compras dentro dele, gasto contado no mês em que a fatura vence, e o gráfico com as três seguintes): programado na mesma ramificação, com testes (`testes/test_fatura.py` e `testes/test_navegador_fatura.py`). Modelo "Tudo junto" escolhido na prévia em 01/01/2027. No ar desde 01/01/2027. A migração 016 guarda o valor informado.
- **Saldos e contas em Hoje** (patrimônio dividido, evolução das aberturas e contas com ícone, com as zeradas recolhidas): programado na mesma ramificação, com testes (`testes/test_navegador_saldos.py`). Modelo "Painel" escolhido na prévia em 01/01/2027. Gastos e Resultado do mês passaram a mostrar o mês inteiro, com o previsto. No ar desde 01/01/2027.
- **Padrão de cores** (o que não é categoria nem titular usa uma família só, `--valor`): programado na mesma ramificação, com testes (`testes/test_cores.py`), em 01/01/2027. Bronze escolhido em 01/01/2027, depois de ver no app. No ar desde 01/01/2027.
- **Patrimônio em dobro** (contas que perderam a ligação com o histórico, tela Contas repetidas e excluir conta sem lançamentos): corrigido na ramificação `fix/contas-em-dobro`, com testes (`testes/test_contas_em_dobro.py` e `testes/test_navegador_em_dobro.py`), em 01/01/2027. No ar desde 01/01/2027. A migração 017 guarda a ligação.
- **Receita com conta e tipo** (corrente, poupança ou investimento; no investimento conta como aporte, a não ser juros e dividendos): programada na mesma ramificação, com testes (`testes/test_entra_em.py` e `testes/test_navegador_entra_em.py`), em 01/01/2027. No ar desde 01/01/2027.
- **Banco, conta e tipo em três campos** (gasto, receita, transferência, cartão, pagamento da fatura e filtro de Lançamentos, também sem internet): programados na mesma ramificação, com testes (`testes/test_navegador_tres_campos.py`), em 01/01/2027. Só vem escolhido o que não deixa dúvida. No ar desde 01/01/2027.
- **Nome da conta nas telas** (banco, marcador do titular e número, sem o nome escrito; sem número, só banco e marcador): pedido em 01/01/2027, programado na mesma ramificação, com testes. No ar desde 01/01/2027. O leitor de tela, as mensagens do servidor e o CSV seguem com o nome do titular.
- **Lista de contas em colunas** (ícone, banco, marcador, agência, conta, tipo e saldo; Editar, Transferir e Ajustar saldo só na conta tocada): programada na mesma ramificação, com testes (`testes/test_navegador_lista_de_contas.py`). Modelo "Colunas" escolhido na prévia em 01/01/2027. No ar desde 01/01/2027. Em coluna estreita e no celular, tipo e número ficam embaixo do banco, e a agência não aparece.
- **Contas do mês no padrão do cadastro** (ícone, banco, "Ag. X, conta Y" embaixo e marcador em coluna própria): programadas na ramificação `feat/contas-do-mes-com-icone`, com testes. Pedidas em 01/01/2027. No ar desde 01/01/2027.
- **Contas do dia a dia no padrão do cadastro** (em Hoje, igual às contas do mês): programadas na ramificação `feat/contas-de-hoje-com-icone`, com testes. Pedidas em 01/01/2027. No ar desde 02/01/2027.
- **Saldo de agora no gráfico de Contas** (linha "Agora" abaixo da abertura e a diferença tracejada na barra do mês atual): programado na mesma ramificação, com testes (`testes/test_navegador_saldo_de_agora.py`). Prévia aprovada em 01/01/2027. No ar desde 02/01/2027. Conta fora do histórico entra na soma, com aviso. Se faltar a abertura de algum banco, não compara.
- **Acesso compartilhado** (outra pessoa entra com o próprio Google e usa a mesma base): programado na mesma ramificação, com testes (`testes/test_acesso.py` e `testes/test_navegador_acesso.py`), em 01/01/2027, como na prévia aprovada. Em Ajustes > Quem usa esta base. Dois jeitos: lança e edita, ou só vê. Quem convida precisa estar em `EMAILS_PERMITIDOS`; quem é convidado, não. Um e-mail usa uma base só, e quem já tem a própria base não pode ser convidado. No ar desde 01/01/2027. A migração 018 guarda os acessos e quem lançou.
- **Assinaturas no cartão** (a cobrança entra sozinha em cada fatura, com a lista e as próximas faturas em Cartões): programadas na ramificação `feat/assinaturas-no-cartao`, com testes (`testes/test_assinaturas.py`, `testes/test_assinaturas_api.py` e `testes/test_navegador_assinaturas.py`). Prévia aprovada em 02/01/2027. No ar desde 02/01/2027. A migração 019 guarda as assinaturas.
- **Digital para entrar** (trava a mais no celular, com a digital, o rosto ou a senha do aparelho): programada na mesma ramificação das assinaturas, com testes (`testes/test_digital.py` e `testes/test_navegador_digital.py`). Prévia aprovada em 02/01/2027, só para o celular. "Entrar com o Google" saiu da tela trancada, porque pularia a trava. No ar desde 02/01/2027. Testada pela pessoa no celular em 02/01/2027. A migração 020 guarda as chaves.
- **Revisão geral** (segurança, dinheiro e telas): achados corrigidos na mesma ramificação, com testes (`testes/test_revisao.py` e `testes/test_navegador_revisao.py`), em 01/01/2027. Inclui o total aplicado, que somava o saldo antigo de um banco que saiu da planilha. No ar desde 01/01/2027. As cópias continuam só no servidor.
- **Tela de entrada** no padrão do Orbita (símbolo, nome e botão do Google com contorno): programada, com testes. No ar desde 01/01/2027.
- **Nome FinUP:** trocado no código e na stack.
- **Versão do app:** aparece no fim de Ajustes e na tela de entrada. O código e a data saem dos arquivos, sem número para trocar à mão.
- **Fase 2** (contas que se repetem, "Livre no mês" e Hoje completa): não começou. A prévia aprovada da tela Hoje é `previa/hoje.html`.
