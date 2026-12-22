import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from conftest import FIXTURES
from fastapi.testclient import TestClient
from psycopg import sql

from app import store
from app.main import REQUEST_LIMIT, app
from app.parsing import MAX_BYTES

BASE = "/api/lotes"


@pytest.fixture
def client(monkeypatch):
    if os.environ.get("PGDATABASE") != "conciliacao_test":
        pytest.fail(
            "Execute a suíte PostgreSQL pelo scripts/verify.ps1 em banco de teste isolado."
        )
    schema = "qa_" + uuid4().hex
    with psycopg.connect(autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            monkeypatch.setenv("PGOPTIONS", "-c search_path=" + schema)
            command.upgrade(Config(str(FIXTURES.parent / "api/alembic.ini")), "head")
            with TestClient(app, base_url="http://localhost") as http:
                yield http
        finally:
            admin.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )


def send(client, files, prefix=""):
    return client.post(
        BASE, files={k: (prefix + k + ".csv", v, "text/csv") for k, v in files.items()}
    )


def simultaneous(action):
    barrier = Barrier(2, timeout=10)

    def worker(_):
        barrier.wait()
        return action()

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(worker, range(2)))


def counts():
    with store.connect() as db:
        return [
            db.execute(
                sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(t))
            ).fetchone()["n"]
            for t in (
                "batches",
                "vendas",
                "pagamentos",
                "repasses",
                "cases",
                "occurrences",
                "reviews",
            )
        ]


def test_import_and_versioning(client, files, expected):
    new = send(client, files)
    assert new.status_code == 201, new.text
    first = new.json()
    assert first["summary"] == expected["summary"] and not first["reused"]
    again = send(client, files, "outra-")
    assert again.status_code == 200
    assert again.json() == {**first, "reused": True}
    assert counts() == [1, 6, 6, 6, 8, 8, 0]
    files["repasses"] = files["repasses"].replace(b"115.00", b"116.00")
    other = send(client, files)
    assert other.status_code == 201 and other.json()["id"] != first["id"]
    assert other.json()["summary"]["net_diff"] == -200
    assert client.get(f"{BASE}/{first['id']}").json()["summary"] == expected["summary"]
    for page, record in enumerate([other.json(), first], 1):
        result = client.get(f"{BASE}?size=1&page={page}").json()
        assert result["total"] == 2 and result["items"][0]["id"] == record["id"]


def test_simultaneous_import(client, files):
    results = simultaneous(lambda: send(client, files))
    assert sorted(r.status_code for r in results) == [200, 201]
    assert len({r.json()["id"] for r in results}) == 1
    assert counts() == [1, 6, 6, 6, 8, 8, 0]


def test_invalid_trio_and_rollback(client, files, monkeypatch):
    for key, code in zip(files, ["DATE", "FEE", "DUPLICATE"], strict=True):
        name = key + ".csv"
        bad = send(client, {**files, key: (FIXTURES / "invalidos" / name).read_bytes()})
        assert bad.status_code == 422
        detail = bad.json()["detail"]
        assert (detail["code"], detail["file"]) == (code, name)
        assert detail["field"] and detail["line"] >= 2
        assert counts() == [0] * 7
    original = store.insert_cases

    def fail_after_writing(cur, batch_id, cases):
        original(cur, batch_id, cases)
        assert cur.execute("SELECT count(*) AS n FROM occurrences").fetchone()["n"] == 8
        assert client.get(BASE).json()["total"] == 0
        cur.execute("SELECT 1/0")

    monkeypatch.setattr(store, "insert_cases", fail_after_writing)
    assert send(client, files).status_code == 503
    assert counts() == [0] * 7
    assert client.get(BASE).json()["total"] == 0


def test_limits_and_hosts(client, files):
    mixed = {**files, "vendas": b"bad", "repasses": b"x" * (MAX_BYTES + 1)}
    assert send(client, mixed).status_code == 413
    assert (
        send(client, {**files, "repasses": b"x" * (MAX_BYTES + 1)}).status_code == 413
    )
    assert client.post(BASE, content=b"x" * (REQUEST_LIMIT + 1)).status_code == 413
    assert (
        client.post(BASE, content=iter([b"x" * REQUEST_LIMIT, b"!"])).status_code == 413
    )
    assert send(client, {**files, "extra": b"extra"}).status_code == 422
    assert client.get(BASE, headers={"host": "externo.invalid"}).status_code == 400
    assert (
        client.post(BASE, headers={"origin": "https://externo.invalid"}).status_code
        == 403
    )
    assert client.get(BASE + "?page=0").status_code == 422
    assert client.get(BASE + "?size=101").status_code == 422
    assert counts() == [0] * 7
    # Size is checked before CSV decoding. Exactly one MiB reaches the parser.
    assert send(client, {k: b"x" * MAX_BYTES for k in files}).status_code == 422


