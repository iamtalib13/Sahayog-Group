import frappe

RENT_ROLES = ("Rent Master", "Rent Checker")


def execute():
	"""Disable manual Payment Entry creation for rent roles.

	Rent Master/Rent Checker must not use the list-view "Add Payment
	Entry" (New) button; rent entries are created only via the
	Compliance "Create Payment Entries" generation flow, which inserts
	with ignore_permissions=True and is unaffected by this change.
	"""
	if not frappe.db.exists("DocType", "Payment Entry"):
		return
	from frappe.permissions import add_permission, update_permission_property

	for role in RENT_ROLES:
		if not frappe.db.exists("Custom DocPerm", {"parent": "Payment Entry", "role": role}):
			add_permission("Payment Entry", role, 0)
		update_permission_property("Payment Entry", role, 0, "create", 0)
