"""Rent payment generation on Payment Entry (replaces Rent Payment Schedule).

BRD flow kept, without the duplicate Schedule document:
monthly cron / manual generation creates a draft Payment Entry per landlord
with gross/GST/TDS/net calculation (including rent increments), Admin uploads
and reviewer verifies the landlord invoice for NEFT/GST rows, and submit is
blocked until the invoice is Verified. Payment Entries are the single
payment document; duplicate creation per period is prevented by reference_no.
"""

from calendar import month_name
from datetime import datetime
import random
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

import frappe
import requests
from frappe import _
from frappe.utils import flt, getdate, now_datetime, nowdate

FINACLE_FI_URL_DEFAULT = "https://smcprd.sahayog.net.in:2950/FISERVLET/fihttp"

ADMIN_PORTAL_ROLES = {"System Manager", "Compliance Master", "Compliance Executive", "Compliance User"}
REVIEWER_ROLES = {"System Manager", "Compliance Master", "Compliance Checker", "Rent Checker"}
GENERATOR_ROLES = ADMIN_PORTAL_ROLES | REVIEWER_ROLES

MONTH_NUMBERS = {name: i for i, name in enumerate(month_name) if name}


def _ensure_role(allowed_roles):
	if not (set(frappe.get_roles()) & allowed_roles):
		frappe.throw(_("You are not authorized to perform this action."), frappe.PermissionError)


def _resolve_month_year(date=None, month=None, year=None):
	"""The dialog sends one date; month/year stay as fallback for older callers."""
	if date:
		picked = getdate(date)
		return month_name[picked.month], picked.year
	today = getdate()
	return month or month_name[today.month], int(year or today.year)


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
		hold_reason = _get_supplier_payment_hold_reason(supplier)
		if hold_reason:
			skipped.append(f"{supplier} ({hold_reason})")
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
			"rent_invoice_status": "Invoice Pending" if _requires_invoice(row) else "Invoice Not Required",
		})
		pe.setup_party_account_field()
		pe.set_missing_values()
		pe.set_missing_ref_details()
		pe.flags.ignore_permissions = True
		pe.insert(ignore_permissions=True)
		created.append(pe.name)

	return {"created": created, "skipped": skipped}


@frappe.whitelist()
def generate_rent_payment_entries(compliance_name, month=None, year=None, date=None):
	"""Create draft Payment Entries for one Rent Compliance + month (manual button)."""
	_ensure_role(GENERATOR_ROLES | {"Rent Maker"})
	month, year = _resolve_month_year(date, month, year)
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


def _rent_invoice_required(doc):
	return bool(doc.get("rent_payment_mode") == "External Bank - NEFT" or doc.get("rent_gst_applicable"))


def sync_rent_invoice_workflow_state(doc, method=None):
	"""Keep rent invoice status in sync with Payment Workflow state."""
	if not doc.get("rent_month"):
		return
	state = (doc.get("workflow_state") or "").strip()
	if state in ("Verified", "Rejected", "Approved") and _rent_invoice_required(doc) and not doc.get("rent_invoice_file"):
		frappe.throw(_("Invoice is required and not uploaded yet. Reviewer cannot verify, reject, or approve until invoice is uploaded."))
	if state == "Verified":
		if not doc.get("rent_invoice_file"):
			frappe.throw(_("Cannot verify without an uploaded invoice attachment."))
		doc.rent_invoice_status = "Invoice Verified"
	elif state == "Rejected":
		if not (doc.get("rent_return_remarks") or "").strip():
			frappe.throw(_("Return remarks are mandatory when rejecting an invoice."))
		# Keep "Invoice Uploaded" when invoice was re-uploaded but workflow state not moved yet.
		if doc.get("rent_invoice_status") != "Invoice Uploaded":
			doc.rent_invoice_status = "Invoice Rejected"
	elif state == "Pending":
		# Invoice attached directly on the Payment Entry form: advance Pending -> Uploaded.
		if doc.get("rent_invoice_file") and doc.get("rent_invoice_status") in ("Invoice Pending", "", None):
			doc.rent_invoice_status = "Invoice Uploaded"


