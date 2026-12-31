# Controle financeiro

App pessoal de finanças: contas, lançamentos e transferências, com saldo sempre calculado. Funciona no computador e no celular, e aceita lançamentos sem internet.

Regras e fases em [docs/plano-fase-1.md](docs/plano-fase-1.md). Visual em [DESIGN.md](DESIGN.md).

## Rodar neste computador

Precisa do Python 3.13. No PowerShell, dentro da pasta do projeto:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
$env:APP_URL="http://localhost:8000"; $env:LOGIN_SIMULADO="1"; $env:EMAILS_PERMITIDOS="teste@exemplo.com"
.venv\Scripts\python -m uvicorn app.main:app --factory --host localhost --port 8000
```

Abra http://localhost:8000. Para ver o app já com dados fictícios: `.venv\Scripts\python -X utf8 demonstracao.py`.

O login simulado entra sem Google e só funciona em `localhost`: com outro endereço, o app se recusa a ligar.

## Testes

```powershell
.venv\Scripts\python -m pytest -q -n 4
node --test testes/fila.test.mjs
```

Os testes de tela usam o Chrome instalado. Para pular: `-m "not navegador"`.

## Publicar

### 1. Credencial do Google
1. Em https://console.cloud.google.com, crie um projeto e configure a tela de consentimento como **Externo**.
2. Em Credenciais, crie um **ID do cliente OAuth** do tipo **Aplicativo da Web**.
3. Em "URIs de redirecionamento autorizados", inclua `https://SEU-ENDERECO/entrar/retorno`.
4. Guarde o ID e a chave secreta. Eles vão só no Portainer.
5. Publique o app no Google ou inclua os seus e-mails como usuários de teste.

### 2. Portainer
1. Em **Stacks > Add stack > Repository**, informe o repositório do GitHub. O arquivo é `docker-compose.yml` e a referência, `refs/heads/main`. Como o repositório é privado, ligue a autenticação com o seu usuário e um token do GitHub (**Settings > Developer settings > Fine-grained tokens**), com acesso só a este repositório e permissão **Contents: Read-only**. O token vence: sem um novo, o app segue no ar, mas não atualiza.
2. Preencha as variáveis de [.env.exemplo](.env.exemplo). `REDE_CADDY` é o nome da rede em que o seu Caddy está (veja em **Networks**).
3. Clique em **Deploy the stack**.

### 3. Caddy
Acrescente ao seu Caddyfile e recarregue o Caddy. O HTTPS é automático.

```
financas.exemplo.com {
	encode
	reverse_proxy financas:8000
}
```

### Atualizar
Na stack, use **Pull and redeploy**. Se a versão nova mudar o banco, o app faz uma cópia antes.

## Backup

Uma cópia por dia, guardada por 30 dias, em `/dados/copias`. Cada cópia é conferida ao ser criada. Outra é feita antes de cada mudança de versão do banco. A data da última aparece em **Ajustes**.

**As cópias ficam no mesmo servidor.** Se ele for perdido, elas vão junto. Leve-as de tempos em tempos para outro lugar. No servidor:

```bash
docker cp financas:/dados/copias ./copias-financas
```

As cópias têm os dados de todas as pessoas que usam o app: guarde em lugar seguro.

### Restaurar
No Portainer, abra o container `financas` > **Console** e rode:

```bash
python -m app.backup listar
python -m app.backup restaurar diaria-2027-03-18.db
```

Depois, reinicie o container. O estado anterior fica guardado como `antes-de-restaurar-...`, e dá para voltar a ele do mesmo jeito. Se o arquivo estiver com defeito, nada é mudado.

Para trazer uma cópia de fora: `docker cp copia.db financas:/dados/copias/` e siga os passos acima. Se o app não conseguir ler o arquivo, rode `docker exec -u root financas chown app /dados/copias/copia.db`.

## Sem internet

Dá para incluir gasto, receita e transferência. Eles ficam no aparelho e sobem quando a internet volta **com o app aberto**. Limpar os dados do navegador antes disso apaga o que ainda não subiu.
