"""S4: Is this a known, approved vendor? GSTIN first, then normalised name/alias (D-009).

Only a GSTIN match is strong enough to REJECT (e.g. a blocked vendor). A name-only match
can at most HOLD, because names are easy to imitate.
"""

from dataclasses import dataclass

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
        rules.append(RuleResult("VEN-STATUS", STAGE, "pass", f"Vendor status is active."))

    blocking = [r for r in rules if r.blocking]
    summary = f"{vendor.legal_name} ({vendor.code}) via {match.method}" + (
        f"; {', '.join(r.code for r in blocking)}" if blocking else "; active")
    return match, StageReport(STAGE, "Vendor check", rules, summary,
                              {"vendor_code": vendor.code, "vendor_name": vendor.legal_name, "match_method": match.method})
