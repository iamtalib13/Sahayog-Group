import frappe


def execute():
	"""Move Finacle FI URL setting to Compliance Setting (single doctype)."""
	old = frappe.db.get_single_value("System Settings", "finacle_fi_url")
	if old and not frappe.db.get_single_value("Compliance Setting", "finacle_fi_url"):
		frappe.db.set_single_value("Compliance Setting", "finacle_fi_url", old)

	for fieldname in ("finacle_fi_url", "finacle_integration_tab"):
		cf_name = frappe.db.get_value("Custom Field", {"dt": "System Settings", "fieldname": fieldname})
		if cf_name:
			frappe.delete_doc("Custom Field", cf_name, ignore_permissions=True)
