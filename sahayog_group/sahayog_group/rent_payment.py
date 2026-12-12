"""Rent payment generation on Payment Entry (replaces Rent Payment Schedule).

BRD flow kept, without the duplicate Schedule document:
monthly cron / manual generation creates a draft Payment Entry per landlord
with gross/GST/TDS/net calculation (including rent increments), Admin uploads
and reviewer verifies the landlord invoice for NEFT/GST rows, and submit is
blocked until the invoice is Verified. Payment Entries are the single
payment document; duplicate creation per period is prevented by reference_no.
"""

from calendar import month_name

import frappe
from frappe import _
from frappe.utils import flt, getdate, now_datetime, nowdate

ADMIN_PORTAL_ROLES = {"System Manager", "Compliance Master", "Compliance Executive", "Compliance User"}
REVIEWER_ROLES = {"System Manager", "Compliance Master", "Compliance Checker"}
GENERATOR_ROLES = ADMIN_PORTAL_ROLES | REVIEWER_ROLES

MONTH_NUMBERS = {name: i for i, name in enumerate(month_name) if name}


def _ensure_role(allowed_roles):
	if not (set(frappe.get_roles()) & allowed_roles):
		frappe.throw(_("You are not authorized to perform this action."), frappe.PermissionError)


def _effective_monthly_rent(comp, period_date):
	"""Revised rent effective on period_date from the increment schedule (BRD Sec 9)."""
	period_date = getdate(period_date)
	best = None
	for row in comp.get("rent_increments") or []:
		if row.effective_from and getdate(row.effective_from) <= period_date:
			if best is None or getdate(row.effective_from) > getdate(best.effective_from):
				best = row
	if best and flt(best.revised_monthly_rent) > 0:
		return flt(best.revised_monthly_rent)
	return flt(comp.monthly_rent)


def _row_amounts(row, effective_rent, invoice_amount=None):
	"""Return (gross_rent, gst_amount, tds_amount, net_payable) for a landlord row."""
	gross = round(flt(effective_rent) * (flt(row.share_ratio or 100.0) / 100.0), 2)

	if row.tds_applicable:
		rate = flt(row.tds_rate) or 10.0
		tds = round(gross * (rate / 100.0), 2)
	else:
		tds = 0.0

	gst = 0.0
	if row.gst_applicable and row.landlord_gstin:
		if invoice_amount is not None and flt(invoice_amount):
			gst = round(max(0.0, flt(invoice_amount) - gross), 2)
		else:
			gst = round(gross * 0.18, 2)

	net = round(gross + gst - tds, 2)
	return gross, gst, tds, net


def _requires_invoice(row):
	return row.payment_mode == "External Bank - NEFT" or bool(row.gst_applicable)


def _mode_of_payment_for(row):
	"""ERPNext Mode of Payment for generation, tolerant of site setup.

	Rent modes are the Mode of Payment documents themselves ("Sahayog
	Savings Account" / "External Bank - NEFT", ensured by patch), so the
	rent entry's mode_of_payment carries the BRD payment mode. Until that
	patch has run on a site, fall back to standard modes instead of
	failing link validation.
	"""
	preferred = row.payment_mode or ""
	if preferred and frappe.db.exists("Mode of Payment", preferred):
		return preferred
	for fallback in ("Wire Transfer", "Bank", "Cash"):
		if frappe.db.exists("Mode of Payment", fallback):
			return fallback
	return None


