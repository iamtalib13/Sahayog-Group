import frappe


def execute():
	"""Re-sync Compliance MS sidebar from app JSON (Rent Payment Schedule link removed)."""
	if frappe.db.exists("DocType", "Sidebar"):
		frappe.reload_doc("sahayog_group", "sidebar", "compliance_ms", force=True)
	frappe.db.commit()
