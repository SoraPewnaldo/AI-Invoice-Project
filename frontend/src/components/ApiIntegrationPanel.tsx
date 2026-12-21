import { useState } from "react";
import { Code2, Database, Search } from "lucide-react";

interface RagHit {
  id: string;
  document: string;
  metadata: Record<string, string | number | boolean>;
  distance: number | null;
}

export function ApiIntegrationPanel() {
  const [query, setQuery] = useState("Ergonomic chair or office supplies");
  const [collection, setCollection] = useState<"purchase_orders" | "vendor_policies" | "processed_invoices">(
    "purchase_orders"
  );
  const [hits, setHits] = useState<RagHit[]>([]);
  const [loading, setLoading] = useState(false);

  const runSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await fetch("/api/v1/integrations/rag-search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, collection, top_k: 3 }),
      });
      const data = (await res.json()) as { hits: RagHit[] };
      setHits(data.hits ?? []);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {/* External Integration API */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex items-center gap-2">
          <Code2 className="h-5 w-5 text-indigo-600" />
          <h2 className="text-base font-bold text-slate-900">External ERP Integration API</h2>
        </div>
        <p className="text-sm text-slate-600">
          Other applications can verify PDF invoices synchronously via REST and receive payment
          approval verdicts, structured extractions, and discrepancy reports.
        </p>

        <div className="mt-4 space-y-3">
          <div className="rounded-xl bg-slate-950 p-4 text-xs text-slate-100">
            <p className="mb-2 font-semibold text-emerald-400">
              POST /api/v1/integrations/verify (Base64 PDF + ERP Reference ID)
            </p>
            <pre className="overflow-x-auto leading-relaxed">{`curl -X POST http://localhost:8000/api/v1/integrations/verify \\
  -H "Content-Type: application/json" \\
  -d '{
    "filename": "vendor_invoice.pdf",
    "external_reference_id": "ERP-AP-9042",
    "pdf_base64": "<BASE64_ENCODED_PDF>"
  }'`}</pre>
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
            <p className="font-semibold text-slate-900">Interactive OpenAPI Docs</p>
            <p className="mt-1">
              Visit{" "}
              <a
                href="http://127.0.0.1:8000/docs"
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-indigo-600 underline"
              >
                http://127.0.0.1:8000/docs
              </a>{" "}
              for Swagger UI covering upload, PO CRUD, RAG search, and report export endpoints.
            </p>
          </div>
        </div>
      </div>

      {/* Live ChromaDB RAG Explorer */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex items-center gap-2">
          <Database className="h-5 w-5 text-indigo-600" />
          <h2 className="text-base font-bold text-slate-900">ChromaDB RAG Explorer</h2>
        </div>
        <p className="mb-4 text-sm text-slate-600">
          Query the semantic vector collections used by the LangGraph agent for fallback PO
          matching and accounting policy retrieval.
        </p>

        <form onSubmit={(e) => void runSearch(e)} className="flex flex-wrap gap-2">
          <select
            value={collection}
            onChange={(e) =>
              setCollection(
                e.target.value as "purchase_orders" | "vendor_policies" | "processed_invoices"
              )
            }
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700"
          >
            <option value="purchase_orders">purchase_orders</option>
            <option value="vendor_policies">vendor_policies</option>
            <option value="processed_invoices">processed_invoices</option>
          </select>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Semantic query..."
            className="min-w-44 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
          />
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            <Search className="h-3.5 w-3.5" />
            Search
          </button>
        </form>

        <div className="mt-4 space-y-2.5">
          {hits.length === 0 ? (
            <p className="text-xs text-slate-400">Run a search to inspect ChromaDB matches.</p>
          ) : (
            hits.map((hit) => (
              <div key={hit.id} className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-indigo-700">{hit.id}</span>
                  {hit.distance !== null && (
                    <span className="text-slate-500">distance: {hit.distance.toFixed(4)}</span>
                  )}
                </div>
                <p className="mt-1 text-slate-700">{hit.document}</p>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
