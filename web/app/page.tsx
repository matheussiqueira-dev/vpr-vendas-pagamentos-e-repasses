"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import {
  ArrowDownUp,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Clock3,
  Database,
  FileUp,
  ListChecks,
  Search,
} from "lucide-react";
import {
  api,
  caseLabel,
  count,
  kinds,
  money,
  sources,
  timestamp,
  type Batch,
  type Case,
  type List,
  type Source,
  type Summary,
} from "./contracts";
import { CaseDetail } from "./case-detail";
import { ImportForm } from "./import-form";

type Resource<T> = { key: string; path: string; data?: T; error?: string };

function useResource<T>(path: string | null, revision = 0) {
  const [result, setResult] = useState<Resource<T>>();
  const key = path + "@" + revision;
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api<T>(path, { signal: controller.signal }).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ key, path, data });
      },
      (failure: unknown) => {
        if (!controller.signal.aborted) {
          setResult({
            key,
            path,
            error:
              failure instanceof Error
                ? failure.message
                : "Não foi possível consultar a API.",
          });
        }
      },
    );
    return () => controller.abort();
  }, [path, key]);

  return {
    data: result?.path === path ? result.data : undefined,
    error: result?.key === key ? result.error : undefined,
    loading:
      Boolean(path) &&
      result?.key !== key &&
      !(result?.path === path && result.data),
  };
}

function Loading({ children }: { children: string }) {
  return (
    <p className="loading" role="status">
      {children}
    </p>
  );
}

function Pagination({
  items,
  href,
}: {
  items: List<unknown>;
  href: (page: number) => string;
}) {
  const pages = Math.max(1, Math.ceil(items.total / items.size));
  return (
    <nav className="pagination" aria-label="Paginação">
      <span>
        Página {count(items.page)} de {count(pages)} · {count(items.total)}{" "}
        resultados
      </span>
      <div>
        {items.page > 1 ? (
          <Link
            className="button secondary"
            rel="prev"
            href={href(items.page - 1)}
          >
            <ChevronLeft size={16} aria-hidden="true" /> Anterior
          </Link>
        ) : (
          <button className="button secondary" disabled>
            <ChevronLeft size={16} aria-hidden="true" /> Anterior
          </button>
        )}
        {items.page < pages ? (
          <Link
            className="button secondary"
            rel="next"
            href={href(items.page + 1)}
          >
            Próxima <ChevronRight size={16} aria-hidden="true" />
          </Link>
        ) : (
          <button className="button secondary" disabled>
            Próxima <ChevronRight size={16} aria-hidden="true" />
          </button>
        )}
      </div>
    </nav>
  );
}

function History({
  page,
  href,
}: {
  page: number;
  href: (page: number) => string;
}) {
  const history = useResource<List<Batch>>("lotes?page=" + page + "&size=10");
  return (
    <section aria-labelledby="history-title">
      <header className="page-heading">
        <div className="eyebrow">
          <Clock3 size={15} aria-hidden="true" /> Lotes importados
        </div>
        <h1 id="history-title">Histórico de lotes</h1>
        <p>
          Consulte importações anteriores, os arquivos de origem e o estado das
          ocorrências.
        </p>
      </header>
      <div className="panel">
        {history.loading && <Loading>Carregando histórico…</Loading>}
        {history.error && (
          <p role="alert" className="notice error">
            {history.error}
          </p>
        )}
        {history.data?.items.length === 0 && (
          <div className="empty">
            <h2>Nenhum lote nesta página</h2>
            <p>Os lotes ficam disponíveis após a importação.</p>
            <Link className="button primary" href="/">
              Importar CSVs
            </Link>
          </div>
        )}
        {history.data?.items.map((batch) => (
          <article className="batch-row" key={batch.id}>
            <div>
              <h2>
                <Link href={"/?lote=" + batch.id}>Lote #{batch.id}</Link>
              </h2>
              <p>
                <time dateTime={batch.created_at}>
                  {timestamp(batch.created_at)}
                </time>{" "}
                · {count(batch.summary.cases)} casos ·{" "}
                {count(batch.summary.open)} ocorrências abertas ·{" "}
                {count(batch.summary.reviewed)} tratadas
              </p>
              <ul className="batch-files">
                {(Object.keys(sources) as Source[]).map((type) => (
                  <li key={type}>
                    {sources[type]} · {batch.files[type]} (
                    {count(batch.counts[type])})
                  </li>
                ))}
              </ul>
            </div>
            <Link
              className="button secondary"
              href={"/?lote=" + batch.id}
              aria-label={"Abrir lote " + batch.id}
            >
              Abrir <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </article>
        ))}
        {history.data && <Pagination items={history.data} href={href} />}
      </div>
    </section>
  );
}