def validate_rent_payment_on_submit(doc, method=None):
	"""Block submitting a rent Payment Entry before its invoice is Verified (BRD Sec 6).

	Registered on Payment Entry `validate` (not on_submit) so the check runs
	before any GL posting is attempted.
	"""
	if not doc.get("rent_month"):
		return
	# Invoice attached directly on the Payment Entry form: advance Pending -> Uploaded.
	if doc.get("rent_invoice_file") and doc.get("rent_invoice_status") == "Invoice Pending":
		doc.rent_invoice_status = "Invoice Uploaded"
	if doc.docstatus != 1:
		return
	requires = doc.get("rent_payment_mode") == "External Bank - NEFT" or doc.get("rent_gst_applicable")
	if requires and doc.get("rent_invoice_status") != "Invoice Verified":
		frappe.throw(
			_("Rent invoice must be uploaded and Verified before this Payment Entry can be submitted.")
		)


@frappe.whitelist()
def upload_or_resubmit_invoice(payment_entry, invoice_number, invoice_date, invoice_amount, invoice_file):
	"""Upload / resubmit the landlord invoice on a draft rent Payment Entry."""
	_ensure_role(ADMIN_PORTAL_ROLES | {"Rent Maker"})
	if not invoice_file:
		frappe.throw(_("Invoice Attachment is required."))

	doc = frappe.get_doc("Payment Entry", payment_entry)
	if not doc.get("rent_month"):
		frappe.throw(_("Not a rent Payment Entry."))
	if doc.docstatus != 0:
		frappe.throw(_("Cannot modify invoices on a submitted Payment Entry."))
	if doc.rent_invoice_status == "Invoice Verified":
		frappe.throw(_("Invoice is already verified."))

	was_rejected = doc.rent_invoice_status == "Invoice Rejected" or (doc.get("workflow_state") == "Rejected")
	doc.rent_invoice_number = invoice_number
	doc.rent_invoice_date = invoice_date
	doc.rent_invoice_amount = flt(invoice_amount)
	doc.rent_invoice_file = invoice_file
	doc.rent_invoice_status = "Invoice Uploaded"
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

	if was_rejected:
		frappe.db.set_value("Payment Entry", payment_entry, "workflow_state", "Pending", update_modified=False)

	return {"payment_entry": doc.name, "invoice_status": "Invoice Uploaded"}



@frappe.whitelist()
def get_neft_export_rows(compliance_name, month=None, year=None, date=None):
	"""NEFT export rows from rent Payment Entries (External Bank - NEFT landlords)."""
	_ensure_role(REVIEWER_ROLES | ADMIN_PORTAL_ROLES | {"Rent Maker"})
	month, year = _resolve_month_year(date, month, year)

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


# --- Payment Entry form layout (business-flow order) -----------------------
# Standard fields keep their ERPNext design; only ordering, section
# labels and a few visibility/read-only properties are adjusted. Runs on
# every migrate (after_migrate hook) because DocType sync resets field
# order from ERPNext's JSON on each migrate.