def _generate_for_compliance(compliance_name, month, year):
	comp = frappe.get_doc("Compliance", compliance_name)
	if not comp.is_rent:
		frappe.throw(_("{0} is not marked as Rent & Lease.").format(compliance_name))

	month_num = MONTH_NUMBERS.get(month)
	if not month_num:
		frappe.throw(_("Invalid rent month: {0}").format(month))
	posting_date = getdate(f"{year}-{month_num:02d}-01")
	effective_rent = _effective_monthly_rent(comp, posting_date)

	company = comp.company
	paid_from = (
		frappe.db.get_value("Company", company, "default_cash_account")
		or frappe.db.get_value("Account", {"account_name": "Cash", "company": company, "is_group": 0}, "name")
	)
	paid_to = (
		frappe.db.get_value("Account", {"account_name": "Landlord Payable", "company": company, "is_group": 0}, "name")
		or frappe.db.get_value("Company", company, "default_payable_account")
	)
	if not paid_from or not paid_to:
		frappe.throw(_("Default cash/payable account not found for company {0}.").format(company))

	created, skipped = [], []
	for row in comp.get("landlords") or []:
		supplier = row.supplier or row.landlord_name
		if not supplier:
			continue
		gross, gst, tds, net = _row_amounts(row, effective_rent)
		if net <= 0 and gross <= 0:
			continue

		reference_no = f"RENT:{comp.name}:{month}:{year}:{supplier}"
		existing = frappe.db.exists(
			"Payment Entry",
			{
				"compliance": comp.name,
				"party_type": "Supplier",
				"party": supplier,
				"reference_no": reference_no,
				"docstatus": ["!=", 2],
			},
		)
		if existing:
			skipped.append(existing)
			continue

		pe = frappe.get_doc({
			"doctype": "Payment Entry",
			"payment_type": "Pay",
			"party_type": "Supplier",
			"party": supplier,
			"company": company,
			"posting_date": posting_date,
			"paid_from": paid_from,
			"paid_to": paid_to,
			"paid_amount": net,
			"received_amount": net,
			"reference_no": reference_no,
			"reference_date": posting_date,
			"mode_of_payment": _mode_of_payment_for(row),
			"compliance": comp.name,
			"cost_center": comp.branch,
			"remarks": f"Rent {month} {year} | {comp.name} | {supplier} | Gross {gross} TDS {tds} GST {gst} Net {net}",
			"rent_month": month,
			"rent_year": int(year),
			"rent_payment_mode": row.payment_mode or "",
			"rent_gst_applicable": 1 if row.gst_applicable else 0,
			"rent_gross_amount": gross,
			"rent_gst_amount": gst,
			"rent_tds_amount": tds,
			"rent_net_payable": net,
			"rent_invoice_status": "Pending" if _requires_invoice(row) else "Not Required",
		})
		pe.setup_party_account_field()
		pe.set_missing_values()
		pe.set_missing_ref_details()
		pe.flags.ignore_permissions = True
		pe.insert(ignore_permissions=True)
		created.append(pe.name)

	return {"created": created, "skipped": skipped}


@frappe.whitelist()
def generate_rent_payment_entries(compliance_name, month=None, year=None):
	"""Create draft Payment Entries for one Rent Compliance + month (manual button)."""
	_ensure_role(GENERATOR_ROLES)
	today = getdate()
	month = month or month_name[today.month]
	year = int(year or today.year)
	return _generate_for_compliance(compliance_name, month, year)


def generate_all_rent_payment_entries():
	"""Monthly cron: draft Payment Entries for all active rent compliances."""
	today = getdate()
	month, year = month_name[today.month], today.year
	rent_compliances = frappe.get_all(
		"Compliance", filters={"is_rent": 1, "is_active": 1}, pluck="name"
	)
	count = 0
	for c_name in rent_compliances:
		try:
			result = _generate_for_compliance(c_name, month, year)
			count += len(result["created"])
		except Exception:
			frappe.logger("rent_payment").error(
				f"Failed to generate rent payment entries for {c_name}", exc_info=True
			)
	return count


