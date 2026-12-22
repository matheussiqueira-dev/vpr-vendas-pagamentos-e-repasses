# Conciliação de vendas e repasses

Estudo de caso de Matheus Siqueira. Demonstração local com dados fictícios em BRL para um operador.

## Abrir a demonstração no Windows

Use o Docker Desktop com contêineres Linux, Compose v2 ou superior e a porta 3180 livre em loopback. A primeira construção baixa imagens e pacotes públicos. A aplicação funciona sem contas, chaves de terceiros ou serviços pagos. Execute os comandos no PowerShell, na raiz deste repositório.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose build
docker compose up -d --wait --no-build
docker compose ps
docker compose exec -T api alembic current
```

Acesse [http://127.0.0.1:3180](http://127.0.0.1:3180). Use **Carregar exemplos** e **Conciliar arquivos**. Também é possível baixar os três arquivos na própria página ou selecioná-los em [fixtures](fixtures/). Procure **H** e abra o caso para comparar a venda, o pagamento e o repasse.

O primeiro acesso de um banco novo começa sem lotes. O comando de inicialização da API aplica `alembic upgrade head` antes de aceitar tráfego. Para migrar explicitamente após o build, execute `docker compose run --rm api alembic upgrade head`. A revisão esperada é `001`.

Para parar, use `docker compose down`. Os lotes e revisões permanecem no volume do PostgreSQL. Para retomar, use `docker compose up -d --wait`. Para repetir uma apresentação do zero sem alterar os dados anteriores, use outro projeto Compose com um nome novo e outra porta em uma nova sessão PowerShell.

```powershell
$env:WEB_PORT = '3182'
docker compose -p conciliacao-ensaio up -d --build --wait
# Abra http://127.0.0.1:3182 e, ao terminar, pare somente o ensaio.
docker compose -p conciliacao-ensaio down
Remove-Item Env:WEB_PORT
```

## Verificar em ambiente isolado

Além do Docker, use PowerShell 7.3 ou superior, Node.js 24 com npm, Microsoft Edge instalado e a porta 3181 livre. Mantenha o arquivo `.env` preparado acima. O script não depende da demo estar aberta. Use uma janela do PowerShell na raiz.

```powershell
pwsh -NoProfile -File .\scripts\verify.ps1
```

O [script](scripts/verify.ps1) instala as dependências com `npm ci`, verifica o Compose e constrói as imagens com [package-lock.json](web/package-lock.json) e [requirements.lock](api/requirements.lock). A imagem web executa ESLint, TypeScript e o build de produção. O script aplica a migração pelo serviço, executa Ruff, pytest e Playwright e consulta o resultado final via SQL. O Docker pode reutilizar camadas idênticas do build.

Cada execução cria um projeto Compose com nome aleatório, banco `conciliacao_test` e volume próprio. Cada teste de integração abre um esquema temporário. O navegador usa o esquema público dessa instância de teste. No final o script remove apenas o ambiente temporário, inclusive seu volume. As capturas permanecem em `web/test-results` até a execução seguinte. Para usar Google Chrome instalado, defina `$env:PW_CHANNEL = 'chrome'` na janela de teste.

### Verificações rápidas fora do Docker

Com Python 3.12 e uv instalados, é possível testar o núcleo sem conexão ao banco. Execute os comandos na raiz. O build da web usa as fontes empacotadas e copia os três exemplos locais.

```powershell
uv venv --python 3.12 .venv
uv pip sync api/requirements.lock
.\.venv\Scripts\python.exe -m pytest api/tests/test_core.py -q
.\.venv\Scripts\ruff.exe check api
.\.venv\Scripts\ruff.exe format --check api
npm.cmd ci --prefix web
npm.cmd run lint --prefix web
npm.cmd run typecheck --prefix web
npm.cmd run build --prefix web
```

## Decisões de engenharia

- **Arquivos do mesmo recorte.** Inclua os pagamentos e repasses ligados às vendas mesmo se registrados depois. As datas auxiliam a análise. Uma ausência descreve o conteúdo enviado.
- **Dinheiro.** Centavos inteiros e colunas `BIGINT` evitam arredondamento na leitura e na soma. Cada valor aceita até R$ 999.999.999,99 e cada CSV admite até 1 MiB e 1.000 registros.
- **Transações.** FastAPI valida o trio completo. A inserção de lote, origens, casos e ocorrências é atômica. A impressão do conteúdo é única e independe do nome dos arquivos.
- **Auditoria.** Uma única linha de revisão determina o estado operacional. O operador fixo é `operador-demo`. A classificação e as diferenças originais são preservadas. As somas de bruto e líquido consideram conjuntos distintos de pares.
- **Escopo local.** Só a web expõe porta, em 127.0.0.1. O navegador usa a mesma origem e a rede interna conecta os serviços. A senha fictícia do exemplo serve apenas para o banco local. Evite arquivos reais ou sensíveis. Não há autenticação.

## Material para entrevista

| Recurso | Conteúdo |
| --- | --- |
| [Estudo de caso](docs/estudo-de-caso.md) | Problema, diagrama, decisões e demonstração guiada |
| [Contrato](docs/contrato.md) | Dados de entrada, rotas, erros, limites e regras |
| [Matriz de aceite](docs/aceite.md) | Comandos, testes, capturas e resultados observados |
| [Saída esperada](fixtures/expected.json) | Casos A a H e totais iniciais em centavos |

## Fora do MVP

Ficam no backlog integrações reais, credenciais externas, Pix e cartão em produção, repasses agregados, parcelamento, estorno, chargeback, múltiplas moedas ou empresas, autenticação e agendamento. O fluxo é manual e local.

## Referências técnicas

Foram consultados o guia local de Route Handlers instalado em `web/node_modules/next/dist/docs` e as respectivas documentações de [Next.js](https://nextjs.org/docs/app/api-reference/file-conventions/route), [FastAPI](https://fastapi.tiangolo.com/tutorial/request-files/), [PostgreSQL 18](https://www.postgresql.org/docs/18/sql-insert.html), [Psycopg](https://www.psycopg.org/psycopg3/docs/basic/transactions.html), [Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html), [Docker Compose](https://docs.docker.com/reference/compose-file/services/) e [Playwright](https://playwright.dev/docs/input). As versões resolvidas dos pacotes estão nos locks.

## Plano de execução

1. Fixar dependências, contrato dos CSVs, exemplos A–H e ambiente isolado.
2. Testar a leitura e as seis regras em memória antes de ligar o banco.
3. Migrar PostgreSQL e testar a transação de importação e a revisão concorrente.
4. Conectar a interface ao mesmo domínio e verificar o fluxo por teclado e no celular.
5. Repetir a instalação limpa, conferir a demo e registrar a matriz de aceite.
