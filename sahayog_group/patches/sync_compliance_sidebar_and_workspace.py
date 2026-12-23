import frappe


def execute():
	"""Sync Compliance MS workspace, sidebar, and dashboard page in database."""
	if frappe.db.exists("DocType", "Sidebar"):
		frappe.reload_doc("sahayog_group", "sidebar", "compliance_ms", force=True)

	if frappe.db.exists("DocType", "Workspace"):
		frappe.reload_doc("sahayog_group", "workspace", "compliance_management", force=True)

	if frappe.db.exists("DocType", "Page"):
		frappe.reload_doc("sahayog_group", "page", "compliance_dashboard", force=True)
