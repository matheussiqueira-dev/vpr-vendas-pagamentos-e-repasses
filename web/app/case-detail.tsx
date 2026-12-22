"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowLeft, CheckCircle2, CircleAlert } from "lucide-react";
import Link from "next/link";
import {
  api,
  caseLabel,
  date,
  kinds,
  money,
  timestamp,
  type Case,
  type Occurrence,
} from "./contracts";

function ReviewForm({
  batch,
  occurrence,
  onReview,
}: {
  batch: number;
  occurrence: Occurrence;
  onReview: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const reason = String(
      new FormData(event.currentTarget).get("reason") ?? "",
    ).trim();
    if (!reason) {
      setError("Informe a justificativa da revisão.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      await api(
        "lotes/" + batch + "/ocorrencias/" + occurrence.id + "/tratar",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ reason }),
        },
      );
      document.getElementById("kind-" + occurrence.id)?.focus();
      onReview();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Não foi possível registrar a revisão.",
      );
      setBusy(false);
    }
  }

  return (
    <form className="review-form" onSubmit={submit}>
      <label htmlFor={"reason-" + occurrence.id}>Justificativa</label>
      <textarea
        name="reason"
        id={"reason-" + occurrence.id}
        required
        maxLength={1000}
        rows={3}
        placeholder="Descreva o que foi verificado neste caso."
      />
      <button className="button primary" disabled={busy}>
        {busy ? "Registrando revisão…" : "Marcar como tratada"}
      </button>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

export function CaseDetail({
  batch,
  item,
  back,
  onReview,
}: {
  batch: number;
  item: Case;
  back: string;
  onReview: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  const label = caseLabel(item);
  return (
    <section className="panel detail-panel" aria-labelledby="case-title">
      <Link className="back-link" href={back}>
        <ArrowLeft size={16} aria-hidden="true" /> Voltar para a fila
      </Link>
      <div className="card-heading">
        <div>
          <h2 id="case-title" tabIndex={-1} ref={heading}>
            Caso {label}
          </h2>
          <p>Registros de origem e valores do mesmo lote.</p>
        </div>
        <span
          className={"pill " + (item.occurrences.length ? "warning" : "done")}
        >
          {item.occurrences.length ? "Com divergência" : "Conciliado"}
        </span>
      </div>
      <div className="origins">
        {[
          {
            title: "Venda",
            id: item.sale?.venda_id,
            rows: [
              ["Data", date(item.sale?.data_venda)],
              ["Valor da venda", money(item.sale?.valor_venda)],
            ],
          },
          {
            title: "Pagamento",
            id: item.payment?.pagamento_id,
            rows: [
              ["Data", date(item.payment?.data_pagamento)],
              ["Referência da venda", item.payment?.venda_id ?? "Indisponível"],
              ["Valor bruto", money(item.payment?.valor_bruto)],
              ["Tarifa", money(item.payment?.tarifa)],
            ],
          },
          {
            title: "Repasse",
            id: item.payout?.repasse_id,
            rows: [
              ["Data", date(item.payout?.data_repasse)],
              [
                "Referência do pagamento",
                item.payout?.pagamento_id ?? "Indisponível",
              ],
              ["Valor líquido", money(item.payout?.valor_liquido)],
            ],
          },
        ].map((source) => (
          <section className="origin" key={source.title}>
            <h3>{source.title}</h3>
            {source.id ? (
              <>
                <strong className="origin-id">{source.id}</strong>
                <dl>
                  {source.rows.map(([key, value]) => (
                    <div key={key}>
                      <dt>{key}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              </>
            ) : (
              <p>Registro indisponível no lote.</p>
            )}
          </section>
        ))}
      </div>
      <dl className="comparison">
        <div>
          <dt>Diferença bruta</dt>
          <dd>{money(item.gross_diff, true)}</dd>
        </div>
        <div>
          <dt>Líquido esperado</dt>
          <dd>{money(item.expected_net)}</dd>
        </div>
        <div>
          <dt>Diferença líquida</dt>
          <dd>{money(item.net_diff, true)}</dd>
        </div>
      </dl>
      <h3>Ocorrências e histórico</h3>
      {item.occurrences.length === 0 && <p>Nenhuma ocorrência detectada.</p>}
      <div className="occurrences">
        {item.occurrences.map((occurrence) => (
          <article
            className="occurrence"
            key={occurrence.id}
            aria-labelledby={"kind-" + occurrence.id}
          >
            <div className="card-heading">
              <h4 id={"kind-" + occurrence.id} tabIndex={-1}>
                {kinds[occurrence.kind]}
              </h4>
              <span
                className={"pill " + (occurrence.review ? "done" : "warning")}
              >
                {occurrence.review ? (
                  <CheckCircle2 size={14} aria-hidden="true" />
                ) : (
                  <CircleAlert size={14} aria-hidden="true" />
                )}
                {occurrence.review ? "Tratada" : "Aberta"}
              </span>
            </div>
            {occurrence.review ? (
              <div className="review-record">
                <p>{occurrence.review.reason}</p>
                <small>
                  {occurrence.review.operator} ·{" "}
                  <time dateTime={occurrence.review.reviewed_at}>
                    {timestamp(occurrence.review.reviewed_at)}
                  </time>
                </small>
              </div>
            ) : (
              <ReviewForm
                batch={batch}
                occurrence={occurrence}
                onReview={onReview}
              />
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
