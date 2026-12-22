"""S4: Is this a known, approved vendor? GSTIN first, then normalised name/alias (D-009).

Only a GSTIN match is strong enough to REJECT (e.g. a blocked vendor). A name-only match
can at most HOLD, because names are easy to imitate.
"""

from dataclasses import dataclass

from ..validators import normalise_account_number, normalise_ifsc
from .context import MasterData, NormInvoice, VendorRecord
from .parsing import normalise_name
from .results import RuleResult, StageReport

STAGE = "S4"
ACTION_VENDOR_MASTER = "Vendor-master team: verify the vendor's identity and registration before payment."


@dataclass
class VendorMatch:
    vendor: VendorRecord | None
    method: str  # gstin | name | alias | none


def find_vendor(inv: NormInvoice, master: MasterData) -> VendorMatch:
    if inv.vendor_gstin:
        for vendor in master.vendors:
            if inv.vendor_gstin in vendor.gstins:
                return VendorMatch(vendor, "gstin")
    name = normalise_name(inv.vendor_name)
    if name:
        for vendor in master.vendors:
            if normalise_name(vendor.legal_name) == name:
                return VendorMatch(vendor, "name")
        for vendor in master.vendors:
            if any(normalise_name(alias) == name for alias in vendor.aliases):
                return VendorMatch(vendor, "alias")
    return VendorMatch(None, "none")


def mask(account: str | None) -> str:
    """Show only the last 4 digits of a bank account (D-013)."""
    return f"••••{account[-4:]}" if account else "-"


def check_bank(inv: NormInvoice, vendor: VendorRecord) -> RuleResult:
    """EC-E (D-013): bank details on the invoice must match the vendor master EXACTLY (after format
    normalisation only, never fuzzy). One digit different is exactly what impersonation fraud looks like.
    A mismatch HOLDS even an otherwise perfect invoice; it is never a Reject, because vendors do change
    banks legitimately. The fix goes through a call-back to the KNOWN contact, not this invoice."""
    master_account = normalise_account_number(vendor.bank_account or "") or None
    master_ifsc = normalise_ifsc(vendor.bank_ifsc or "") or None
    if not inv.bank_account and not inv.bank_ifsc:
        return RuleResult("BANK-NOT-PRINTED", STAGE, "info",
                          "No bank details printed on the invoice; payment will go to the account in the vendor master.")
    if not master_account:
        return RuleResult("BANK-NO-MASTER", STAGE, "hold",
                          f"The invoice gives bank details, but no bank account is on file for {vendor.legal_name}.",
                          {"invoice_account": mask(inv.bank_account), "invoice_ifsc": inv.bank_ifsc},
                          "Vendor-master team: verify and record the vendor's bank details before payment.")
    differences = []
    if inv.bank_account and inv.bank_account != master_account:
        differences.append(f"account {mask(inv.bank_account)} vs {mask(master_account)} on file")
    if inv.bank_ifsc and inv.bank_ifsc != master_ifsc:
        differences.append(f"IFSC {inv.bank_ifsc} vs {master_ifsc} on file")
    evidence = {"invoice_account": mask(inv.bank_account), "master_account": mask(master_account),
                "invoice_ifsc": inv.bank_ifsc, "master_ifsc": master_ifsc}
    if differences:
        phone = vendor.known_contact_phone or "the contact in the vendor master"
        return RuleResult(
            "BANK-MISMATCH", STAGE, "hold",
            "Bank details on the invoice differ from the vendor master: " + "; ".join(differences) + ". "
            "Changed bank details are the most common sign of invoice fraud.",
            evidence,
            f"Do not pay. Call {vendor.legal_name} on {phone} (number on file, NOT any number on this invoice) to verify "
            "the change; update the vendor master only through the vendor-master process.",
        )
    return RuleResult("BANK-MATCH", STAGE, "pass",
                      f"Bank details match the vendor master (account {mask(master_account)}, IFSC {master_ifsc}).", evidence)


def check_vendor(inv: NormInvoice, master: MasterData) -> tuple[VendorMatch, StageReport]:
    match = find_vendor(inv, master)
    vendor = match.vendor
    rules: list[RuleResult] = []

    if vendor is None:
        rules.append(RuleResult(
            "VEN-UNKNOWN", STAGE, "hold",
            f"Vendor '{inv.vendor_name or '-'}' (GSTIN {inv.vendor_gstin or 'not printed'}) is not in the vendor master.",
            {"vendor_name": inv.vendor_name, "gstin": inv.vendor_gstin},
            "Vendor-master team: onboard the vendor or confirm the invoice is genuine.",
        ))
        return match, StageReport(STAGE, "Vendor check", rules, "Vendor not found in master data",
                                  {"match_method": "none"})

    # Name matched, but the invoice carries a GSTIN that is not registered to this vendor.
    if match.method != "gstin" and inv.vendor_gstin:
        rules.append(RuleResult(
            "VEN-GSTIN-NOT-ON-FILE", STAGE, "hold",
            f"Name matches {vendor.legal_name} ({vendor.code}), but GSTIN {inv.vendor_gstin} is not registered to them "
            f"(on file: {', '.join(vendor.gstins)}).",
            {"invoice_gstin": inv.vendor_gstin, "gstins_on_file": list(vendor.gstins)},
            ACTION_VENDOR_MASTER,
        ))
    elif match.method == "gstin":
        rules.append(RuleResult("VEN-MATCH", STAGE, "pass",
                                f"Identified as {vendor.legal_name} ({vendor.code}) by GSTIN {inv.vendor_gstin}.",
                                {"vendor_code": vendor.code, "method": "gstin"}))
    else:
        # A tax invoice must carry the supplier's GSTIN (needed to claim input tax credit).
        rules.append(RuleResult(
            "VEN-NO-GSTIN", STAGE, "hold",
            f"Matched {vendor.legal_name} ({vendor.code}) by {match.method} only: the supplier GSTIN is not printed, "
            "which a tax invoice requires for input tax credit.",
            {"vendor_code": vendor.code, "method": match.method},
            "AP clerk: request a GST-compliant invoice showing the supplier's GSTIN.",
        ))

    if vendor.status == "blocked":
        certain = match.method == "gstin"
        rules.append(RuleResult(
            "VEN-BLOCKED", STAGE, "reject" if certain else "hold",
            f"{vendor.legal_name} is BLOCKED in the vendor master." + ("" if certain else " (identified by name only, so held, not rejected)"),
            {"status": vendor.status, "match_method": match.method},
            "Do not pay. Return the invoice to the vendor; escalate to procurement." if certain else ACTION_VENDOR_MASTER,
        ))
    elif vendor.status == "inactive":
        rules.append(RuleResult(
            "VEN-INACTIVE", STAGE, "hold", f"{vendor.legal_name} is marked INACTIVE in the vendor master.",
            {"status": vendor.status}, "Procurement: confirm whether the vendor should be reactivated.",
        ))
    else:
        rules.append(RuleResult("VEN-STATUS", STAGE, "pass", "Vendor status is active."))

    rules.append(check_bank(inv, vendor))

    blocking = [r for r in rules if r.blocking]
    summary = f"{vendor.legal_name} ({vendor.code}) via {match.method}" + (
        f"; {', '.join(r.code for r in blocking)}" if blocking else "; active")
    return match, StageReport(STAGE, "Vendor check", rules, summary,
                              {"vendor_code": vendor.code, "vendor_name": vendor.legal_name, "match_method": match.method})
