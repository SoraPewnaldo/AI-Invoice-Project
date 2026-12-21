import type {
  HealthStatus,
  InvoiceDetail,
  InvoiceSummary,
  PurchaseOrder,
  PurchaseOrderCreateInput,
  SampleInfo,
} from "./types";

const API_BASE = "/api/v1";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, init);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) {
        message = body.detail;
      }
    } catch {
      // keep default status error message
    }
    throw new Error(message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  getHealth: (): Promise<HealthStatus> => requestJson<HealthStatus>("/health"),

  listSamples: (): Promise<SampleInfo[]> => requestJson<SampleInfo[]>("/samples"),

  listInvoices: (status?: string): Promise<InvoiceSummary[]> => {
    const qs = status && status !== "all" ? `?status=${encodeURIComponent(status)}` : "";
    return requestJson<InvoiceSummary[]>(`/invoices${qs}`);
  },

  getInvoiceDetail: (invoiceId: string): Promise<InvoiceDetail> =>
    requestJson<InvoiceDetail>(`/invoices/${encodeURIComponent(invoiceId)}`),

  uploadInvoicePdf: (file: File): Promise<InvoiceDetail> => {
    const form = new FormData();
    form.append("file", file);
    return requestJson<InvoiceDetail>("/invoices/upload", {
      method: "POST",
      body: form,
    });
  },

  analyzeSampleInvoice: (filename: string): Promise<InvoiceDetail> =>
    requestJson<InvoiceDetail>(`/invoices/analyze-sample/${encodeURIComponent(filename)}`, {
      method: "POST",
    }),

  deleteInvoice: (invoiceId: string): Promise<void> =>
    requestJson<void>(`/invoices/${encodeURIComponent(invoiceId)}`, {
      method: "DELETE",
    }),

  getReportDownloadUrl: (invoiceId: string, format: "markdown" | "json"): string =>
    `${API_BASE}/invoices/${encodeURIComponent(invoiceId)}/report?format=${format}`,

  listPurchaseOrders: (): Promise<PurchaseOrder[]> =>
    requestJson<PurchaseOrder[]>("/purchase-orders"),

  createPurchaseOrder: (payload: PurchaseOrderCreateInput): Promise<PurchaseOrder> =>
    requestJson<PurchaseOrder>("/purchase-orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deletePurchaseOrder: (poId: number): Promise<void> =>
    requestJson<void>(`/purchase-orders/${poId}`, {
      method: "DELETE",
    }),
};
