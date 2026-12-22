// Client for the FastAPI backend. Money arrives as exact decimal STRINGS and is only formatted here.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Verdict = "approve" | "hold" | "reject";
export type FinalOutcome = "approved" | "rejected" | "pending_review";
export type StageStatus = "pending" | "running" | "passed" | "flagged" | "failed" | "skipped";
export type RuleOutcome = "pass" | "info" | "hold" | "reject" | "skipped";

export interface Rule {
  code: string;
  outcome: RuleOutcome;
  message: string;
  evidence: Record<string, unknown>;
}

export interface Stage {
  code: string;
  name: string;
  seq: number;
  status: StageStatus;
  summary: string | null;
  skip_reason: string | null;
  duration_ms: number | null;
  output: Record<string, unknown>;
  rules: Rule[];
}

export interface RunSummary {
  id: number;
  display_id: string;
  status: "pending" | "running" | "completed";
  file_name: string;
  system_verdict: Verdict | null;
  final_outcome: FinalOutcome | null;
  next_action: string | null;
  explanation: string | null;
  explanation_source: "llm" | "template" | null;
  model_used: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface InvoiceDetail {
  document_type: string | null;
  vendor: { code: string; name: string } | null;
  vendor_name_raw: string | null;
  vendor_gstin: string | null;
  vendor_match_method: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  po_number: string | null;
  po_reference_raw: string | null;
  po_match_method: string | null;
  currency: string | null;
  subtotal: string | null;
  cgst: string | null;
  sgst: string | null;
  igst: string | null;
  tax_total: string | null;
  total: string | null;
  bank_account_masked: string | null;
  bank_ifsc: string | null;
  line_items: {
    description: string | null;
    item_code: string | null;
    quantity: string | null;
    uom: string | null;
    unit_price: string | null;
    amount: string | null;
  }[];
  is_approved: boolean;
}

export interface Review {
  action: "approve" | "reject" | "confirm_po";
  reviewer: string;
  note: string;
  at: string;
  po_number: string | null;
}

export interface LedgerRow {
  po_number: string;
  po_line: number;
  description: string;
  quantity: string;
  value: string;
  type: string;
  posted_by: string;
  at: string;
}

export interface RunDetail {
  run: RunSummary & { file_size: number; page_count: number | null; is_scanned: boolean | null; related_run_id: number | null };
  invoice: InvoiceDetail | null;
  stages: Stage[];
  reviews: Review[];
  review_checks: Rule[];
  ledger: LedgerRow[];
}

export interface RunListItem extends RunSummary {
  vendor_name: string | null;
  invoice_number: string | null;
  total: string | null;
  po_number: string | null;
  reasons: string[];
  duration_s: number | null;
}

export interface Sample {
  file: string;
  title: string;
  scenario: string;
  expected: "Approve" | "Hold" | "Reject";
  vendor: string;
  invoice_number: string | null;
  total: string;
  scanned: boolean;
}

export interface PoLineView {
  line_no: number;
  item_code: string | null;
  description: string;
  billing_basis: "quantity" | "value";
  uom: string;
  unit_price: string;
  gst_rate: string;
  ordered_qty: string;
  ordered_value: string;
  billed_qty: string;
  billed_value: string;
  open_qty: string;
  open_value: string;
  drawdowns: { run_id: number; display_id: string; quantity: string; value: string; posted_by: string }[];
}

export interface PurchaseOrderView {
  po_number: string;
  status: "open" | "closed" | "cancelled";
  is_recurring: boolean;
  po_date: string;
  buyer: string | null;
  currency: string;
  vendor: { code: string; name: string; status: string } | null;
  ordered_value: string;
  billed_value: string;
  lines: PoLineView[];
}

export interface Stats {
  by_outcome: Partial<Record<FinalOutcome, { count: number; value: string }>>;
  top_reasons: { code: string; runs: number }[];
  holds_released_by_reviewers: number;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep the generic message */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  samples: () => request<{ items: Sample[] }>("/samples"),
  runSample: (file: string) => request<{ id: number }>(`/samples/${encodeURIComponent(file)}/runs`, { method: "POST" }),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ id: number }>("/runs", { method: "POST", body: form });
  },
  run: (id: number | string) => request<RunDetail>(`/runs/${id}`),
  runs: (params: { outcome?: string; q?: string } = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]);
    return request<{ items: RunListItem[] }>(`/runs${qs.size ? `?${qs}` : ""}`);
  },
  stats: () => request<Stats>("/stats"),
  pos: () => request<{ items: PurchaseOrderView[] }>("/pos"),
  sampleUrl: (file: string) => `${API_URL}/samples/${encodeURIComponent(file)}`,
  review: (id: number | string, body: { action: string; reviewer: string; note: string; po_number?: string }) =>
    request<{ final_outcome: FinalOutcome; message: string; recheck: { code: string; message: string }[] }>(
      `/runs/${id}/review`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    ),
  eventsUrl: (id: number | string) => `${API_URL}/runs/${id}/events`,
  previewUrl: (id: number | string) => `${API_URL}/runs/${id}/preview.png`,
  fileUrl: (id: number | string) => `${API_URL}/runs/${id}/file`,
};