_PAYMENT_DETAILS_FIELDS = [
	"naming_series", "payment_type", "company", "compliance",
	"column_break_5", "posting_date", "mode_of_payment", "bank_account",
]
_RENT_FIELDS = [
	"rent_payment_section",
	"rent_month", "rent_invoice_number", "rent_invoice_status",
	"rent_gst_applicable", "rent_gross_amount", "rent_tds_amount",
	"rent_col_break_1",
	"rent_year", "rent_invoice_date", "rent_invoice_file",
	"rent_invoice_amount", "rent_gst_amount", "rent_net_payable",
	"rent_return_remarks", "rent_resubmitted_on", "rent_payment_mode",
]
_PARTY_FIELDS = [
	"party_section", "party_type", "party", "party_name",
	"book_advance_payments_in_separate_party_account", "column_break_11",
	"party_bank_account", "contact_person", "contact_email",
	"apply_tds", "tax_withholding_category",
]
_ACCOUNTING_FIELDS = [
	"payment_accounts_section", "paid_from", "paid_from_account_currency",
	"column_break_18", "paid_to", "paid_to_account_currency",
	"cost_center", "project",
]
_AMOUNT_FIELDS = [
	"payment_amounts_section", "paid_amount", "source_exchange_rate",
	"base_paid_amount", "column_break_21", "received_amount",
	"target_exchange_rate", "base_received_amount",
	"reference_no", "reference_date", "clearance_date",
]
_MOVED_FIELDS = set(
	_PAYMENT_DETAILS_FIELDS + _RENT_FIELDS + _PARTY_FIELDS
	+ _ACCOUNTING_FIELDS + _AMOUNT_FIELDS
	+ ["type_of_payment", "rent_col_break_2", "rent_col_break_3", "rent_col_break_4"]
)


def organize_payment_entry_layout():
	"""Reorder Payment Entry fields into business-flow sections (after_migrate)."""
	if not frappe.db.exists("DocType", "Payment Entry"):
		return
	meta = frappe.get_meta("Payment Entry", cached=False)
	current = [f.fieldname for f in meta.fields]
	if "type_of_payment" not in current or "rent_payment_section" not in current:
		return

	present = set(current)

	def seg(names):
		return [n for n in names if n in present]

	payment_details = seg(["type_of_payment"] + _PAYMENT_DETAILS_FIELDS)
	rent = seg(_RENT_FIELDS)
	party = seg(_PARTY_FIELDS)
	accounting = seg(_ACCOUNTING_FIELDS)
	amount = seg(_AMOUNT_FIELDS)

	rest = [f for f in current if f not in _MOVED_FIELDS]
	final = payment_details + rent + party + accounting + amount + rest

	# Sanity: every current field except dropped rent column breaks stays once.
	dropped = {"rent_col_break_2", "rent_col_break_3", "rent_col_break_4"}
	if set(final) != present - dropped or len(final) != len(set(final)):
		frappe.logger("rent_payment").error(
			"Payment Entry layout reorder skipped: field set mismatch"
		)
		return

	# 1) Extra rent column breaks are obsolete in the 2-column layout.
	for break_name in ("rent_col_break_2", "rent_col_break_3", "rent_col_break_4"):
		cf_name = frappe.db.get_value(
			"Custom Field", {"dt": "Payment Entry", "fieldname": break_name}, "name"
		)
		if cf_name:
			frappe.delete_doc("Custom Field", cf_name, ignore_permissions=True, force=True)

	# 2) Standard fields: reorder via DocField idx.
	docfields = {
		r.fieldname: r.name
		for r in frappe.db.get_all(
			"DocField", filters={"parent": "Payment Entry"}, fields=["name", "fieldname"]
		)
	}
	for pos, fieldname in enumerate(final, 1):
		if fieldname in docfields:
			frappe.db.set_value("DocField", docfields[fieldname], "idx", pos, update_modified=False)

	# 3) Custom fields: re-anchor insert_after to the previous field.
	custom_names = {
		r.fieldname: r.name
		for r in frappe.db.get_all(
			"Custom Field", filters={"dt": "Payment Entry"}, fields=["name", "fieldname"]
		)
	}
	previous = None
	for fieldname in final:
		if fieldname in custom_names and previous:
			frappe.db.set_value(
				"Custom Field", custom_names[fieldname], "insert_after", previous,
				update_modified=False,
			)
		previous = fieldname

	# 4) Section labels for the business-flow sections (standard fields).
	for fieldname, label in (
		("type_of_payment", "Payment Details"),
		("rent_payment_section", "Rent & Invoice Details"),
		("party_section", "Party & Bank Details"),
		("payment_accounts_section", "Accounting Details"),
		("payment_amounts_section", "Payment Amount & Reference"),
	):
		frappe.make_property_setter(
			{
				"doctype": "Payment Entry",
				"fieldname": fieldname,
				"property": "label",
				"value": label,
			},
			is_system_generated=False,
		)

	# 5) Auto-fetched party/contact fields are read-only (standard fields).
	for fieldname in ("party_name", "contact_person", "contact_email"):
		frappe.make_property_setter(
			{
				"doctype": "Payment Entry",
				"fieldname": fieldname,
				"property": "read_only",
				"value": "1",
			},
			is_system_generated=False,
		)

	# 6) Conditional visibility on rent custom fields.
	cf_updates = {
		"rent_gst_amount": {"depends_on": "eval:doc.rent_gst_applicable || doc.rent_gst_amount"},
	}
	for fieldname in (
		"rent_invoice_number", "rent_invoice_date", "rent_invoice_amount", "rent_invoice_file",
	):
		cf_updates[fieldname] = {"depends_on": 'eval:doc.rent_invoice_status != "Invoice Not Required"'}
	for fieldname, props in cf_updates.items():
		if fieldname in custom_names:
			frappe.db.set_value("Custom Field", custom_names[fieldname], props, update_modified=False)

	frappe.clear_cache(doctype="Payment Entry")
	frappe.db.commit()


