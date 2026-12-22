# Contrato dos dados e da API

## Como montar o lote

Selecione as vendas do período e, a partir dos identificadores, extraia os pagamentos e repasses relacionados. Inclua registros posteriores ao corte. As datas servem ao diagnóstico. Uma ausência significa que o registro correspondente não veio neste envio. A equipe precisa conferir o extrato antes de concluir que houve falta de pagamento.

| Campo multipart | Cabeçalho literal, na ordem de leitura | Chaves únicas dentro da origem no lote |
| --- | --- | --- |
| `vendas` | `venda_id,data_venda,valor_venda` | venda_id |
| `pagamentos` | `pagamento_id,venda_id,data_pagamento,valor_bruto,tarifa` | pagamento_id e, separadamente, venda_id |
| `repasses` | `repasse_id,pagamento_id,data_repasse,valor_liquido` | repasse_id e, separadamente, pagamento_id |

- Um arquivo de cada tipo. O nome pode mudar. Cada arquivo admite até 1.048.576 bytes e 1.000 registros, além do cabeçalho obrigatório. É permitido deixar uma ou duas origens só com cabeçalho.
- Use UTF-8 com ou sem BOM, vírgulas e aspas duplas para delimitar campos quando necessário. Linhas vazias internas são inválidas. Os espaços externos de todos os campos são removidos. Datas precisam existir no calendário e seguir `AAAA-MM-DD`.
- Os identificadores têm de 1 a 100 caracteres imprimíveis. A comparação é literal, diferencia maiúsculas de minúsculas e preserva zeros e espaços internos. `001`, `1`, `A` e `a` são quatro IDs distintos. Não há normalização de acentos.
- BRL sem símbolo, sinal ou agrupamento, com ponto e dois decimais, como `100.00`. Teto de R$ 999.999.999,99 por valor. Venda e bruto precisam ser positivos. Tarifa e repasse aceitam zero. A tarifa pode chegar ao bruto.
- A API lê os dígitos como centavos inteiros, sem conversão por ponto flutuante. As colunas monetárias são `BIGINT`. Mesmo com mil pares, o máximo absoluto por indicador é 99.999.999.999.000 centavos, inferior a 2⁵³ − 1. JSON usa inteiros e a interface aplica a formatação BRL no momento da exibição. `null` significa indisponível e difere de zero.
- O Next.js e a API limitam o corpo de importação a 3.211.264 bytes, incluindo 64 KiB de folga para o multipart. Ambos conferem o comprimento anunciado e contam os bytes recebidos. A revisão admite corpo de até 16 KiB.

## Endpoints locais

Use a mesma origem da página, por padrão `http://127.0.0.1:3180`. A API interna não publica porta no host. Os modelos de resposta ficam em [models.py](../api/app/models.py).

| Método e rota | Entrada e retorno |
| --- | --- |
| `POST /api/lotes` | Multipart acima. Retorna `{id,summary,reused}`. Novo lote gera 201 e reenvio gera 200. |
| `GET /api/lotes` | Histórico do mais recente para o mais antigo, com desempate por ID decrescente. |
| `GET /api/lotes/{id}` | Mesmo objeto do histórico, com `id,created_at,files,counts,summary`. Arquivos e contagens são agrupados por campo multipart. |
| `GET /api/lotes/{id}/casos` | Ordem crescente de ID interno. Filtros opcionais `q` para trecho literal de ID ou referência, `kind` para um código abaixo e `state=open` ou `state=reviewed`. Tipo e estado precisam coincidir na mesma ocorrência. |
| `GET /api/lotes/{id}/casos/{caso_id}` | Mesmo objeto da fila, com `id,sale,payment,payout,expected_net,gross_diff,net_diff,occurrences`. Cada origem mantém as chaves do respectivo CSV. Cada ocorrência contém `id,kind,review`, em ordem de ID. |
| `POST /api/lotes/{id}/ocorrencias/{ocorrencia_id}/tratar` | JSON `{"reason":"Conferido no extrato fictício."}`, de 1 a 1.000 caracteres após aparar espaços. Retorna 200 com `reason,operator,reviewed_at`. A revisão é única e encerra a ocorrência. Uma segunda tentativa recebe 409. |

Listas retornam `{items,total,page,size}`. A primeira página é 1 e o tamanho padrão é 10, de 1 a 100. Uma página além do fim retorna lista vazia e mantém o total. O resumo tem `cases, matched, divergent, occurrences, open, reviewed, gross_diff, net_diff`. Há um [exemplo exato](../fixtures/expected.json).

### Diagnóstico de erros

A validação informa o primeiro problema encontrado. A linha física começa em 1 para o cabeçalho. Exemplo com [vendas inválidas](../fixtures/invalidos/vendas.csv) e as outras duas origens válidas.

```json
{"detail":{"code":"DATE","message":"Data inválida. Use AAAA-MM-DD.","file":"vendas.csv","line":2,"field":"data_venda"}}
```

Um corpo ou arquivo acima do limite de bytes gera 413. Conteúdo inválido, mais de mil registros ou justificativa vazia geram 422. Um recurso inexistente ou de outro lote gera 404. Falha de banco gera 503 e indisponibilidade do serviço interno pode gerar 502. As respostas de erro não incluem linhas de dados. Os nomes técnicos em `file` indicam a origem lógica.

## Como classificar

A venda abre o caso. Um pagamento sem venda abre seu próprio caso, com o repasse vinculado se disponível. Cada repasse restante abre outro caso e conserva a referência original de pagamento.

| Código | Condição |
| --- | --- |
| `PAGAMENTO_AUSENTE` | Há venda sem pagamento. Não se infere ausência de repasse. |
| `REPASSE_AUSENTE` | Há pagamento sem repasse, inclusive para um pagamento órfão. |
| `BRUTO_DIVERGENTE` | Bruto pago menos venda é diferente de zero. |
| `LIQUIDO_DIVERGENTE` | Repasse menos (bruto pago menos tarifa) é diferente de zero. |
| `PAGAMENTO_SEM_VENDA` | Não existe venda para a referência do pagamento. |
| `REPASSE_SEM_PAGAMENTO` | Não existe pagamento para a referência do repasse. O líquido esperado fica indisponível. |

A soma de cada diferença usa apenas pares comparáveis. O caso completo sem ocorrência é conciliado. Uma revisão não muda o resultado calculado.
