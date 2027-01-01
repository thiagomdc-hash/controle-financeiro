# Aba Indicadores

Situação: prévia (`previa/indicadores.html`) e regras aprovadas em 30/12/2026.

**Para quê:** ver num só lugar os números do mercado e da economia, e saber de quando é cada um.

## Regras
- **Aba própria**, a sexta do menu. Onze indicadores em três colunas: câmbio e mercado, juros, inflação.
- **Hora sempre visível.** Dólar, euro, Ibovespa e bitcoin mostram o dia e a hora da cotação. Os outros mostram a data ou o mês a que se referem. No pé de cada coluna fica a hora da última busca, e a janela do indicador mostra as duas coisas.
- A hora da cotação é a que a fonte informa, no horário de Brasília. Nunca é a hora em que a tela abriu.
- **A cada 15 minutos:** dólar, euro, Ibovespa e bitcoin. **Uma vez por dia:** o resto e o histórico dos gráficos.
- **Se a fonte falhar,** fica o último valor, com a hora dele e um aviso na tela. O app tenta de novo em 15 minutos. O que nunca chegou é citado num aviso, em vez de sumir.
- Quem busca é o servidor. Nenhum dado das pessoas vai para as fontes. Não há chave nem cadastro.
- Subir ou cair não tem cor: só ▲ e ▼.

## Projeção
Aprovada na prévia em 01/01/2027, modelo "Colunas com futuro".
- **Só quatro têm projeção:** dólar, Selic, IPCA e IGP-M, do boletim Focus. Os outros não têm fonte pública confiável e mostram só o valor atual.
- Vale a mediana da pesquisa mais recente. A tela mostra o fim deste ano e o do próximo, a data da pesquisa e o aviso de que não é garantia. Ano que já tem número real sai da projeção.
- A janela mostra também a menor e a maior previsão dos analistas.
- O passado fica em linha cheia e a projeção em tracejado, na mesma escala de tempo.
- O dólar vai mês a mês, a Selic por reunião e a inflação por ano. Sem o detalhe do mês ou da reunião, a linha vai direto ao fim de cada ano.
- O Focus numera as reuniões sem dizer a data. O dia usado no desenho é aproximado, e a tela diz "5ª reunião de 2027", nunca o dia.
- A antiga linha "Previsão do IPCA" saiu, porque a projeção está no próprio IPCA.

## Fontes
| Indicador | Fonte |
|---|---|
| Dólar e euro, em reais; bitcoin, em dólares | AwesomeAPI. A reserva é o Yahoo Finance, sem a variação de 24 horas do bitcoin |
| Ibovespa | B3. O histórico vem do Yahoo Finance, que também é a reserva do valor |
| Selic, CDI, poupança, IPCA, IGP-M, INPC | Banco Central, séries 432, 4389, 195, 433, 189 e 188 |
| Projeções do dólar, da Selic, do IPCA e do IGP-M | Banco Central, boletim Focus: previsões por ano, por mês (dólar) e por reunião (Selic) |

- IPCA, IGP-M e INPC em 12 meses são calculados pela variação de cada mês.
- Juro real é a Selic descontada do IPCA de 12 meses: `(1 + Selic) / (1 + IPCA) - 1`.

## Caminhos considerados
- **Guardar num arquivo na pasta de dados (escolhido):** são dados públicos, que podem ser buscados de novo. Não muda o banco nem pesa nas cópias de segurança.
- **Tabela no banco:** exigiria mudar a versão do banco sem ganho.
- **Buscar direto do navegador:** cada aparelho consultaria as fontes, e o app teria que abrir a proteção que hoje só permite falar com o próprio servidor.

## Fora desta versão
Escolher indicadores, avisos de preço e cotação em tempo real.
