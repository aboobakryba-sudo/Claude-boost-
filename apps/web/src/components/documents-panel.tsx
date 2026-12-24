import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  deleteApiV1DocumentsDocumentId,
  getApiV1Documents,
  postApiV1Documents,
  postApiV1DocumentsSearch,
  postApiV1DocumentsUpload,
} from "@/api/generated";
import type { DocumentSearchResult, DocumentSummary } from "@/api/generated";
import { unwrap } from "@/api/unwrap";

export const DocumentsPanel = () => {
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [results, setResults] = useState<DocumentSearchResult[]>([]);
  const [name, setName] = useState("");
  const [content, setContent] = useState("");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = async () => {
    const refreshed = await unwrap(getApiV1Documents({ throwOnError: true }));
    setDocuments(refreshed);
  };

  useEffect(() => {
    refresh().catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Chargement des documents impossible");
    });
  }, []);

  const importDocument = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !content.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        postApiV1Documents({
          body: { name: name.trim(), content },
          throwOnError: true,
        }),
      );
      setName("");
      setContent("");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Import impossible");
    } finally {
      setBusy(false);
    }
  };

  const uploadFile = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        postApiV1DocumentsUpload({
          body: { file },
          throwOnError: true,
        }),
      );
      setName("");
      setContent("");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Import impossible");
    } finally {
      setBusy(false);
    }
  };

  const search = async (event: FormEvent) => {
    event.preventDefault();
    if (!query.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const matches = await unwrap(
        postApiV1DocumentsSearch({ body: { query: query.trim() }, throwOnError: true }),
      );
      setResults(matches);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Recherche impossible");
    } finally {
      setBusy(false);
    }
  };

  const removeDocument = async (documentId: string) => {
    if (!window.confirm("Supprimer définitivement ce document ?")) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        deleteApiV1DocumentsDocumentId({ path: { document_id: documentId }, throwOnError: true }),
      );
      setResults((current) => current.filter((result) => result.document_id !== documentId));
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Suppression impossible");
    } finally {
      setBusy(false);
    }
  };

  return (
    <details className="rounded border p-3">
      <summary className="cursor-pointer text-sm font-medium">Mes documents · recherche locale</summary>
      <div className="mt-3 flex flex-col gap-4">
        <p className="text-xs text-gray-500">
          Formats TXT, Markdown, PDF, DOCX et PPTX. Extraction locale et documents limités à votre compte.
        </p>
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        <form onSubmit={importDocument} className="flex flex-col gap-2">
          <input
            aria-label="Nom du document"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Nom du document"
            className="rounded border p-2 text-sm"
          />
          <textarea
            aria-label="Contenu du document"
            value={content}
            onChange={(event) => setContent(event.target.value)}
            placeholder="Collez le texte ou importez un fichier TXT/Markdown"
            className="min-h-24 rounded border p-2 text-sm"
          />
          <input
            aria-label="Importer un fichier PDF, Word, PowerPoint, TXT ou Markdown"
            type="file"
            accept=".txt,.md,.markdown,.pdf,.docx,.pptx,text/plain,text/markdown,application/pdf"
            disabled={busy}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) {
                void uploadFile(file);
                event.target.value = "";
              }
            }}
            className="text-xs"
          />
          <button
            type="submit"
            disabled={busy || !name.trim() || !content.trim()}
            className="rounded border px-3 py-2 text-sm disabled:opacity-50"
          >
            Importer le document
          </button>
        </form>

        <form onSubmit={search} className="flex flex-col gap-2 sm:flex-row">
          <input
            aria-label="Rechercher dans mes documents"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Rechercher dans mes documents"
            className="min-w-0 flex-1 rounded border p-2 text-sm"
          />
          <button type="submit" disabled={busy || !query.trim()} className="rounded border px-3 py-2 text-sm disabled:opacity-50">
            Rechercher
          </button>
        </form>

        {results.length > 0 ? (
          <div className="flex flex-col gap-2" aria-live="polite">
            {results.map((result) => (
              <blockquote key={result.document_id} className="rounded bg-gray-50 p-2 text-sm">
                <p className="font-medium">
                  {result.name}
                  {result.location ? <span className="ml-2 text-xs font-normal text-gray-500">{result.location}</span> : null}
                </p>
                <p className="mt-1 text-gray-600">{result.excerpt}</p>
              </blockquote>
            ))}
          </div>
        ) : null}

        {documents.length > 0 ? (
          <ul className="flex flex-col gap-2">
            {documents.map((document) => (
              <li key={document.id} className="flex items-center justify-between gap-2 text-sm">
                <span className="min-w-0 break-words">{document.name}</span>
                <button
                  type="button"
                  onClick={() => removeDocument(document.id)}
                  disabled={busy}
                  className="shrink-0 text-xs text-red-700 underline disabled:opacity-50"
                >
                  Supprimer
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </details>
  );
};
