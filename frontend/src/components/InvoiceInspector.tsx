import { useState } from "react";
import {
  Bot,
  CheckCircle2,
  Download,
  FileText,
  GitBranch,
  Scale,
  Trash2,
  Wrench,
} from "lucide-react";
import { api } from "../api";
import type { InvoiceDetail } from "../types";
import { SeverityBadge, StatusBadge } from "./StatusBadge";

interface InvoiceInspectorProps {
  invoice: InvoiceDetail;
  onDelete: (invoiceId: string) => Promise<void>;
}

type InspectorTab = "reconciliation" | "items" | "trace" | "markdown";

function formatMoney(value: number | null, currency: string): string {
  if (value === null || value === undefined) return "Missing";
  return `${currency} ${value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function InvoiceInspector({ invoice, onDelete }: InvoiceInspectorProps) {
  const [tab, setTab] = useState<InspectorTab>("reconciliation");
  const { discrepancy_report: report, extracted_data: extracted, matched_po: po } = invoice;

  return (
    <div className="rounded-2xl border border-slate-200 bg-white shadow-sm">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 p-5">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-lg font-bold text-slate-900">
              {invoice.invoice_number || invoice.filename}
            </h2>
            <StatusBadge status={invoice.status} />
            <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
              LLM: {invoice.llm_provider_used}
            </span>
            <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
              Confidence: {Math.round(invoice.confidence_score * 100)}%
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            {invoice.vendor_name || "Unknown Vendor"} &bull; File:{" "}
            <span className="font-mono text-xs">{invoice.filename}</span>
            {report.matched_po_number ? (
              <>
                {" "}
                &bull; Matched PO:{" "}
                <span className="font-semibold text-slate-800">{report.matched_po_number}</span> (
                {report.po_match_method})
              </>
            ) : null}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.getReportDownloadUrl(invoice.id, "markdown")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Report .MD
          </a>
          <a
            href={api.getReportDownloadUrl(invoice.id, "json")}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <FileText className="h-3.5 w-3.5" />
            Report JSON
          </a>
          <button
            type="button"
            onClick={() => void onDelete(invoice.id)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete
          </button>
        </div>
      </div>

      {/* Executive Summary Banner */}
      <div
        className={`border-b border-slate-200 px-5 py-4 ${
          invoice.status === "matched"
            ? "bg-emerald-50/50"
            : invoice.status === "flagged"
              ? "bg-rose-50/50"
              : "bg-amber-50/50"
        }`}
      >
        <p className="text-sm font-medium text-slate-900">{report.summary}</p>
        <p className="mt-1 text-xs text-slate-600">
          <span className="font-semibold">Recommended Action:</span> {report.recommended_action}
        </p>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 border-b border-slate-200 px-5 pt-2">
        {(
          [
            { id: "reconciliation", label: `Reconciliation (${report.discrepancy_count})`, icon: Scale },
            { id: "items", label: "Line Items & Raw PDF", icon: FileText },
            { id: "trace", label: `LangGraph Trace (${invoice.processing_trace.length})`, icon: GitBranch },
            { id: "markdown", label: "Generated Report", icon: Bot },
          ] as const
        ).map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-semibold transition ${
              tab === id
                ? "border-indigo-600 text-indigo-700"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      <div className="p-5">
        {tab === "reconciliation" && (
          <div className="space-y-6">
            {/* Side-by-side comparison */}
            <div className="overflow-hidden rounded-xl border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-bold uppercase tracking-wider text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Field</th>
                    <th className="px-4 py-3">Extracted Invoice</th>
                    <th className="px-4 py-3">Matched Purchase Order</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700">Vendor Name</td>
                    <td className="px-4 py-2.5 text-slate-900">
                      {extracted.vendor_name || <span className="text-rose-600">Missing</span>}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">
                      {po?.vendor_name || <span className="text-slate-400">No PO matched</span>}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700">Invoice / PO #</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-900">
                      Inv: {extracted.invoice_number || "Missing"} | Ref PO:{" "}
                      {extracted.po_number || "Missing"}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-700">
                      {po?.po_number || "N/A"}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700">Issue Date</td>
                    <td className="px-4 py-2.5 text-slate-900">
                      {extracted.invoice_date || <span className="text-amber-600">Missing</span>}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">{po?.issue_date || "N/A"}</td>
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700">Subtotal</td>
                    <td className="px-4 py-2.5 font-mono text-slate-900">
                      {formatMoney(extracted.subtotal, extracted.currency)}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">
                      {po ? formatMoney(po.subtotal, po.currency) : "N/A"}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-4 py-2.5 font-medium text-slate-700">Tax Amount</td>
                    <td className="px-4 py-2.5 font-mono text-slate-900">
                      {formatMoney(extracted.tax_amount, extracted.currency)}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">
                      {po ? formatMoney(po.tax_amount, po.currency) : "N/A"}
                    </td>
                  </tr>
                  <tr className="bg-slate-50/70 font-semibold">
                    <td className="px-4 py-2.5 text-slate-900">Grand Total</td>
                    <td className="px-4 py-2.5 font-mono text-slate-900">
                      {formatMoney(extracted.total_amount, extracted.currency)}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-900">
                      {po ? formatMoney(po.total_amount, po.currency) : "N/A"}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            {/* Discrepancy Findings */}
            <div>
              <h3 className="mb-3 text-sm font-bold text-slate-900">
                Flagged Discrepancies & Validation Findings
              </h3>
              {report.findings.length === 0 ? (
                <div className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
                  <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
                  All required fields, line items, taxes, and totals match the Purchase Order.
                </div>
              ) : (
                <div className="space-y-3">
                  {report.findings.map((finding, idx) => (
                    <div
                      key={`${finding.code}-${finding.field}-${idx}`}
                      className="rounded-xl border border-slate-200 bg-slate-50/60 p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <SeverityBadge severity={finding.severity} />
                          <span className="font-mono text-xs font-bold text-slate-800">
                            {finding.code}
                          </span>
                          <span className="text-xs text-slate-500">({finding.field})</span>
                        </div>
                        <div className="flex items-center gap-2 text-xs">
                          <span className="rounded bg-white px-2 py-0.5 text-slate-600 ring-1 ring-slate-200">
                            Expected: <strong>{finding.expected_value || "N/A"}</strong>
                          </span>
                          <span className="rounded bg-white px-2 py-0.5 text-slate-900 ring-1 ring-slate-200">
                            Actual: <strong>{finding.actual_value || "N/A"}</strong>
                          </span>
                        </div>
                      </div>
                      <p className="mt-2 text-sm text-slate-700">{finding.explanation}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "items" && (
          <div className="space-y-6">
            <div>
              <h3 className="mb-2 text-sm font-bold text-slate-900">Extracted Line Items</h3>
              {extracted.line_items.length === 0 ? (
                <p className="text-sm text-slate-500">No structured line items extracted.</p>
              ) : (
                <div className="overflow-hidden rounded-xl border border-slate-200">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-bold uppercase text-slate-600">
                      <tr>
                        <th className="px-4 py-2.5">SKU</th>
                        <th className="px-4 py-2.5">Description</th>
                        <th className="px-4 py-2.5 text-right">Qty</th>
                        <th className="px-4 py-2.5 text-right">Unit Price</th>
                        <th className="px-4 py-2.5 text-right">Line Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {extracted.line_items.map((item, idx) => (
                        <tr key={`${item.description}-${idx}`}>
                          <td className="px-4 py-2 font-mono text-xs text-slate-600">
                            {item.sku || "—"}
                          </td>
                          <td className="px-4 py-2 text-slate-900">{item.description}</td>
                          <td className="px-4 py-2 text-right font-mono">{item.quantity ?? "—"}</td>
                          <td className="px-4 py-2 text-right font-mono">
                            {item.unit_price !== null ? item.unit_price.toFixed(2) : "—"}
                          </td>
                          <td className="px-4 py-2 text-right font-mono font-medium">
                            {item.line_total !== null ? item.line_total.toFixed(2) : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div>
              <h3 className="mb-2 text-sm font-bold text-slate-900">Raw Extracted PDF Text</h3>
              <pre className="max-h-72 overflow-auto rounded-xl border border-slate-200 bg-slate-950 p-4 text-xs leading-relaxed text-slate-100">
                {invoice.raw_text || "(No text extracted)"}
              </pre>
            </div>
          </div>
        )}

        {tab === "trace" && (
          <div className="space-y-5">
            <div className="space-y-3">
              {invoice.processing_trace.map((step, idx) => (
                <div
                  key={`${step.step}-${idx}`}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">
                        {idx + 1}
                      </span>
                      <span className="font-mono text-sm font-bold text-slate-900">{step.step}</span>
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        step.status === "warning"
                          ? "bg-amber-100 text-amber-800"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      {step.status}
                    </span>
                  </div>
                  <p className="mt-2 text-sm text-slate-700">{step.detail}</p>
                  {step.tool_calls.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {step.tool_calls.map((tc, tIdx) => (
                        <span
                          key={`${tc}-${tIdx}`}
                          className="inline-flex items-center gap-1 rounded-md bg-slate-900 px-2 py-1 font-mono text-[11px] text-emerald-300"
                        >
                          <Wrench className="h-3 w-3" />
                          {tc}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>

            {report.rag_policies_applied.length > 0 && (
              <div>
                <h4 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-600">
                  ChromaDB RAG Policies Applied
                </h4>
                <ul className="space-y-1.5 rounded-xl border border-slate-200 bg-white p-3 text-xs text-slate-700">
                  {report.rag_policies_applied.map((policy, idx) => (
                    <li key={idx} className="leading-relaxed">
                      &bull; {policy}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {tab === "markdown" && (
          <pre className="max-h-[28rem] overflow-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-relaxed text-slate-800">
            {invoice.report_markdown}
          </pre>
        )}
      </div>
    </div>
  );
}