def ensure_payment_entry_status_indicators():
	"""Define Payment Entry status badge colors via DocType states.

	Draft yellow, Submitted green, Cancelled light grey. Runs on every
	migrate (after_migrate) because DocType sync resets states from
	ERPNext's JSON; also removes the earlier DocField property setter
	that targeted the wrong level.
	"""
	if not frappe.db.exists("DocType", "Payment Entry"):
		return
	frappe.db.delete(
		"Property Setter", {"doc_type": "Payment Entry", "property": "states"}
	)
	desired = [("Draft", "Yellow"), ("Submitted", "Green"), ("Cancelled", "Red")]
	existing = {
		(s.title, s.color)
		for s in frappe.db.get_all(
			"DocType State",
			filters={"parent": "Payment Entry", "parentfield": "states"},
			fields=["title", "color"],
		)
	}
	if existing == set(desired):
		return
	for row in frappe.db.get_all(
		"DocType State",
		filters={"parent": "Payment Entry", "parentfield": "states"},
		pluck="name",
	):
		frappe.delete_doc("DocType State", row, ignore_permissions=True, force=True)
	for title, color in desired:
		frappe.get_doc({
			"doctype": "DocType State",
			"title": title,
			"color": color,
			"parent": "Payment Entry",
			"parenttype": "DocType",
			"parentfield": "states",
		}).db_insert()
	frappe.clear_cache(doctype="Payment Entry")


def _account_number(account_name):
	return frappe.db.get_value("Account", account_name, "account_number") if account_name else None


def get_rent_gl_mapping(company, cost_center=None, state=None):
	"""Return Finacle GL codes and ERPNext Accounts for Rent, GST (state-wise), TDS, and RCM."""
	comp_doc = frappe.get_cached_doc("Company", company)
	sol_id = None
	if cost_center:
		cc = frappe.db.get_value(
			"Cost Center", cost_center, ["cost_center_number", "custom_state"], as_dict=True
		)
		if cc:
			sol_id = cc.get("cost_center_number")
			state = state or cc.get("custom_state")

	rent_account = comp_doc.get("custom_rent_account")
	rent_suffix = _account_number(rent_account)
	office_rent_gl = f"{sol_id}{rent_suffix}" if (sol_id and rent_suffix) else rent_suffix

	gst_account = comp_doc.get("custom_gst_account")
	if state:
		state_norm = state.strip().lower()
		for row in comp_doc.get("custom_state_gst_accounts") or []:
			if (row.state or "").strip().lower() == state_norm:
				gst_account = row.gst_account
				break

	tds_account = comp_doc.get("custom_tds_account")
	rcm_account = comp_doc.get("custom_rcm_account")
	return {
		"sol_id": sol_id,
		"state": state,
		"office_rent_account": rent_account,
		"office_rent_gl": office_rent_gl,
		"gst_account": gst_account,
		"gst_gl": _account_number(gst_account),
		"tds_account": tds_account,
		"tds_gl": _account_number(tds_account),
		"rcm_account": rcm_account,
		"rcm_gl": _account_number(rcm_account),
	}


