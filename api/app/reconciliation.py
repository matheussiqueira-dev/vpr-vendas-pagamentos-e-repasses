from dataclasses import dataclass
from enum import StrEnum


class Kind(StrEnum):
    MISSING_PAYMENT = "PAGAMENTO_AUSENTE"
    MISSING_PAYOUT = "REPASSE_AUSENTE"
    GROSS = "BRUTO_DIVERGENTE"
    NET = "LIQUIDO_DIVERGENTE"
    ORPHAN_PAYMENT = "PAGAMENTO_SEM_VENDA"
    ORPHAN_PAYOUT = "REPASSE_SEM_PAGAMENTO"


@dataclass(frozen=True)
class Case:
    sale: dict | None
    payment: dict | None
    payout: dict | None
    expected_net: int | None
    gross_diff: int | None
    net_diff: int | None
    kinds: tuple[Kind, ...]


def compare(sale, payment, payout) -> Case:
    kinds = []
    expected = gross = net = None
    if payment is None:
        kinds.append(Kind.MISSING_PAYMENT if sale else Kind.ORPHAN_PAYOUT)
    else:
        expected = payment["valor_bruto"] - payment["tarifa"]
        if sale is None:
            kinds.append(Kind.ORPHAN_PAYMENT)
        else:
            gross = payment["valor_bruto"] - sale["valor_venda"]
            if gross:
                kinds.append(Kind.GROSS)
        if payout is None:
            kinds.append(Kind.MISSING_PAYOUT)
        else:
            net = payout["valor_liquido"] - expected
            if net:
                kinds.append(Kind.NET)
    return Case(sale, payment, payout, expected, gross, net, tuple(kinds))


def reconcile(rows: dict[str, list[dict]]) -> list[Case]:
    sales = {row["venda_id"]: row for row in rows["vendas"]}
    payments = {row["venda_id"]: row for row in rows["pagamentos"]}
    payouts = {row["pagamento_id"]: row for row in rows["repasses"]}
    cases = []
    for sale_id in dict.fromkeys([*sales, *payments]):
        payment = payments.get(sale_id)
        payout = payouts.pop(payment["pagamento_id"], None) if payment else None
        cases.append(compare(sales.get(sale_id), payment, payout))
    cases.extend(compare(None, None, row) for row in payouts.values())
    return cases
