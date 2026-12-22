"""Reconciliation sources, calculated cases and one append-only review per incident."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE batches (
        id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        fingerprint char(64) NOT NULL UNIQUE,
        created_at timestamptz NOT NULL DEFAULT now(),
        files jsonb NOT NULL
    );
    CREATE TABLE vendas (
        batch_id integer NOT NULL REFERENCES batches,
        venda_id varchar(100) COLLATE "C" NOT NULL,
        data_venda date NOT NULL,
        valor_venda bigint NOT NULL CHECK (valor_venda BETWEEN 1 AND 99999999999),
        PRIMARY KEY (batch_id, venda_id)
    );
    CREATE TABLE pagamentos (
        batch_id integer NOT NULL REFERENCES batches,
        pagamento_id varchar(100) COLLATE "C" NOT NULL,
        venda_id varchar(100) COLLATE "C" NOT NULL,
        data_pagamento date NOT NULL,
        valor_bruto bigint NOT NULL CHECK (valor_bruto BETWEEN 1 AND 99999999999),
        tarifa bigint NOT NULL CHECK (tarifa BETWEEN 0 AND valor_bruto),
        PRIMARY KEY (batch_id, pagamento_id),
        UNIQUE (batch_id, venda_id)
    );
    CREATE TABLE repasses (
        batch_id integer NOT NULL REFERENCES batches,
        repasse_id varchar(100) COLLATE "C" NOT NULL,
        pagamento_id varchar(100) COLLATE "C" NOT NULL,
        data_repasse date NOT NULL,
        valor_liquido bigint NOT NULL CHECK (valor_liquido BETWEEN 0 AND 99999999999),
        PRIMARY KEY (batch_id, repasse_id),
        UNIQUE (batch_id, pagamento_id)
    );
    CREATE TABLE cases (
        id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        batch_id integer NOT NULL REFERENCES batches,
        venda_id varchar(100) COLLATE "C",
        pagamento_id varchar(100) COLLATE "C",
        repasse_id varchar(100) COLLATE "C",
        expected_net bigint,
        gross_diff bigint,
        net_diff bigint,
        FOREIGN KEY (batch_id, venda_id) REFERENCES vendas,
        FOREIGN KEY (batch_id, pagamento_id) REFERENCES pagamentos,
        FOREIGN KEY (batch_id, repasse_id) REFERENCES repasses,
        UNIQUE (batch_id, venda_id),
        UNIQUE (batch_id, pagamento_id),
        UNIQUE (batch_id, repasse_id),
        CHECK (num_nonnulls(venda_id,pagamento_id,repasse_id) > 0),
        CHECK (pagamento_id IS NOT NULL OR venda_id IS NULL OR repasse_id IS NULL),
        CHECK ((expected_net IS NOT NULL) = (pagamento_id IS NOT NULL)),
        CHECK ((gross_diff IS NOT NULL) = (venda_id IS NOT NULL AND pagamento_id IS NOT NULL)),
        CHECK ((net_diff IS NOT NULL) = (pagamento_id IS NOT NULL AND repasse_id IS NOT NULL))
    );
    CREATE INDEX cases_page ON cases (batch_id, id);
    CREATE TABLE occurrences (
        id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        case_id integer NOT NULL REFERENCES cases,
        kind text NOT NULL CHECK (kind IN ('PAGAMENTO_AUSENTE','REPASSE_AUSENTE',
            'BRUTO_DIVERGENTE','LIQUIDO_DIVERGENTE','PAGAMENTO_SEM_VENDA','REPASSE_SEM_PAGAMENTO')),
        UNIQUE (case_id, kind)
    );
    CREATE TABLE reviews (
        occurrence_id integer PRIMARY KEY REFERENCES occurrences,
        reason varchar(1000) NOT NULL CHECK (btrim(reason) <> ''),
        operator text NOT NULL DEFAULT 'operador-demo' CHECK (operator = 'operador-demo'),
        reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp()
    );
    CREATE FUNCTION reject_edits() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Registro imutável'; END;
    $$;
    """)
    for table in (
        "batches",
        "vendas",
        "pagamentos",
        "repasses",
        "cases",
        "occurrences",
        "reviews",
    ):
        op.execute(
            f"CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_edits()"
        )
    op.execute("""
    CREATE VIEW batch_overview AS
        SELECT b.id,b.created_at,b.files,
            jsonb_build_object('vendas',count(c.venda_id),'pagamentos',count(c.pagamento_id),
                'repasses',count(c.repasse_id)) AS counts,
            jsonb_build_object(
                'cases',count(*), 'matched',count(*) FILTER (WHERE s.detected=0),
                'divergent',count(*) FILTER (WHERE s.detected>0),
                'occurrences',sum(s.detected),'open',sum(s.detected-s.reviewed),
                'reviewed',sum(s.reviewed),'gross_diff',sum(c.gross_diff),
                'net_diff',sum(c.net_diff)) AS summary
        FROM batches b JOIN cases c ON c.batch_id=b.id
        CROSS JOIN LATERAL (
            SELECT count(*) AS detected, count(r.occurrence_id) AS reviewed
            FROM occurrences o LEFT JOIN reviews r ON r.occurrence_id=o.id WHERE o.case_id=c.id
        ) s GROUP BY b.id;

    CREATE VIEW case_details AS
        SELECT c.id,c.batch_id,c.expected_net,c.gross_diff,c.net_diff,
            to_jsonb(v)-'batch_id' AS sale, to_jsonb(p)-'batch_id' AS payment,
            to_jsonb(t)-'batch_id' AS payout,
            coalesce(v.venda_id,p.venda_id) AS sale_ref,
            coalesce(p.pagamento_id,t.pagamento_id) AS payment_ref,t.repasse_id AS payout_ref,
            COALESCE((
                SELECT jsonb_agg(jsonb_build_object('id',o.id,'kind',o.kind,
                    'review',to_jsonb(r)-'occurrence_id') ORDER BY o.id)
                FROM occurrences o LEFT JOIN reviews r ON r.occurrence_id=o.id WHERE o.case_id=c.id
            ), '[]'::jsonb) AS occurrences
        FROM cases c
        LEFT JOIN vendas v ON (v.batch_id,v.venda_id)=(c.batch_id,c.venda_id)
        LEFT JOIN pagamentos p ON (p.batch_id,p.pagamento_id)=(c.batch_id,c.pagamento_id)
        LEFT JOIN repasses t ON (t.batch_id,t.repasse_id)=(c.batch_id,c.repasse_id);
    """)


def downgrade():
    op.execute("""
        DROP VIEW case_details, batch_overview;
        DROP TABLE reviews, occurrences, cases, repasses, pagamentos, vendas, batches;
        DROP FUNCTION reject_edits();
    """)