def post_rent_split_journal_entry(doc, method=None):
	"""Create and submit split GL Journal Entry (Rent, State GST, TDS, Landlord Payable) on Rent Payment Entry submit."""
	if not doc.get("compliance") or flt(doc.get("rent_gross_amount")) <= 0:
		return
	if not frappe.db.get_value("Compliance", doc.compliance, "is_rent"):
		return

	je_ref = f"RENT-JE:{doc.name}"
	if frappe.db.exists("Journal Entry", {"cheque_no": je_ref, "docstatus": 1}):
		return

	gl = get_rent_gl_mapping(doc.company, doc.cost_center)
	gross = flt(doc.get("rent_gross_amount"))
	gst = flt(doc.get("rent_gst_amount"))
	tds = flt(doc.get("rent_tds_amount"))
	net = flt(doc.get("rent_net_payable"))
	rcm = round(gross * 0.18, 2) if not doc.get("rent_gst_applicable") else 0.0

	accounts = []
	if gross > 0 and gl.get("office_rent_account"):
		accounts.append({
			"account": gl["office_rent_account"],
			"debit_in_account_currency": gross,
			"cost_center": doc.cost_center,
		})
	if gst > 0 and gl.get("gst_account"):
		accounts.append({
			"account": gl["gst_account"],
			"debit_in_account_currency": gst,
			"cost_center": doc.cost_center,
		})
	if rcm > 0 and gl.get("gst_account") and gl.get("rcm_account"):
		accounts.append({
			"account": gl["gst_account"],
			"debit_in_account_currency": rcm,
			"cost_center": doc.cost_center,
		})
		accounts.append({
			"account": gl["rcm_account"],
			"credit_in_account_currency": rcm,
			"cost_center": doc.cost_center,
		})
	if tds > 0 and gl.get("tds_account"):
		accounts.append({
			"account": gl["tds_account"],
			"credit_in_account_currency": tds,
			"cost_center": doc.cost_center,
		})
	if net > 0 and doc.paid_to:
		accounts.append({
			"account": doc.paid_to,
			"party_type": doc.party_type,
			"party": doc.party,
			"credit_in_account_currency": net,
			"cost_center": doc.cost_center,
		})

	if not accounts:
		return

	je = frappe.get_doc({
		"doctype": "Journal Entry",
		"voucher_type": "Journal Entry",
		"company": doc.company,
		"posting_date": doc.posting_date,
		"cheque_no": je_ref,
		"cheque_date": doc.posting_date,
		"user_remark": f"Rent GL Split for {doc.name} ({doc.compliance}) | {doc.party}",
		"accounts": accounts,
	})
	je.flags.ignore_permissions = True
	je.insert(ignore_permissions=True)
	je.submit()


def cancel_rent_split_journal_entry(doc, method=None):
	"""Cancel linked split GL Journal Entry when Rent Payment Entry is cancelled."""
	je_ref = f"RENT-JE:{doc.name}"
	for je_name in frappe.get_all("Journal Entry", filters={"cheque_no": je_ref, "docstatus": 1}, pluck="name"):
		je = frappe.get_doc("Journal Entry", je_name)
		je.flags.ignore_permissions = True
		je.cancel()


