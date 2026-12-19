import frappe


def execute():
	"""Ensure GST category exists in Compliance Category."""
	cat = "GST"
	if not frappe.db.exists("Compliance Category", {"category": cat}):
		doc = frappe.get_doc(
			{
				"doctype": "Compliance Category",
				"category": cat,
				"description": "Compliance related to GST registration, periodic returns, filings, and tax reconciliations.",
				"is_active": 1,
			}
		)
		doc.insert(ignore_permissions=True)
		frappe.db.commit()
