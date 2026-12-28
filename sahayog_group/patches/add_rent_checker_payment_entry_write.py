import frappe


def execute():
	"""Allow Rent Checker/Master to apply Payment Workflow actions on rent Payment Entries."""
	if not frappe.db.exists("DocType", "Payment Entry"):
		return
	from frappe.permissions import add_permission, update_permission_property

	for role in ("Rent Checker", "Rent Master"):
		if not frappe.db.exists("Custom DocPerm", {"parent": "Payment Entry", "role": role}):
			add_permission("Payment Entry", role, 0)
		submit = 1 if role == "Rent Checker" else 0
		for perm, value in (
			("read", 1), ("write", 1), ("create", 0), ("delete", 0),
			("submit", submit), ("cancel", 0), ("amend", 0),
		):
			try:
				update_permission_property("Payment Entry", role, 0, perm, value)
			except Exception:
				pass
