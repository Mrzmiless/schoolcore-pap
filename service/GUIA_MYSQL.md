# Guia pessoal: MySQL na SchoolCore

> **Nota:** este guia refere-se à base anterior. A base ativa da app é agora um ficheiro SQLite; consulta [GUIA_BASE_DE_DADOS.md](GUIA_BASE_DE_DADOS.md). O MySQL anterior não é atualizado pelas alterações feitas no SQLite.

Este guia explica como a SchoolCore usa a base de dados e como a podes gerir no teu computador Windows. Não contém palavras-passe.

## 1. Como funciona

- **MySQL Server** é o programa que guarda os dados. No teu computador funciona como o serviço Windows `MySQL84`.
- **SchoolCore** liga-se ao MySQL local através de `127.0.0.1:3306`, usando o utilizador `schoolcore` e a base `schoolcore`.
- A app usa **PyMySQL** para comunicar com o servidor. As passwords das contas da app são guardadas como hashes Argon2, não como texto simples.
- Os ficheiros da app e a base de dados são coisas diferentes: reiniciar ou atualizar o código não deve apagar os dados da conta.

As tabelas principais são:

| Tabela | O que guarda |
| --- | --- |
| `users` | Contas, dados de perfil, hash da password e preferências. |
| `sessions` | Sessões de login, identificadas por um hash do token e com data de expiração. |
| `posts` | Publicações e dados usados para as ordenar. |
| `login_rate_limits` | Contadores temporários para limitar tentativas de login. |

Cada tabela tem colunas indexadas para consultas e uma coluna `document` com os restantes dados em JSON. Os IDs e datas já existentes continuam compatíveis.

## 2. Configuração privada

A configuração deste computador está em `service/.env`. Instalações novas podem usar `service/config/.env`. Não tenhas os dois ficheiros ao mesmo tempo: a app recusa escolher entre eles.

Os campos usados pelo MySQL são:

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=schoolcore
MYSQL_USER=schoolcore
MYSQL_PASSWORD=<palavra-passe-privada>
```

O valor entre `<...>` é apenas um exemplo: usa a palavra-passe já configurada, sem os sinais `<` e `>`. A app também usa `HOST`, `PORT` e `APP_ORIGIN` para o acesso ao site; esses campos não são o endereço da base de dados.

**Nunca publiques o `.env`, partilhes passwords ou as coloques em comandos, capturas de ecrã ou commits.** As variáveis de ambiente já definidas no terminal têm prioridade sobre o `.env`. Se alterares a configuração, reinicia a app.

## 3. Verificar e iniciar

No PowerShell, verifica o estado do MySQL:

```powershell
Get-Service MySQL84
```

Se estiver parado, abre o PowerShell **como administrador** e executa:

```powershell
Start-Service MySQL84
```

Depois, num PowerShell normal, inicia a SchoolCore:

```powershell
cd "C:\Users\DárioRaimundoVaz\schoolcore-pap\service"
.\.venv\Scripts\Activate.ps1
python launch.py serve
```

Mantém esse terminal aberto enquanto utilizas a app. Para parar a app, prime `Ctrl+C` nesse terminal. O MySQL é um serviço separado e mantém-se em funcionamento.

No telemóvel ligado à mesma rede Tailscale, usa o endereço configurado em `APP_ORIGIN`. Atualmente é `http://100.66.237.28:8080`. Se o endereço mudar, atualiza o valor em `service/.env` e reinicia a app; não alteres o `MYSQL_HOST` por causa disso.

## 4. Consultar a base sem mostrar dados pessoais

Abre o cliente MySQL. Ele pedirá a password **sem a colocares no comando**; usa a palavra-passe do utilizador MySQL configurado no `.env`, não a password de login da app:

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" --host=127.0.0.1 --user=schoolcore --password schoolcore
```

Dentro do cliente, podes consultar apenas a estrutura e as contagens:

```sql
SHOW TABLES;
SELECT COUNT(*) AS contas FROM users;
SELECT COUNT(*) AS publicacoes FROM posts;
SELECT COUNT(*) AS sessoes FROM sessions;
```

Escreve `exit` para sair. Evita publicar o conteúdo de `document`: pode conter dados pessoais e hashes de passwords.

## 5. Cópias de segurança

Faz backups regulares do MySQL e guarda-os num local protegido, preferencialmente também fora deste computador. Uma cópia SQL contém dados pessoais e hashes: não a coloques no projeto nem a publiques.

Por exemplo, num PowerShell normal, este comando pede a password e guarda a cópia no Ambiente de Trabalho:

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe" --host=127.0.0.1 --user=schoolcore --password --single-transaction --no-tablespaces --skip-triggers --result-file="$env:USERPROFILE\Desktop\schoolcore-backup.sql" schoolcore
```

Confirma que o comando terminou sem erro e testa a recuperação **numa base separada e vazia**, nunca por cima da base em utilização. Guarda várias versões: o ficheiro anterior do mesmo nome é substituído pelo comando.

## 6. Se algo falhar

- **A app não arranca ou diz que a base está indisponível:** confirma que `MySQL84` está ativo e verifica as opções `MYSQL_*` no `.env`, sem as partilhar.
- **Erro 403 ao guardar ou iniciar sessão:** confirma que `APP_ORIGIN` corresponde exatamente ao endereço usado no navegador, incluindo `http` ou `https` e a porta.
- **O telemóvel não abre o site:** confirma que o servidor da app está ligado, que o telemóvel está no Tailscale e que estás a usar o endereço correto.
- **Não consegues iniciar sessão:** confirma as credenciais da conta da app. Elas não são as credenciais do utilizador MySQL.

## 7. Segurança

O MySQL deve continuar acessível apenas localmente. As portas 3306 e 33060 não precisam de estar abertas para a rede para a SchoolCore funcionar: quem acede pelo telemóvel comunica com o servidor da app na porta 8080.

O endereço HTTP atual destina-se a testes numa rede privada. Antes de usar dados reais em produção, configura HTTPS, `COOKIE_SECURE=true`, `APP_ENV=production`, backups e uma revisão de segurança. A aplicação ainda não está pronta para produção.