@frappe.whitelist()
def build_finacle_legs(payment_entry_name):
	"""Build balanced multi-leg Finacle transaction payload for a Rent Payment Entry."""
	pe = frappe.get_doc("Payment Entry", payment_entry_name)
	gl = get_rent_gl_mapping(pe.company, pe.cost_center)
	gross = flt(pe.get("rent_gross_amount"))
	gst = flt(pe.get("rent_gst_amount"))
	tds = flt(pe.get("rent_tds_amount"))
	net = flt(pe.get("rent_net_payable"))
	rcm = round(gross * 0.18, 2) if not pe.get("rent_gst_applicable") else 0.0

	month_label = (pe.get("rent_month") or "").upper()[:3]
	ll_acc = frappe.db.get_value(
		"Compliance Landlord Item",
		{"parent": pe.compliance, "supplier": pe.party},
		["sahayog_account_no", "bank_account_no", "ifsc_code"],
		as_dict=True,
	) or {}
	party_foracid = (
		ll_acc.get("sahayog_account_no")
		if pe.get("rent_payment_mode") == "Sahayog Savings Account"
		else ll_acc.get("bank_account_no")
	)

	legs = []
	if gross > 0:
		legs.append({"foracid": gl.get("office_rent_gl"), "sol_id": gl.get("sol_id"), "part_tran_type": "D", "amount": gross, "particulars": f"BEING RENT PAID FOR {month_label} MONTH"})
	if gst > 0:
		legs.append({"foracid": gl.get("gst_gl"), "sol_id": (gl.get("gst_gl") or "")[:4], "part_tran_type": "D", "amount": gst, "particulars": f"GST INPUT ON RENT {month_label}"})
	if rcm > 0:
		legs.append({"foracid": gl.get("gst_gl"), "sol_id": (gl.get("gst_gl") or "")[:4], "part_tran_type": "D", "amount": rcm, "particulars": f"RCM INPUT ON RENT {month_label}"})
		legs.append({"foracid": gl.get("rcm_gl"), "sol_id": (gl.get("rcm_gl") or "")[:4], "part_tran_type": "C", "amount": rcm, "particulars": f"RCM ON RENT FROM {pe.party}"[:30]})
	if tds > 0:
		legs.append({"foracid": gl.get("tds_gl"), "sol_id": (gl.get("tds_gl") or "")[:4], "part_tran_type": "C", "amount": tds, "particulars": f"TDS DEDUCTED FROM {pe.party}"[:30]})
	if net > 0:
		legs.append({"foracid": party_foracid, "sol_id": gl.get("sol_id"), "part_tran_type": "C", "amount": net, "payment_mode": pe.get("rent_payment_mode"), "ifsc_code": ll_acc.get("ifsc_code"), "particulars": f"BEING RENT PAID FOR {month_label} MONTH"})

	total_dr = round(sum(l["amount"] for l in legs if l["part_tran_type"] == "D"), 2)
	total_cr = round(sum(l["amount"] for l in legs if l["part_tran_type"] == "C"), 2)
	return {"payment_entry": pe.name, "balanced": total_dr == total_cr, "total_dr": total_dr, "total_cr": total_cr, "legs": legs}


def _get_finacle_config():
	fi_url = frappe.db.get_single_value("Compliance Setting", "finacle_fi_url")
	if not fi_url:
		fi_url = frappe.db.get_single_value("System Settings", "finacle_fi_url")
	return {
		"url": (fi_url or "").strip() or FINACLE_FI_URL_DEFAULT,
		"bank_id": "01",
		"channel_id": "COR",
		"timeout": 30,
		"verify_ssl": False,
	}


