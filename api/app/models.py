from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from .reconciliation import Kind


class Summary(BaseModel):
    cases: int
    matched: int
    divergent: int
    occurrences: int
    open: int
    reviewed: int
    gross_diff: int | None
    net_diff: int | None


class Batch(BaseModel):
    id: int
    created_at: datetime
    files: dict[str, str]
    counts: dict[str, int]
    summary: Summary


class Imported(BaseModel):
    id: int
    summary: Summary
    reused: bool


class Sale(BaseModel):
    venda_id: str
    data_venda: date
    valor_venda: int


class Payment(BaseModel):
    pagamento_id: str
    venda_id: str
    data_pagamento: date
    valor_bruto: int
    tarifa: int


class Payout(BaseModel):
    repasse_id: str
    pagamento_id: str
    data_repasse: date
    valor_liquido: int


class Reason(BaseModel):
    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


class Review(Reason):
    operator: str
    reviewed_at: datetime


class Occurrence(BaseModel):
    id: int
    kind: Kind
    review: Review | None


class CaseDetail(BaseModel):
    id: int
    sale: Sale | None
    payment: Payment | None
    payout: Payout | None
    expected_net: int | None
    gross_diff: int | None
    net_diff: int | None
    occurrences: list[Occurrence]


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    size: int
