import { formatDate, rupees, type InvoiceDetail, type RunDetail } from "@/lib/api";

const MATCHED_BY: Record<string, string> = {
  gstin: "matched by GSTIN",
  name: "matched by name only",
  alias: "matched by a known alias",
  none: "not in the vendor master",
};

const PO_HOW: Record<string, string> = {
  explicit: "quoted on the invoice",
  reviewer_confirmed: "confirmed by a reviewer",
  suggested: "suggested",
  none: "not quoted",
};

/** What the AI reader extracted, after code normalised and verified it. */
export function InvoiceRead({ invoice, detail }: { invoice: InvoiceDetail; detail: RunDetail }) {
  const facts: [string, React.ReactNode][] = [
    ["Vendor", <>{invoice.vendor?.name ?? invoice.vendor_name_raw ?? "–"} <span className="text-ink-2">({MATCHED_BY[invoice.vendor_match_method ?? "none"]})</span></>],
    ["Supplier GSTIN", invoice.vendor_gstin ?? "–"],
    ["Invoice number", invoice.invoice_number ?? "–"],
    ["Invoice date", formatDate(invoice.invoice_date)],
    ["Due date", formatDate(invoice.due_date)],
    ["Purchase order", invoice.po_number ? <>{invoice.po_number} <span className="text-ink-2">({PO_HOW[invoice.po_match_method ?? "none"]})</span></> : "None quoted"],
    ["Pay to", invoice.bank_account_masked ? `Account ${invoice.bank_account_masked}, IFSC ${invoice.bank_ifsc ?? "–"}` : "Not printed"],
    ["Document", detail.run.is_scanned ? "Scanned image (no text layer)" : "Text PDF"],
  ];
  const taxes: [string, string | null][] = [
    ["Taxable value", invoice.subtotal],
    ["CGST", invoice.cgst],
    ["SGST", invoice.sgst],
    ["IGST", invoice.igst],
  ];

  return (
    <div className="space-y-8">
      <dl className="grid grid-cols-[minmax(0,10rem)_minmax(0,1fr)] gap-x-6 border-t border-rule text-sm">
        {facts.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="border-b border-rule py-2 text-ink-2">{label}</dt>
            <dd className="border-b border-rule py-2 text-ink">{value}</dd>
          </div>
        ))}
      </dl>

      <table className="w-full text-sm">
        <caption className="pb-2 text-left font-semibold text-ink">Lines</caption>
        <thead>
          <tr className="border-y border-rule text-left text-ink-2">
            <th className="py-2 font-medium">Description</th>
            <th className="py-2 text-right font-medium">Qty</th>
            <th className="py-2 text-right font-medium">Rate</th>
            <th className="py-2 text-right font-medium">Amount</th>
          </tr>
        </thead>
        <tbody>
          {invoice.line_items.map((line, i) => (
            <tr key={i} className="border-b border-rule">
              <td className="py-2 pr-4 text-ink">
                {line.description}
                {line.item_code && <span className="block text-xs text-ink-2">{line.item_code}</span>}
              </td>
              <td className="figures py-2 text-right">{line.quantity} {line.uom}</td>
              <td className="figures py-2 text-right">{rupees(line.unit_price)}</td>
              <td className="figures py-2 text-right">{rupees(line.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          {taxes.filter(([, v]) => v && Number(v) !== 0).map(([label, value]) => (
            <tr key={label}>
              <td colSpan={3} className="pt-2 text-right text-ink-2">{label}</td>
              <td className="figures pt-2 text-right">{rupees(value)}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={3} className="pt-2 text-right font-semibold text-ink">Total</td>
            <td className="figures pt-2 text-right font-semibold text-ink">{rupees(invoice.total)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
