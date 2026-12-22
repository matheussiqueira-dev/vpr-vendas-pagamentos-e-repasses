"use client";

import {
  Download,
  FileSpreadsheet,
  FlaskConical,
  FolderOpen,
  LoaderCircle,
} from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { api, sources, type Source, type Summary } from "./contracts";

const types = Object.keys(sources) as Source[];

export function ImportForm({
  onSuccess,
}: {
  onSuccess: (batch: { id: number; summary: Summary; reused: boolean }) => void;
}) {
  const form = useRef<HTMLFormElement>(null);
  const [action, setAction] = useState<"none" | "import" | "examples">("none");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const busy = action !== "none";

  async function importBatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    setAction("import");
    setError("");
    setMessage("");
    try {
      onSuccess(await api("lotes", { method: "POST", body }));
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Não foi possível importar o lote.",
      );
    } finally {
      setAction("none");
    }
  }

  async function loadExamples() {
    setAction("examples");
    setError("");
    setMessage("");
    try {
      const files = await Promise.all(
        types.map(async (type) => {
          const response = await fetch("/exemplos/" + type + ".csv");
          if (!response.ok)
            throw new Error(
              "Não foi possível carregar os arquivos de exemplo.",
            );
          return new File([await response.blob()], type + ".csv", {
            type: "text/csv",
          });
        }),
      );
      files.forEach((file, index) => {
        const input = form.current?.elements.namedItem(
          types[index],
        ) as HTMLInputElement | null;
        if (!input) return;
        const transfer = new DataTransfer();
        transfer.items.add(file);
        input.files = transfer.files;
      });
      setMessage(
        "Exemplos selecionados. Use Conciliar arquivos para importar.",
      );
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Não foi possível carregar os exemplos.",
      );
    } finally {
      setAction("none");
    }
  }

  return (
    <section aria-labelledby="import-title">
      <header className="page-heading">
        <div className="eyebrow">
          <FolderOpen size={15} aria-hidden="true" /> Importação de lotes
        </div>
        <h1 id="import-title">Conciliação de vendas e repasses</h1>
        <p>
          Compare vendas, pagamentos e repasses para identificar diferenças e
          registrar a revisão.
        </p>
      </header>
      <form className="panel import-panel" ref={form} onSubmit={importBatch}>
        <div className="card-heading">
          <div>
            <h2>Arquivos do lote</h2>
            <p>
              Selecione um CSV de cada origem para o mesmo recorte de vendas.
            </p>
          </div>
          <button
            type="button"
            className="button secondary"
            onClick={loadExamples}
            disabled={busy}
          >
            <FlaskConical size={17} aria-hidden="true" />{" "}
            {action === "examples"
              ? "Carregando exemplos…"
              : "Carregar exemplos"}
          </button>
        </div>
        <div className="upload-grid">
          {types.map((type) => (
            <div className="upload-card" key={type}>
              <div className="source-icon">
                <FileSpreadsheet size={20} aria-hidden="true" />
              </div>
              <label htmlFor={"file-" + type}>{sources[type]}</label>
              <input
                id={"file-" + type}
                name={type}
                type="file"
                accept=".csv,text/csv"
                required
                disabled={busy}
              />
              <a href={"/exemplos/" + type + ".csv"} download>
                <Download size={15} aria-hidden="true" /> Baixar {type}.csv
              </a>
            </div>
          ))}
        </div>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <div className="notice-region" role="status">
          {message && <p className="notice success">{message}</p>}
        </div>
        <div className="form-footer">
          <p>
            CSV em UTF-8, com cabeçalho, até 1 MiB e 1.000 linhas de dados por
            arquivo.
          </p>
          <button className="button primary" disabled={busy}>
            {action === "import" && (
              <LoaderCircle className="spinner" size={17} aria-hidden="true" />
            )}
            {action === "import"
              ? "Conciliando arquivos…"
              : "Conciliar arquivos"}
          </button>
        </div>
      </form>
      <aside className="context-note">
        <h2>Como preparar o lote</h2>
        <p>
          Inclua os pagamentos e repasses relacionados às vendas do recorte,
          mesmo quando registrados depois. Uma ausência indica que o registro
          correspondente ficou fora do lote.
        </p>
        <p>
          Use vírgulas como separadores, datas no formato AAAA-MM-DD e valores
          em reais com duas casas decimais, como 100.00.
        </p>
      </aside>
    </section>
  );
}