// ---- formatting ------------------------------------------------------------------------------

const inr = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** "4492260.00" -> "₹44,92,260.00" (Indian grouping). */
export function rupees(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "–";
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? `₹${inr.format(n)}` : "–";
}

/** Compact Indian amounts for tiles: 4562658.80 -> "₹45.63 L", 15000000 -> "₹1.50 Cr". */
export function rupeesCompact(value: string | number | null | undefined): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return "–";
  if (Math.abs(n) >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`;
  if (Math.abs(n) >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`;
  return rupees(n);
}

export function formatDate(value: string | null | undefined, withTime = false): string {
  if (!value) return "–";
  const d = new Date(value);
  return d.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export const OUTCOME_LABEL: Record<FinalOutcome, string> = {
  approved: "Approved",
  pending_review: "On hold",
  rejected: "Rejected",
};

export const VERDICT_LABEL: Record<Verdict, string> = { approve: "Approved", hold: "On hold", reject: "Rejected" };


/** Plain-language names for rule codes, for people who don't read rule codes. */
export const RULE_LABEL: Record<string, string> = {
  "FILE-INVALID": "Not a usable PDF",
  "DUP-FILE": "Same file already approved",
  "DOC-UNREADABLE": "Document unreadable",
  "EXT-FAILED": "Could not be read",
  "EXT-NOT-INVOICE": "Not an invoice",
  "EXT-MISSING-FIELD": "Required details missing",
  "EXT-FORMAT": "Details in the wrong format",
  "EXT-DATE-RANGE": "Implausible invoice date",
  "EXT-MATH": "Totals don't add up",
  "EXT-BILL-TO": "Billed to another company",
  "EXT-UNGROUNDED": "Possible misread",
  "EXT-LOW-CONFIDENCE": "Hard-to-read fields",
  "VEN-UNKNOWN": "Unknown vendor",
  "VEN-NO-GSTIN": "No supplier GSTIN",
  "VEN-GSTIN-NOT-ON-FILE": "GSTIN not on file",
  "VEN-BLOCKED": "Blocked vendor",
  "VEN-INACTIVE": "Inactive vendor",
  "BANK-MISMATCH": "Bank details changed",
  "BANK-NO-MASTER": "No bank details on file",
  "DUP-EXACT": "Duplicate of an approved invoice",
  "DUP-IN-QUEUE": "Copy already awaiting review",
  "DUP-NUMBER-CONFLICT": "Invoice number reused",
  "DUP-SUSPECT": "Suspected duplicate",
  "DUP-PERIOD": "Same month billed twice",
  "DUP-PERIOD-MISSING": "Service month not stated",
  "PO-MISSING": "No PO number",
  "PO-NOT-FOUND": "PO not found",
  "PO-CLOSED": "PO is closed",
  "PO-VENDOR-MISMATCH": "PO belongs to another vendor",
  "CUR-MISMATCH": "Wrong currency",
  "LINE-UNMATCHED": "Item not on the PO",
  "TOL-PRICE": "Price above tolerance",
  "TOL-UNDER": "Price unexpectedly low",
  "LEDGER-OVERRUN": "More than the PO allows",
  "LEDGER-CHANGED": "PO balance changed",
  "DUP-RACE": "Approved twice at once",
  "TAX-TYPE": "Wrong GST type",
  "TAX-RATE": "Wrong GST rate",
  "DEC-INCOMPLETE": "Checks incomplete",
};

export function ruleLabel(code: string): string {
  return RULE_LABEL[code] ?? code;
}

const VERDICT_PREFIX: Record<string, string> = { HOLD: "On hold: ", REJECT: "Rejected: ", APPROVE: "Approved: " };

/** Stage summaries come from the engine with rule codes in them ("via gstin; BANK-MISMATCH").
 *  Translate them for people: rule codes become plain labels, matching jargon becomes words. */
export function humanize(text: string | null | undefined): string {
  if (!text) return "";
  return text
    .replace(/^(HOLD|REJECT|APPROVE): /, (_, v: string) => VERDICT_PREFIX[v])
    .replace(/\bvia gstin\b/gi, "matched by GSTIN")
    .replace(/\bvia (name|alias)\b/gi, "matched by $1 only")
    .replace(/\b[A-Z]{2,}(?:-[A-Z]{2,})+\b/g, (code) => {
      const label = RULE_LABEL[code];
      return label ? label.charAt(0).toLowerCase() + label.slice(1) : code;
    })
    .replace(/^([a-z])/, (c) => c.toUpperCase());
}
