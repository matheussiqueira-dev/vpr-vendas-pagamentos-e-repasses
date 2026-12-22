# Como investigar uma diferença de repasse

**Matheus Siqueira · Estudo de caso com dados sintéticos**

Uma equipe financeira recebe três exportações. Se comparar apenas a soma das vendas com a dos repasses, mistura tarifas, registros ausentes e diferenças de valores. O objetivo desta demonstração é localizar a origem de cada diferença e registrar o que o operador conferiu.

## Arquitetura

```mermaid
flowchart LR
    CSV[Três CSVs] --> UI[Next.js em loopback]
    UI -->|mesma origem /api| API[FastAPI]
    API --> V[Validação e centavos]
    V --> C[Conciliação em memória]
    C -->|transação única| DB[(PostgreSQL)]
    API -->|revisão única| DB
    DB -->|resumo e fila| API
    API --> UI
    A[Alembic] --> DB
```

A validação rejeita duplicatas antes da montagem dos índices. Com no máximo um pagamento por venda e um repasse por pagamento, a função [reconcile](../api/app/reconciliation.py) percorre as três origens com custo esperado linear. O processamento cabe na própria requisição. O banco mantém as referências órfãs para explicar as ausências.

O SHA-256 final recebe a concatenação dos três resumos binários SHA-256 dos arquivos, em ordem de vendas, pagamentos e repasses. Renomear um arquivo preserva o lote. Mudar os bytes, inclusive BOM, quebras de linha ou ordenação, cria outra versão. A unicidade da impressão no banco decide envios concorrentes. Uma segunda consulta na transação lê o lote vencedor.

A [migração 001](../api/migrations/versions/001_reconciliation.py) vincula cada origem ao caso pelo lote e pelo identificador. As ocorrências são contadas por caso antes de somar diferenças financeiras, para que duas ocorrências não dupliquem um valor. A revisão é um registro com chave primária na ocorrência, justificativa, operador e instante UTC. Sua existência define o estado tratado. Gatilhos impedem atualização e exclusão das linhas pelo fluxo normal.

## Demonstração de três minutos

1. Abra **Carregar exemplos** e **Conciliar arquivos**. Os seis registros de cada origem formam oito casos. Apenas A está conciliado. Sete casos têm divergências e geram oito ocorrências.
2. Abra B e mostre que a ausência de pagamento é a única ocorrência. Em P-F, a venda não veio no lote, mas o repasse R-F de R$ 58,00 corresponde ao bruto de R$ 60,00 menos R$ 2,00 de tarifa. Em R-G, o pagamento ausente impede calcular a diferença.
3. Busque H. A venda foi de R$ 100,00 e o pagamento de R$ 90,00. Há uma diferença bruta de −R$ 10,00. Descontando a tarifa de R$ 3,00, o líquido esperado é R$ 87,00. O repasse de R$ 85,00 abre uma segunda ocorrência de −R$ 2,00.
4. Registre a justificativa “Extrato fictício conferido. Diferença bruta registrada para verificação.” apenas em **Bruto divergente**. Recarregue a página. O histórico conserva a revisão e a diferença líquida continua aberta. O lote passa a sete abertas, uma tratada e oito detectadas.
5. Volte à fila mantendo H na busca. Combine **Bruto divergente** e **Aberta**. Nenhum caso deve aparecer. Mude para **Tratada** e H volta à lista. Reimporte os exemplos e confira que o identificador e a justificativa continuam iguais.
6. Se quiser demonstrar a rejeição, substitua somente vendas por [este exemplo](../fixtures/invalidos/vendas.csv). O dia 30 de fevereiro gera erro na linha 2 e o histórico não ganha outro lote.

### Leitura financeira

| Indicador | Pares que contribuíram com valores diferentes de zero | Soma |
| --- | --- | --- |
| Bruto | E com −R$ 5,00 e H com −R$ 10,00 | **−R$ 15,00** |
| Líquido | D com −R$ 1,00 e H com −R$ 2,00 | **−R$ 3,00** |

Os dois totais medem etapas diferentes. Somá-los como perda financeira confundiria a base de comparação. Uma ausência no lote pede conferência do recorte e dos arquivos antes de qualquer decisão operacional.

[Ver contrato](contrato.md) · [Ver testes e capturas](aceite.md)
