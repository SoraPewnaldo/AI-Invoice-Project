import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { PurchaseOrder, PurchaseOrderCreateInput } from "../types";

interface PurchaseOrdersPanelProps {
  purchaseOrders: PurchaseOrder[];
  onCreate: (payload: PurchaseOrderCreateInput) => Promise<void>;
  onDelete: (poId: number) => Promise<void>;
}

export function PurchaseOrdersPanel({
  purchaseOrders,
  onCreate,
  onDelete,
}: PurchaseOrdersPanelProps) {
  const [showForm, setShowForm] = useState(false);
  const [poNumber, setPoNumber] = useState("");
  const [vendorName, setVendorName] = useState("");
  const [issueDate, setIssueDate] = useState("2026-12-22");
  const [taxRate, setTaxRate] = useState("0.08");
  const [sku, setSku] = useState("");
  const [description, setDescription] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [unitPrice, setUnitPrice] = useState("100");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await onCreate({
        po_number: poNumber.trim(),
        vendor_name: vendorName.trim(),
        currency: "USD",
        issue_date: issueDate,
        tax_rate: Number(taxRate) || 0,
        line_items: [
          {
            sku: sku.trim() || undefined,
            description: description.trim(),
            quantity: Number(quantity) || 1,
            unit_price: Number(unitPrice) || 0,
          },
        ],
      });
      setPoNumber("");
      setVendorName("");
      setSku("");
      setDescription("");
      setShowForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create Purchase Order");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Purchase Order Records</h2>
          <p className="text-sm text-slate-500">
            Stored in SQL database and automatically indexed in ChromaDB for RAG reconciliation.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowForm((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" />
          {showForm ? "Cancel" : "New Purchase Order"}
        </button>
      </div>

      {showForm && (
        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="rounded-2xl border border-indigo-200 bg-indigo-50/40 p-5 shadow-xs"
        >
          <h3 className="mb-3 text-sm font-bold text-slate-900">Create Purchase Order</h3>
          {error && (
            <p className="mb-3 rounded-lg bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
              {error}
            </p>
          )}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <input
              required
              placeholder="PO Number (e.g. PO-2026-006)"
              value={poNumber}
              onChange={(e) => setPoNumber(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Vendor Name"
              value={vendorName}
              onChange={(e) => setVendorName(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              type="date"
              value={issueDate}
              onChange={(e) => setIssueDate(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              type="number"
              step="0.01"
              min="0"
              max="1"
              placeholder="Tax Rate (e.g. 0.08)"
              value={taxRate}
              onChange={(e) => setTaxRate(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              placeholder="SKU (optional)"
              value={sku}
              onChange={(e) => setSku(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Line Item Description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              type="number"
              min="1"
              step="1"
              placeholder="Qty"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              type="number"
              min="0"
              step="0.01"
              placeholder="Unit Price ($)"
              value={unitPrice}
              onChange={(e) => setUnitPrice(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
          </div>
          <div className="mt-4 flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {submitting ? "Saving & Indexing..." : "Create & Index in ChromaDB"}
            </button>
          </div>
        </form>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {purchaseOrders.map((po) => (
          <div key={po.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold text-indigo-700">{po.po_number}</span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold uppercase text-slate-600">
                    {po.status}
                  </span>
                </div>
                <h3 className="mt-1 text-base font-semibold text-slate-900">{po.vendor_name}</h3>
                <p className="text-xs text-slate-500">Issued {po.issue_date}</p>
              </div>

              <div className="text-right">
                <p className="font-mono text-base font-bold text-slate-900">
                  {po.currency} {po.total_amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                </p>
                <p className="text-[11px] text-slate-500">
                  Sub: {po.subtotal.toFixed(2)} | Tax: {po.tax_amount.toFixed(2)}
                </p>
              </div>
            </div>

            <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-3">
              {po.line_items.map((item) => (
                <div key={item.id} className="flex items-center justify-between text-xs text-slate-700">
                  <span>
                    <span className="font-mono text-slate-500">{item.sku || "ITEM"}</span>{" "}
                    {item.description} ({item.quantity} × ${item.unit_price.toFixed(2)})
                  </span>
                  <span className="font-mono font-medium">${item.line_total.toFixed(2)}</span>
                </div>
              ))}
            </div>

            <div className="mt-4 flex justify-end">
              <button
                type="button"
                onClick={() => void onDelete(po.id)}
                className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium text-rose-600 hover:bg-rose-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete PO
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
