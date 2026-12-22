#requires -Version 7.3
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$project = 'conciliacao-test-' + [guid]::NewGuid().ToString('N').Substring(0, 10)
$previousDb = $env:DB_NAME
$previousPort = $env:WEB_PORT
$env:DB_NAME = 'conciliacao_test'
$env:WEB_PORT = '3181'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    docker compose -p $project config --quiet
    npm.cmd ci --prefix web --no-audit --no-fund
    docker compose -p $project build
    docker compose -p $project up --no-build --wait -d
    docker compose -p $project ps
    docker compose -p $project exec -T api alembic current
    docker compose -p $project exec -T api ruff check --no-cache .
    docker compose -p $project exec -T api ruff format --check --no-cache .
    docker compose -p $project exec -T api python -m pytest -p no:cacheprovider -v --tb=short
    npm.cmd run test:e2e --prefix web
    docker compose -p $project exec -T db psql -X -U conciliacao -d conciliacao_test -v ON_ERROR_STOP=1 -c 'SHOW server_version' -c 'SELECT id, counts, summary FROM batch_overview' -c "SELECT expected_net, gross_diff, net_diff, occurrences FROM case_details WHERE sale_ref = 'H'"
} finally {
    try {
        docker compose -p $project down --volumes --rmi local
    } finally {
        $env:DB_NAME = $previousDb
        $env:WEB_PORT = $previousPort
        Pop-Location
    }
}