const metricLabels = {
  cases: "Casos no lote",
  matched: "Casos conciliados",
  divergent: "Casos com divergência",
  occurrences: "Ocorrências detectadas",
  open: "Ocorrências abertas",
  reviewed: "Ocorrências tratadas",
  gross_diff: "Diferença bruta",
  net_diff: "Diferença líquida",
} as const;

function Metrics({ summary }: { summary: Summary }) {
  const metrics = Object.keys(metricLabels) as (keyof Summary)[];
  return (
    <section aria-label="Resumo do lote">
      <dl className="metrics">
        {metrics.map((metric) => {
          const isMoney = metric === "gross_diff" || metric === "net_diff";
          return (
            <div
              className={"metric " + (isMoney ? "financial" : "")}
              data-testid={"kpi-" + metric}
              key={metric}
            >
              <dt>{metricLabels[metric]}</dt>
              <dd>
                {isMoney
                  ? money(summary[metric], true)
                  : count(summary[metric] ?? 0)}
              </dd>
            </div>
          );
        })}
      </dl>
      <p className="metric-note">
        Diferenças calculadas sobre pares comparáveis. As ocorrências tratadas
        continuam no total detectado.
      </p>
    </section>
  );
}

function CaseQueue({
  batch,
  query,
  revision,
  link,
}: {
  batch: string;
  query: URLSearchParams;
  revision: number;
  link: (updates: Record<string, string>) => string;
}) {
  const router = useRouter();
  const page = query.get("page") ?? "1";
  const kind = query.get("kind") ?? "";
  const state = query.get("state") ?? "";
  const search = query.get("q") ?? "";
  const filters = new URLSearchParams({ page, size: "10" });
  if (kind) filters.set("kind", kind);
  if (state) filters.set("state", state);
  if (search) filters.set("q", search);
  const cases = useResource<List<Case>>(
    "lotes/" + batch + "/casos?" + filters,
    revision,
  );

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    router.push(
      link({
        kind: String(fields.get("kind")),
        state: String(fields.get("state")),
        q: String(fields.get("q")).trim(),
        page: "",
      }),
      { scroll: false },
    );
  }

  return (
    <section className="panel queue" aria-labelledby="queue-title">
      <div className="card-heading">
        <div>
          <h2 id="queue-title">Fila de revisão</h2>
          <p>
            Filtre os casos e abra um deles para ver os registros e tratar
            ocorrências.
          </p>
        </div>
      </div>
      <form
        key={[kind, state, search].join("|")}
        className="filters"
        onSubmit={submit}
      >
        <label>
          Buscar por ID
          <input
            type="search"
            name="q"
            defaultValue={search}
            maxLength={120}
            placeholder="Venda, pagamento ou repasse"
          />
        </label>
        <label>
          Tipo de divergência
          <select name="kind" defaultValue={kind}>
            <option value="">Todos</option>
            {Object.entries(kinds).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Estado da revisão
          <select name="state" defaultValue={state}>
            <option value="">Todos</option>
            <option value="open">Aberta</option>
            <option value="reviewed">Tratada</option>
          </select>
        </label>
        <button className="button primary">
          <Search size={17} aria-hidden="true" /> Filtrar
        </button>
      </form>
      {cases.loading && <Loading>Carregando casos…</Loading>}
      {cases.error && (
        <p className="notice error" role="alert">
          {cases.error}
        </p>
      )}
      {cases.data?.items.length === 0 && (
        <p className="empty">
          Nenhum caso corresponde aos filtros nesta página.
        </p>
      )}
      {Boolean(cases.data?.items.length) && (
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Tabela de casos"
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Caso</th>
                <th scope="col">Resultado</th>
                <th scope="col">Diferença bruta</th>
                <th scope="col">Diferença líquida</th>
                <th scope="col">Ocorrências</th>
              </tr>
            </thead>
            <tbody>
              {cases.data?.items.map((item) => (
                <tr key={item.id}>
                  <th scope="row">
                    <Link
                      aria-label={"Abrir caso " + caseLabel(item)}
                      href={link({ caso: String(item.id) })}
                    >
                      {caseLabel(item)}{" "}
                      <ArrowRight size={14} aria-hidden="true" />
                    </Link>
                  </th>
                  <td>
                    <span
                      className={
                        "pill " + (item.occurrences.length ? "warning" : "done")
                      }
                    >
                      {item.occurrences.length
                        ? "Com divergência"
                        : "Conciliado"}
                    </span>
                  </td>
                  <td>{money(item.gross_diff, true)}</td>
                  <td>{money(item.net_diff, true)}</td>
                  <td>
                    {item.occurrences.length === 0 ? (
                      "Nenhuma"
                    ) : (
                      <ul className="table-occurrences">
                        {item.occurrences.map((occurrence) => (
                          <li key={occurrence.id}>
                            {kinds[occurrence.kind]}{" "}
                            <span>
                              {occurrence.review ? "Tratada" : "Aberta"}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {cases.data && (
        <Pagination
          items={cases.data}
          href={(value) => link({ page: String(value) })}
        />
      )}
    </section>
  );
}

function Workspace() {
  const router = useRouter();
  const query = useSearchParams();
  const batchId = query.get("lote");
  const caseId = query.get("caso");
  const isHistory = query.get("tela") === "historico";
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState<{ batch: string; message: string }>();
  const batch = useResource<Batch>(
    batchId ? "lotes/" + encodeURIComponent(batchId) : null,
    revision,
  );
  const detail = useResource<Case>(
    batchId && caseId
      ? "lotes/" +
          encodeURIComponent(batchId) +
          "/casos/" +
          encodeURIComponent(caseId)
      : null,
    revision,
  );

  function link(updates: Record<string, string>) {
    const next = new URLSearchParams(query);
    for (const [key, value] of Object.entries(updates)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    return next.size ? "/?" + next : "/";
  }

  return (
    <>
      <a href="#principal" className="skip-link">
        Ir para o conteúdo
      </a>
      <div className="shell">
        <aside className="sidebar">
          <Link className="brand" href="/">
            <span className="brand-icon">
              <ArrowDownUp size={21} aria-hidden="true" />
            </span>
            <span>
              Conciliação <small>Vendas e repasses</small>
            </span>
          </Link>
          <nav aria-label="Navegação principal" className="main-nav">
            <Link
              aria-current={!isHistory && !batchId ? "page" : undefined}
              href="/"
            >
              <FileUp size={18} aria-hidden="true" /> Importar CSVs
            </Link>
            <Link
              aria-current={isHistory ? "page" : undefined}
              href="/?tela=historico"
            >
              <Clock3 size={18} aria-hidden="true" /> Histórico de lotes
            </Link>
            {batchId && !isHistory && (
              <Link
                aria-current="page"
                href={"/?lote=" + encodeURIComponent(batchId)}
              >
                <ListChecks size={18} aria-hidden="true" /> Lote #{batchId}
              </Link>
            )}
          </nav>
          <div className="sidebar-footer">
            <Database size={16} aria-hidden="true" /> Demonstração local
          </div>
        </aside>
        <main id="principal" tabIndex={-1}>
          {isHistory ? (
            <History
              page={Number(query.get("page") ?? "1")}
              href={(value) => link({ page: String(value) })}
            />
          ) : !batchId ? (
            <ImportForm
              onSuccess={({ id, reused }) => {
                setNotice({
                  batch: String(id),
                  message: reused
                    ? "Lote já existente. Os resultados foram reaproveitados."
                    : "Lote importado com sucesso.",
                });
                setRevision((previous) => previous + 1);
                router.push("/?lote=" + id);
              }}
            />
          ) : (
            <>
              <header className="page-heading">
                <div className="eyebrow">
                  <ClipboardList size={15} aria-hidden="true" /> Resultado da
                  conciliação
                </div>
                <h1>Lote #{batchId}</h1>
                {batch.data && (
                  <p>
                    Importado em{" "}
                    <time dateTime={batch.data.created_at}>
                      {timestamp(batch.data.created_at)}
                    </time>
                  </p>
                )}
              </header>
              {batch.loading && <Loading>Carregando resumo…</Loading>}
              {batch.error && (
                <p role="alert" className="notice error">
                  {batch.error}
                </p>
              )}
              {batch.data && <Metrics summary={batch.data.summary} />}
              <div className="notice-region" role="status">
                {notice?.batch === batchId && (
                  <p className="notice success">{notice.message}</p>
                )}
              </div>
              {batch.data && !caseId && (
                <CaseQueue
                  batch={encodeURIComponent(batchId)}
                  query={new URLSearchParams(query)}
                  revision={revision}
                  link={link}
                />
              )}
              {detail.loading && <Loading>Carregando detalhe do caso…</Loading>}
              {detail.error && (
                <div>
                  <p role="alert" className="notice error">
                    {detail.error}
                  </p>
                  <Link className="back-link" href={link({ caso: "" })}>
                    Voltar para a fila
                  </Link>
                </div>
              )}
              {detail.data && (
                <CaseDetail
                  batch={Number(batchId)}
                  item={detail.data}
                  back={link({ caso: "" })}
                  onReview={() => {
                    setRevision((previous) => previous + 1);
                    setNotice({
                      batch: batchId,
                      message: "Revisão registrada com sucesso.",
                    });
                  }}
                />
              )}
            </>
          )}
        </main>
      </div>
    </>
  );
}

export default function Home() {
  return (
    <Suspense fallback={<Loading>Carregando a aplicação…</Loading>}>
      <Workspace />
    </Suspense>
  );
}
