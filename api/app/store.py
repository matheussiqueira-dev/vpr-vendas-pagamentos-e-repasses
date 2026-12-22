import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .parsing import HEADERS
from .reconciliation import Case


class NotFound(Exception):
    pass


class AlreadyReviewed(Exception):
    pass


def connect():
    return psycopg.connect(row_factory=dict_row, connect_timeout=5)


def required(row):
    if row is None:
        raise NotFound
    return row


def insert_cases(cur, batch_id, cases: list[Case]):
    cur.executemany(
        """INSERT INTO cases (batch_id,venda_id,pagamento_id,repasse_id,expected_net,gross_diff,net_diff)
           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        [
            (
                batch_id,
                (c.sale or {}).get("venda_id"),
                (c.payment or {}).get("pagamento_id"),
                (c.payout or {}).get("repasse_id"),
                c.expected_net,
                c.gross_diff,
                c.net_diff,
            )
            for c in cases
        ],
        returning=True,
    )
    occurrences = []
    for case, result in zip(cases, cur.results(), strict=True):
        case_id = result.fetchone()["id"]
        occurrences.extend((case_id, kind.value) for kind in case.kinds)
    cur.executemany(
        "INSERT INTO occurrences (case_id,kind) VALUES (%s,%s)", occurrences
    )


def save_batch(digest, names, rows, cases):
    with connect() as db, db.cursor() as cur:
        created = cur.execute(
            """INSERT INTO batches (fingerprint,files) VALUES (%s,%s)
               ON CONFLICT (fingerprint) DO NOTHING RETURNING id""",
            (digest, Jsonb(names)),
        ).fetchone()
        if created:
            for key, fields in HEADERS.items():
                statement = sql.SQL("INSERT INTO {} (batch_id,{}) VALUES ({})").format(
                    sql.Identifier(key),
                    sql.SQL(",").join(map(sql.Identifier, fields)),
                    sql.SQL(",").join([sql.Placeholder()] * (len(fields) + 1)),
                )
                cur.executemany(
                    statement,
                    [(created["id"], *(row[f] for f in fields)) for row in rows[key]],
                )
            insert_cases(cur, created["id"], cases)
        # A new statement sees the winning transaction under READ COMMITTED.
        result = cur.execute(
            """SELECT s.id,s.summary FROM batch_overview s JOIN batches b USING(id)
               WHERE b.fingerprint=%s""",
            (digest,),
        ).fetchone()
        return {**required(result), "reused": created is None}


def list_batches(page, size):
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        total = db.execute("SELECT count(*) AS n FROM batches").fetchone()["n"]
        items = db.execute(
            "SELECT * FROM batch_overview ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s",
            (size, (page - 1) * size),
        ).fetchall()
        return {"items": items, "page": page, "size": size, "total": total}


def batch(batch_id):
    with connect() as db:
        return required(
            db.execute(
                "SELECT * FROM batch_overview WHERE id=%s", (batch_id,)
            ).fetchone()
        )


def case_detail(batch_id, case_id):
    with connect() as db:
        return required(
            db.execute(
                "SELECT * FROM case_details WHERE batch_id=%s AND id=%s",
                (batch_id, case_id),
            ).fetchone()
        )


def list_cases(batch_id, page, size, kind, state, q):
    params = {
        "batch": batch_id,
        "kind": kind.value if kind else None,
        "state": state,
        "q": q.strip(),
        "size": size,
        "offset": (page - 1) * size,
    }
    conditions = """
        FROM case_details d WHERE d.batch_id=%(batch)s
        AND (%(q)s='' OR strpos(d.sale_ref,%(q)s)>0 OR strpos(d.payment_ref,%(q)s)>0
             OR strpos(d.payout_ref,%(q)s)>0)
        AND ((%(kind)s::text IS NULL AND %(state)s::text IS NULL) OR EXISTS (
            SELECT 1 FROM occurrences o LEFT JOIN reviews r ON r.occurrence_id=o.id
            WHERE o.case_id=d.id AND (%(kind)s::text IS NULL OR o.kind=%(kind)s)
              AND (%(state)s::text IS NULL OR (r.occurrence_id IS NULL)=(%(state)s='open'))
        ))"""
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        required(
            db.execute("SELECT id FROM batches WHERE id=%s", (batch_id,)).fetchone()
        )
        total = db.execute("SELECT count(*) AS n " + conditions, params).fetchone()["n"]
        items = db.execute(
            "SELECT d.* "
            + conditions
            + " ORDER BY d.id LIMIT %(size)s OFFSET %(offset)s",
            params,
        ).fetchall()
        return {"items": items, "page": page, "size": size, "total": total}


def review(batch_id, occurrence_id, reason):
    with connect() as db:
        required(
            db.execute(
                """SELECT o.id FROM occurrences o JOIN cases c ON c.id=o.case_id
               WHERE o.id=%s AND c.batch_id=%s""",
                (occurrence_id, batch_id),
            ).fetchone()
        )
        row = db.execute(
            """INSERT INTO reviews (occurrence_id,reason) VALUES (%s,%s)
               ON CONFLICT (occurrence_id) DO NOTHING RETURNING reason,operator,reviewed_at""",
            (occurrence_id, reason),
        ).fetchone()
        if row is None:
            raise AlreadyReviewed
        return row
