import frappe
from frappe import _
from frappe.utils import flt

from sahayog_group.sahayog_group.rent_payment import get_rent_gl_mapping


def execute(filters=None):
	filters = filters or {}
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"fieldname": "payment_entry", "label": _("Payment Entry"), "fieldtype": "Link", "options": "Payment Entry", "width": 150},
		{"fieldname": "posting_date", "label": _("Posting Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "party", "label": _("Landlord"), "fieldtype": "Link", "options": "Supplier", "width": 180},
		{"fieldname": "cost_center", "label": _("Branch"), "fieldtype": "Link", "options": "Cost Center", "width": 170},
		{"fieldname": "sol_id", "label": _("SOL ID"), "fieldtype": "Data", "width": 75},
		{"fieldname": "state", "label": _("State"), "fieldtype": "Data", "width": 130},
		{"fieldname": "office_rent_gl", "label": _("Office Rent GL"), "fieldtype": "Data", "width": 145},
		{"fieldname": "gross", "label": _("Office Rent"), "fieldtype": "Currency", "width": 115},
		{"fieldname": "gst_gl", "label": _("GST GL"), "fieldtype": "Data", "width": 145},
		{"fieldname": "gst", "label": _("GST Input"), "fieldtype": "Currency", "width": 105},
		{"fieldname": "tds_gl", "label": _("TDS GL"), "fieldtype": "Data", "width": 145},
		{"fieldname": "tds", "label": _("TDS"), "fieldtype": "Currency", "width": 100},
		{"fieldname": "rcm_gl", "label": _("RCM GL"), "fieldtype": "Data", "width": 145},
		{"fieldname": "rcm", "label": _("RCM"), "fieldtype": "Currency", "width": 100},
		{"fieldname": "net", "label": _("Net Paid"), "fieldtype": "Currency", "width": 115},
		{"fieldname": "journal_entry", "label": _("Journal Entry"), "fieldtype": "Link", "options": "Journal Entry", "width": 150},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 95},
	]


def get_data(filters):
	conditions = ["pe.docstatus != 2", "c.is_rent = 1"]
	values = {}
	if filters.get("company"):
		conditions.append("pe.company = %(company)s")
		values["company"] = filters["company"]
	if filters.get("from_date"):
		conditions.append("pe.posting_date >= %(from_date)s")
		values["from_date"] = filters["from_date"]
	if filters.get("to_date"):
		conditions.append("pe.posting_date <= %(to_date)s")
		values["to_date"] = filters["to_date"]
	if filters.get("cost_center"):
		conditions.append("pe.cost_center = %(cost_center)s")
		values["cost_center"] = filters["cost_center"]

	rows = frappe.db.sql(
		f"""
		SELECT
			pe.name AS payment_entry,
			pe.posting_date,
			pe.company,
			pe.party,
			pe.cost_center,
			pe.docstatus,
			pe.rent_gst_applicable,
			pe.rent_gross_amount,
			pe.rent_gst_amount,
			pe.rent_tds_amount,
			pe.rent_net_payable
		FROM `tabPayment Entry` pe
		INNER JOIN `tabCompliance` c ON c.name = pe.compliance
		WHERE {" AND ".join(conditions)}
		ORDER BY pe.posting_date DESC, pe.name DESC
		""",
		values,
		as_dict=True,
	)

	je_map = dict(
		frappe.db.sql(
			"""
			SELECT cheque_no, name
			FROM `tabJournal Entry`
			WHERE cheque_no LIKE 'RENT-JE:%' AND docstatus = 1
			"""
		)
	)

	out = []
	for r in rows:
		gl = get_rent_gl_mapping(r.company, r.cost_center)
		gross = flt(r.rent_gross_amount)
		gst = flt(r.rent_gst_amount)
		rcm = round(gross * 0.18, 2) if not r.rent_gst_applicable else 0.0
		out.append({
			"payment_entry": r.payment_entry,
			"posting_date": r.posting_date,
			"party": r.party,
			"cost_center": r.cost_center,
			"sol_id": gl.get("sol_id"),
			"state": gl.get("state"),
			"office_rent_gl": gl.get("office_rent_gl"),
			"gross": gross,
			"gst_gl": gl.get("gst_gl"),
			"gst": gst if gst > 0 else rcm,
			"tds_gl": gl.get("tds_gl"),
			"tds": flt(r.rent_tds_amount),
			"rcm_gl": gl.get("rcm_gl"),
			"rcm": rcm,
			"net": flt(r.rent_net_payable),
			"journal_entry": je_map.get(f"RENT-JE:{r.payment_entry}"),
			"status": "Submitted" if r.docstatus == 1 else "Draft",
		})
	return out
