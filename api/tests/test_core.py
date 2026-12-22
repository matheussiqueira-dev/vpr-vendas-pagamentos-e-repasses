import pytest

from app.parsing import (
    HEADERS,
    MAX_BYTES,
    InvalidFile,
    fingerprint,
    parse_batch,
    parse_csv,
)
from app.reconciliation import Kind, reconcile


def csv_data(key, rows):
    return (",".join(HEADERS[key]) + "\n" + rows).encode()


def test_exact_money_bom_and_identifiers():
    data = csv_data("vendas", " 001 ,2024-02-29,0.01\n1,2024-01-01,999999999.99")
    rows = parse_csv("vendas", b"\xef\xbb\xbf" + data)
    assert [(r["venda_id"], r["valor_venda"]) for r in rows] == [
        ("001", 1),
        ("1", 99999999999),
    ]


@pytest.mark.parametrize(
    "key,row,code,field",
    [
        ("vendas", "A,2026-02-29,1.00", "DATE", "data_venda"),
        ("vendas", "A,20260228,1.00", "DATE", "data_venda"),
        ("vendas", "A,2026-01-01", "COLUMNS", "valor_venda"),
        ("vendas", ",2026-01-01,1.00", "REQUIRED", "venda_id"),
        ("vendas", "A,2026-01-01,1.001", "MONEY", "valor_venda"),
        ("vendas", "A,2026-01-01,1.0", "MONEY", "valor_venda"),
        ("vendas", "A,2026-01-01,0.00", "POSITIVE", "valor_venda"),
        ("vendas", "A,2026-01-01,1000000000.00", "LIMIT", "valor_venda"),
        ("pagamentos", "P,A,2026-01-01,1.00,1.01", "FEE", "tarifa"),
        ("pagamentos", "P,A,2026-01-01,0.00,0.00", "POSITIVE", "valor_bruto"),
        ("pagamentos", "P,A,2026-01-01,1.00,-1.00", "MONEY", "tarifa"),
        ("repasses", "R,P,2026-01-01,-0.01", "MONEY", "valor_liquido"),
    ],
)
def test_error_location(key, row, code, field):
    with pytest.raises(InvalidFile) as error:
        parse_csv(key, csv_data(key, row))
    detail = error.value.detail
    assert (detail["file"], detail["line"], detail["field"], detail["code"]) == (
        key + ".csv",
        2,
        field,
        code,
    )


@pytest.mark.parametrize(
    "key,index",
    [
        ("vendas", 0),
        ("pagamentos", 0),
        ("pagamentos", 1),
        ("repasses", 0),
        ("repasses", 1),
    ],
)
def test_duplicate_ids_and_references(files, key, index):
    header, a, b = files[key].decode().splitlines()[:3]
    fields = b.split(",")
    fields[index] = " " + a.split(",")[index] + " "
    with pytest.raises(InvalidFile) as error:
        parse_csv(key, "\n".join([header, a, ",".join(fields)]).encode())
    assert error.value.detail["code"] == "DUPLICATE"
    assert error.value.detail["field"] == HEADERS[key][index]
    assert error.value.detail["line"] == 3


@pytest.mark.parametrize(
    "data,code",
    [
        (b"\xff", "ENCODING"),
        (b"", "HEADER"),
        (b"x,y,z", "HEADER"),
        (csv_data("vendas", '"abc'), "CSV"),
        (b"x" * (MAX_BYTES + 1), "FILE_SIZE"),
    ],
)
def test_invalid_csv(data, code):
    with pytest.raises(InvalidFile) as error:
        parse_csv("vendas", data)
    assert error.value.detail["code"] == code


def test_row_count():
    data = csv_data("vendas", "".join(f"{n},2026-01-01,1.00\n" for n in range(1000)))
    assert len(parse_csv("vendas", data)) == 1000
    with pytest.raises(InvalidFile, match="1.000"):
        parse_csv("vendas", data + b"next,2026-01-01,1.00")


def test_empty_and_orphan():
    files = {key: csv_data(key, "") for key in HEADERS}
    with pytest.raises(InvalidFile, match="pelo menos"):
        parse_batch(files)
    files["pagamentos"] += b"P,X,2026-01-01,1.00,1.00"
    (case,) = reconcile(parse_batch(files))
    assert case.kinds == (Kind.ORPHAN_PAYMENT, Kind.MISSING_PAYOUT)
    assert case.expected_net == 0 and case.net_diff is None
    files["repasses"] += b"R,P,2026-01-02,0.01"
    (case,) = reconcile(parse_batch(files))
    assert case.kinds == (Kind.ORPHAN_PAYMENT, Kind.NET)
    assert case.net_diff == 1


def test_fixture(files, expected):
    result = reconcile(parse_batch(files))
    cases = {
        (c.sale or c.payment or {}).get("venda_id") or c.payout["repasse_id"][-1]: c
        for c in result
    }
    assert len(result) == 8
    assert {key: list(c.kinds) for key, c in cases.items()} == expected["cases"]
    assert cases["F"].payout["repasse_id"] == "R-F"
    assert cases["G"].net_diff is None
    assert (cases["H"].gross_diff, cases["H"].net_diff) == (-1000, -200)
    assert sum(c.gross_diff or 0 for c in result) == -1500
    assert sum(c.net_diff or 0 for c in result) == -300
    assert sum(len(c.kinds) for c in result) == 8
    assert fingerprint(files) == fingerprint(dict(reversed(files.items())))
    assert fingerprint(files) != fingerprint(
        {**files, "vendas": b"\xef\xbb\xbf" + files["vendas"]}
    )
