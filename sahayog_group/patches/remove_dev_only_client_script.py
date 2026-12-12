import frappe


def execute():
	"""Remove dev-site-only Client Script; its logic now lives in code.

	"Compliance - Hide Assignment Tab for Rent" (created via UI on one site
	only) auto-populated Zone/State from Branch and hid Assignment/Risk
	fields for Rent. That behaviour is now codified in compliance.js
	(branch handler) and compliance.json depends_on rules, so the DB
	script is redundant and would only exist on sites cloned from dev.
	Also ensure the Page custom permission for Compliance User exists.
	"""
	if frappe.db.exists("Client Script", "Compliance - Hide Assignment Tab for Rent"):
		frappe.delete_doc(
			"Client Script",
			"Compliance - Hide Assignment Tab for Rent",
			ignore_permissions=True,
			force=True,
		)

	if frappe.db.exists("Role", "Compliance User") and not frappe.db.exists(
		"Custom DocPerm", {"parent": "Page", "role": "Compliance User"}
	):
		frappe.get_doc({
			"doctype": "Custom DocPerm",
			"parent": "Page",
			"parenttype": "DocType",
			"parentfield": "permissions",
			"role": "Compliance User",
			"read": 1,
			"permlevel": 0,
		}).insert(ignore_permissions=True)

	frappe.db.commit()