def _build_xfer_trn_add_xml(legs, current_date, guid, bank_id="01", channel_id="COR"):
	part_recs = []
	for leg in legs:
		particulars = xml_escape((leg.get("particulars") or "RENT PAYMENT")[:50])
		acct_id = xml_escape(str(leg.get("foracid") or "").strip())
		amt = f"{flt(leg.get('amount')):.2f}"
		part_recs.append(
			f"""                    <PartTrnRec>
                        <AcctId>
                            <AcctId>{acct_id}</AcctId>
                        </AcctId>
                        <CreditDebitFlg>{leg["part_tran_type"]}</CreditDebitFlg>
                        <TrnAmt>
                            <amountValue>{amt}</amountValue>
                            <currencyCode>INR</currencyCode>
                        </TrnAmt>
                        <TrnParticulars>{particulars}</TrnParticulars>
                        <PartTrnRmks>{particulars}</PartTrnRmks>
                        <ValueDt>{current_date}</ValueDt>
                    </PartTrnRec>"""
		)

	details_xml = "\n".join(part_recs)
	return f"""<?xml version="1.0" encoding="UTF-8"?>
<FIXML xsi:schemaLocation="http://www.finacle.com/fixml XferTrnAdd.xsd" xmlns="http://www.finacle.com/fixml" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
    <Header>
        <RequestHeader>
            <MessageKey>
                <RequestUUID>{guid}</RequestUUID>
                <ServiceRequestId>XferTrnAdd</ServiceRequestId>
                <ServiceRequestVersion>10.2</ServiceRequestVersion>
                <ChannelId>{xml_escape(channel_id)}</ChannelId>
                <LanguageId></LanguageId>
            </MessageKey>
            <RequestMessageInfo>
                <BankId>{xml_escape(bank_id)}</BankId>
                <TimeZone></TimeZone>
                <EntityId></EntityId>
                <EntityType></EntityType>
                <ArmCorrelationId></ArmCorrelationId>
                <MessageDateTime>{current_date}</MessageDateTime>
            </RequestMessageInfo>
            <Security>
                <Token>
                    <PasswordToken>
                        <UserId></UserId>
                        <Password></Password>
                    </PasswordToken>
                </Token>
            </Security>
        </RequestHeader>
    </Header>
    <Body>
        <XferTrnAddRequest>
            <XferTrnAddRq>
                <XferTrnHdr>
                    <TrnType>T</TrnType>
                    <TrnSubType>CI</TrnSubType>
                </XferTrnHdr>
                <XferTrnDetail>
{details_xml}
                </XferTrnDetail>
            </XferTrnAddRq>
        </XferTrnAddRequest>
    </Body>
</FIXML>"""


def _parse_xfer_trn_add_response(xml_text):
	"""Extract Status, TrnId, and optional error description from Finacle XML."""
	root = ET.fromstring(xml_text)

	def find_first(tag_name):
		for el in root.iter():
			if el.tag.rsplit("}", 1)[-1] == tag_name and el.text:
				return el.text.strip()
		return ""

	return {
		"status": find_first("Status"),
		"trn_id": find_first("TrnId"),
		"error_desc": find_first("ErrorDesc") or find_first("ErrorCode"),
	}


def _mark_finacle_sync(pe_name, status, trn_id="", error=""):
	values = {
		"finacle_sync_status": status,
		"finacle_tran_id": trn_id or "",
		"finacle_error": (error or "")[:500],
	}
	if status == "Success":
		values["finacle_synced_at"] = now_datetime()
	frappe.db.set_value("Payment Entry", pe_name, values, update_modified=True)
	frappe.db.commit()


def _get_supplier_payment_hold_reason(supplier):
	"""Return a reason string if Supplier is disabled or blocked for Payments."""
	if not supplier:
		return None
	info = frappe.db.get_value(
		"Supplier",
		supplier,
		["disabled", "on_hold", "hold_type", "release_date"],
		as_dict=True,
	)
	if not info:
		return None
	if info.get("disabled"):
		return f"Supplier {supplier} is disabled."
	if info.get("on_hold") and (info.get("hold_type") or "All") in ("All", "Payments"):
		release_date = info.get("release_date")
		if not release_date or getdate(nowdate()) < getdate(release_date):
			return f"Supplier {supplier} is on hold for Payments."
	return None


