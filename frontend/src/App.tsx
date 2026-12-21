import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Bot,
  CheckCircle2,
  ClipboardList,
  Code2,
  FileCheck2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { api } from "./api";
import { ApiIntegrationPanel } from "./components/ApiIntegrationPanel";
import { InvoiceInspector } from "./components/InvoiceInspector";
import { PurchaseOrdersPanel } from "./components/PurchaseOrdersPanel";
import { StatusBadge } from "./components/StatusBadge";
import { UploadPanel } from "./components/UploadPanel";
import type {
  HealthStatus,
  InvoiceDetail,
  InvoiceSummary,
  PurchaseOrder,
  PurchaseOrderCreateInput,
  SampleInfo,
} from "./types";

type ActiveTab = "invoices" | "purchase-orders" | "integrations";

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("invoices");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [samples, setSamples] = useState<SampleInfo[]>([]);
  const [invoices, setInvoices] = useState<InvoiceSummary[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([]);
  const [selectedInvoice, setSelectedInvoice] = useState<InvoiceDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    try {
      setError(null);
      const [healthData, sampleList, invoiceList, poList] = await Promise.all([
        api.getHealth(),
        api.listSamples(),
        api.listInvoices(),
        api.listPurchaseOrders(),
      ]);
      setHealth(healthData);
      setSamples(sampleList);
      setInvoices(invoiceList);
      setPurchaseOrders(poList);

      const firstInvoice = invoiceList[0];
      if (firstInvoice) {
        const detail = await api.getInvoiceDetail(firstInvoice.id);
        setSelectedInvoice((prev) => prev ?? detail);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect to FastAPI backend on port 8000."
      );
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const handleSelectInvoice = async (invoiceId: string) => {
    try {
      const detail = await api.getInvoiceDetail(invoiceId);
      setSelectedInvoice(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load invoice detail.");
    }
  };

  const handleUploadFile = async (file: File) => {
    setIsProcessing(true);
    setError(null);
    try {
      const detail = await api.uploadInvoicePdf(file);
      setSelectedInvoice(detail);
      const [invoiceList, healthData] = await Promise.all([
        api.listInvoices(),
        api.getHealth(),
      ]);
      setInvoices(invoiceList);
      setHealth(healthData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF upload failed.");
    } finally {
      setIsProcessing(false);
    }
  };

  const handleRunSample = async (filename: string) => {
    setIsProcessing(true);
    setError(null);
    try {
      const detail = await api.analyzeSampleInvoice(filename);
      setSelectedInvoice(detail);
      const [invoiceList, healthData] = await Promise.all([
        api.listInvoices(),
        api.getHealth(),
      ]);
      setInvoices(invoiceList);
      setHealth(healthData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sample analysis failed.");
    } finally {
      setIsProcessing(false);
    }
  };

  const handleDeleteInvoice = async (invoiceId: string) => {
    try {
      await api.deleteInvoice(invoiceId);
      const remaining = invoices.filter((inv) => inv.id !== invoiceId);
      setInvoices(remaining);
      if (selectedInvoice?.id === invoiceId) {
        const nextItem = remaining[0];
        if (nextItem) {
          setSelectedInvoice(await api.getInvoiceDetail(nextItem.id));
        } else {
          setSelectedInvoice(null);
        }
      }
      setHealth(await api.getHealth());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete invoice failed.");
    }
  };

  const handleCreatePO = async (payload: PurchaseOrderCreateInput) => {
    await api.createPurchaseOrder(payload);
    const [poList, healthData] = await Promise.all([
      api.listPurchaseOrders(),
      api.getHealth(),
    ]);
    setPurchaseOrders(poList);
    setHealth(healthData);
  };

  const handleDeletePO = async (poId: number) => {
    await api.deletePurchaseOrder(poId);
    const [poList, healthData] = await Promise.all([
      api.listPurchaseOrders(),
      api.getHealth(),
    ]);
    setPurchaseOrders(poList);
    setHealth(healthData);
  };

  const filteredInvoices =
    statusFilter === "all"
      ? invoices
      : invoices.filter((inv) => inv.status === statusFilter);

  const matchedCount = invoices.filter((i) => i.status === "matched").length;
  const flaggedCount = invoices.filter((i) => i.status === "flagged").length;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Navbar */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900">
                AI Invoice Intelligence Agent
              </h1>
              <p className="text-xs text-slate-500">
                LangGraph &bull; ChromaDB RAG &bull; Purchase Order Reconciliation
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {health ? (
              <>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 ring-1 ring-emerald-600/20">
                  <Activity className="h-3.5 w-3.5" />
                  LLM: {health.active_llm_provider}
                </span>
                <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                  DB: {health.database_dialect} &bull; {health.purchase_order_count} POs
                </span>
              </>
            ) : (
              <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-700">
                Connecting...
              </span>
            )}
            <button
              type="button"
              onClick={() => void loadWorkspace()}
              aria-label="Refresh workspace"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="mx-auto flex max-w-7xl gap-2 px-4 sm:px-6">
          {(
            [
              { id: "invoices", label: "Invoice Workspace", icon: FileCheck2 },
              { id: "purchase-orders", label: `Purchase Orders (${purchaseOrders.length})`, icon: ClipboardList },
              { id: "integrations", label: "API & RAG Explorer", icon: Code2 },
            ] as const
          ).map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`inline-flex items-center gap-2 border-b-2 px-3 py-3 text-xs font-semibold transition ${
                activeTab === id
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-800">
            {error}
          </div>
        )}

        {/* KPI Cards */}
        <section className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Processed Invoices
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{invoices.length}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Matched & Approved
              </p>
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            </div>
            <p className="mt-1 text-2xl font-bold text-emerald-700">{matchedCount}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Flagged Discrepancies
              </p>
              <ShieldAlert className="h-4 w-4 text-rose-600" />
            </div>
            <p className="mt-1 text-2xl font-bold text-rose-700">{flaggedCount}</p>
          </div>
        </section>

        {activeTab === "invoices" && (
          <div className="space-y-6">
            <UploadPanel
              samples={samples}
              isProcessing={isProcessing}
              onUploadFile={handleUploadFile}
              onRunSample={handleRunSample}
            />

            <div className="grid gap-6 lg:grid-cols-12">
              {/* Left Invoice Queue */}
              <div className="lg:col-span-4">
                <div className="rounded-2xl border border-slate-200 bg-white shadow-sm">
                  <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
                    <h2 className="text-sm font-bold text-slate-900">Invoice Queue</h2>
                    <select
                      aria-label="Filter invoices by status"
                      value={statusFilter}
                      onChange={(e) => setStatusFilter(e.target.value)}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-xs font-medium text-slate-700"
                    >
                      <option value="all">All ({invoices.length})</option>
                      <option value="matched">Matched ({matchedCount})</option>
                      <option value="flagged">Flagged ({flaggedCount})</option>
                    </select>
                  </div>

                  {filteredInvoices.length === 0 ? (
                    <div className="p-6 text-center text-xs text-slate-500">
                      No invoices yet. Upload a PDF or click a 1-click sample scenario above.
                    </div>
                  ) : (
                    <ul className="divide-y divide-slate-100">
                      {filteredInvoices.map((inv) => {
                        const isSelected = selectedInvoice?.id === inv.id;
                        return (
                          <li key={inv.id}>
                            <button
                              type="button"
                              onClick={() => void handleSelectInvoice(inv.id)}
                              className={`w-full px-4 py-3 text-left transition ${
                                isSelected ? "bg-indigo-50/80" : "hover:bg-slate-50"
                              }`}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="truncate text-sm font-semibold text-slate-900">
                                  {inv.invoice_number || inv.filename}
                                </span>
                                <StatusBadge status={inv.status} />
                              </div>
                              <p className="mt-1 truncate text-xs text-slate-600">
                                {inv.vendor_name || "Unknown Vendor"}
                              </p>
                              <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                                <span>PO: {inv.matched_po_number || inv.po_number_ref || "None"}</span>
                                <span className="font-mono font-semibold text-slate-800">
                                  {inv.total_amount !== null
                                    ? `${inv.currency} ${inv.total_amount.toFixed(2)}`
                                    : "Amount N/A"}
                                </span>
                              </div>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </div>

              {/* Right Invoice Inspector */}
              <div className="lg:col-span-8">
                {selectedInvoice ? (
                  <InvoiceInspector
                    invoice={selectedInvoice}
                    onDelete={handleDeleteInvoice}
                  />
                ) : (
                  <div className="flex min-h-64 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center">
                    <FileCheck2 className="mb-3 h-10 w-10 text-slate-300" />
                    <p className="text-sm font-semibold text-slate-700">
                      Select or process an invoice to inspect reconciliation details
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      You will see extracted fields, PO comparison, discrepancy flags, and LangGraph tool traces.
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === "purchase-orders" && (
          <PurchaseOrdersPanel
            purchaseOrders={purchaseOrders}
            onCreate={handleCreatePO}
            onDelete={handleDeletePO}
          />
        )}

        {activeTab === "integrations" && <ApiIntegrationPanel />}
      </main>
    </div>
  );
}

export default App;