def validate_rent_payment_on_submit(doc, method=None):
	"""Block submitting a rent Payment Entry before its invoice is Verified (BRD Sec 6).

	Registered on Payment Entry `validate` (not on_submit) so the check runs
	before any GL posting is attempted.
	"""
	if not doc.get("rent_month"):
		return
	# Invoice attached directly on the Payment Entry form (instead of the
	# portal): advance Pending -> Uploaded so the portal/checker flow sees it.
	if doc.get("rent_invoice_file") and doc.get("rent_invoice_status") == "Pending":
		doc.rent_invoice_status = "Uploaded"
	if doc.docstatus != 1:
		return
	requires = doc.get("rent_payment_mode") == "External Bank - NEFT" or doc.get("rent_gst_applicable")
	if requires and doc.get("rent_invoice_status") != "Verified":
		frappe.throw(
			_("Rent invoice must be uploaded and Verified before this Payment Entry can be submitted.")
		)


@frappe.whitelist()
def get_admin_invoice_queue(status_filter=None, month=None, year=None):
	"""Draft rent Payment Entries requiring a landlord invoice (Admin Invoice Portal)."""
	_ensure_role(ADMIN_PORTAL_ROLES | REVIEWER_ROLES)

	conditions = [
		"pe.compliance IS NOT NULL AND pe.compliance != ''",
		"pe.rent_month IS NOT NULL AND pe.rent_month != ''",
		"pe.docstatus = 0",
		"(pe.rent_payment_mode = 'External Bank - NEFT' OR pe.rent_gst_applicable = 1)",
	]
	values = {}
	if status_filter and status_filter != "All":
		conditions.append("pe.rent_invoice_status = %(status_filter)s")
		values["status_filter"] = status_filter
	if month:
		conditions.append("pe.rent_month = %(month)s")
		values["month"] = month
	if year:
		conditions.append("pe.rent_year = %(year)s")
		values["year"] = int(year)

	return frappe.db.sql(
		f"""
		SELECT
			pe.name AS payment_entry,
			pe.compliance,
			pe.cost_center AS branch_name,
			pe.rent_month,
			pe.rent_year,
			pe.party AS landlord_name,
			pe.rent_payment_mode AS payment_mode,
			pe.rent_gst_applicable AS gst_applicable,
			pe.rent_gross_amount AS gross_rent,
			pe.rent_gst_amount AS gst_amount,
			pe.rent_tds_amount AS tds_amount,
			pe.rent_net_payable AS net_payable,
			pe.rent_invoice_number AS invoice_number,
			pe.rent_invoice_date AS invoice_date,
			pe.rent_invoice_amount AS invoice_amount,
			pe.rent_invoice_file AS invoice_file,
			pe.rent_invoice_status AS invoice_status,
			pe.rent_return_remarks AS return_remarks,
			pe.rent_resubmitted_on AS resubmitted_on,
			pe.docstatus
		FROM `tabPayment Entry` pe
		WHERE {' AND '.join(conditions)}
		ORDER BY FIELD(pe.rent_invoice_status, 'Rejected', 'Pending', 'Uploaded', 'Verified'),
			pe.rent_year DESC, pe.creation DESC
		""",
		values,
		as_dict=True,
	)


@frappe.whitelist()
def upload_or_resubmit_invoice(payment_entry, invoice_number, invoice_date, invoice_amount, invoice_file):
	"""Upload / resubmit the landlord invoice on a draft rent Payment Entry."""
	_ensure_role(ADMIN_PORTAL_ROLES)
	if not invoice_file:
		frappe.throw(_("Invoice Attachment is required."))

	doc = frappe.get_doc("Payment Entry", payment_entry)
	if not doc.get("rent_month"):
		frappe.throw(_("Not a rent Payment Entry."))
	if doc.docstatus != 0:
		frappe.throw(_("Cannot modify invoices on a submitted Payment Entry."))
	if doc.rent_invoice_status == "Verified":
		frappe.throw(_("Invoice is already verified."))

	was_rejected = doc.rent_invoice_status == "Rejected"
	doc.rent_invoice_number = invoice_number
	doc.rent_invoice_date = invoice_date
	doc.rent_invoice_amount = flt(invoice_amount)
	doc.rent_invoice_file = invoice_file
	doc.rent_invoice_status = "Uploaded"
	if was_rejected:
		doc.rent_resubmitted_on = now_datetime()

	# GST now follows the actual invoice amount; keep payable in sync while draft.
	if doc.rent_gst_applicable:
		doc.rent_gst_amount = round(max(0.0, flt(invoice_amount) - flt(doc.rent_gross_amount)), 2)
	doc.rent_net_payable = round(
		flt(doc.rent_gross_amount) + flt(doc.rent_gst_amount) - flt(doc.rent_tds_amount), 2
	)
	doc.paid_amount = doc.rent_net_payable
	doc.received_amount = doc.rent_net_payable

	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)
	return {"payment_entry": doc.name, "invoice_status": doc.rent_invoice_status}