def _post_finacle_xfer_trn(payment_entry_name):
	"""Post a single submitted Sahayog Savings rent Payment Entry to Finacle XferTrnAdd."""
	pe = frappe.get_doc("Payment Entry", payment_entry_name)
	if pe.docstatus != 1:
		frappe.throw(_("Only submitted Payment Entries can be synced to Finacle."))
	if pe.get("rent_payment_mode") != "Sahayog Savings Account":
		frappe.throw(_("Finacle XferTrnAdd only supports 'Sahayog Savings Account' rent payments."))
	if pe.get("finacle_sync_status") == "Success":
		return {"payment_entry": pe.name, "status": "Success", "trn_id": pe.get("finacle_tran_id") or ""}

	hold_reason = _get_supplier_payment_hold_reason(pe.party)
	if hold_reason:
		frappe.throw(_(hold_reason))

	payload = build_finacle_legs(pe.name)
	legs = payload.get("legs") or []
	if not payload.get("balanced") or not legs:
		err = f"Unbalanced Finacle legs (DR={payload.get('total_dr')}, CR={payload.get('total_cr')})"
		_mark_finacle_sync(pe.name, "Failed", error=err)
		return {"payment_entry": pe.name, "status": "Failed", "error": err}

	missing = [l for l in legs if not str(l.get("foracid") or "").strip()]
	if missing:
		err = "Missing Finacle account number (foracid) on one or more legs."
		_mark_finacle_sync(pe.name, "Failed", error=err)
		return {"payment_entry": pe.name, "status": "Failed", "error": err}

	cfg = _get_finacle_config()
	current_date = datetime.now().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
	guid = random.randint(1000000000, 9999999999)
	xml_data = _build_xfer_trn_add_xml(legs, current_date, guid, cfg["bank_id"], cfg["channel_id"])

	try:
		response = requests.post(
			cfg["url"],
			data=xml_data,
			headers={"Content-Type": "application/xml"},
			verify=cfg["verify_ssl"],
			timeout=cfg["timeout"],
		)
		if response.status_code != 200:
			err = f"HTTP {response.status_code}: {response.text[:300]}"
			_mark_finacle_sync(pe.name, "Failed", error=err)
			return {"payment_entry": pe.name, "status": "Failed", "error": err}

		parsed = _parse_xfer_trn_add_response(response.text)
		if parsed["status"] == "SUCCESS":
			_mark_finacle_sync(pe.name, "Success", trn_id=parsed["trn_id"])
			return {"payment_entry": pe.name, "status": "Success", "trn_id": parsed["trn_id"]}

		err = parsed["error_desc"] or f"Finacle status: {parsed['status'] or 'UNKNOWN'}"
		_mark_finacle_sync(pe.name, "Failed", trn_id=parsed["trn_id"], error=err)
		return {"payment_entry": pe.name, "status": "Failed", "trn_id": parsed["trn_id"], "error": err}
	except Exception as exc:
		err = str(exc)
		_mark_finacle_sync(pe.name, "Failed", error=err)
		return {"payment_entry": pe.name, "status": "Failed", "error": err}


@frappe.whitelist()
def sync_payment_entry_to_finacle(payment_entry_name):
	"""Manual/individual Finacle XferTrnAdd sync for a single Rent Payment Entry."""
	_ensure_role(GENERATOR_ROLES)
	return _post_finacle_xfer_trn(payment_entry_name)


def sync_pending_rent_payments_to_finacle(batch_size=40):
	"""Scheduled bulk sync of submitted Sahayog Savings rent Payment Entries to Finacle."""
	pending = frappe.get_all(
		"Payment Entry",
		filters={
			"docstatus": 1,
			"rent_payment_mode": "Sahayog Savings Account",
			"finacle_sync_status": "Pending",
			"compliance": ["is", "set"],
		},
		fields=["name", "party"],
		order_by="creation asc",
		limit=batch_size,
	)
	if not pending:
		return {"processed": 0, "synced": 0, "failed": 0}

	synced = 0
	failed = 0
	processed = 0
	for row in pending:
		if _get_supplier_payment_hold_reason(row.party):
			continue
		pe_name = row.name
		processed += 1
		try:
			res = _post_finacle_xfer_trn(pe_name)
			if res.get("status") == "Success":
				synced += 1
			else:
				failed += 1
		except Exception:
			failed += 1
			frappe.log_error(frappe.get_traceback(), f"Finacle sync failed for {pe_name}")

	return {"processed": processed, "synced": synced, "failed": failed}
