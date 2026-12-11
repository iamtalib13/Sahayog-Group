import frappe


def execute():
	"""Sync Compliance MS sidebar with ERPNext Employee link."""
	if frappe.db.exists("DocType", "Sidebar"):
		frappe.reload_doc("sahayog_group", "sidebar", "compliance_ms", force=True)