@frappe.whitelist()
def review_payment_invoice(payment_entry, action, remarks=None):
	"""Verify or reject the landlord invoice on a draft rent Payment Entry."""
	_ensure_role(REVIEWER_ROLES)
	if action not in ("Verify", "Reject"):
		frappe.throw(_("Invalid action: {0}").format(action))
	if action == "Reject" and not (remarks or "").strip():
		frappe.throw(_("Return remarks are mandatory when rejecting an invoice."))

	doc = frappe.get_doc("Payment Entry", payment_entry)
	if not doc.get("rent_month"):
		frappe.throw(_("Not a rent Payment Entry."))
	if doc.docstatus != 0:
		frappe.throw(_("Cannot review invoices on a submitted Payment Entry."))

	if action == "Verify":
		if not doc.rent_invoice_file:
			frappe.throw(_("Cannot verify without an uploaded invoice attachment."))
		doc.rent_invoice_status = "Verified"
		doc.rent_return_remarks = ""
	else:
		doc.rent_invoice_status = "Rejected"
		doc.rent_return_remarks = remarks.strip()

	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)
	return {"payment_entry": doc.name, "invoice_status": doc.rent_invoice_status}


@frappe.whitelist()
def get_neft_export_rows(compliance_name, month=None, year=None):
	"""NEFT export rows from rent Payment Entries (External Bank - NEFT landlords)."""
	_ensure_role(REVIEWER_ROLES | ADMIN_PORTAL_ROLES)
	today = getdate()
	month = month or month_name[today.month]
	year = int(year or today.year)

	payment_entries = frappe.get_all(
		"Payment Entry",
		filters={
			"compliance": compliance_name,
			"rent_month": month,
			"rent_year": year,
			"rent_payment_mode": "External Bank - NEFT",
			"docstatus": ["!=", 2],
		},
		fields=[
			"name", "party", "rent_gross_amount", "rent_tds_amount", "rent_gst_amount",
			"rent_net_payable", "rent_invoice_number", "rent_invoice_status",
		],
	)
	rows = []
	for pe in payment_entries:
		supp = frappe.db.get_value(
			"Supplier", pe.party,
			["pan", "tax_id", "default_bank_account", "bank_name", "bank_account_no", "ifsc_code"],
			as_dict=True,
		) or {}
		bank = {}
		if supp.get("default_bank_account"):
			bank = frappe.db.get_value(
				"Bank Account", supp.default_bank_account,
				["bank", "bank_account_no", "branch_code"], as_dict=True,
			) or {}
		rows.append({
			"payment_entry": pe.name,
			"compliance": compliance_name,
			"rent_month": month,
			"rent_year": year,
			"landlord_name": pe.party,
			"landlord_pan": supp.get("pan") or supp.get("tax_id") or "",
			"bank_name": bank.get("bank") or supp.get("bank_name") or "",
			"bank_account_no": bank.get("bank_account_no") or supp.get("bank_account_no") or "",
			"ifsc_code": bank.get("branch_code") or supp.get("ifsc_code") or "",
			"gross_rent": pe.rent_gross_amount,
			"tds_amount": pe.rent_tds_amount,
			"gst_amount": pe.rent_gst_amount,
			"net_payable": pe.rent_net_payable,
			"invoice_number": pe.rent_invoice_number or "",
			"invoice_status": pe.rent_invoice_status or "",
		})
	return rows
