import frappe


def execute():
	"""Give Rent Checker the access needed to review rent invoices.

	- Payment Entry: read access so the role can open rent Payment Entries.
	- General Ledger report: role access so it appears in sidebar/reports,
	  plus report permission on GL Entry (its ref_doctype) or the report
	  throws "You don't have permission to get a report on: GL Entry".
	- Compliance Category: handled in DocType JSON; reload here for safety.
	"""
	_ensure_payment_entry_read()
	_ensure_general_ledger_role()
	_ensure_gl_entry_report()
	frappe.reload_doc("sahayog_group", "doctype", "compliance_category", force=True)


def _ensure_payment_entry_read():
	if not frappe.db.exists("DocType", "Payment Entry"):
		return
	from frappe.permissions import add_permission, update_permission_property

	if not frappe.db.exists("Custom DocPerm", {"parent": "Payment Entry", "role": "Rent Checker"}):
		add_permission("Payment Entry", "Rent Checker", 0)

	for perm, value in (("read", 1), ("email", 1), ("print", 1), ("report", 1), ("export", 1)):
		update_permission_property("Payment Entry", "Rent Checker", 0, perm, value)


def _ensure_gl_entry_report():
	if not frappe.db.exists("DocType", "GL Entry"):
		return
	from frappe.permissions import add_permission, update_permission_property

	if not frappe.db.exists("Custom DocPerm", {"parent": "GL Entry", "role": "Rent Checker"}):
		add_permission("GL Entry", "Rent Checker", 0)

	for perm, value in (("read", 1), ("report", 1), ("export", 1)):
		update_permission_property("GL Entry", "Rent Checker", 0, perm, value)


def _ensure_general_ledger_role():
	if not frappe.db.exists("Report", "General Ledger"):
		return
	doc = frappe.get_doc("Report", "General Ledger")
	if any((row.role or "").strip() == "Rent Checker" for row in doc.get("roles") or []):
		return
	doc.append("roles", {"role": "Rent Checker"})
	doc.save(ignore_permissions=True)
