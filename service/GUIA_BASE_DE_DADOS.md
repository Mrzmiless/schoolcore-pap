# Guia pessoal: a base de dados da SchoolCore

## Onde está o ficheiro?

A app usa **SQLite**. A base ativa fica, por defeito, em:

```text
service/database/schoolcore.db
```

No teu computador, o caminho completo é:

```text
C:\Users\DárioRaimundoVaz\schoolcore-pap\service\database\schoolcore.db
```

O ficheiro guarda as contas, preferências, publicações, sessões e limites de login. O SQLite faz parte do Python: **não precisas de iniciar o MySQL para usar a app**.

Os dados estão organizados em tabelas separadas: `users` (contas), `preferences` (definições de cada conta), `sessions` (sessões), `posts` (publicações) e `login_rate_limits` (limites de login). O ficheiro novo começa vazio.

O ficheiro e a pasta `database` estão excluídos do Git, porque contêm dados privados. Não os publiques nem os envies a outras pessoas. Durante uma gravação, pode aparecer temporariamente um ficheiro auxiliar junto do `.db`; não o apagues enquanto a app estiver a funcionar.

## Iniciar a app

No PowerShell:

```powershell
cd "C:\Users\DárioRaimundoVaz\schoolcore-pap\service"
.\.venv\Scripts\Activate.ps1
python launch.py serve
```

Mantém o terminal aberto. Para parar a app, prime **Ctrl+C** nesse terminal. No telemóvel, usa o endereço indicado por `APP_ORIGIN` no `service/.env`.

**Não executes `python launch.py init-db` para a tua base existente.** Esse comando é apenas para criar uma base nova e recusa substituir um ficheiro já existente.

## Criar uma conta

Na pasta `service`, com o ambiente virtual ativo, executa:

```powershell
python .\create_user.py
```

O programa pede os dados da conta e a password duas vezes. A password não aparece enquanto escreves e é guardada como hash, não como texto simples. Podes também usar `python .\launch.py create-user`. Cria primeiro uma conta com o perfil `admin` se precisares de publicar.

## Como ver se existe

Na pasta `service`, executa:

```powershell
Test-Path .\database\schoolcore.db
```

`True` significa que o ficheiro existe. Se não existir, **não cries outro por cima nem apagues ficheiros**: confirma se `SQLITE_PATH` no `.env` aponta para outro local ou recupera uma cópia de segurança.

## Cópias de segurança

Faz cópias regulares e guarda-as num local privado e separado do projeto. A cópia contém dados pessoais e hashes de passwords.

1. Para a app com `Ctrl+C` e confirma que não existem outras instâncias a usá-la.
2. Verifica que não ficou um ficheiro `schoolcore.db-journal` ao lado da base. Se existir, não o apagues nem copies apenas o `.db`; pede ajuda para verificar a recuperação.
3. Na pasta `service`, cria uma cópia com nome diferente:

```powershell
$backup = Join-Path $env:USERPROFILE ("Desktop\schoolcore-backup-{0}.db" -f (Get-Date -Format "yyyyMMdd-HHmmss"))
if (Test-Path $backup) { throw "A cópia já existe; escolhe outro nome." }
Copy-Item -LiteralPath .\database\schoolcore.db -Destination $backup
```

Guarda a cópia num local seguro e testa a recuperação primeiro numa pasta separada. Não substituas a base ativa sem confirmares qual é a cópia correta.

## E a base MySQL anterior?

A base anterior foi mantida sem alterações, mas os seus dados não foram importados para a base SQLite nova. As novas alterações são guardadas apenas no ficheiro SQLite: a base MySQL **não é uma cópia atualizada**.

## Se algo falhar

- **A app diz que a base está indisponível:** confirma que o ficheiro existe e que tens permissões para o abrir e escrever na pasta `database`.
- **A porta 8080 está ocupada:** outra instância pode estar a funcionar. Fecha-a antes de iniciar outra.
- **Erro 403:** confirma que `APP_ORIGIN` no `.env` corresponde exatamente ao endereço usado no navegador.
- **O telemóvel não liga:** confirma que a app está iniciada e que o telemóvel tem ligação à rede Tailscale.

SQLite é prático para uma app pequena num computador, mas permite apenas um escritor de cada vez. Antes de uma utilização escolar com muitos acessos, é necessário testar a carga, os backups e a segurança. A app ainda não está pronta para produção.