def test_pages_origins_and_search(client, files):
    path = f"{BASE}/{send(client, files).json()['id']}/casos"
    items = client.get(path).json()["items"]
    assert len(items) == 8 and len({i["id"] for i in items}) == 8
    pages = [client.get(f"{path}?page={i}&size=3").json() for i in range(1, 5)]
    assert all(p["total"] == 8 for p in pages)
    assert [item for p in pages for item in p["items"]] == items
    assert client.get(path + "?q=P-G").json()["items"][0]["payment"] is None
    assert client.get(path + "?q=F").json()["items"][0]["payout"]["repasse_id"] == "R-F"
    assert client.get(path + "?q=R-H").json()["items"][0]["gross_diff"] == -1000
    assert client.get(path + "?q=h").json()["total"] == 0
    assert client.get(path, params={"q": "%"}).json()["total"] == 0
    assert client.get(path + "?state=open").json()["total"] == 7
    assert client.get(path + "?kind=BRUTO_DIVERGENTE").json()["total"] == 2
    assert client.get(path + "?kind=XXX").status_code == 422
    assert client.get(BASE + "/909/casos").status_code == 404


def test_review_race_audit_and_combined_filters(client, files, expected):
    base = f"{BASE}/{send(client, files).json()['id']}"
    path = base + "/casos?q=H"
    (item,) = client.get(path).json()["items"]
    detail = f"{base}/casos/{item['id']}"
    occurrence = item["occurrences"][0]
    assert occurrence["kind"] == "BRUTO_DIVERGENTE"
    action = f"/ocorrencias/{occurrence['id']}/tratar"
    reason = {"reason": "  Conferido no extrato fictício  "}
    for bad in [{}, {"reason": "   "}, {"reason": "x" * 1001}, {"reason": "\0"}]:
        assert client.post(base + action, json=bad).status_code == 422
    other = send(client, {**files, "vendas": b"\xef\xbb\xbf" + files["vendas"]}).json()
    outside = f"{BASE}/{other['id']}"
    assert client.post(outside + action, json=reason).status_code == 404
    assert client.get(f"{outside}/casos/{item['id']}").status_code == 404
    assert client.post(base + "/ocorrencias/999/tratar", json=reason).status_code == 404
    results = simultaneous(lambda: client.post(base + action, json=reason))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert counts()[-1] == 1
    updated = client.get(detail).json()
    record = updated["occurrences"][0]["review"]
    assert record["reason"] == reason["reason"].strip()
    assert record["operator"] == "operador-demo" and record["reviewed_at"].endswith("Z")
    updated["occurrences"][0]["review"] = None
    assert updated == item
    summary = {**expected["summary"], "open": 7, "reviewed": 1}
    assert client.get(base).json()["summary"] == summary
    assert send(client, files).json()["summary"] == summary
    for kind, state, n in [
        ("BRUTO", "open", 0),
        ("BRUTO", "reviewed", 1),
        ("LIQUIDO", "open", 1),
        ("LIQUIDO", "reviewed", 0),
    ]:
        assert (
            client.get(f"{path}&kind={kind}_DIVERGENTE&state={state}").json()["total"]
            == n
        )
    with pytest.raises(psycopg.errors.RaiseException), store.connect() as db:
        db.execute("UPDATE cases SET gross_diff=0 WHERE id=%s", (item["id"],))


def test_no_pairs_and_matched_only(client, files):
    files = {k: v.splitlines(keepends=True)[0] for k, v in files.items()}
    assert send(client, files).status_code == 422
    files["vendas"] += b"001,2026-01-01,0.01"
    summary = send(client, files).json()["summary"]
    assert summary["gross_diff"] is None and summary["net_diff"] is None
    files["pagamentos"] += b"0P,001,2026-02-01,0.01,0.01"
    files["repasses"] += b"0R,0P,2026-03-01,0.00"
    result = send(client, files).json()
    assert result["summary"]["matched"] == 1 and result["summary"]["occurrences"] == 0
    assert result["summary"]["gross_diff"] == result["summary"]["net_diff"] == 0


def test_maximum_batch(client, files):
    rows = {key: [value.splitlines()[0]] for key, value in files.items()}
    for i in range(1000):
        rows["vendas"].append(f"{i:04d},2026-01-01,0.01".encode())
        rows["pagamentos"].append(f"P{i},{i:04d},2026-02-01,999999999.99,0.00".encode())
        rows["repasses"].append(f"R{i},P{i},2026-03-01,0.00".encode())
    # Outer whitespace keeps every field valid at exactly 1 MiB per file.
    data = {}
    for key, lines in rows.items():
        padding, remainder = divmod(MAX_BYTES - len(b"\n".join(lines)), 1000)
        data[key] = (
            lines[0]
            + b"\n"
            + b"\n".join(
                line + b" " * (padding + (i < remainder))
                for i, line in enumerate(lines[1:])
            )
        )
        assert len(data[key]) == MAX_BYTES
    response = send(client, data)
    assert response.status_code == 201
    batch = response.json()
    assert batch["summary"] == {
        "cases": 1000,
        "matched": 0,
        "divergent": 1000,
        "occurrences": 2000,
        "open": 2000,
        "reviewed": 0,
        "gross_diff": 99_999_999_998_000,
        "net_diff": -99_999_999_999_000,
    }
    page = client.get(f"{BASE}/{batch['id']}/casos?size=100&page=10").json()
    assert page["items"][-1]["sale"]["venda_id"] == "0999"
