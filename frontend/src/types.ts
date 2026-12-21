export interface ExtractedLineItem {
  sku: string | null;
  description: string;
  quantity: number | null;
  unit_price: number | null;
  line_total: number | null;
}

export interface ExtractedInvoiceData {
  vendor_name: string | null;
  vendor_tax_id: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  po_number: string | null;
  currency: string;
  subtotal: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  line_items: ExtractedLineItem[];
  interpretation_notes: string;
  confidence_score: number;
}

export interface DiscrepancyFinding {
  code: string;
  severity: "critical" | "warning" | "info";
  field: string;
  expected_value: string | null;
  actual_value: string | null;
  explanation: string;
}

export interface DiscrepancyReport {
  overall_status: "matched" | "flagged" | "needs_review";
  summary: string;
  matched_po_number: string | null;
  po_match_method: string;
  discrepancy_count: number;
  critical_count: number;
  warning_count: number;
  total_variance: number | null;
  findings: DiscrepancyFinding[];
  recommended_action: string;
  rag_policies_applied: string[];
}

export interface AgentTraceStep {
  step: string;
  status: "completed" | "skipped" | "warning";
  detail: string;
  tool_calls: string[];
}

export interface POLineItem {
  id: number;
  sku: string | null;
  description: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface PurchaseOrder {
  id: number;
  po_number: string;
  vendor_name: string;
  vendor_tax_id: string | null;
  currency: string;
  issue_date: string;
  expected_delivery_date: string | null;
  subtotal: number;
  tax_amount: number;
  total_amount: number;
  status: string;
  notes: string | null;
  created_at: string;
  line_items: POLineItem[];
}

export interface PurchaseOrderCreateInput {
  po_number: string;
  vendor_name: string;
  vendor_tax_id?: string;
  currency: string;
  issue_date: string;
  tax_rate: number;
  notes?: string;
  line_items: Array<{
    sku?: string;
    description: string;
    quantity: number;
    unit_price: number;
  }>;
}

export interface InvoiceSummary {
  id: string;
  filename: string;
  status: string;
  vendor_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  po_number_ref: string | null;
  currency: string;
  total_amount: number | null;
  confidence_score: number;
  llm_provider_used: string;
  discrepancy_count: number;
  matched_po_number: string | null;
  created_at: string;
}

export interface InvoiceDetail {
  id: string;
  filename: string;
  status: string;
  vendor_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  po_number_ref: string | null;
  currency: string;
  subtotal: number | null;
  tax_amount: number | null;
  total_amount: number | null;
  confidence_score: number;
  llm_provider_used: string;
  external_reference_id: string | null;
  raw_text: string;
  extracted_data: ExtractedInvoiceData;
  matched_po: PurchaseOrder | null;
  discrepancy_report: DiscrepancyReport;
  report_markdown: string;
  processing_trace: AgentTraceStep[];
  created_at: string;
  updated_at: string;
}

export interface SampleInfo {
  filename: string;
  label: string;
  scenario: string;
  expected_outcome: string;
}

export interface HealthStatus {
  status: string;
  app_name: string;
  version: string;
  database_dialect: string;
  active_llm_provider: string;
  configured_llm_mode: string;
  chroma_collections: Record<string, number>;
  purchase_order_count: number;
  invoice_count: number;
}
