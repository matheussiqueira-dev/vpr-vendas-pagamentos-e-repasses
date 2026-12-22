# Matriz de aceite

A verificação usa somente dados sintéticos. Os totais iniciais estão em [expected.json](../fixtures/expected.json). O [roteiro](estudo-de-caso.md) permite conferir as mesmas regras sem ler o código.

## Execução de 22 de dezembro de 2026

**34 testes Python passaram em 2,75 s e 3 testes Playwright em 6,9 s.** A consulta SQL após o recarregamento confirmou oito casos, sete ocorrências abertas e uma tratada. [Saída do pytest, Playwright e PostgreSQL](evidencias/verificacao.txt)

| Comando ou etapa executada | Resultado observado |
| --- | --- |
| `uv pip compile api/requirements.in --universal -o api/requirements.lock` e `uv pip sync api/requirements.lock` | Lock resolvido e instalado em ambiente virtual Python 3.12.10. O teste inicial com `python -m pytest api/tests/test_core.py -q` passou nos 26 exemplos antes da conexão ao banco. |
| `git checkout-index --all --prefix=.local/pristine/`, cópia de `.env.example` e `pwsh -NoProfile -File .local/pristine/scripts/verify.ps1` | A [instalação limpa](evidencias/instalacao.txt) completou `npm ci`, build e migração. O Ruff detectou permissões de execução nos arquivos Python trazidos do Windows. A imagem passou a aplicar 0644 nos módulos. |
| `docker compose config --quiet`, `docker compose build` e `docker compose build api` após corrigir as permissões | [Build de produção](evidencias/build.txt) concluído com `npm run lint`, `npm run typecheck` e `npm run build`. A imagem usa Node 24.22.2 e Next.js 16.5.3. |
| `docker compose up -d --wait --no-build`, `docker compose ps` e `docker compose exec -T api alembic current` | [Demo](evidencias/demo.txt) com três serviços saudáveis, revisão 001, HTTP 200 e histórico vazio. Os hashes SHA-256 dos três downloads coincidiram com os arquivos locais. |
| `ruff check --no-cache .`, `ruff format --check --no-cache .`, `python -m pytest -p no:cacheprovider -v --tb=short` no serviço isolado e `npm.cmd run test:e2e --prefix web` no Windows | [Rodada final](evidencias/verificacao.txt) com 11 arquivos Python verificados, 26 testes unitários, 8 testes de integração e 3 testes de navegador aprovados. Python 3.12.16, FastAPI 0.168.4, PostgreSQL 18.6, Alembic 1.20.1, Playwright 1.66.1 e Edge 159.0.4402.78. |

O registro reúne execuções por etapa. Uma segunda instalação no Windows e um build nativo adicional foram interrompidos sem resultado final. Para evitar repetir essas operações, a última rodada usou as imagens prontas da demo em um projeto Compose novo, com banco e volume descartáveis. O build confirmado é o do Docker. Depois da correção, as etapas foram validadas separadamente. A nova execução do script inteiro em uma única chamada ficou sem confirmação. As saídas em texto são trechos dos logs locais com ruído de instalação e caminhos pessoais removidos.

## Critérios e evidências

| Critério | Teste | O que conferir |
| --- | --- | --- |
| Parser e valores | [test_core.py](../api/tests/test_core.py) · `test_exact_money_bom_and_identifiers`, `test_error_location`, `test_duplicate_ids_and_references`, `test_invalid_csv`, `test_row_count` | BOM, espaços, 001 distinto de 1, 0.01 convertido em um centavo, calendário, campos, precisão, teto, tarifa, IDs e referências repetidos. [Erro na linha 2](evidencias/erro.png) |
| Resultado determinístico | [test_fixture](../api/tests/test_core.py) e [test_import_and_versioning](../api/tests/test_api.py) | 8 casos, 1 conciliado, 7 com divergência e 8 ocorrências. B tem somente pagamento ausente. F mantém R-F. H contém duas ocorrências. Somas de −1.500 e −300 centavos. [Resumo](evidencias/resumo.png) |
| Atomicidade | [test_invalid_trio_and_rollback](../api/tests/test_api.py) | Cada origem inválida é combinada com duas válidas. A falha SQL induzida após inserir as oito ocorrências comprova invisibilidade durante a transação e contagem zero nas sete tabelas depois do rollback. |
| Idempotência | [test_import_and_versioning e test_simultaneous_import](../api/tests/test_api.py) | Nomes diferentes com os mesmos bytes retornam o mesmo ID. Dois envios concorrentes retornam 201 e 200, com um lote e oito casos. Corrigir apenas o repasse de D preserva o primeiro lote e muda a diferença líquida para −200 centavos no segundo. |
| Auditoria | [test_review_race_audit_and_combined_filters](../api/tests/test_api.py) e [teste no navegador](../web/e2e/reconciliation.spec.ts) | Duas revisões simultâneas resultam em 200 e 409, com só uma linha no histórico. Após recarregar há 7 abertas, 1 tratada e 8 detectadas. Justificativa, operador e instante UTC permanecem visíveis. [Caso H](evidencias/revisao.png) |
| API | [test_limits_and_hosts, test_pages_origins_and_search, test_no_pairs_and_matched_only e test_maximum_batch](../api/tests/test_api.py) | Paginação estável, busca literal, ausência de pares, limites e isolamento de lote. Em H o filtro bruto + aberta fica vazio após tratar o bruto, embora o líquido continue aberto. O teste de capacidade envia três arquivos de 1 MiB e mil linhas cada, com mil casos e duas mil ocorrências. |
| Ponta a ponta | [reconciliation.spec.ts](../web/e2e/reconciliation.spec.ts) | Upload real, erro 422 localizado, 201, 200, resumo, teclado, revisão de H, recarga, filtros e histórico em 1440 × 900 e 390 × 844. A entrada também rejeita origem externa e excesso de bytes com e sem Content-Length. A falha de comunicação é simulada num teste separado. [Revisão mobile](evidencias/mobile.png) · [Importação mobile](evidencias/importacao-mobile.png) |
| Ambiente limpo | [verify.ps1](../scripts/verify.ps1) e [README](../README.md) | Cópia gerada pelo índice Git, sem .env, node_modules ou banco prévio. Instalação a partir dos locks, migração 001, três serviços saudáveis e testes isolados. |

## Como repetir

Com as ferramentas e a configuração do [README](../README.md), na raiz do projeto, rode `pwsh -NoProfile -File .\scripts\verify.ps1`. A porta de testes é 3181. A porta da demo é 3180. Os bancos, volumes e projetos Compose são separados.

O código de teste cria a falha SQL dentro de uma função substituída pelo pytest. Não há endpoint para injetar falhas. A barreira entre duas threads sincroniza os clientes antes de cada disputa. A condição de unicidade é verificada em PostgreSQL real.
