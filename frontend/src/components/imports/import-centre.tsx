"use client";

import { Download, FileCheck2, FileWarning, Upload } from "lucide-react";
import { useRef, useState } from "react";

import { EmptyState } from "@/components/feedback/empty-state";
import type { components } from "@/lib/api/generated/schema";
import { ApiError } from "@/lib/api/errors";
import { apiDownloadWithSession, apiRequestWithSession } from "@/lib/api/session-client";

type Preview = components["schemas"]["ImportPreviewResult"];
type Commit = components["schemas"]["ImportCommitResult"];
const importTypes = ["skills", "machines", "workers", "products", "orders"] as const;

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function ImportCentre({ factoryId }: { factoryId: string }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [importType, setImportType] = useState<(typeof importTypes)[number]>("orders");
  const [mode, setMode] = useState<"create_only" | "upsert">("create_only");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [commit, setCommit] = useState<Commit | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function downloadTemplate() {
    setError(null);
    try {
      const blob = await apiDownloadWithSession(
        `factories/${factoryId}/imports/templates/${importType}`,
      );
      saveBlob(blob, `${importType}-template.csv`);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Template download failed.");
    }
  }

  async function validateFile() {
    if (!file) return;
    setBusy(true);
    setError(null);
    setCommit(null);
    try {
      const response = await apiRequestWithSession<{ data: Preview }>(
        `factories/${factoryId}/imports/preview`,
        { body: { csvText: await file.text(), importType, mode }, method: "POST" },
      );
      setPreview(response.data);
    } catch (cause) {
      const apiError = cause instanceof ApiError ? cause : null;
      setError(
        `${apiError?.message ?? "The CSV could not be validated."}${apiError?.requestId ? ` Request ID: ${apiError.requestId}` : ""}`,
      );
    } finally {
      setBusy(false);
    }
  }

  async function commitImport() {
    if (!preview?.valid) return;
    setBusy(true);
    setError(null);
    try {
      const response = await apiRequestWithSession<{ data: Commit }>(
        `factories/${factoryId}/imports/commit`,
        { body: { confirm: true, importToken: preview.importToken }, method: "POST" },
      );
      setCommit(response.data);
    } catch (cause) {
      const apiError = cause instanceof ApiError ? cause : null;
      setError(apiError?.message ?? "The import was not committed; no partial rows were kept.");
    } finally {
      setBusy(false);
    }
  }

  function downloadErrors() {
    if (!preview?.errors.length) return;
    const rows = [
      "row,column,code,message",
      ...preview.errors.map((item) =>
        [item.row, item.column, item.code, JSON.stringify(item.message)].join(","),
      ),
    ];
    saveBlob(
      new Blob(["\ufeff", rows.join("\r\n"), "\r\n"], { type: "text/csv;charset=utf-8" }),
      `${importType}-errors.csv`,
    );
  }

  return (
    <div className="workspace-grid">
      <section className="panel" aria-labelledby="import-file-title">
        <header className="panel-header">
          <div>
            <p className="page-kicker">Step 1 · prepare</p>
            <h2 id="import-file-title">Choose and validate a CSV</h2>
          </div>
          <button className="secondary-button" onClick={downloadTemplate} type="button">
            <Download aria-hidden="true" /> Template
          </button>
        </header>
        <div className="panel-body resource-form">
          <div className="form-grid">
            <div className="form-field">
              <label htmlFor="import-type">Data type</label>
              <select
                id="import-type"
                onChange={(event) => {
                  setImportType(event.target.value as typeof importType);
                  setPreview(null);
                }}
                value={importType}
              >
                {importTypes.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="import-mode">Conflict mode</label>
              <select
                id="import-mode"
                onChange={(event) => setMode(event.target.value as typeof mode)}
                value={mode}
              >
                <option value="create_only">Create only</option>
                <option value="upsert">Upsert by code</option>
              </select>
            </div>
          </div>
          <div className="import-dropzone">
            <div>
              <Upload aria-hidden="true" />
              <p>
                <strong>{file?.name ?? "Select a UTF-8 CSV file"}</strong>
              </p>
              <p className="field-help">
                Maximum 5,000 rows. Preview does not mutate operational tables.
              </p>
              <p className="field-help">
                The template includes one filled example row — replace it with your own data before
                validating. Dates use ISO-8601 with a timezone offset and costs are in paise.
              </p>
              <button
                className="secondary-button"
                onClick={() => inputRef.current?.click()}
                type="button"
              >
                Browse files
              </button>
              <input
                accept=".csv,text/csv"
                className="sr-only"
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null);
                  setPreview(null);
                }}
                ref={inputRef}
                type="file"
              />
            </div>
          </div>
          <button
            className="action-button"
            disabled={!file || busy}
            onClick={validateFile}
            type="button"
          >
            <FileCheck2 aria-hidden="true" /> {busy ? "Validating…" : "Validate file"}
          </button>
          {error ? (
            <div className="form-status form-status-error" role="alert">
              {error}
            </div>
          ) : null}
        </div>
      </section>

      <section className="panel" aria-labelledby="import-preview-title">
        <header className="panel-header">
          <div>
            <p className="page-kicker">Step 2 · review</p>
            <h2 id="import-preview-title">Atomic commit preview</h2>
          </div>
          {preview ? (
            preview.valid ? (
              <FileCheck2 aria-label="Valid preview" />
            ) : (
              <FileWarning aria-label="Preview has errors" />
            )
          ) : null}
        </header>
        <div className="panel-body">
          {preview ? (
            <>
              <div className="import-summary">
                <div>
                  <strong>{preview.rows}</strong>
                  <span>Rows</span>
                </div>
                <div>
                  <strong>{preview.validRows}</strong>
                  <span>Valid</span>
                </div>
                <div>
                  <strong>{preview.errorRows}</strong>
                  <span>Errors</span>
                </div>
                <div>
                  <strong>{preview.valid ? "Ready" : "Blocked"}</strong>
                  <span>Commit</span>
                </div>
              </div>
              {preview.errors.length ? (
                <>
                  <ul className="error-list">
                    {preview.errors.map((item, index) => (
                      <li key={`${item.row}-${item.code}-${index}`}>
                        <strong>
                          Row {item.row} · {item.code}
                        </strong>
                        <br />
                        {item.message}
                      </li>
                    ))}
                  </ul>
                  <button className="secondary-button" onClick={downloadErrors} type="button">
                    <Download aria-hidden="true" /> Download error CSV
                  </button>
                </>
              ) : null}
              {preview.valid && !commit ? (
                <button
                  className="action-button"
                  disabled={busy}
                  onClick={commitImport}
                  type="button"
                >
                  Commit all valid rows
                </button>
              ) : null}
              {commit ? (
                <div className="form-status" role="status">
                  Committed atomically: {commit.created} created, {commit.updated} updated,{" "}
                  {commit.unchanged} unchanged.
                </div>
              ) : null}
            </>
          ) : (
            <EmptyState
              description="Choose a template-compatible CSV and validate it first."
              title="No preview yet."
            />
          )}
        </div>
      </section>
    </div>
  );
}
