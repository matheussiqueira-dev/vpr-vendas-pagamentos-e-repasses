export const sources = {
  vendas: "Vendas",
  pagamentos: "Pagamentos",
  repasses: "Repasses",
} as const;

export const kinds = {
  PAGAMENTO_AUSENTE: "Pagamento ausente",
  REPASSE_AUSENTE: "Repasse ausente",
  BRUTO_DIVERGENTE: "Bruto divergente",
  LIQUIDO_DIVERGENTE: "Líquido divergente",
  PAGAMENTO_SEM_VENDA: "Pagamento sem venda",
  REPASSE_SEM_PAGAMENTO: "Repasse sem pagamento",
} as const;

export type Source = keyof typeof sources;
export type Summary = {
  cases: number;
  matched: number;
  divergent: number;
  occurrences: number;
  open: number;
  reviewed: number;
  gross_diff: number | null;
  net_diff: number | null;
};
export type Batch = {
  id: number;
  created_at: string;
  files: Record<Source, string>;
  counts: Record<Source, number>;
  summary: Summary;
};
export type Review = { reason: string; operator: string; reviewed_at: string };
export type Occurrence = {
  id: number;
  kind: keyof typeof kinds;
  review: Review | null;
};
export type Case = {
  id: number;
  sale: { venda_id: string; data_venda: string; valor_venda: number } | null;
  payment: {
    pagamento_id: string;
    venda_id: string;
    data_pagamento: string;
    valor_bruto: number;
    tarifa: number;
  } | null;
  payout: {
    repasse_id: string;
    pagamento_id: string;
    data_repasse: string;
    valor_liquido: number;
  } | null;
  expected_net: number | null;
  gross_diff: number | null;
  net_diff: number | null;
  occurrences: Occurrence[];
};
export type List<T> = { items: T[]; total: number; page: number; size: number };

const brl = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
});
const signedBrl = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  signDisplay: "exceptZero",
});
const number = new Intl.NumberFormat("pt-BR");
const clock = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "UTC",
});

export function money(value: number | null | undefined, signed = false) {
  return value == null
    ? "Indisponível"
    : (signed ? signedBrl : brl).format(value / 100);
}

export function count(value: number) {
  return number.format(value);
}
export function date(value?: string) {
  return value ? value.split("-").reverse().join("/") : "Indisponível";
}
export function timestamp(value: string) {
  return clock.format(new Date(value)) + " UTC";
}

export function caseLabel(item: Case) {
  return (
    item.sale?.venda_id ??
    item.payment?.pagamento_id ??
    item.payout?.repasse_id ??
    String(item.id)
  );
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch("/api/" + path, {
    cache: "no-store",
    ...options,
  });
  if (response.ok) return response.json();
  const body = await response.json().catch(() => null);
  const detail = body?.detail;
  const fallback = "A API não pôde concluir a solicitação. Tente novamente.";
  if (!detail || typeof detail !== "object" || Array.isArray(detail)) {
    throw new Error(typeof detail === "string" ? detail : fallback);
  }
  const location = [
    detail.file,
    detail.line && "linha " + detail.line,
    detail.field,
  ]
    .filter(Boolean)
    .join(" · ");
  throw new Error(
    [location, detail.message || fallback].filter(Boolean).join(" — "),
  );
}
