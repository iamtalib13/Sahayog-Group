import frappe


DEFAULT_INSURERS = [
	"ICICI Lombard",
	"The Oriental Insurance Company Limited",
]


def execute():
	"""Seed default Insurer records and any existing insurer strings from Compliance / Compliance Request."""
	if not frappe.db.exists("DocType", "Insurer"):
		return

	names = list(DEFAULT_INSURERS)
	for doctype in ("Compliance", "Compliance Request"):
		if frappe.db.exists("DocType", doctype) and frappe.db.has_column(doctype, "insurer"):
			existing = frappe.db.sql_list(
				f"SELECT DISTINCT insurer FROM `tab{doctype}` WHERE insurer IS NOT NULL AND insurer != ''"
			)
			for val in existing:
				val = (val or "").strip()
				if val and val not in names:
					names.append(val)

	for name in names:
		if not frappe.db.exists("Insurer", name):
			frappe.get_doc({"doctype": "Insurer", "insurer_name": name}).insert(ignore_permissions=True)

	frappe.db.commit()
